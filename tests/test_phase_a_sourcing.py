"""Phase A Proposal 1 tests: Tiered sourcing, priority scoring, and Stage 1 funnel."""

import datetime
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import ai_client
import collect_rss_gemini
import config


def _utc(hours_ago: float = 1.0) -> datetime.datetime:
    return datetime.datetime(2026, 12, 1, 6, 0, tzinfo=datetime.timezone.utc) - datetime.timedelta(
        hours=hours_ago
    )


def _fake_usage():
    return SimpleNamespace(
        prompt_token_count=100,
        cached_content_token_count=0,
        candidates_token_count=50,
        thoughts_token_count=0,
        tool_use_prompt_token_count=0,
        total_token_count=150,
    )


class _FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _FakeClient:
    def __init__(self, outcomes):
        self.models = _FakeModels(outcomes)


# ============================================================
# config.py — Tier定義・定数整合性
# ============================================================


def test_all_58_feeds_mapped_in_feed_tiers():
    assert len(config.RSS_FEEDS) == 58
    feed_names = {f["name"] for f in config.RSS_FEEDS}
    tier_names = set(config.FEED_TIERS.keys())
    assert feed_names == tier_names

    counts = {1: 0, 2: 0, 3: 0}
    for tier in config.FEED_TIERS.values():
        assert tier in counts
        counts[tier] += 1
    assert counts == {1: 15, 2: 22, 3: 21}


def test_get_feed_tier_and_stage1_constants():
    assert config.get_feed_tier("OpenAI Blog") == 1
    assert config.get_feed_tier("MIT Technology Review") == 2
    assert config.get_feed_tier("TechCrunch AI") == 3
    assert config.get_feed_tier("Unknown Custom Source") == 3

    assert config.STAGE1_MAX_ARTICLES == 55
    assert config.STAGE1_OUTPUT_MAX_ARTICLES == 35
    assert config.TIER_MIN_QUOTAS == {1: 12, 2: 18, 3: 15}
    assert config.MAX_PER_SOURCE_IN_POOL == 5


# ============================================================
# collect_rss_gemini.py — score_articles / select_tiered_candidates
# ============================================================


def test_score_articles_tier_title_and_freshness_ordering():
    now = datetime.datetime(2026, 12, 1, 6, 0, tzinfo=datetime.timezone.utc)
    pub_1h = now - datetime.timedelta(hours=1)
    pub_20h = now - datetime.timedelta(hours=20)

    articles = [
        {
            "title": "Sports recap",
            "summary": "Baseball finals",
            "source": "OpenAI Blog",  # Tier 1 でも関連度0は最下位
            "published": pub_1h,
        },
        {
            "title": "Weekly industry wrap",
            "summary": "OpenAI news inside",
            "source": "TechCrunch AI",  # Tier 3, summary only
            "published": pub_20h,
        },
        {
            "title": "OpenAI launches model",
            "summary": "Summary text",
            "source": "TechCrunch AI",  # Tier 3, title match (+1.5)
            "published": pub_1h,
        },
        {
            "title": "OpenAI launches model",
            "summary": "Summary text",
            "source": "OpenAI Blog",  # Tier 1 (+3.0), title match (+1.5), fresh
            "published": pub_1h,
        },
    ]

    scored = collect_rss_gemini.score_articles(articles, now=now)
    assert scored[0]["source"] == "OpenAI Blog"
    assert scored[0]["_relevance"] == 1
    assert scored[1]["source"] == "TechCrunch AI"
    assert "launches" in scored[1]["title"]
    assert scored[0]["_priority_score"] > scored[1]["_priority_score"] > scored[2]["_priority_score"]
    assert scored[3]["_relevance"] == 0
    assert scored[3]["_priority_score"] == 0.0


def test_score_articles_handles_missing_and_naive_published():
    now = datetime.datetime(2026, 12, 1, 6, 0, tzinfo=datetime.timezone.utc)
    articles = [
        {"title": "AI research", "summary": "LLM", "source": "ArXiv AI", "published": None},
        {
            "title": "AI research",
            "summary": "LLM",
            "source": "ArXiv AI",
            "published": datetime.datetime(2026, 12, 1, 5, 0),  # naive
        },
    ]
    scored = collect_rss_gemini.score_articles(articles, now=now)
    assert len(scored) == 2
    assert scored[0]["_priority_score"] > scored[1]["_priority_score"]


