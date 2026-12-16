import datetime
import json
from collections import Counter

import pytest

from collect_rss_gemini import score_articles, select_tiered_candidates
import config
import rss_client
from collect_rss_gemini import collect_from_rss_feeds
from config import get_feed_tier, morning_feeds


NOW = datetime.datetime(2026, 12, 16, 0, 0, tzinfo=datetime.timezone.utc)


def article(title, source="ITmedia エンタープライズ", summary=""):
    return {"title": title, "source": source, "summary": summary, "published": NOW}


def test_reader_feeds_are_registered_with_explicit_tiers():
    expected = {
        "ITmedia エンタープライズ": 2,
        "MONOist": 2,
        "デジタル庁": 1,
        "東京都 報道発表": 1,
        "METR": 1,
    }
    feeds = morning_feeds()
    assert len(feeds) == 63
    assert len({feed["url"] for feed in feeds}) == len(feeds)
    assert all(f["region"].strip() and f["url"].startswith(("https://", "http://")) for f in feeds)
    assert len({feed["name"] for feed in feeds}) == len(feeds)
    assert {feed["name"] for feed in feeds} == set(config.FEED_TIERS) | set(expected)
    assert Counter(get_feed_tier(f["name"]) for f in feeds) == {1: 18, 2: 24, 3: 21}
    assert {name: get_feed_tier(name) for name in expected} == expected


@pytest.mark.parametrize(
    "title, summary",
    [
        ("都立公園の整備", "新施設の利用ガイドラインと予約APIを公開"),
        ("Rail maintenance", "The mail service will deploy a new API."),
        ("新しい調査", '<a href="https://example.com/ai">調査結果</a>'),
    ],
)
def test_broad_new_feeds_do_not_fill_vacant_slots_with_unrelated_entries(title, summary):
    unrelated = article(title, "東京都 報道発表", summary)
    existing_fallback = article("Sports news", "TechCrunch AI")
    scored = score_articles([unrelated, existing_fallback], now=NOW)
    assert unrelated["_relevance"] == 0
    assert select_tiered_candidates(scored, total=8) == [existing_fallback]


@pytest.mark.parametrize(
    "title, summary",
    [
        ("町内企業での生成ＡＩ活用", ""),
        ("新しい請求書の作成手順", "実務で機械学習を用いる方法"),
        ("How a company measured Claude Code's review time", ""),
    ],
)
def test_new_sources_accept_explicit_ai_titles_and_summaries(title, summary):
    candidate = article(title, summary=summary)
    assert select_tiered_candidates(score_articles([candidate], now=NOW)) == [candidate]
    assert candidate["_relevance"] > 0


@pytest.mark.parametrize(
    "topic",
    ["中小企業で試した手戻り", "自治体の実測結果", "導入費用を比較", "撤回の理由を検証"],
)
def test_reader_context_breaks_close_calls_without_changing_tiers(topic):
    announcement = article("生成AIの新製品発表")
    practical = article(f"生成AI：{topic}")
    scored = score_articles([announcement, practical], now=NOW)
    assert scored == [practical, announcement]
    assert select_tiered_candidates(scored, total=1) == [practical]


def test_daily_collector_fetches_all_sources_and_records_health(monkeypatch, tmp_path):
    previous = rss_client.RSS_FEEDS
    names = {feed["name"] for feed in morning_feeds()}

    def fetch(feed):
        return [article("AIの導入事例", source=feed["name"])], rss_client.STATUS_OK, ""

    monkeypatch.setattr(rss_client, "_fetch_feed_with_status", fetch)
    rows = collect_from_rss_feeds(health_dir=tmp_path)
    assert rss_client.RSS_FEEDS is previous
    assert len(rows) == 63 and {row["source"] for row in rows} == names
    report, = tmp_path.glob("feeds-*.json")
    health = json.loads(report.read_text())
    assert health["total"] == 63 and len(health["feeds"]) == 63
    assert {item["name"] for item in health["feeds"]} == names


def test_daily_collector_preserves_override_and_restores_after_failure(monkeypatch):
    previous = rss_client.RSS_FEEDS
    custom = [{"name": "custom", "url": "https://example.org/feed", "region": "日本"}]
    monkeypatch.setattr(config, "_external", custom)
    monkeypatch.setattr(config, "RSS_FEEDS", custom)

    def fail(**kwargs):
        assert rss_client.RSS_FEEDS == custom and rss_client.RSS_FEEDS is not custom
        raise RuntimeError("offline")

    monkeypatch.setattr(rss_client, "collect_from_rss_feeds", fail)
    with pytest.raises(RuntimeError, match="offline"):
        collect_from_rss_feeds()
    assert rss_client.RSS_FEEDS is previous
