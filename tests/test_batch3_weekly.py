"""Batch 3 (Proposal 9) tests for generate_weekly_column.py, weekly_column.yml, and requirements-weekly.txt."""

import builtins
import datetime
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import generate_weekly_column as gw
import line_notifier as ln
from config import JST


SAMPLE_COLUMN = (
    "今週いちばんの転換点は、主要AIラボがエージェントの自律実行から制御・監査重視へ舵を切ったことだ。"
    "安全性の検証を優先したリリース延期が相次ぎ、現場の導入基準も速度一辺倒から信頼性重視へ移り始めている。\n\n"
    "まず注目すべき変化の1つ目は、オフィス業務向けエージェントの低価格化である。"
    "月額数ドル規模のツールが登場し、中小チームでも定型ドキュメント処理を自動化できる土壌が整った。\n\n"
    "2つ目は推論コストの劇的な低下だ。検索システムに軽量モデルを組み合わせることで運用費を大幅に削る実践例が広がっている。\n\n"
    "3つ目は企業内の活用格差である。個人利用だけでは組織全体の成果につながらず、ワークフローの再設計が避けられない。\n\n"
    "来週は各社が公開する安全基準の詳細と、既存開発ツールからの移行スケジュールを注視したい。"
)


class TestWeeklyConfigAndWorkflow:
    def test_requirements_weekly_includes_tweepy(self):
        req = Path("requirements-weekly.txt").read_text(encoding="utf-8")
        assert "tweepy>=4.16.0,<5.0.0" in req

    def test_workflow_passes_x_secrets(self):
        yml = Path(".github/workflows/weekly_column.yml").read_text(encoding="utf-8")
        for key in (
            "X_CONSUMER_KEY: ${{ secrets.X_CONSUMER_KEY }}",
            "X_CONSUMER_SECRET: ${{ secrets.X_CONSUMER_SECRET }}",
            "X_ACCESS_TOKEN: ${{ secrets.X_ACCESS_TOKEN }}",
            "X_ACCESS_TOKEN_SECRET: ${{ secrets.X_ACCESS_TOKEN_SECRET }}",
        ):
            assert key in yml


class TestGenerateColumnPrompt:
    def test_prompt_uses_weekly_report_card_structure(self, monkeypatch):
        captured = {}

        class FakeModels:
            def generate_content(self, **kwargs):
                captured["contents"] = kwargs["contents"]
                return SimpleNamespace(text="生成された今週のAI通信簿本文", usage_metadata=None)

        class FakeClient:
            def __init__(self, **kwargs):
                self.models = FakeModels()

        monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
        monkeypatch.setattr(gw.genai, "Client", FakeClient)
        monkeypatch.setattr(gw.meter, "record", lambda *a, **kw: None)

        res = gw.generate_column([{"title": "Test", "summary": "Summary", "url": "https://e.com/1"}])
        assert res == "生成された今週のAI通信簿本文"
        assert "今週のAI通信簿" in captured["contents"]
        assert "今週の重要変化トップ3" in captured["contents"]
        assert "来週のウォッチポイント" in captured["contents"]


class TestBuildWeeklyFlexMessage:
    def test_builds_single_bubble_with_safe_urls_and_bounds(self):
        msg = gw.build_weekly_flex_message(SAMPLE_COLUMN, "2026/12/01")
        assert isinstance(msg, ln.FlexMessage)
        assert len(msg.alt_text) <= 380
        assert isinstance(msg.contents, ln.FlexBubble)
        assert len(msg.to_json().encode("utf-8")) <= ln._LINE_FLEX_JSON_MAX_BYTES

        texts = [c.text for c in msg.contents.body.contents if getattr(c, "text", None)]
        assert texts and all(len(t) > 0 for t in texts)
        assert "今週のAI通信簿（2026/12/01）" in texts[0]

        actions = [b.action for b in msg.contents.footer.contents]
        assert actions[0].label == "Webで全文を読む"
        assert actions[0].uri == gw.COLUMN_WEB_URL
        assert actions[1].label == "アーカイブを見る"
        assert actions[1].uri == gw.ARCHIVE_WEB_URL

    def test_sanitizes_invalid_column_url_and_returns_none_when_empty_or_over_limit(self, monkeypatch):
        msg = gw.build_weekly_flex_message("本文です。", "2026/12/01", column_url="javascript:alert(1)")
        assert msg is not None
        assert msg.contents.footer.contents[0].action.uri == gw.COLUMN_WEB_URL

        assert gw.build_weekly_flex_message("   ", "2026/12/01") is None

        monkeypatch.setattr(ln, "_LINE_FLEX_JSON_MAX_BYTES", 100)
        assert gw.build_weekly_flex_message(SAMPLE_COLUMN, "2026/12/01") is None


