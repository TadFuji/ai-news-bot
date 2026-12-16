"""Compare against the actual published text, without sending the whole archive to the model."""
import re
import unicodedata
from functools import lru_cache

from dedup import _normalize, _tokens

_METRIC = re.compile(r"\d+(?:\.\d+)?(?:分の\d+|%|億ドル|ドル|万円|円|倍|時間|秒|日間|カ国|件|人|問|GB|TB)", re.I)
_PRODUCT = re.compile(r"[a-z][a-z0-9]{1,24}[- ]?v?\d+(?:\.\d+)*(?:[- ](?:flash|pro|mini|astra|max|lite|sonnet|opus))?", re.I)


def clean(value):
    return unicodedata.normalize("NFKC", value or "").lower().replace(",", "")


def title(a):
    return a.get("title_ja") or a.get("title") or ""


def summary(a):
    return a.get("summary_ja") or a.get("summary") or ""


@lru_cache(maxsize=512)
def words(s):
    return _tokens(_normalize(s))


def overlap(s, t):
    a, b = words(s), words(t)
    return len(a & b) / max(1, len(a | b))


def products(s):
    return {re.sub("[- ]", "", m) for m in _PRODUCT.findall(clean(s))}


def metrics(s):
    return set(_METRIC.findall(clean(s)))


def related(a, past):
    """Require a model in common or specific vocabulary. A vendor alone isn't enough."""
    at, pt = title(a), title(past)
    ap, pp = products(at), products(pt)
    if ap and pp:
        return bool(ap & pp)
    return (len(words(at) & words(pt)) >= 4 and overlap(at, pt) >= .27
            or len(words(summary(a)) & words(summary(past))) >= 12
            and overlap(summary(a), summary(past)) >= .42)


def history_line(p, candidates):
    """Only supply summary details for relevant topics to bound input size."""
    line = f"- {p['date']}: {title(p)}"
    if any(related(a, p) for a in candidates):
        line += "　既報本文 " + summary(p)[:180]
    return line


def check_history(a, past):
    """Return a fresh copy, or None for a clear reprint. A repeated headline
    metric without a matching story is never enough for automatic exclusion.
    """
    if not past:
        return dict(a)
    out = dict(a)
    follow = a.get("follow_up_of") or ""
    previous = [p for p in past if related(a, p)]
    if not previous:
        return out
    change = re.split(r"からの進展[:：]", follow)[-1].strip() if follow else ""
    for p in previous:
        before = title(p) + " " + summary(p)
        known = metrics(before)
        now = metrics(title(a) + " " + summary(a))
        headline = metrics(title(a))
        delta = metrics(change)
        if summary(a) and len(summary(a)) >= 30 and overlap(summary(a), summary(p)) >= .83 and not now - known:
            return None
        # Repeated headline and explicitly claimed "new" numbers, just as on Dec 12/13.
        if (len(headline) >= 2 and headline <= known and not now - known
                and (not change or delta and delta <= known)
                and not re.search("日本語対応|提供地域を拡大|正式提供|提供終了|価格改定|撤回|訂正|撤退", title(a) + change)):
            return None
        if change and delta and delta <= known and p.get("date") in follow:
            out["follow_up_of"] = ""
    if out.get("follow_up_of"):
        for p in previous:
            if out["follow_up_of"].startswith(f"{p.get('date')}「{title(p)}」"):
                out["previous_date"] = p["date"]
                out["previous_summary"] = summary(p)[:180]
                break
    return out