def test_select_tiered_candidates_enforces_quotas_and_source_cap():
    now = datetime.datetime(2026, 12, 1, 6, 0, tzinfo=datetime.timezone.utc)
    pub = now - datetime.timedelta(hours=1)
    articles = []

    # Tier 1: ArXiv AI x 20 (should be capped at 5) + OpenAI Blog x 4 + Anthropic News x 4 + Google AI Blog x 4
    for i in range(20):
        articles.append({
            "title": f"AI Paper {i}",
            "summary": "LLM transformer",
            "source": "ArXiv AI",
            "url": f"https://arxiv.org/abs/{i}",
            "published": pub,
        })
    for src in ("OpenAI Blog", "Anthropic News", "Google AI Blog"):
        for i in range(4):
            articles.append({
                "title": f"AI Release {src} {i}",
                "summary": "LLM",
                "source": src,
                "url": f"https://example.com/{src}/{i}",
                "published": pub,
            })

    # Tier 2: 20 articles across 4 sources
    for src in ("MIT Technology Review", "Hacker News AI", "Import AI", "Latent Space"):
        for i in range(5):
            articles.append({
                "title": f"AI Deep Dive {src} {i}",
                "summary": "AI agent",
                "source": src,
                "url": f"https://example.com/{src}/{i}",
                "published": pub,
            })

    # Tier 3: 20 articles across 4 sources
    for src in ("TechCrunch AI", "The Verge AI", "Wired AI", "Ars Technica AI"):
        for i in range(5):
            articles.append({
                "title": f"AI News {src} {i}",
                "summary": "AI funding",
                "source": src,
                "url": f"https://example.com/{src}/{i}",
                "published": pub,
            })

    scored = collect_rss_gemini.score_articles(articles, now=now)
    selected = collect_rss_gemini.select_tiered_candidates(scored)

    assert len(selected) == 55
    arxiv_count = sum(1 for a in selected if a["source"] == "ArXiv AI")
    assert arxiv_count == 5

    tier_counts = {1: 0, 2: 0, 3: 0}
    for a in selected:
        tier_counts[config.get_feed_tier(a["source"])] += 1
    assert tier_counts[1] >= 12
    assert tier_counts[2] >= 18
    assert tier_counts[3] >= 15


def test_select_tiered_candidates_relaxes_cap_and_prioritizes_relevant():
    now = datetime.datetime(2026, 12, 1, 6, 0, tzinfo=datetime.timezone.utc)
    pub = now - datetime.timedelta(hours=1)
    articles = [
        {
            "title": f"AI Paper {i}",
            "summary": "LLM",
            "source": "ArXiv AI",
            "url": f"https://arxiv.org/abs/{i}",
            "published": pub,
        }
        for i in range(8)
    ] + [
        {
            "title": f"Sports news {i}",
            "summary": "Cooking recipe",
            "source": "TechCrunch AI",
            "url": f"https://example.com/sports/{i}",
            "published": pub,
        }
        for i in range(10)
    ]
    scored = collect_rss_gemini.score_articles(articles, now=now)

    # Pool size 10: all 8 relevant ArXiv articles must be chosen (cap relaxed) before 2 non-AI items
    selected = collect_rss_gemini.select_tiered_candidates(
        scored, total=10, quotas={1: 4, 2: 3, 3: 3}, max_per_source=5
    )
    assert len(selected) == 10
    relevant_count = sum(1 for a in selected if a["_relevance"] > 0)
    assert relevant_count == 8
    assert collect_rss_gemini.select_tiered_candidates([], total=10) == []


def test_collect_main_uses_tiered_pool_top30_full_text_and_35_stage1_output(tmp_path):
    now = datetime.datetime.now(datetime.timezone.utc)
    articles = [
        {
            "title": f"AI News {i}",
            "summary": "OpenAI LLM release",
            "source": "OpenAI Blog" if i < 20 else "TechCrunch AI",
            "region": "米国",
            "url": f"https://example.com/{i}",
            "published": now - datetime.timedelta(minutes=i),
        }
        for i in range(60)
    ]

    recorded = {}

    def fake_enrich(items, top_n=30):
        recorded["enrich_len"] = len(items)
        recorded["enrich_top_n"] = top_n
        return items

    def fake_process(items, max_articles=config.STAGE1_OUTPUT_MAX_ARTICLES):
        recorded["process_len"] = len(items)
        recorded["process_max"] = max_articles
        out = []
        for item in items[:max_articles]:
            c = item.copy()
            if isinstance(c.get("published"), datetime.datetime):
                c["published"] = c["published"].isoformat()
            out.append(c)
        return out

    with patch.object(collect_rss_gemini, "collect_from_rss_feeds", return_value=articles), \
         patch.object(collect_rss_gemini, "enrich_with_full_text", side_effect=fake_enrich), \
         patch.object(collect_rss_gemini, "process_with_gemini", side_effect=fake_process), \
         patch.object(collect_rss_gemini, "NEWS_BOT_OUTPUT_DIR", str(tmp_path)):
        collect_rss_gemini.main()

    assert recorded["enrich_len"] == 55
    assert recorded["enrich_top_n"] == 30
    assert recorded["process_len"] == 55
    assert recorded["process_max"] == 35


