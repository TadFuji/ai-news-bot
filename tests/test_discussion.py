import discussion
from sister_signals import _normalize_url


def test_hn_requires_real_same_parent_and_authoritative_link(monkeypatch):
    art = {"url": "https://example.org/product"}
    item = {"source": "HN", "urls": [art["url"], "https://news.ycombinator.com/item?id=4567"]}
    story = dict(type="story", url=art["url"], kids=[123], id=4567)
    comment = dict(type="comment", id=123, parent=4567, text="What about the price?")
    monkeypatch.setattr(discussion, "_get", lambda url, deadline: story if "4567" in url else comment)
    r = discussion.reaction(art, [item], _normalize_url, 0)
    assert r["topic"] == "費用" and r["url"].endswith("=123") and "text" not in r
    comment["parent"] = 9
    assert not discussion.reaction(art, [item], _normalize_url, 0)
    story["url"] = "https://other.example"
    comment["parent"] = 4567
    assert not discussion.reaction(art, [item], _normalize_url, 0)


def test_reddit_requires_exact_url_and_post(monkeypatch):
    u = "https://www.reddit.com/r/test/comments/abcd/entry/"
    section = dict(source="Reddit", urls=[u])
    data = dict(id="cs1234", link_id="t3_abcd", body="I care about privacy")
    monkeypatch.setattr(discussion, "_get", lambda url, deadline: {"data": [data]})
    assert discussion.reaction({"url": u}, [section], _normalize_url, 0)["topic"] == "プライバシー"
    assert not discussion.reaction({"url": "https://other.example"}, [section], _normalize_url, 0)
    data["link_id"] = "t3_else"
    assert not discussion.reaction({"url": u}, [section], _normalize_url, 0)
