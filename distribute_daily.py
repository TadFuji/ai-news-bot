import os
import json
import glob
import re
import time

import tweepy
from dotenv import load_dotenv
from config import NEWS_BOT_OUTPUT_DIR
from line_notifier import send_news_to_line

# Load Env
load_dotenv()

# X (Twitter) の長文ポスト上限（目安）
_X_MAX_CHARS = 25000

# 公開ポータルURL・LINE誘導URL
WEB_URL = "https://tadfuji.github.io/ai-news-bot/"
LINE_ADD_URL = "https://lin.ee/gTGnitS"

# X の長文投稿の結び（2026-10-21 藤川さんの依頼）。いいねとフォローを売り込まずに頼む
X_CLOSING = (
    "今日の10件がお役に立てば、いいねをいただけると励みになります。"
    "毎朝お届けしていますので、よろしければフォローしていただけると嬉しいです。"
)

# カテゴリ → ハッシュタグ（カテゴリ連動の動的ハッシュタグ生成に使用）
CATEGORY_HASHTAGS = {
    "対話型AI": ["#生成AI", "#ChatGPT"],
    "画像・動画AI": ["#画像生成AI", "#動画生成"],
    "中国AI": ["#中国AI", "#DeepSeek"],
    "ビジネス活用": ["#業務効率化", "#AI活用"],
    "リスク・規制": ["#AI規制", "#AIリスク"],
    "日本市場": ["#日本のAI", "#国内AI"],
    "研究・技術": ["#AI研究", "#LLM"],
}


def get_latest_report():
    # Find latest report JSON in output/ (morning_brief preferred, ai_news as fallback)
    files = glob.glob(os.path.join(NEWS_BOT_OUTPUT_DIR, "morning_brief_*.json"))
    if not files:
        files = glob.glob(os.path.join(NEWS_BOT_OUTPUT_DIR, "ai_news_*.json"))
    if not files:
        return None
    # Sort by mtime
    latest_file = max(files, key=os.path.getmtime)
    return latest_file


def _safe_http_url(url):
    """http:// または https:// の URL のみ通し、それ以外は空文字を返す。"""
    if not isinstance(url, str):
        return ""
    cleaned = url.strip()
    return cleaned if cleaned.startswith(("http://", "https://")) else ""


def build_daily_web_url(report_date=""):
    """YYYY-MM-DD が渡された場合は当日直リンクを返し、それ以外は WEB_URL を返す。"""
    clean_date = (report_date or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean_date):
        return f"{WEB_URL}?json={clean_date}.json"
    return WEB_URL


def _valid_sister_links(sister_links, max_items=2):
    """有効な http(s) URL を持つ姉妹記事リンクだけを最大 max_items 件抽出する。"""
    valid = []
    for item in sister_links or []:
        if not isinstance(item, dict):
            continue
        url = _safe_http_url(item.get("url", ""))
        if not url:
            continue
        name = (item.get("name") or item.get("title") or "姉妹解説").strip()
        valid.append({"name": name, "url": url})
        if len(valid) >= max_items:
            break
    return valid


def _takeaway_prefix(takeaway_type):
    """takeaway_type に応じた先頭ラベルを返す。"""
    return {
        "try_prompt": "🧪 試す: ",
        "benchmark_or_cost": "📊 比較: ",
        "watch_point": "👀 注目: ",
    }.get((takeaway_type or "").strip(), "👉 ")


