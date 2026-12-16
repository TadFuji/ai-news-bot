import os
import re
import json
import time
import datetime
import tempfile
from threading import Lock

import rss_client
from ai_client import process_with_gemini
from article_extractor import enrich_with_full_text
from reader_feeds import reader_feed_signals
from config import (
    NEWS_BOT_OUTPUT_DIR,
    AI_KEYWORDS,
    JST,
    STAGE1_MAX_ARTICLES,
    STAGE1_OUTPUT_MAX_ARTICLES,
    TIER_MIN_QUOTAS,
    MAX_PER_SOURCE_IN_POOL,
    READER_CONTEXT_SOURCES,
    morning_feeds,
    get_feed_tier,
)
from dotenv import load_dotenv

load_dotenv()

# キーワードを正規表現パターンに事前コンパイル（大文字小文字無視）
_KEYWORD_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in AI_KEYWORDS),
    re.IGNORECASE,
)


def save_candidates_atomic(filepath, output_data):
    """Never truncate a valid same-minute candidate file during a retry."""
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=os.path.dirname(filepath),
                                         prefix=".candidates-", suffix=".tmp",
                                         delete=False) as temp:
            temp_path = temp.name
            json.dump(output_data, temp, indent=2, ensure_ascii=False)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_path, filepath)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def filter_by_time(articles, hours=24):
    """Filter articles published within the last N hours."""
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)
    filtered = [a for a in articles if a.get('published') and a['published'] >= cutoff]
    return filtered


_TIER_BONUSES = {1: 3.0, 2: 1.5, 3: 0.0}


def _published_utc(article: dict) -> datetime.datetime:
    """Return aware UTC published datetime, or datetime.min (UTC) when missing."""
    pub = article.get("published")
    if isinstance(pub, datetime.datetime):
        if pub.tzinfo is None:
            return pub.replace(tzinfo=datetime.timezone.utc)
        return pub
    return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def score_articles(
    articles: list[dict],
    now: datetime.datetime | None = None,
) -> list[dict]:
    """キーワード・ソースTier・鮮度で優先度スコアを算出して降順ソートする。"""
    ref_now = now or datetime.datetime.now(datetime.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=datetime.timezone.utc)

    scored = []
    for a in articles:
        title = a.get('title', '') or ''
        summary = a.get('summary', '') or ''
        source = a.get("source", "")
        if source in READER_CONTEXT_SOURCES:
            rel, title_match, reader_bonus = reader_feed_signals(title, summary)
        else:
            rel = len(_KEYWORD_PATTERN.findall(f"{title} {summary}"))
            title_match = bool(_KEYWORD_PATTERN.search(title))
            reader_bonus = reader_feed_signals(title, summary)[2] if rel else 0.0
        a['_relevance'] = rel

        if rel == 0:
            a['_priority_score'] = 0.0
        else:
            tier = get_feed_tier(source)
            tier_bonus = _TIER_BONUSES.get(tier, 0.0)
            rel_score = min(rel, 5) * 0.8
            title_bonus = 1.5 if title_match else 0.0
            pub = a.get('published')
            if isinstance(pub, datetime.datetime):
                pub_aware = pub if pub.tzinfo is not None else pub.replace(tzinfo=datetime.timezone.utc)
                age_hours = max(0.0, (ref_now - pub_aware).total_seconds() / 3600.0)
                freshness = max(0.0, 1.0 - age_hours / 24.0) * 3.0
            else:
                freshness = 0.0
            a['_priority_score'] = tier_bonus + rel_score + title_bonus + freshness + reader_bonus

        scored.append(a)

    # AI関連度 > 0 を優先、次に _priority_score 降順、公開日時降順
    scored.sort(
        key=lambda x: (
            x['_relevance'] > 0,
            x['_priority_score'],
            _published_utc(x),
        ),
        reverse=True,
    )
    return scored


