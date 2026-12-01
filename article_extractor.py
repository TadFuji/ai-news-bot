"""article_extractor.py — 記事URLから本文を取得する（trafilatura）。

RSS の冒頭要約だけでは AI の判断材料が薄いため、上位候補の記事本文を取得して
1次分析（ai_client.process_with_gemini）へ渡す。本文は AI への入力専用とし、
出力JSONには残さない（呼び出し側で copy 後に pop する想定）。

重要（CRITICAL）:
    trafilatura.extract() は抽出のタイムアウトを SIGALRM シグナルで実装している。
    ThreadPoolExecutor のワーカースレッド内で呼ぶと
    ``ValueError: signal only works in main thread`` で必ず失敗する。
    そのため EXTRACTION_TIMEOUT=0 でシグナルを無効化することが必須。
    （並列取得そのもの = fetch_url はシグナルを使わないため影響を受けない）
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit

import trafilatura
from trafilatura.settings import use_config

# 既存 rss_client.py の並列度に合わせる
_MAX_WORKERS = 8
_DOWNLOAD_TIMEOUT_SEC = 15
_BODY_MAX_CHARS = 6000    # Gemini トークン節約のための本文上限
_MIN_BODY_CHARS = 200     # これ未満の抽出は失敗扱い（呼び出し側で要約へフォールバック）

# 一次情報リンク抽出で許可するドメイン（公式AIラボ・論文・コード・主要テック公式）
PRIMARY_SOURCE_DOMAINS = (
    "arxiv.org",
    "github.com",
    "huggingface.co",
    "openai.com",
    "anthropic.com",
    "deepmind.google",
    "blog.google",
    "ai.meta.com",
    "engineering.fb.com",
    "blogs.microsoft.com",
    "developer.nvidia.com",
    "nvidianews.nvidia.com",
    "mistral.ai",
    "qwenlm.github.io",
    "stability.ai",
)

# ナビゲーションや認証・規約などの定型ページは一次情報から除外する
_BOILERPLATE_PATH_SEGMENTS = frozenset({
    "login", "signin", "sign-in", "signup", "sign-up", "register", "logout",
    "privacy", "privacy-policy", "terms", "terms-of-service", "tos",
    "about", "about-us", "pricing", "careers", "jobs", "contact",
    "search", "features", "legal", "cookies", "cookie-policy",
    "account", "settings",
})

# モジュールレベルで config を1度だけ構築する。
# EXTRACTION_TIMEOUT=0 でシグナル（SIGALRM）を無効化し、スレッド内 extract() を安全にする。
_CONFIG = use_config()
_CONFIG.set("DEFAULT", "EXTRACTION_TIMEOUT", "0")
_CONFIG.set("DEFAULT", "DOWNLOAD_TIMEOUT", str(_DOWNLOAD_TIMEOUT_SEC))
_CONFIG.set("DEFAULT", "MIN_EXTRACTED_SIZE", str(_MIN_BODY_CHARS))


class _AnchorHrefParser(HTMLParser):
    """HTML 内の <a href="..."> 属性値を順に収集する軽量パーサ。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.hrefs.append(value)


def _normalize_url_for_compare(url: str) -> str:
    """末尾スラッシュやフラグメントの差を吸収して同一URL判定に使う。"""
    u = (url or "").strip()
    if not u:
        return ""
    parts = urlsplit(u)
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def _is_primary_domain(hostname: str) -> bool:
    host = (hostname or "").lower().rstrip(".")
    if not host:
        return False
    return any(host == domain or host.endswith(f".{domain}") for domain in PRIMARY_SOURCE_DOMAINS)


def _has_meaningful_path(path: str) -> bool:
    clean_path = (path or "").strip().rstrip("/")
    if not clean_path:
        return False
    first_seg = clean_path.lstrip("/").split("/", 1)[0].lower()
    return first_seg not in _BOILERPLATE_PATH_SEGMENTS