def post_to_x_single(articles, theme="", morning_comment="", report_date="", sister_links=None):
    """
    Post Top 10 articles as a single long-form post on X.
    """
    consumer_key = os.environ.get("X_CONSUMER_KEY")
    consumer_secret = os.environ.get("X_CONSUMER_SECRET")
    access_token = os.environ.get("X_ACCESS_TOKEN")
    access_token_secret = os.environ.get("X_ACCESS_TOKEN_SECRET")

    if not all([consumer_key, consumer_secret, access_token, access_token_secret]):
        print("⚠️ X API Credentials missing. Skipping X post.")
        return False

    client = tweepy.Client(
        consumer_key=consumer_key, consumer_secret=consumer_secret,
        access_token=access_token, access_token_secret=access_token_secret
    )

    if not articles:
        return False

    # Process up to 10 articles
    target_articles = articles[:10]

    print(f"📝 Preparing Single X Post ({len(target_articles)} articles)...")

    clean_date = (report_date or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean_date):
        header_lines = [f"【AI NEWS TOP 10 🚀 {clean_date}】"]
    else:
        header_lines = ["【AI NEWS TOP 10 🚀 デイリーダイジェスト】"]
    if morning_comment:
        header_lines.append(morning_comment.strip())
    if theme:
        header_lines.append(f"本日のテーマ：{theme.strip()}")
    top1_lead = (target_articles[0].get("one_liner") or "").strip()
    if top1_lead:
        header_lines.append(f"💡 最注目：{top1_lead}")
    header_text = "\n".join(header_lines) + "\n\n"

    daily_web_url = build_daily_web_url(report_date)
    valid_sisters = _valid_sister_links(sister_links, max_items=2)
    reply_lines = [
        "🔍 ここから先が、本編です。",
        "",
        "10件の詳しい背景・一次リンク・過去アーカイブはウェブ版へまとめています。",
        "",
        f"▼ 本日の全文・背景解説はこちら\n{daily_web_url}",
        "",
        f"▼ 毎朝届く LINE 友だち追加\n{LINE_ADD_URL}",
    ]
    if valid_sisters:
        reply_lines.append("")
        reply_lines.append("▼ 姉妹メディア（HN / Reddit 日本語解説）")
        for s in valid_sisters:
            reply_lines.append(f"・{s['name']}: {s['url']}")
    links_text = "\n".join(reply_lines)

    body_blocks = []
    for i, article in enumerate(target_articles, 1):
        title = article.get('title_ja', 'No Title')
        summary = article.get('summary_ja', '')
        one_liner = article.get('one_liner', '')
        action_item = article.get('action_item', '')
        tier = article.get('tier', '')
        takeaway_type = article.get('takeaway_type', '')

        lines = []
        if one_liner:
            lines.append(f"{i}. 💡 {one_liner}")
            lines.append(title)
        else:
            lines.append(f"{i}. {title}")

        is_featured = (i <= 3) or (tier == "lead")
        if summary:
            lines.append(summary if is_featured else _truncate(summary, 120))
        if action_item:
            lines.append(f"{_takeaway_prefix(takeaway_type)}{action_item}")
        body_blocks.append("\n".join(lines))

    body_text = "\n\n".join(body_blocks) + "\n\n"
    closing_block = (
        f"{X_CLOSING}\n\n"
        "（詳しくはリプライ欄をご覧ください 👇）\n\n"
        "#AI #Tech #AINews"
    )

    max_body_chars = _X_MAX_CHARS - len(header_text) - len(closing_block)
    if len(body_text) > max_body_chars:
        print(f"   ⚠️ 本文が上限超過（{len(header_text) + len(body_text) + len(closing_block)}文字）— 本文を切り詰め")
        body_text = body_text[:max(0, max_body_chars - 3)].rstrip() + "…\n\n"

    full_text = header_text + body_text + closing_block

    media_id = _upload_card_media(target_articles, theme=theme, date_str=report_date)
    try:
        # 1. Post main long-form tweet（画像カード付き）
        print("🚀 Sending main long-form tweet...")
        main_kwargs = {"text": full_text}
        if media_id:
            main_kwargs["media_ids"] = [media_id]
        resp = client.create_tweet(**main_kwargs)
        main_tweet_id = resp.data['id']
        print(f"✅ Main Post complete (ID: {main_tweet_id})")

        # 2. Post reply with URLs (To evade impression penalty)
        print("🔗 Posting links in the reply...")
        time.sleep(2)  # Small buffer
        client.create_tweet(text=links_text, in_reply_to_tweet_id=main_tweet_id)
        print("✅ Links Reply complete.")
        return True

    except Exception as e:
        print(f"❌ Failed to post to X: {e}")
        return False