class TestSendWeeklyToLine:
    def test_sends_single_flex_message_on_success(self):
        captured = []
        with patch.object(ln, "_push_messages", side_effect=lambda m: captured.append(m) or True):
            ok = gw.send_weekly_to_line("full", SAMPLE_COLUMN, "2026/12/01")

        assert ok is True
        assert len(captured) == 1
        assert len(captured[0]) == 1
        assert isinstance(captured[0][0], ln.FlexMessage)

    def test_does_not_fallback_on_timeout(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")

        class FakeApiClient:
            def __init__(self, cfg):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class FakeMessagingApi:
            def __init__(self, client):
                pass

            def push_message(self, req, _request_timeout=None):
                raise TimeoutError("Read timed out")

        with patch.object(ln, "ApiClient", FakeApiClient), \
             patch.object(ln, "MessagingApi", FakeMessagingApi), \
             patch.object(ln, "send_to_line") as mock_text:
            ok = gw.send_weekly_to_line("full", SAMPLE_COLUMN, "2026/12/01")

        assert ok is False
        mock_text.assert_not_called()

    def test_does_not_fallback_when_credentials_missing(self, monkeypatch):
        monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("LINE_USER_ID", raising=False)
        with patch.object(ln, "send_to_line") as mock_text:
            ok = gw.send_weekly_to_line("full", SAMPLE_COLUMN, "2026/12/01")

        assert ok is False
        mock_text.assert_not_called()

    def test_falls_back_to_text_on_non_timeout_error_or_flex_none(self, monkeypatch):
        monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("LINE_USER_ID", "usr")
        calls = []

        def fake_push(msgs):
            calls.append(msgs[0])
            return len(calls) > 1

        with patch.object(ln, "_push_messages", side_effect=fake_push):
            ok = gw.send_weekly_to_line("full text", SAMPLE_COLUMN, "2026/12/01")

        assert ok is True
        assert len(calls) == 2
        assert isinstance(calls[0], ln.FlexMessage)
        assert isinstance(calls[1], ln.TextMessage)
        assert calls[1].text == "full text"

        with patch.object(gw, "build_weekly_flex_message", return_value=None), \
             patch.object(ln, "send_to_line", return_value=True) as mock_text:
            assert gw.send_weekly_to_line("full text", SAMPLE_COLUMN, "2026/12/01") is True
            mock_text.assert_called_once_with("full text")


class TestPostWeeklyToX:
    def test_splits_into_3_to_4_tweets_with_hook_no_links_and_cta_links(self):
        tweets = gw._split_weekly_thread(SAMPLE_COLUMN, "2026/12/01")
        assert 3 <= len(tweets) <= 4
        assert len(tweets[0]) <= 270
        assert "http://" not in tweets[0]
        assert "https://" not in tweets[0]
        for body_t in tweets[1:-1]:
            assert len(body_t) <= 260
        assert len(tweets[-1]) <= 260
        assert gw.COLUMN_WEB_URL in tweets[-1]
        assert gw.LINE_ADD_FRIEND_URL in tweets[-1]

    def test_short_heading_fragments_are_merged_not_standalone_tweets(self):
        # 40字未満の短い見出し断片が単独ツイートにならず、前後と結合されること
        column_with_short_heading = (
            "今週のAI業界はエージェントの安全性検証へ大きく舵を切った。\n\n"
            "## 本文\n\n"
            + ("これは重要な変化を解説する段落です。" * 6)
            + "\n\n## 来週の注目\n\n"
            + "企業の導入基準の変化を引き続き注視したい。"
        )
        tweets = gw._split_weekly_thread(column_with_short_heading, "2026/12/01")
        assert 3 <= len(tweets) <= 4
        for body_t in tweets[1:-1]:
            assert len(body_t) >= 40
            assert len(body_t) <= 260
            assert body_t.strip() != "本文"
            assert body_t.strip() != "来週の注目"

        # 結合不能な短い見出し断片が2本目の末尾に来た場合も単独ツイートにしない
        long_para = "これは非常に長い解説段落であり、約250文字近くを占める文章の連続です。" * 6  # ~228字
        column_dangling_heading = (
            "今週のAI業界の結論は安全性重視への転換である。\n\n"
            f"{long_para}\n\n"
            "短い見出し\n\n"
            + ("次の長文解説段落です。" * 23)  # > 250字
        )
        tweets2 = gw._split_weekly_thread(column_dangling_heading, "2026/12/01")
        for body_t in tweets2[1:-1]:
            assert len(body_t) >= 40
            assert len(body_t) <= 260

    def test_posts_thread_and_handles_missing_creds_missing_tweepy_and_api_error(self, monkeypatch):
        # 認証未設定時は False
        for k in ("X_CONSUMER_KEY", "X_CONSUMER_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"):
            monkeypatch.delenv(k, raising=False)
        assert gw.post_weekly_to_x(SAMPLE_COLUMN, "2026/12/01") is False

        # 認証設定済みで正常投稿
        for k in ("X_CONSUMER_KEY", "X_CONSUMER_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"):
            monkeypatch.setenv(k, "dummy")

        posted = []

        class FakeClient:
            def __init__(self, **kwargs):
                pass

            def create_tweet(self, **kwargs):
                posted.append(kwargs)
                return SimpleNamespace(data={"id": str(len(posted))})

        fake_tweepy = SimpleNamespace(Client=FakeClient)
        with patch.dict(sys.modules, {"tweepy": fake_tweepy}), \
             patch.object(gw.time, "sleep"):
            assert gw.post_weekly_to_x(SAMPLE_COLUMN, "2026/12/01") is True

        assert 3 <= len(posted) <= 4
        assert "in_reply_to_tweet_id" not in posted[0]
        assert posted[1]["in_reply_to_tweet_id"] == "1"

        # tweepy 未導入時は False（例外を投げない）
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "tweepy":
                raise ImportError("no tweepy")
            return real_import(name, *args, **kwargs)

        with patch.dict(sys.modules, {"tweepy": None}), \
             patch.object(builtins, "__import__", side_effect=fake_import):
            assert gw.post_weekly_to_x(SAMPLE_COLUMN, "2026/12/01") is False

        # API 例外時も False（非ブロッキング）
        class FailingClient:
            def __init__(self, **kwargs):
                pass

            def create_tweet(self, **kwargs):
                raise RuntimeError("X 500")

        with patch.dict(sys.modules, {"tweepy": SimpleNamespace(Client=FailingClient)}):
            assert gw.post_weekly_to_x(SAMPLE_COLUMN, "2026/12/01") is False


class TestWeeklyMainWiring:
    def test_main_succeeds_even_when_x_fails(self, tmp_path, monkeypatch):
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        monkeypatch.setattr(gw, "DOCS_DIR", str(docs_dir))
        monkeypatch.delenv("FORCE_REDELIVER", raising=False)
        monkeypatch.setattr(gw, "get_weekly_highlights", lambda: [{"title": "t", "summary": "s", "url": "https://e.com"}])
        monkeypatch.setattr(gw, "generate_column", lambda items: SAMPLE_COLUMN)
        monkeypatch.setattr(gw, "send_weekly_to_line", lambda full, col, d: True)
        monkeypatch.setattr(gw, "post_weekly_to_x", lambda col, d: False)

        # 例外・sys.exit(1) なしで正常終了すること
        gw.main()
        today = datetime.datetime.now(JST).strftime("%Y%m%d")
        assert (docs_dir / "columns" / f"weekly_column_{today}.md").exists()
        assert (docs_dir / "columns" / f"weekly_column_{today}.txt").exists()

    def test_main_exits_1_when_line_fails(self, tmp_path, monkeypatch):
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        monkeypatch.setattr(gw, "DOCS_DIR", str(docs_dir))
        monkeypatch.delenv("FORCE_REDELIVER", raising=False)
        monkeypatch.setattr(gw, "get_weekly_highlights", lambda: [{"title": "t", "summary": "s", "url": "https://e.com"}])
        monkeypatch.setattr(gw, "generate_column", lambda items: SAMPLE_COLUMN)
        monkeypatch.setattr(gw, "send_weekly_to_line", lambda full, col, d: False)

        import pytest
        with pytest.raises(SystemExit) as exc:
            gw.main()
        assert exc.value.code == 1
