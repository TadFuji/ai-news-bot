"""Batch 3 Worker 1 tests: X single/thread redesign, daily URLs, sister links, and PIL brand band."""

import io
import json
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import distribute_daily as dd
from generators import infographic_maker as im


def _make_articles(count=10):
    items = []
    for i in range(1, count + 1):
        items.append({
            "title_ja": f"AIニュースタイトル{i}",
            "summary_ja": f"第{i}位の詳しい要約文です。" * (8 if i > 3 else 3),
            "one_liner": f"一言見出し{i}",
            "action_item": f"今日試せる具体的な一手{i}",
            "takeaway_type": ("try_prompt", "benchmark_or_cost", "watch_point")[i % 3],
            "tier": "lead" if i == 1 else "standard",
            "category": "研究・技術" if i % 2 else "ビジネス活用",
            "url": f"https://example.com/article/{i}",
        })
    return items


class _FakeClient:
    def __init__(self, sent):
        self.sent = sent

    def create_tweet(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(data={"id": str(len(self.sent))})


# ============================================================
# generators/infographic_maker.py — PIL ブランド帯
# ============================================================


def test_load_brand_font_falls_back_to_default_when_truetype_missing():
    from PIL import ImageFont

    real_truetype = ImageFont.truetype

    def fake_truetype(font_path, *args, **kwargs):
        if isinstance(font_path, str):
            raise OSError("missing OS font")
        return real_truetype(font_path, *args, **kwargs)

    with patch("PIL.ImageFont.truetype", side_effect=fake_truetype), \
         patch("PIL.ImageFont.load_default", wraps=ImageFont.load_default) as mock_default:
        font = im._load_brand_font(20)
    assert font is not None
    assert mock_default.called


def test_save_for_x_draws_dark_brand_band_before_lighting_and_keeps_2arg_compat(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (1600, 900), (140, 140, 140)).save(buf, format="PNG")
    raw = buf.getvalue()

    # 2引数互換
    out2 = im._save_for_x(raw, str(tmp_path / "card2.png"))
    img2 = Image.open(out2)
    assert img2.size == (1600, 900)

    # 3引数（日本語日付も ASCII 化して描画）
    out3 = im._save_for_x(raw, str(tmp_path / "card3.png"), date_str="2026年12月01日")
    img3 = Image.open(out3)
    assert img3.size == (1600, 900)
    assert im._format_brand_date_ascii("2026年12月01日") == "2026-12-01"

    # 下部帯の背景が濃色 (#0F172A に陰影適用) かつ左上 > 右下輝度差を維持
    band_px = img3.getpixel((10, 880))
    assert max(band_px) <= 45
    assert img3.getpixel((40, 40))[0] > img3.getpixel((1560, 860))[0] + 10


def test_create_infographic_passes_date_str_to_save(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (1600, 900), (128, 128, 128)).save(buf, format="PNG")
    with patch.object(im, "_generate_image", return_value=buf.getvalue()), \
         patch.object(im, "_save_for_x", wraps=im._save_for_x) as mock_save:
        out = im.create_infographic(
            [{"one_liner": "見出し1", "summary_ja": "要約1"}],
            theme="テーマ",
            date_str="2026-12-01",
            output_path=str(tmp_path / "x.png"),
        )
    assert out == str(tmp_path / "x.png")
    assert mock_save.call_args.kwargs["date_str"] == "2026-12-01"


# ============================================================
# distribute_daily.py — build_daily_web_url / single / thread
# ============================================================


def test_build_daily_web_url():
    assert dd.build_daily_web_url("2026-12-01") == f"{dd.WEB_URL}?json=2026-12-01.json"
    assert dd.build_daily_web_url("") == dd.WEB_URL
    assert dd.build_daily_web_url("bad-date") == dd.WEB_URL


def test_post_to_x_single_hook_closing_and_reply_links(monkeypatch):
    for k in ("X_CONSUMER_KEY", "X_CONSUMER_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"):
        monkeypatch.setenv(k, "dummy")
    sent = []
    monkeypatch.setattr(dd.tweepy, "Client", lambda **kw: _FakeClient(sent))
    monkeypatch.setattr(dd, "_upload_card_media", lambda *a, **k: "media_123")
    monkeypatch.setattr(dd.time, "sleep", lambda s: None)

    sisters = [
        {"name": "Hacker News日本語解説", "url": "https://note.com/fujikawa/n/nhn123"},
        {"name": "Reddit日本語解説", "url": "https://note.com/fujikawa/n/nrd456"},
        {"name": "XSSリンク", "url": "javascript:alert(1)"},
        {"name": "3件目は省略", "url": "https://note.com/fujikawa/n/nextra"},
    ]
    ok = dd.post_to_x_single(
        _make_articles(10),
        theme="エージェント実用化",
        morning_comment="今朝の一言テスト",
        report_date="2026-12-01",
        sister_links=sisters,
    )
    assert ok is True
    assert len(sent) == 2

    main_text = sent[0]["text"]
    assert sent[0]["media_ids"] == ["media_123"]
    assert "2026-12-01" in main_text
    assert "今朝の一言テスト" in main_text
    assert "本日のテーマ：エージェント実用化" in main_text
    assert "🧪 試す:" in main_text
    assert "📊 比較:" in main_text
    assert "👀 注目:" in main_text
    assert dd.X_CLOSING in main_text
    assert main_text.index(dd.X_CLOSING) < main_text.index("（詳しくはリプライ欄")
    assert main_text.endswith("#AI #Tech #AINews")

    reply_text = sent[1]["text"]
    assert dd.X_CLOSING not in reply_text
    assert f"{dd.WEB_URL}?json=2026-12-01.json" in reply_text
    assert "https://lin.ee/gTGnitS" in reply_text
    assert "https://note.com/fujikawa/n/nhn123" in reply_text
    assert "https://note.com/fujikawa/n/nrd456" in reply_text
    assert "javascript:" not in reply_text
    assert "nextra" not in reply_text


def test_pack_thread_tweets_never_splits_blocks_and_respects_270_limit():
    blocks = [f"{i}. 記事タイトル{i}\n要点の解説です。\n👉 行動{i}" for i in range(1, 11)]
    packed = dd._pack_thread_tweets(blocks, max_chars=270)
    assert len(packed) >= 2
    for tweet in packed:
        assert len(tweet) <= 270
    joined = "\n\n".join(packed)
    for i in range(1, 11):
        assert f"{i}. 記事タイトル{i}\n要点の解説です。\n👉 行動{i}" in joined

    # 単一ブロックが270字超でも安全に270字以内に圧縮されること
    oversized = ["1. 長文見出し\n" + ("長い文章です。" * 50)]
    packed_over = dd._pack_thread_tweets(oversized, max_chars=270)
    assert len(packed_over) == 1
    assert len(packed_over[0]) <= 270


def test_post_to_x_thread_no_url_in_hook_covers_all_10_and_final_reply(monkeypatch):
    for k in ("X_CONSUMER_KEY", "X_CONSUMER_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"):
        monkeypatch.setenv(k, "dummy")
    sent = []
    monkeypatch.setattr(dd.tweepy, "Client", lambda **kw: _FakeClient(sent))
    monkeypatch.setattr(dd, "_upload_card_media", lambda *a, **k: "media_999")
    monkeypatch.setattr(dd.time, "sleep", lambda s: None)

    sisters = [
        {"name": "Hacker News日本語解説", "url": "https://note.com/fujikawa/n/nhn123"},
        {"name": "Reddit日本語解説", "url": "https://note.com/fujikawa/n/nrd456"},
    ]
    ok = dd.post_to_x_thread(
        _make_articles(10),
        theme="推論効率化",
        morning_comment="URL混入テスト https://malicious.example.com を含むコメント",
        report_date="2026-12-01",
        sister_links=sisters,
    )
    assert ok is True
    assert len(sent) >= 3

    hook = sent[0]["text"]
    assert sent[0]["media_ids"] == ["media_999"]
    assert len(hook) <= 270
    assert "http://" not in hook and "https://" not in hook

    # 中間ツイートは270字以内・外部URLなし・1〜10位全件を含む
    middle_texts = [t["text"] for t in sent[1:-1]]
    for mt in middle_texts:
        assert len(mt) <= 270
        assert "http://" not in mt and "https://" not in mt
    combined_middle = "\n".join(middle_texts)
    for rank in range(1, 11):
        assert f"{rank}. " in combined_middle

    # 最終リプライのみ URL・LINE・姉妹リンクを含む
    final_reply = sent[-1]["text"]
    assert len(final_reply) <= 270
    assert f"{dd.WEB_URL}?json=2026-12-01.json" in final_reply
    assert "https://lin.ee/gTGnitS" in final_reply
    assert "https://note.com/fujikawa/n/nhn123" in final_reply


def test_main_passes_sister_links_only_when_nonempty_and_wires_report_date(tmp_path, monkeypatch):
    report_with_sister = tmp_path / "morning_brief_20261201.json"
    sisters = [{"name": "Hacker News日本語解説", "url": "https://note.com/fujikawa/n/nhn1"}]
    report_with_sister.write_text(
        json.dumps({
            "theme": "T",
            "morning_comment": "M",
            "articles": _make_articles(4),
            "sister_links": sisters,
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(dd, "get_latest_report", lambda: str(report_with_sister))
    monkeypatch.setenv("X_THREAD_MODE", "1")
    called = {}

    def fake_line(articles, theme="", morning_comment="", report_date="", sister_links=None):
        called["line"] = {
            "theme": theme,
            "morning_comment": morning_comment,
            "report_date": report_date,
            "sister_links": sister_links,
        }
        return True

    def fake_thread(articles, theme="", morning_comment="", report_date="", sister_links=None):
        called["thread"] = {
            "report_date": report_date,
            "sister_links": sister_links,
        }
        return True

    monkeypatch.setattr(dd, "send_news_to_line", fake_line)
    monkeypatch.setattr(dd, "post_to_x_thread", fake_thread)
    res = dd.main()

    assert res == {"line": True, "x": True}
    assert called["line"]["sister_links"] == sisters
    assert called["thread"]["report_date"] == "2026-12-01"
    assert called["thread"]["sister_links"] == sisters

    # sister_links が空のときは 4引数のみで send_news_to_line を呼ぶ（既存スタブ互換）
    report_no_sister = tmp_path / "morning_brief_20261202.json"
    report_no_sister.write_text(
        json.dumps({"theme": "T2", "morning_comment": "M2", "articles": _make_articles(2)}),
        encoding="utf-8",
    )
    monkeypatch.setattr(dd, "get_latest_report", lambda: str(report_no_sister))
    monkeypatch.delenv("X_THREAD_MODE", raising=False)

    def strict_4arg_line(articles, theme="", morning_comment="", report_date=""):
        called["line_4arg"] = report_date
        return True

    def fake_single(articles, theme="", morning_comment="", report_date="", sister_links=None):
        called["single"] = {"report_date": report_date, "sister_links": sister_links}
        return True

    monkeypatch.setattr(dd, "send_news_to_line", strict_4arg_line)
    monkeypatch.setattr(dd, "post_to_x_single", fake_single)
    res2 = dd.main()

    assert res2 == {"line": True, "x": True}
    assert called["line_4arg"] == "2026-12-02"
    assert called["single"] == {"report_date": "2026-12-02", "sister_links": None}