def _truncate(text, limit):
    """文字数上限で安全に切り詰める（末尾に省略記号）。"""
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _upload_card_media(articles, theme="", date_str=""):
    """トップ10記事からインフォグラフィック画像を生成し X(v1.1) へアップロードして media_id を返す。

    画像生成・アップロードに失敗しても None を返し、テキストのみで投稿を継続する
    （配信を止めない）。
    """
    if not articles:
        return None
    try:
        from generators.infographic_maker import CARD_FILENAME, create_infographic
        path = create_infographic(
            articles[:10],
            theme=theme,
            date_str=date_str or None,
            output_path=os.path.join(NEWS_BOT_OUTPUT_DIR, CARD_FILENAME),
        )
        if not path:
            return None

        auth = tweepy.OAuth1UserHandler(
            os.environ.get("X_CONSUMER_KEY"),
            os.environ.get("X_CONSUMER_SECRET"),
            os.environ.get("X_ACCESS_TOKEN"),
            os.environ.get("X_ACCESS_TOKEN_SECRET"),
        )
        api = tweepy.API(auth)
        media = api.media_upload(path)
        return media.media_id_string
    except Exception as e:
        print(f"⚠️ X画像カード生成/アップロード失敗（テキストのみで継続）: {e}")
        return None


def generate_hashtags(articles, max_tags=5):
    """記事カテゴリの頻度上位2つからハッシュタグを動的生成する。"""
    counts = {}
    for a in articles:
        c = a.get("category", "")
        if c in CATEGORY_HASHTAGS:
            counts[c] = counts.get(c, 0) + 1
    top = sorted(counts, key=lambda c: counts[c], reverse=True)[:2]
    tags = ["#AI"]
    for c in top:
        for t in CATEGORY_HASHTAGS[c]:
            if t not in tags:
                tags.append(t)
    return " ".join(tags[:max_tags])


def _strip_urls(text):
    """テキスト内の URL を除去する（1ツイ目や中間ツイートへの URL 混入防止）。"""
    return re.sub(r"https?://\S+", "", text or "").strip()


def _format_thread_article_block(rank, article):
    """スレッド用の1記事ブロックを組み立てる（URL を含めない）。"""
    one_liner = _strip_urls(article.get("one_liner", ""))
    title = _strip_urls(article.get("title_ja") or article.get("title") or "No Title")
    summary = _strip_urls(article.get("summary_ja") or article.get("summary") or "")
    action = _strip_urls(article.get("action_item", ""))
    takeaway_type = article.get("takeaway_type", "")

    head = f"{rank}. 💡 {one_liner}" if one_liner else f"{rank}. {title}"
    parts = [head]
    if one_liner and title and title != one_liner:
        parts.append(_truncate(title, 65))
    if summary:
        parts.append(_truncate(summary, 70))
    if action:
        parts.append(_truncate(f"{_takeaway_prefix(takeaway_type)}{action}", 75))
    return "\n".join(parts)


def _compress_block_to_limit(block, max_chars=270):
    """単一ブロックが max_chars を超えた場合のみ文・行境界で圧縮する。"""
    if len(block) <= max_chars:
        return block
    lines = [ln for ln in block.splitlines() if ln.strip()]
    kept = []
    for ln in lines:
        candidate = "\n".join(kept + [ln])
        if len(candidate) <= max_chars:
            kept.append(ln)
        else:
            break
    if kept:
        return "\n".join(kept)
    # 1行目自体が超過している場合は文境界（。）優先で切る
    first = lines[0] if lines else block
    cut = first[:max_chars]
    last_period = cut.rfind("。")
    if last_period >= max_chars // 2:
        return cut[:last_period + 1]
    return _truncate(first, max_chars)


