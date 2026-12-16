#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
姉妹媒体（Hacker News 日本語解説 / Reddit 日本語解説 on note.com）の疎結合シグナル取得。

- 追加の認証情報なしで公開 RSS（https://note.com/fujikawa/rss）および
  公開 note API v3 を参照する。反応の確認には discussion.py の固定 API を使う。
- SSRF 防止のため外部任意 URL へは一切アクセスせず、note_id は正規表現で検証する。
- ネットワーク障害・パース失敗・時間予算超過時は空結果を返し、朝刊配信を絶対に止めない。
"""

import datetime
import email.utils
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

JST = datetime.timezone(datetime.timedelta(hours=9))
NOTE_RSS_URL = "https://note.com/fujikawa/rss"
NOTE_API_TEMPLATE = "https://note.com/api/v3/notes/{note_id}"
_NOTE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_ALLOWED_RSS_HOSTS = ("note.com", "www.note.com")
_DEFAULT_HTTP_TIMEOUT = 4.0
_DEFAULT_BUDGET_SEC = 10.0
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_H2_SPLIT_RE = re.compile(r"<h[23][^>]*>(.*?)</h[23]>", re.IGNORECASE | re.DOTALL)
_HREF_RE = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
_PLAIN_URL_RE = re.compile(r"https?://[^\s<>\"')\]」』】]+")
_TAG_RE = re.compile(r"<[^>]+>")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{2,}")

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "about",
    "have", "has", "will", "are", "was", "were", "can", "could", "would",
    "new", "how", "why", "what", "when", "where", "who", "which", "more",
    "than", "also", "over", "after", "before", "between", "through",
    "http", "https", "www", "com", "org", "net", "html", "index",
    "news", "blog", "post", "posts", "article", "update", "updates",
    "release", "released", "using", "used", "use", "via", "now", "today",
    "model", "models", "system", "systems", "tool", "tools", "data",
    "show", "ask", "2025", "2026", "2027", "api",
})

_GENERIC_AI_TERMS = frozenset({
    "openai", "anthropic", "google", "meta", "microsoft", "nvidia", "apple",
    "claude", "gemini", "chatgpt", "gpt", "llm", "llms", "model", "models",
    "agent", "agents", "code", "coding", "api", "new", "update", "release",
})


def _safe_http_url(url: str) -> str:
    if not isinstance(url, str):
        return ""
    stripped = url.strip()
    return stripped if stripped.lower().startswith(("http://", "https://")) else ""


def _extract_note_id(link: str) -> str:
    """note.com の記事 URL から安全な note_id のみを抽出する（SSRF 防止）。"""
    safe = _safe_http_url(link)
    if not safe:
        return ""
    parsed = urllib.parse.urlparse(safe)
    if parsed.scheme.lower() != "https" or parsed.netloc.lower() not in _ALLOWED_RSS_HOSTS:
        return ""
    segments = [seg for seg in parsed.path.split("/") if seg]
    if not segments:
        return ""
    candidate = segments[-1]
    return candidate if _NOTE_ID_RE.match(candidate) else ""


def _http_get_text(url: str, timeout: float = _DEFAULT_HTTP_TIMEOUT) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ai-news-bot/1.0 (+https://tadfuji.github.io/ai-news-bot/)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(_MAX_RESPONSE_BYTES)
    return raw.decode("utf-8", errors="replace")


def _classify_sister_source(title: str) -> tuple[str, str, str] | None:
    lower = (title or "").lower()
    if "hacker news" in lower:
        return ("Hacker News日本語解説", "HN", "HNでも話題")
    if "reddit" in lower:
        return ("Reddit日本語解説", "Reddit", "Redditでも話題")
    return None


def _is_recent_pubdate(pub_date_str: str, now: datetime.datetime) -> bool:
    if not pub_date_str:
        return True
    try:
        dt = email.utils.parsedate_to_datetime(pub_date_str.strip())
    except Exception:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    now_jst = now.astimezone(JST)
    dt_jst = dt.astimezone(JST)
    if dt_jst.date() == now_jst.date():
        return True
    age_sec = (now_jst - dt_jst).total_seconds()
    return -3600 <= age_sec <= 24 * 3600


def _strip_html(raw_html: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", raw_html or "")).strip()


def _extract_urls_from_html(fragment: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for raw in _HREF_RE.findall(fragment or "") + _PLAIN_URL_RE.findall(fragment or ""):
        cleaned = html.unescape(raw).rstrip(".,;:!?")
        safe = _safe_http_url(cleaned)
        if not safe:
            continue
        host = urllib.parse.urlparse(safe).netloc.lower()
        if host in _ALLOWED_RSS_HOSTS or host.endswith(".note.com"):
            continue
        if safe not in seen:
            seen.add(safe)
            urls.append(safe)
    return urls


def _parse_note_sections(body_html: str, source: str, label: str, note_url: str, fallback_title: str) -> list[dict]:
    if not isinstance(body_html, str) or not body_html.strip():
        return []
    matches = list(_H2_SPLIT_RE.finditer(body_html))
    if not matches:
        urls = _extract_urls_from_html(body_html)
        return [{
            "source": source,
            "title": fallback_title,
            "urls": urls,
            "note_url": note_url,
            "label": label,
        }]

    items = []
    for idx, m in enumerate(matches):
        heading = _strip_html(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body_html)
        section_html = body_html[start:end]
        urls = _extract_urls_from_html(section_html)
        if heading or urls:
            items.append({
                "source": source,
                "title": heading or fallback_title,
                "urls": urls,
                "note_url": note_url,
                "label": label,
            })
    return items


def _normalize_url(url: str) -> str:
    safe = _safe_http_url(url)
    if not safe:
        return ""
    parsed = urllib.parse.urlparse(safe)
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    query_pairs = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in ("ref", "fbclid", "gclid")
    ]
    query = urllib.parse.urlencode(query_pairs)
    return f"{parsed.scheme.lower()}://{netloc}{path}" + (f"?{query}" if query else "")


def _extract_signal_tokens(text: str) -> set[str]:
    tokens = set()
    for tok in _TOKEN_RE.findall((text or "").lower()):
        cleaned = tok.strip("._+-")
        if len(cleaned) >= 3 and cleaned not in _STOPWORDS and not cleaned.isdigit():
            tokens.add(cleaned)
    return tokens


def fetch_sister_signals(
    now: datetime.datetime | None = None,
    budget_sec: float = _DEFAULT_BUDGET_SEC,
) -> dict:
    """公開 note RSS・v3 API から姉妹媒体の当日記事リンクと話題項目を取得する。"""
    empty = {"sister_links": [], "items": []}
    if now is None:
        now = datetime.datetime.now(JST)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=JST)

    start_ts = time.monotonic()

    def _remaining_timeout() -> float:
        rem = budget_sec - (time.monotonic() - start_ts)
        return min(_DEFAULT_HTTP_TIMEOUT, rem)

    try:
        rem = _remaining_timeout()
        if rem <= 0.1:
            return empty
        rss_xml = _http_get_text(NOTE_RSS_URL, timeout=rem)
        root = ET.fromstring(rss_xml)
    except Exception:
        return empty

    sister_links: list[dict] = []
    seen_sources: set[str] = set()
    items: list[dict] = []

    for elem in root.findall(".//item"):
        title = (elem.findtext("title") or "").strip()
        link = (elem.findtext("link") or "").strip()
        pub_date = (elem.findtext("pubDate") or "").strip()

        classified = _classify_sister_source(title)
        if not classified:
            continue
        name, source, label = classified
        if source in seen_sources:
            continue
        if not _is_recent_pubdate(pub_date, now):
            continue

        note_id = _extract_note_id(link)
        safe_note_url = _safe_http_url(link)
        if not note_id or not safe_note_url:
            continue

        seen_sources.add(source)
        sister_links.append({
            "name": name,
            "title": title,
            "url": safe_note_url,
        })

        rem = _remaining_timeout()
        if rem <= 0.1:
            continue
        try:
            api_url = NOTE_API_TEMPLATE.format(note_id=note_id)
            raw_json = _http_get_text(api_url, timeout=rem)
            parsed_json = json.loads(raw_json)
            note_data = parsed_json.get("data") if isinstance(parsed_json, dict) else None
            body_html = ""
            if isinstance(note_data, dict):
                body_html = note_data.get("body") or ""
            elif isinstance(parsed_json, dict):
                body_html = parsed_json.get("body") or ""
            items.extend(_parse_note_sections(body_html, source, label, safe_note_url, title))
        except Exception:
            continue

    return {"sister_links": sister_links, "items": items}


def match_community_signal(article: dict, sister_items: list[dict]) -> dict | None:
    """記事と姉妹媒体の話題項目を URL 完全一致または固有トークン3語以上（具体語1語以上必須）で照合する。"""
    if not isinstance(article, dict) or not sister_items:
        return None

    article_urls = {
        u for u in (
            _normalize_url(article.get("url", "")),
            _normalize_url(article.get("primary_url", "")),
        ) if u
    }
    article_text = " ".join(
        str(article.get(k) or "")
        for k in ("title_ja", "title", "one_liner", "summary_ja", "summary")
    )
    article_tokens = _extract_signal_tokens(article_text)

    for item in sister_items:
        if not isinstance(item, dict):
            continue
        item_urls = {_normalize_url(u) for u in (item.get("urls") or [])}
        item_urls.discard("")
        if article_urls and (article_urls & item_urls):
            return {
                "source": str(item.get("source") or ""),
                "label": str(item.get("label") or ""),
                "url": _safe_http_url(item.get("note_url", "")),
            }

        item_tokens = _extract_signal_tokens(item.get("title", ""))
        overlap = article_tokens & item_tokens
        if len(overlap) >= 3 and bool(overlap - _GENERIC_AI_TERMS):
            return {
                "source": str(item.get("source") or ""),
                "label": str(item.get("label") or ""),
                "url": _safe_http_url(item.get("note_url", "")),
            }

    return None


def enrich_brief_with_sister_signals(
    brief: dict,
    now: datetime.datetime | None = None,
) -> dict:
    """朝刊データへ sister_links と各記事の community_signal を安全に付与する。"""
    if not isinstance(brief, dict):
        return brief
    try:
        signals = fetch_sister_signals(now=now)
        sister_links = [
            {
                "name": str(s.get("name") or "").strip(),
                "title": str(s.get("title") or "").strip(),
                "url": _safe_http_url(s.get("url", "")),
            }
            for s in (signals.get("sister_links") or [])
            if isinstance(s, dict) and _safe_http_url(s.get("url", ""))
        ]
        sister_items = signals.get("items") or []

        from discussion import reaction
        deadline = time.monotonic() + 3.0
        enriched_articles = []
        for art in brief.get("articles") or []:
            if not isinstance(art, dict):
                enriched_articles.append(art)
                continue
            art_copy = dict(art)
            sig = match_community_signal(art_copy, sister_items)
            if sig and sig.get("label"):
                art_copy["community_signal"] = sig
                try:
                    comment = reaction(art_copy, sister_items, _normalize_url, deadline)
                    if comment:
                        art_copy["reaction"] = comment
                except Exception:
                    pass  # 反応を確認できない場合はバッジのみ残す
            enriched_articles.append(art_copy)

        out = dict(brief)
        out["sister_links"] = sister_links
        out["articles"] = enriched_articles
        return out
    except Exception:
        return brief