# ============================================================
# ai_client.py — Stage 1 順序保持・1500字制限・primary_urls保持
# ============================================================


def test_process_with_gemini_preserves_order_1500_chars_and_primary_urls():
    long_text = "A" * 1500 + "SHOULD_NOT_BE_IN_PROMPT"
    articles = [
        {
            "title": "Older High-Priority Tier1",
            "source": "OpenAI Blog",
            "region": "米国",
            "summary": "summary 1",
            "full_text": long_text,
            "primary_urls": ["https://arxiv.org/abs/2612.00001"],
            "url": "https://openai.com/blog/1",
            "published": _utc(hours_ago=10),
        },
        {
            "title": "Newer Lower-Priority Tier3",
            "source": "TechCrunch AI",
            "region": "米国",
            "summary": "summary 2",
            "url": "https://techcrunch.com/2",
            "published": _utc(hours_ago=1),
        },
    ]

    payload = json.dumps([
        {
            "index": 1,
            "title_ja": "上位記事",
            "summary_ja": "要約1",
            "one_liner": "一言1",
            "why_important": "重要1",
            "action_item": "行動1",
            "category": "研究・技術",
            "importance_score": 9,
            "reason": "理由1",
        },
        {
            "index": 2,
            "title_ja": "下位記事",
            "summary_ja": "要約2",
            "one_liner": "一言2",
            "why_important": "重要2",
            "action_item": "行動2",
            "category": "ビジネス活用",
            "importance_score": 7,
            "reason": "理由2",
        },
    ])
    fake_client = _FakeClient([SimpleNamespace(text=payload, usage_metadata=_fake_usage())])

    with patch.dict(os.environ, {"GOOGLE_API_KEY": "dummy-key"}), \
         patch.object(ai_client.genai, "Client", return_value=fake_client):
        res = ai_client.process_with_gemini(articles)

    prompt_sent = fake_client.models.calls[0]["contents"]
    assert "最大 35 件" in prompt_sent
    assert "SHOULD_NOT_BE_IN_PROMPT" not in prompt_sent
    assert "A" * 1500 in prompt_sent
    # 入力順を壊さないため Older High-Priority Tier1 が 記事1 になる
    assert prompt_sent.index("Older High-Priority Tier1") < prompt_sent.index("Newer Lower-Priority Tier3")

    assert len(res) == 2
    assert res[0]["title_ja"] == "上位記事"
    assert "full_text" not in res[0]
    assert res[0]["primary_urls"] == ["https://arxiv.org/abs/2612.00001"]


def test_process_with_gemini_respects_max_articles_in_normal_and_fallback():
    articles = [
        {
            "title": f"Article {i}",
            "source": "OpenAI Blog",
            "region": "米国",
            "summary": f"summary {i}",
            "full_text": "body text",
            "primary_urls": [f"https://github.com/org/repo{i}"],
            "url": f"https://example.com/{i}",
            "published": _utc(hours_ago=i),
        }
        for i in range(4)
    ]

    # Normal path: API returns 4 items, max_articles=2 slices to 2
    payload = json.dumps([
        {
            "index": i + 1,
            "title_ja": f"記事{i}",
            "summary_ja": "要約",
            "one_liner": "一言",
            "why_important": "重要",
            "action_item": "行動",
            "category": "研究・技術",
            "importance_score": 10 - i,
            "reason": "理由",
        }
        for i in range(4)
    ])
    fake_client_ok = _FakeClient([SimpleNamespace(text=payload, usage_metadata=_fake_usage())])
    with patch.dict(os.environ, {"GOOGLE_API_KEY": "dummy-key"}), \
         patch.object(ai_client.genai, "Client", return_value=fake_client_ok):
        res_ok = ai_client.process_with_gemini(articles, max_articles=2)
    assert len(res_ok) == 2

    # Fallback path: fatal key error returns max_articles items with primary_urls intact and full_text removed
    fake_client_err = _FakeClient([RuntimeError("400 INVALID_ARGUMENT: API key not valid")])
    with patch.dict(os.environ, {"GOOGLE_API_KEY": "bad-key"}), \
         patch.object(ai_client.genai, "Client", return_value=fake_client_err):
        res_fb = ai_client.process_with_gemini(articles, max_articles=2)
    assert len(res_fb) == 2
    assert "full_text" not in res_fb[0]
    assert res_fb[0]["primary_urls"] == ["https://github.com/org/repo0"]

    assert ai_client.process_with_gemini([]) == []