def _pack_thread_tweets(blocks, max_chars=270):
    """記事ブロック配列を、ブロック途中で絶対に切断せず max_chars 以内へパッキングする。"""
    tweets = []
    current = ""
    for raw_block in blocks:
        block = _compress_block_to_limit((raw_block or "").strip(), max_chars=max_chars)
        if not block:
            continue
        if not current:
            current = block
        elif len(current) + 2 + len(block) <= max_chars:
            current = f"{current}\n\n{block}"
        else:
            tweets.append(current)
            current = block
    if current:
        tweets.append(current)
    return tweets


def _build_thread_hook(target_articles, theme="", morning_comment="", hashtags=""):
    """1ツイ目（URL 一切なし）を 270 字以内で安全生成する。"""
    lead_raw = ""
    if target_articles:
        lead_raw = target_articles[0].get("one_liner") or target_articles[0].get("title_ja", "")
    lead = _strip_urls(lead_raw)
    mc = _strip_urls(morning_comment)
    th = _strip_urls(theme)
    cue = "👇 1〜10位の要点をスレッドで解説"
    tail = f"{cue}\n{hashtags}" if hashtags else cue

    candidates = []
    if mc:
        candidates.append(mc)
    if th:
        candidates.append(f"本日のテーマ：{th}")
    if lead:
        candidates.append(f"💡 {lead}")

    chosen = []
    for line in candidates:
        trial = "\n\n".join(chosen + [line, tail])
        if len(trial) <= 270:
            chosen.append(line)
        elif not chosen:
            # 先頭行すら長い場合は残余枠に合わせて文/文字境界で短縮
            room = 270 - len(tail) - 2
            if room >= 20:
                chosen.append(_truncate(line, room))
            break

    hook = "\n\n".join(chosen + [tail]) if chosen else tail
    return _truncate(hook, 270)


def _build_thread_final_reply(report_date="", sister_links=None):
    """最終リプライ用のリンク集約ツイートを 270 字以内で組み立てる。"""
    daily_url = build_daily_web_url(report_date)
    base_lines = [
        f"▶ 全10件の全文・背景解説\n{daily_url}",
        f"▶ 毎朝届く LINE 友だち追加\n{LINE_ADD_URL}",
    ]
    base_text = "\n\n".join(base_lines)
    valid_sisters = _valid_sister_links(sister_links, max_items=2)
    if not valid_sisters:
        return base_text

    # 2件 → 1件の順で 270 字以内に収まる範囲で姉妹リンクを追加
    for count in (len(valid_sisters), 1):
        sister_lines = ["▶ 姉妹解説"]
        for s in valid_sisters[:count]:
            sister_lines.append(f"・{_truncate(s['name'], 18)}: {s['url']}")
        candidate = base_text + "\n\n" + "\n".join(sister_lines)
        if len(candidate) <= 270:
            return candidate
    return base_text