def extract_primary_urls(raw_html: str, article_url: str = "", max_urls: int = 5) -> list[str]:
    """生 HTML の <a href> から許可ドメインの一次情報 URL を最大 max_urls 件抽出する。

    トップページ（`/`）や `/login`, `/privacy`, `/about` 等の定型ナビゲーションリンク、
    および元記事 URL 自身（末尾 `/` 正規化後）は除外する。
    """
    if not raw_html or not isinstance(raw_html, str) or max_urls <= 0:
        return []

    parser = _AnchorHrefParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:
        return []

    article_norm = _normalize_url_for_compare(article_url)
    seen: set[str] = set()
    extracted: list[str] = []

    for raw_href in parser.hrefs:
        href = raw_href.strip()
        if not href:
            continue
        parsed = urlsplit(href)
        if parsed.scheme.lower() not in ("http", "https"):
            continue
        if not parsed.netloc or not _is_primary_domain(parsed.hostname or ""):
            continue
        if not _has_meaningful_path(parsed.path):
            continue

        norm = _normalize_url_for_compare(href)
        if not norm or norm == article_norm or norm in seen:
            continue
        seen.add(norm)
        extracted.append(href)
        if len(extracted) >= max_urls:
            break

    return extracted


def fetch_article_bundle(url: str) -> tuple[str | None, list[str]]:
    """単一 URL を1回取得し、(本文またはNone, 一次情報URLリスト) を返す。"""
    if not url:
        return None, []
    try:
        # fetch_url は 403・UAブロック・タイムアウト時に None を返す
        downloaded = trafilatura.fetch_url(url, config=_CONFIG)
        if not downloaded:
            return None, []
        html_str = (
            downloaded.decode("utf-8", errors="replace")
            if isinstance(downloaded, bytes)
            else downloaded
        )
        primary_urls = extract_primary_urls(html_str, article_url=url)
        text = trafilatura.extract(
            downloaded,
            config=_CONFIG,           # EXTRACTION_TIMEOUT=0（スレッド安全）
            favor_precision=True,     # ナビ・広告・関連リンクの混入を抑える
            include_comments=False,
            include_tables=True,      # ベンチマーク比較表・価格表を保持する
        )
        body = text[:_BODY_MAX_CHARS] if text and len(text) >= _MIN_BODY_CHARS else None
        return body, primary_urls
    except Exception:
        # 1 件の失敗が全体を止めないよう握りつぶす（呼び出し側で要約へフォールバック）
        return None, []


def fetch_article_text(url: str) -> str | None:
    """単一 URL から本文を抽出する。取得・抽出に失敗したら None を返す。

    呼び出し側は None のとき RSS 要約へフォールバックする想定。

    Returns:
        本文文字列（最大 _BODY_MAX_CHARS）/ 取得・抽出失敗時は None
    """
    body, _ = fetch_article_bundle(url)
    return body


def enrich_with_full_text(articles: list[dict], top_n: int = 30) -> list[dict]:
    """上位 top_n 件のうち本文未取得の記事だけ、本文と一次情報URLを並列取得して付与する。

    各記事 dict に ``full_text`` キー（および抽出できた場合のみ ``primary_urls`` キー）を
    **追加** する（既存キーは一切変更しない）。
    冪等: 既に full_text を持つ記事は再取得しない（同一プロセス内の二重取得を回避）。
    本文取得に失敗した記事には full_text を付けない（呼び出し側で要約を使う）。

    Returns:
        articles（in-place で更新済みの同一リスト）
    """
    targets = [
        a for a in articles[:top_n]
        if not a.get("full_text") and a.get("url")
    ]
    if not targets:
        return articles

    start = time.time()
    print(f"📄 上位 {len(targets)} 件の本文を並列取得中（最大{_MAX_WORKERS}スレッド）...")

    success = 0
    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
        future_to_article = {
            executor.submit(fetch_article_bundle, a["url"]): a for a in targets
        }
        for future in as_completed(future_to_article):
            article = future_to_article[future]
            try:
                # 遅いサイトの足切りは fetch_url の DOWNLOAD_TIMEOUT が担う。
                # as_completed が返す future は完了済みのため、ここの timeout は
                # （実質的な足切りではなく）完了済み future への安全弁。
                body, primary_urls = future.result(timeout=_DOWNLOAD_TIMEOUT_SEC + 5)
            except Exception as e:
                print(f"  ⚠️ 本文取得失敗 [{article.get('source', '?')}]: {e}")
                body, primary_urls = None, []
            if body:
                article["full_text"] = body
                success += 1
            if primary_urls:
                article["primary_urls"] = primary_urls

    elapsed = time.time() - start
    print(
        f"✅ 本文取得: {success}/{len(targets)} 件成功"
        f"（残りは要約で代替, {elapsed:.1f}秒）"
    )
    return articles
