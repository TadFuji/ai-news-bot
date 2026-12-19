"""LINE の共有ページと OGP 画像に同じ版を付ける。"""

from hashlib import sha256
from pathlib import Path

WEB_BASE = "https://tadfuji.github.io/ai-news-bot/"
OGP_CARD_FILENAME = "ogp_card.jpg"


def with_card_version(url: str, docs_dir: Path = Path(__file__).resolve().parent / "docs") -> str:
    """固定カードが変わるときだけ URL を更新する。記事の #rank は呼び出し側で後置する。"""
    try:
        card = (docs_dir / OGP_CARD_FILENAME).read_bytes()
    except OSError:
        # 画像がない環境でも、LINE の本文と Web の生成は続ける。
        return url
    version = sha256(card).hexdigest()[:12]
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}v={version}"
