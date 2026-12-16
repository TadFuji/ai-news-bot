"""Summarize a topic mentioned by a real commenter without republishing user text."""
import html
import json
import re
import time
from urllib.request import HTTPRedirectHandler, build_opener

HN = "https://hacker-news.firebaseio.com/v0/item/"
REDDIT = "https://arctic-shift.photon-reddit.com/api/comments/search?link_id=t3_"
TOPICS = [
    (r"\b(costs?|price|pricing|expensive|cheaper)\b|料金|価格", "費用"),
    (r"\b(privacy|personal data|data sharing)\b|プライバシー", "プライバシー"),
    (r"\b(latency|speed|faster|slower)\b|応答速度", "処理速度"),
    (r"\b(benchmarks?|evaluation|accuracy)\b|評価方法|精度", "評価方法や精度"),
    (r"\b(licenses?|licensing)\b|ライセンス", "ライセンス"),
    (r"\b(hallucinations?|reliability)\b|誤回答", "回答の信頼性"),
]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _get(url, deadline):
    left = deadline - time.monotonic()
    if left < .15:
        raise TimeoutError
    with build_opener(NoRedirect).open(url, timeout=min(1.5, left)) as r:
        return json.loads(r.read(256 * 1024))


def _mention(source, body, link):
    if not isinstance(body, str):
        return
    text = html.unescape(re.sub(r"<[^>]*>", " ", body))
    for pattern, topic in TOPICS:
        if re.search(pattern, text, re.I):
            return {"source": source, "url": link, "topic": topic}


def reaction(article, sections, normalize, deadline):
    """An exact story URL AND an API-confirmed thread are required. Never use title overlap."""
    targets = {normalize(article.get(k, "")) for k in ("url", "primary_url")} - {""}
    for section in sections:
        urls = section.get("urls", [])
        if not targets.intersection(normalize(u) for u in urls):
            continue
        for u in urls:
            hn = re.fullmatch(r"https://news\.ycombinator\.com/item\?id=(\d{1,12})", u)
            rd = re.fullmatch(r"https://(?:www\.)?reddit\.com/r/\w+/comments/([a-z0-9]{4,12})(?:/[^?#]*)?", u)
            if hn and section.get("source") == "HN":
                story = _get(HN + hn[1] + ".json", deadline)
                if (story.get("id") != int(hn[1]) or story.get("type") != "story"
                        or story.get("dead") or story.get("deleted")
                        or not (normalize(story.get("url", "")) in targets or normalize(u) in targets)):
                    continue
                for cid in (story.get("kids") or [])[:3]:
                    if type(cid) is not int or cid <= 0:
                        continue
                    comment = _get(HN + str(cid) + ".json", deadline)
                    if (comment.get("parent") != story["id"] or comment.get("id") != cid
                            or comment.get("type") != "comment" or comment.get("dead") or comment.get("deleted")):
                        continue
                    found = _mention("HN", comment.get("text"), "https://news.ycombinator.com/item?id=" + str(cid))
                    if found:
                        return found
                return None
            if rd and section.get("source") == "Reddit" and normalize(u) in targets:
                data = _get(REDDIT + rd[1] + "&limit=12&sort=desc", deadline)
                for comment in data.get("data", []):
                    cid = comment.get("id", "")
                    if (not re.fullmatch("[a-z0-9]{3,15}", cid) or comment.get("link_id") != "t3_" + rd[1]
                            or comment.get("author") in ("[deleted]", "AutoModerator")
                            or comment.get("removed_by_category")):
                        continue
                    found = _mention("Reddit", comment.get("body"), f"https://www.reddit.com/comments/{rd[1]}/_/{cid}/")
                    if found:
                        return found
                return None
