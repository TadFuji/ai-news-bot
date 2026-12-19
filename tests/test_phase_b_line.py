"""Phase B (Proposal 6) tests for line_notifier.py and distribute_daily.py."""

import hashlib
import json
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import pytest

import distribute_daily as dd
import line_notifier as ln


def _expected_report_url(report_date=""):
    ogp_path = Path(__file__).resolve().parents[1] / "docs" / "ogp_card.jpg"
    version = hashlib.sha256(ogp_path.read_bytes()).hexdigest()[:12]
    query = f"json={report_date}.json&" if report_date else ""
    return f"https://tadfuji.github.io/ai-news-bot/?{query}v={version}"


def _assert_share_uri(uri, expected_url):
    assert uri.startswith("https://line.me/R/share?text=")
    assert len(uri) <= 950
    parts = urllib.parse.urlsplit(uri)
    assert not parts.fragment
    params = urllib.parse.parse_qs(parts.query, strict_parsing=True, errors="strict")
    assert set(params) == {"text"}
    assert len(params["text"]) == 1
    lines = params["text"][0].splitlines()
    assert lines[0] == expected_url
    assert "https://lin.ee/gTGnitS" in lines


def _make_articles(count=10):
    items = []
    takeaways = ["try_prompt", "benchmark_or_cost", "watch_point", ""]
    evidences = ["公式発表", "実測・論文", "報道", ""]
    for i in range(1, count + 1):
        items.append({
            "title_ja": f"AIニュース記事タイトル {i}",
            "summary_ja": f"要約テキスト {i}。" * 5,
            "one_liner": f"一言要約 {i}",
            "why_important": f"重要理由 {i}",
            "action_item": f"具体的なアクション {i}",
            "takeaway_type": takeaways[(i - 1) % len(takeaways)],
            "evidence_level": evidences[(i - 1) % len(evidences)],
            "category": "研究・技術",
            "url": f"https://example.com/news/{i}",
        })
    return items


class TestCreateNewsCarousel:
    def test_8_bubble_structure_and_urls_for_10_articles(self):
        articles = _make_articles(10)
        msg = ln.create_news_carousel(
            articles,
            theme="エージェント実用化",
            morning_comment="重要な進展が続く朝です。",
            report_date="2026-12-01",
        )
        bubbles = msg.contents.contents
        assert len(bubbles) == 8
        assert len(msg.alt_text) <= 380

        # バブル1: 表紙
        cover = bubbles[0]
        cover_texts = [c.text for c in cover.body.contents if getattr(c, "text", None)]
        assert any("2026-12-01" in t for t in cover_texts)
        assert any("エージェント実用化" in t for t in cover_texts)
        assert any("重要な進展" in t for t in cover_texts)
        report_url = _expected_report_url("2026-12-01")
        assert cover.footer.contents[0].action.uri == report_url

        # バブル2〜6: Top 1〜5
        for idx, bubble in enumerate(bubbles[1:6], 1):
            texts = [c.text for c in bubble.body.contents if getattr(c, "text", None)]
            assert any(t.startswith(f"{idx}位") for t in texts)
            actions = [b.action for b in bubble.footer.contents]
            assert actions[0].label == "元記事を読む"
            assert actions[0].uri == f"https://example.com/news/{idx}"
            assert actions[1].label == "同僚にシェア"
            _assert_share_uri(actions[1].uri, f"{report_url}#rank-{idx}")

        # バブル2の takeaway_type ラベル & evidence_level 表示
        b1_texts = [c.text for c in bubbles[1].body.contents if getattr(c, "text", None)]
        assert "[公式発表]" in b1_texts[0]
        assert any("🧪 今日試せる一手:" in t for t in b1_texts)
        b2_texts = [c.text for c in bubbles[2].body.contents if getattr(c, "text", None)]
        assert any("📊 比較・コスト視点:" in t for t in b2_texts)
        b3_texts = [c.text for c in bubbles[3].body.contents if getattr(c, "text", None)]
        assert any("👀 注目ポイント:" in t for t in b3_texts)

        # バブル7: 6〜10位一覧
        rank6_bubble = bubbles[6]
        rank6_texts = [c.text for c in rank6_bubble.body.contents if getattr(c, "text", None)]
        assert any("6. 一言要約 6" in t for t in rank6_texts)
        assert any("10. 一言要約 10" in t for t in rank6_texts)
        assert rank6_bubble.footer.contents[0].action.uri == f"{report_url}#rank-6"

        # バブル8: 案内・シェア
        share_bubble = bubbles[7]
        share_actions = [b.action for b in share_bubble.footer.contents]
        assert share_actions[0].label == "この朝刊をシェア"
        _assert_share_uri(share_actions[0].uri, report_url)
        assert share_actions[1].uri == "https://tadfuji.github.io/ai-news-bot/archive.html"

    @pytest.mark.parametrize("report_date", ["", "invalid-date", "2026-02-30"])
    def test_omits_rank6_bubble_when_5_or_fewer_articles(self, report_date):
        msg = ln.create_news_carousel(_make_articles(3), report_date=report_date)
        bubbles = msg.contents.contents
        # 表紙(1) + Top3(3) + 案内シェア(1) = 5バブル
        assert len(bubbles) == 5
        report_url = _expected_report_url()
        assert bubbles[0].footer.contents[0].action.uri == report_url
        for rank, bubble in enumerate(bubbles[1:4], 1):
            _assert_share_uri(bubble.footer.contents[1].action.uri, f"{report_url}#rank-{rank}")
        _assert_share_uri(bubbles[-1].footer.contents[0].action.uri, report_url)

    def test_reduced_carousel_links_to_first_remaining_story(self):
        msg = ln._build_news_carousel(_make_articles(10), report_date="2026-12-01", max_cards=3)
        more = msg.contents.contents[-2].footer.contents[0].action
        assert more.uri == _expected_report_url("2026-12-01") + "#rank-4"

    def test_sanitizes_invalid_article_urls_and_caps_long_share_uris(self):
        articles = [
            {
                "title_ja": "日本語の非常に長いタイトル🚀" * 20,
                "one_liner": "非常に長い一言要約テスト文字列🤖" * 15,
                "summary_ja": "要約",
                "url": "javascript:alert(1)",
            },
            {
                "title_ja": "空URL",
                "summary_ja": "要約",
                "url": "",
            },
        ]
        msg = ln.create_news_carousel(
            articles,
            theme="長いテーマ文字列📚" * 20,
            morning_comment="コメント",
            report_date="2026-12-01",
        )
        bubbles = msg.contents.contents
        report_url = _expected_report_url("2026-12-01")
        for rank, art_bubble in enumerate(bubbles[1:3], 1):
            read_action = art_bubble.footer.contents[0].action
            share_action = art_bubble.footer.contents[1].action
            assert read_action.uri == ln.WEB_URL
            _assert_share_uri(share_action.uri, f"{report_url}#rank-{rank}")
        digest_action = bubbles[-1].footer.contents[0].action
        _assert_share_uri(digest_action.uri, report_url)


