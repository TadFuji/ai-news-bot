"""日曜コラムの原稿生成・保存と LINE 配信の検証。"""

import datetime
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


class TestWeeklyMainWiring:
    def test_main_saves_and_prevents_duplicate_delivery(self, tmp_path, monkeypatch):
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        monkeypatch.setattr(gw, "DOCS_DIR", str(docs_dir))
        monkeypatch.delenv("FORCE_REDELIVER", raising=False)
        monkeypatch.setattr(gw, "get_weekly_highlights", lambda: [{"title": "t", "summary": "s", "url": "https://e.com"}])
        monkeypatch.setattr(gw, "generate_column", lambda items: SAMPLE_COLUMN)
        sent = []
        monkeypatch.setattr(gw, "send_weekly_to_line", lambda full, col, d: sent.append(full) or True)

        # 例外・sys.exit(1) なしで正常終了すること
        gw.main()
        today = datetime.datetime.now(JST).strftime("%Y%m%d")
        assert (docs_dir / "columns" / f"weekly_column_{today}.md").exists()
        assert (docs_dir / "columns" / f"weekly_column_{today}.txt").exists()
        gw.main()
        assert len(sent) == 1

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
