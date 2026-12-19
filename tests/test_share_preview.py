"""公開済みの HTML と毎朝の生成結果で同じ固定カードの版を使う。"""

import hashlib
from pathlib import Path

import build_pages


def _check_card(docs, content):
    page = (docs / "index.html").read_text(encoding="utf-8")
    version = hashlib.sha256(content).hexdigest()[:12]
    url = f"https://tadfuji.github.io/ai-news-bot/ogp_card.jpg?v={version}"
    for key in ('property="og:image"', 'name="twitter:image"'):
        assert page.count(f"<meta {key}") == 1
        assert f'{key} content="{url}"' in page


def test_published_card_matches_html():
    docs = Path(__file__).resolve().parents[1] / "docs"
    _check_card(docs, (docs / "ogp_card.jpg").read_bytes())


def test_preview_version_follows_card_only(tmp_path):
    (tmp_path / "index.html").write_text("<head><!-- OGP_START --><!-- OGP_END --></head>")
    for day, content in [(1, b"first"), (2, b"first"), (2, b"replacement")]:
        (tmp_path / "latest.json").write_text(f'{{"theme": "Day {day}", "articles": []}}')
        (tmp_path / "ogp_card.jpg").write_bytes(content)
        build_pages.inject_ogp_and_prerender(tmp_path)
        _check_card(tmp_path, content)