def select_tiered_candidates(
    scored_articles: list[dict],
    total: int = STAGE1_MAX_ARTICLES,
    quotas: dict[int, int] = TIER_MIN_QUOTAS,
    max_per_source: int = MAX_PER_SOURCE_IN_POOL,
) -> list[dict]:
    """Tier別の最低確保枠とソース上限を守りつつ上位候補を選出する。"""
    if not scored_articles or total <= 0:
        return []

    ordered = sorted(
        enumerate(scored_articles),
        key=lambda item: (
            item[1].get("_relevance", 0) > 0,
            item[1].get("_priority_score", 0.0),
            _published_utc(item[1]),
        ),
        reverse=True,
    )
    relevant = [(idx, a) for idx, a in ordered if a.get("_relevance", 0) > 0]
    non_relevant = [
        (idx, a) for idx, a in ordered
        if a.get("_relevance", 0) <= 0 and a.get("source", "") not in READER_CONTEXT_SOURCES
    ]

    selected: list[dict] = []
    selected_set: set[int] = set()
    source_counts: dict[str, int] = {}

    def _try_select(idx: int, article: dict, enforce_cap: bool) -> bool:
        if idx in selected_set or len(selected) >= total:
            return False
        src = article.get("source", "")
        if enforce_cap and source_counts.get(src, 0) >= max_per_source:
            return False
        selected_set.add(idx)
        selected.append(article)
        source_counts[src] = source_counts.get(src, 0) + 1
        return True

    # 1. AI関連記事から各 Tier の最低枠を確保（ソース上限あり）
    for tier in sorted(quotas.keys()):
        quota = max(0, quotas.get(tier, 0))
        picked = 0
        for idx, article in relevant:
            if len(selected) >= total or picked >= quota:
                break
            if get_feed_tier(article.get("source", "")) != tier:
                continue
            if _try_select(idx, article, enforce_cap=True):
                picked += 1

    # 2. 残り枠を全体の _priority_score 降順で補充（ソース上限あり）
    for idx, article in relevant:
        if len(selected) >= total:
            break
        _try_select(idx, article, enforce_cap=True)

    # 3. 枠に満たない場合はソース上限を緩和して AI関連記事から補充
    for idx, article in relevant:
        if len(selected) >= total:
            break
        _try_select(idx, article, enforce_cap=False)

    # 4. それでも不足する場合のみ非AI記事から補充（上限あり → 緩和の順）
    for enforce_cap in (True, False):
        if len(selected) >= total:
            break
        for idx, article in non_relevant:
            if len(selected) >= total:
                break
            _try_select(idx, article, enforce_cap=enforce_cap)

    selected.sort(
        key=lambda x: (
            x.get("_relevance", 0) > 0,
            x.get("_priority_score", 0.0),
            _published_utc(x),
        ),
        reverse=True,
    )
    return selected


_collection_lock = Lock()


def collect_from_rss_feeds(health_dir=None):
    """Collect both groups in one pass, with a single feed health report."""
    # The daily collector runs in its own process. The shared RSS client reads
    # its configuration at module level, before dispatching per-feed workers.
    with _collection_lock:
        previous = rss_client.RSS_FEEDS
        try:
            rss_client.RSS_FEEDS = morning_feeds()
            return rss_client.collect_from_rss_feeds(health_dir=health_dir)
        finally:
            rss_client.RSS_FEEDS = previous


def main():
    start = time.time()
    print("=== Hybrid News Collection Start ===")

    print("1. Fetching RSS Feeds...")
    articles = collect_from_rss_feeds()

    # Simple Time Filter (24h)
    print("2. Filtering by Time (24h)...")
    articles = filter_by_time(articles)
    print(f"-> {len(articles)} articles remaining.")

    if not articles:
        print("No recent articles found.")
        return

    print("3. Prioritizing AI-related articles...")
    scored_articles = score_articles(articles)

    # Tier別配分プールで Stage 1 候補を選出
    input_articles = select_tiered_candidates(scored_articles)
    print(f"-> Selected {len(input_articles)} articles for Gemini analysis (Tiered Priority Pool).")

    # 3.5. 上位記事の本文を取得して判断材料を厚くする（失敗時は RSS 要約で代替）
    print("3.5. Fetching full article text for top items...")
    enrich_with_full_text(input_articles, top_n=30)

    print("4. Processing with Gemini (AI Trend Analyst Mode)...")
    processed = process_with_gemini(input_articles, max_articles=STAGE1_OUTPUT_MAX_ARTICLES)

    # Save as JSON
    timestamp = datetime.datetime.now(JST).strftime("%Y%m%d_%H%M")
    filename = f"candidates_{timestamp}.json"
    filepath = os.path.join(NEWS_BOT_OUTPUT_DIR, filename)

    os.makedirs(NEWS_BOT_OUTPUT_DIR, exist_ok=True)

    output_data = {"articles": processed}
    save_candidates_atomic(filepath, output_data)

    print(f"✅ Saved Top {len(processed)} to: {filepath}")

    # Also save as Markdown for visibility
    md_filename = f"candidates_{timestamp}.md"
    md_filepath = os.path.join(NEWS_BOT_OUTPUT_DIR, md_filename)

    now_jst = datetime.datetime.now(JST)
    updated_str = now_jst.strftime("%Y年%m月%d日 %H:%M")

    with open(md_filepath, 'w', encoding='utf-8') as f:
        f.write(f"# AI News Top {len(processed)}\n\n")
        f.write(f"**更新日時**: {updated_str} (JST)\n\n")
        f.write("Generated by gemini-4-hydrogen (via RSS)\n\n")
        for i, item in enumerate(processed, 1):
            title = item.get('title_ja', item.get('title', 'No Title'))
            summary = item.get('summary_ja', item.get('summary', ''))
            category = item.get('category', '未分類')
            source = item.get('source', 'Unknown')
            url = item.get('url', '')
            f.write(f"## {i}. {title}\n\n")
            f.write(f"**カテゴリ**: {category}\n\n")
            f.write(f"{summary}\n\n")
            f.write(f"- **出典**: {source}\n")
            f.write(f"- **URL**: {url}\n\n")

    elapsed = time.time() - start
    print(f"✅ Saved Markdown to: {md_filepath}")
    print(f"⏱️  Stage 1 合計: {elapsed:.1f}秒")


if __name__ == "__main__":
    try:
        main()
    finally:
        # Collection now has its own process: preserve its Gemini usage instead
        # of relying on the curator's in-memory meter. Native aborts cannot flush.
        from usage_meter import meter
        print(meter.summary_line(), flush=True)
        meter.flush(log_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "usage"))

