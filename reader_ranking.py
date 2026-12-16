"""Compare verified stories with the reader's decision as the first criterion."""
from urllib.parse import parse_qsl, urlencode, urlsplit

# The model rates each dimension 0..5 in the existing collection request.
WEIGHTS = (30, 20, 15, 15, 10, 10)
RUBRIC = """reader_scores は次の順の整数6個。各0〜5点（根拠なし0、中程度3、非常に高い5）。
仕事・生活の判断への影響30、今試せる実用性20、新規性15、出典の信頼性15、日本との関連10、社会への長期的影響10。
上の重みで100点に換算し選ぶ。知名度や派手な数値自体は加点理由にしない。利用終了、重大な制度変更も影響で評価。
国内の中小企業・個人事業・自治体の実例では工程や導入前後の違いに注目する。
検証できる失敗、想定外の費用や手戻り、撤退も、原因と回避策を学べる場合は成功事例と同じく重視する。
同じ発表の転載は独立した裏付けに数えない。出典のない効果や原因を補ってはならない。"""


def weighted_score(scores):
    if not (isinstance(scores, list) and len(scores) == len(WEIGHTS)
            and all(type(n) is int and 0 <= n <= 5 for n in scores)):
        return None
    return sum(n * weight for n, weight in zip(scores, WEIGHTS)) // 5


def priority(candidate):
    score = weighted_score(candidate.get("_reader_scores"))
    if score is not None:
        return score
    legacy = candidate.get("importance_score")
    return legacy * 10 if type(legacy) is int and 1 <= legacy <= 10 else 0


def reference(url):
    """Canonicalize a specific source, keeping article IDs in query strings."""
    try:
        parts = urlsplit(url or "")
        if not parts.hostname or parts.scheme not in ("http", "https"):
            return None
        query = sorted((k, v) for k, v in parse_qsl(parts.query)
                       if not k.lower().startswith("utm_") and k not in ("fbclid", "gclid"))
        path = parts.path.rstrip("/")
        if not path and not query:
            return None
        return parts.hostname.removeprefix("www."), path, urlencode(query)
    except (TypeError, ValueError):
        return None


def references(article):
    return {reference(article.get(k)) for k in ("url", "primary_url")} - {None}


def batch_priority(candidates):
    """A legacy score is comparable only when the whole batch uses that scale."""
    if any(weighted_score(c.get("_reader_scores")) is not None for c in candidates):
        def score(c):
            value = weighted_score(c.get("_reader_scores"))
            return -1 if value is None else value
        return score
    return priority


def order_for_readers(rows, pool):
    """Use candidate scores, never scores or publisher names invented at rewrite time."""
    if not any(weighted_score(pool[r["url"]].get("_reader_scores")) is not None for r in rows):
        return list(rows)
    priority_for_batch = batch_priority(pool.values())

    def score(r):
        value = priority_for_batch(pool[r["url"]])
        if r.get("evidence_level") == "未検証の主張":
            value = min(value, 45)
        return value

    # A repeated publisher needs a clear lead over the next different source.
    left = sorted(rows, key=score, reverse=True)
    result, used = [], set()
    while left:
        first = left[0]
        if len(result) < 3:
            first = next((r for r in left if r.get("source") not in used
                          and score(r) >= max(0, score(first) - 4)), first)
        result.append(first)
        used.add(first.get("source"))
        left.remove(first)
    return result