def post_to_x_thread(articles, theme="", morning_comment="", report_date="", sister_links=None):
    """スレッド形式で投稿する（1ツイ目URLなしフック → Top10記事パック → 最終リプライ誘導）。

    環境変数 X_THREAD_MODE=1 のときのみ main() から呼ばれる。
    未設定時は既存の post_to_x_single() が使われるため既存挙動を壊さない。
    """
    consumer_key = os.environ.get("X_CONSUMER_KEY")
    consumer_secret = os.environ.get("X_CONSUMER_SECRET")
    access_token = os.environ.get("X_ACCESS_TOKEN")
    access_token_secret = os.environ.get("X_ACCESS_TOKEN_SECRET")

    if not all([consumer_key, consumer_secret, access_token, access_token_secret]):
        print("⚠️ X API Credentials missing. Skipping X post.")
        return False

    if not articles:
        return False

    client = tweepy.Client(
        consumer_key=consumer_key, consumer_secret=consumer_secret,
        access_token=access_token, access_token_secret=access_token_secret
    )

    target_articles = articles[:10]
    hashtags = generate_hashtags(target_articles)
    hook = _build_thread_hook(
        target_articles, theme=theme, morning_comment=morning_comment, hashtags=hashtags
    )
    article_blocks = [
        _format_thread_article_block(i, article)
        for i, article in enumerate(target_articles, 1)
    ]
    article_tweets = _pack_thread_tweets(article_blocks, max_chars=270)
    final_reply = _build_thread_final_reply(report_date=report_date, sister_links=sister_links)

    media_id = _upload_card_media(target_articles, theme=theme, date_str=report_date)
    print(f"📝 Preparing X thread (hook + {len(article_tweets)} article tweets + final links)...")
    try:
        hook_kwargs = {"text": hook}
        if media_id:
            hook_kwargs["media_ids"] = [media_id]
        resp = client.create_tweet(**hook_kwargs)
        parent_id = resp.data["id"]
        print(f"✅ Hook tweet posted (ID: {parent_id})")

        for tweet_text in article_tweets:
            time.sleep(2)
            r = client.create_tweet(
                text=tweet_text,
                in_reply_to_tweet_id=parent_id,
            )
            parent_id = r.data["id"]

        time.sleep(2)
        client.create_tweet(text=final_reply, in_reply_to_tweet_id=parent_id)

        print("✅ Thread complete.")
        return True
    except Exception as e:
        print(f"❌ Failed to post thread to X: {e}")
        return False


def _extract_report_date(report_path):
    """レポートファイル名（morning_brief_YYYYMMDD.json 等）から YYYY-MM-DD を抽出する。"""
    match = re.search(r"(\d{4})(\d{2})(\d{2})", os.path.basename(report_path or ""))
    if not match:
        return ""
    y, m, d = match.groups()
    return f"{y}-{m}-{d}"


def main():
    """配信を実行し、チャネル別の成否 {"line": bool, "x": bool} を返す。

    呼び出し元（curate_morning_brief.main）はこの戻り値で「全チャネル失敗」を
    検知して run を失敗にする（欠配が緑のまま固定されるのを防ぐ）。
    """
    print("🚀 Starting Daily Distribution...")
    result = {"line": False, "x": False}

    report_path = get_latest_report()
    if not report_path:
        print("❌ No report found to distribute.")
        return result

    print(f"📄 Loading report: {report_path}")
    with open(report_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    articles = data.get("articles", [])
    if not articles:
        print("⚠️ No articles in report.")
        return result

    # 1. LINE Distribution
    report_date = _extract_report_date(report_path)
    raw_sister = data.get("sister_links")
    sister_links = raw_sister if isinstance(raw_sister, list) and raw_sister else None
    try:
        line_kwargs = {
            "theme": data.get("theme", ""),
            "morning_comment": data.get("morning_comment", ""),
            "report_date": report_date,
        }
        if sister_links:
            line_kwargs["sister_links"] = sister_links
        result["line"] = bool(send_news_to_line(articles, **line_kwargs))
    except Exception as e:
        print(f"❌ Error sending to LINE: {e}")

    # 2. X Distribution（X_THREAD_MODE=1 でスレッド形式、未設定は従来の単一投稿）
    try:
        if os.environ.get("X_THREAD_MODE") == "1":
            result["x"] = bool(post_to_x_thread(
                articles,
                theme=data.get("theme", ""),
                morning_comment=data.get("morning_comment", ""),
                report_date=report_date,
                sister_links=sister_links,
            ))
        else:
            result["x"] = bool(post_to_x_single(
                articles,
                theme=data.get("theme", ""),
                morning_comment=data.get("morning_comment", ""),
                report_date=report_date,
                sister_links=sister_links,
            ))
    except Exception as e:
        print(f"❌ Error sending to X: {e}")

    return result


if __name__ == "__main__":
    main()