class TestSendNewsToLine:
    def test_sends_single_flex_carousel_message_and_supports_one_arg(self):
        captured = []

        def fake_push(messages):
            captured.append(messages)
            return True

        with patch.object(ln, "_push_messages", side_effect=fake_push):
            ok = ln.send_news_to_line(_make_articles(10))

        assert ok is True
        assert len(captured) == 1
        assert len(captured[0]) == 1
        assert isinstance(captured[0][0], ln.FlexMessage)
        assert len(captured[0][0].contents.contents) == 8

    def test_shrinks_carousel_to_fit_under_45kb_before_falling_back(self, monkeypatch):
        # 1回目(summary=110)は上限超、2回目(summary=50)は上限内になる中間サイズで検証
        articles = _make_articles(10)
        for a in articles:
            a["summary_ja"] = "長文のAIニュース要約テキストです。" * 8  # > 110字
        full_msg = ln.create_news_carousel(articles)
        shrunk_msg = ln._build_news_carousel(articles, summary_limit=50, action_limit=50)
        full_bytes = len(full_msg.to_json().encode("utf-8"))
        shrunk_bytes = len(shrunk_msg.to_json().encode("utf-8"))
        assert shrunk_bytes < full_bytes

        monkeypatch.setattr(ln, "_LINE_FLEX_JSON_MAX_BYTES", (full_bytes + shrunk_bytes) // 2)
        sent = []
        with patch.object(ln, "_push_messages", side_effect=lambda m: sent.append(m) or True):
            ok = ln.send_news_to_line(articles)

        assert ok is True
        assert len(sent) == 1
        assert isinstance(sent[0][0], ln.FlexMessage)
        assert len(sent[0][0].to_json().encode("utf-8")) <= ln._LINE_FLEX_JSON_MAX_BYTES

    @pytest.mark.parametrize(("report_date", "expected_date"), [
        ("2026-12-01", "2026-12-01"),
        ("", ""),
        ("2026-02-30", ""),
    ])
    def test_shrinks_or_falls_back_when_flex_payload_exceeds_45kb(
        self, monkeypatch, report_date, expected_date
    ):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")
        # 全ティアが 45KB 超過した場合にテキストフォールバックすること
        monkeypatch.setattr(ln, "_LINE_FLEX_JSON_MAX_BYTES", 100)
        sent = []
        with patch.object(ln, "_push_messages", side_effect=lambda m: sent.append(m) or True):
            ok = ln.send_news_to_line(_make_articles(10), report_date=report_date)

        assert ok is True
        assert len(sent) == 1
        assert isinstance(sent[0][0], ln.TextMessage)
        assert _expected_report_url(expected_date) in sent[0][0].text.splitlines()

    def test_falls_back_to_text_on_carousel_exception(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")
        sent = []
        with patch.object(ln, "_build_sized_carousel", side_effect=RuntimeError("boom")), \
             patch.object(ln, "_push_messages", side_effect=lambda m: sent.append(m) or True):
            ok = ln.send_news_to_line(_make_articles(5), report_date="2026-12-01")

        assert ok is True
        assert len(sent) == 1
        assert isinstance(sent[0][0], ln.TextMessage)
        assert _expected_report_url("2026-12-01") in sent[0][0].text.splitlines()

    def test_falls_back_to_text_when_authenticated_push_fails(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")
        calls = []

        def fake_push(messages):
            calls.append(messages[0])
            return len(calls) > 1  # 1回目(Flex)失敗 → 2回目(Text)成功

        with patch.object(ln, "_push_messages", side_effect=fake_push):
            ok = ln.send_news_to_line(_make_articles(10), report_date="2026-12-01")

        assert ok is True
        assert len(calls) == 2
        assert isinstance(calls[0], ln.FlexMessage)
        assert isinstance(calls[1], ln.TextMessage)
        assert _expected_report_url("2026-12-01") in calls[1].text.splitlines()

    def test_does_not_retry_fallback_when_credentials_missing(self, monkeypatch):
        monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("LINE_USER_ID", raising=False)
        with patch.object(ln, "send_to_line") as mock_text_send:
            ok = ln.send_news_to_line(_make_articles(5))

        assert ok is False
        mock_text_send.assert_not_called()

    def test_does_not_fallback_on_timeout_exception_to_prevent_duplicate_send(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")

        class FakeReadTimeout(Exception):
            pass

        class FakeApiClient:
            def __init__(self, cfg):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        calls = []

        class FakeMessagingApi:
            def __init__(self, client):
                pass

            def push_message(self, req, _request_timeout=None):
                calls.append(req)
                raise FakeReadTimeout("Read timed out")

        with patch.object(ln, "ApiClient", FakeApiClient), \
             patch.object(ln, "MessagingApi", FakeMessagingApi), \
             patch.object(ln, "send_to_line") as mock_text_send:
            ok = ln.send_news_to_line(_make_articles(5))

        assert ok is False
        assert len(calls) == 1
        mock_text_send.assert_not_called()

    def test_falls_back_on_non_timeout_api_error(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")

        class FakeApiClient:
            def __init__(self, cfg):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        sent_reqs = []

        class FakeMessagingApi:
            def __init__(self, client):
                pass

            def push_message(self, req, _request_timeout=None):
                sent_reqs.append(req)
                if len(sent_reqs) == 1:
                    raise RuntimeError("400 Bad Request")

        with patch.object(ln, "ApiClient", FakeApiClient), \
             patch.object(ln, "MessagingApi", FakeMessagingApi):
            ok = ln.send_news_to_line(_make_articles(5))

        assert ok is True
        assert len(sent_reqs) == 2
        assert isinstance(sent_reqs[0].messages[0], ln.FlexMessage)
        assert isinstance(sent_reqs[1].messages[0], ln.TextMessage)


class TestDistributeDailyLineWiring:
    def test_passes_theme_comment_and_report_date_to_send_news_to_line(self, tmp_path, monkeypatch):
        report_file = tmp_path / "morning_brief_20261201.json"
        report_file.write_text(
            json.dumps({
                "theme": "テストテーマ",
                "morning_comment": "テスト一言",
                "articles": _make_articles(6),
            }),
            encoding="utf-8",
        )
        monkeypatch.setattr(dd, "get_latest_report", lambda: str(report_file))

        captured = {}

        def fake_send(articles, theme="", morning_comment="", report_date=""):
            captured["count"] = len(articles)
            captured["theme"] = theme
            captured["morning_comment"] = morning_comment
            captured["report_date"] = report_date
            return True

        monkeypatch.setattr(dd, "send_news_to_line", fake_send)
        res = dd.main()

        assert res == {"line": True}
        assert captured == {
            "count": 6,
            "theme": "テストテーマ",
            "morning_comment": "テスト一言",
            "report_date": "2026-12-01",
        }
