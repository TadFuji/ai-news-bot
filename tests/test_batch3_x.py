"""Web 図解のブランド帯、LINE 配信、X 投稿経路の廃止を検証する。"""

import io
import json
from pathlib import Path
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


def test_save_card_draws_dark_brand_band_before_lighting_and_keeps_2arg_compat(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (1600, 900), (140, 140, 140)).save(buf, format="PNG")
    raw = buf.getvalue()

    # 2引数互換
    out2 = im._save_card(raw, str(tmp_path / "card2.png"))
    img2 = Image.open(out2)
    assert img2.size == (1600, 900)

    # 3引数（日本語日付も ASCII 化して描画）
    out3 = im._save_card(raw, str(tmp_path / "card3.png"), date_str="2026年12月01日")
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
         patch.object(im, "_save_card", wraps=im._save_card) as mock_save:
        out = im.create_infographic(
            [{"one_liner": "見出し1", "summary_ja": "要約1"}],
            theme="テーマ",
            date_str="2026-12-01",
            output_path=str(tmp_path / "card.png"),
        )
    assert out == str(tmp_path / "card.png")
    assert mock_save.call_args.kwargs["date_str"] == "2026-12-01"


def test_daily_only_sends_line_with_legacy_x_credentials(tmp_path, monkeypatch):
    report = tmp_path / "morning_brief_20261201.json"
    items = _make_articles(2)
    links = [{"title": "HN", "url": "https://example.com/hn"}]
    report.write_text(json.dumps({"articles": items, "theme": "T", "sister_links": links}), encoding="utf-8")
    for key in ("X_CONSUMER_KEY", "X_CONSUMER_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"):
        monkeypatch.setenv(key, "dummy")
    monkeypatch.setenv("X_THREAD_MODE", "1")
    with patch.object(dd, "send_news_to_line", return_value=True) as send:
        assert dd.main(str(report)) == {"line": True}
    send.assert_called_once_with(items, theme="T", morning_comment="", report_date="2026-12-01", sister_links=links)


def test_no_posting_configuration_or_code():
    root = Path(__file__).resolve().parents[1]
    paths = [
        ".github/workflows/daily_rss_gemini.yml", ".github/workflows/weekly_column.yml",
        ".env.example", "requirements.txt", "requirements-ci.txt", "requirements-weekly.txt",
        "distribute_daily.py", "curate_morning_brief.py", "generate_weekly_column.py", "_archive/app.py",
    ]
    for path in paths[:2]:
        workflow = (root / path).read_text(encoding="utf-8")
        assert "secrets.LINE_CHANNEL_ACCESS_TOKEN" in workflow and "secrets.LINE_USER_ID" in workflow
    assert "secrets.GEMINI_IMAGE_API_KEY" in (root / paths[0]).read_text(encoding="utf-8")
    for path in paths:
        content = (root / path).read_text(encoding="utf-8").lower()
        for forbidden in ("x_consumer_", "x_access_token", "x_thread_mode", "tweepy", "create_tweet",
                          "post_to_x", "post_weekly_to_x", "media_upload", "api.x.com/2/tweets",
                          "api.twitter.com/2/tweets", "auto-post", "generate_x_posts"):
            assert forbidden not in content, (path, forbidden)
