import datetime as dt
import json
from types import SimpleNamespace
from pathlib import Path

import pytest

import ai_client
import curate_morning_brief as cm
from daily_extras import add_exercise
from editorial_review import review_one, review_selection, valid_header
from reader_guide import add_guides, judgement
from reader_ranking import priority, weighted_score, reference, order_for_readers
from reader_perspective import add_perspective

DAY = dt.date(2026, 12, 16)


def row(i, **kwargs):
    return dict({"url": f"https://example.org/{i}", "title": f"記事{i}", "source": str(i)}, **kwargs)


def test_dimensions_and_legacy():
    assert weighted_score([5]*6) == 100
    for i, points in enumerate([30, 20, 15, 15, 10, 10]):
        assert weighted_score([5 if j == i else 0 for j in range(6)]) == points
    for value in (None, (), 5, [True]*6, ["5"]*6, [6]*6, [-1]*6, [2]*7, [3]*5):
        assert weighted_score(value) is None
        assert priority(dict(_reader_scores=value, importance_score=8)) == 80


def test_reader_ranking_uses_original_source_and_caps_unverified():
    rows = [row(1, source="A"), row(2, source="A"), row(3, source="B"),
            row(4, source="C", evidence_level="未検証の主張")]
    pool = {r["url"]: dict(r, _reader_scores=[5, 5, 5, 5, 5, x]) for r, x in zip(rows, [4, 3, 2, 5])}
    assert order_for_readers(rows, pool) == [rows[0], rows[2], rows[1], rows[3]]
    assert order_for_readers(rows, {r["url"]: r for r in rows}) == rows


def test_repeated_source_and_replacements():
    ref = "https://lab.example.com/paper?id=123&utm_source=sample#title"
    other = "https://lab.example.com/paper?id=124"
    assert reference(ref) == reference("https://www.lab.example.com/paper/?id=123")
    assert reference(ref) != reference(other)
    assert reference("https://example.com/") is None
    pool = [row(1, primary_urls=[ref]), row(2, url="https://lab.example.com/paper?id=123"),
            row(3, url=ref), row(4, url=other)]
    result = review_selection([dict(pool[0], primary_url=ref), pool[1]], pool, [], cm.sanitize_curated_articles)
    assert [r["url"] for r in result] == [pool[0]["url"], other]


def test_two_mocked_generation_calls_use_scores_and_protect_private_data(monkeypatch):
    feeds = [row(1, summary="a private phrase"), row(2, summary="another input")]
    first = [dict(index=n, title_ja=f"記事{n}", summary_ja="概要", importance_score=10-n,
                  reader_scores=[n]*6) for n in (1, 2)]
    responses = iter([first, {"articles": [dict(r, source="書き換え", rank_reason=r["title"]) for r in feeds],
                              "theme": "入れ替え前", "morning_comment": "古い順位"}])
    calls = []

    def generate(**kw):
        calls.append(kw["contents"])
        return SimpleNamespace(text=json.dumps(next(responses)), usage_metadata=None)

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    for module in [ai_client, cm]:
        monkeypatch.setattr(module.genai, "Client", lambda **kw: client)
        monkeypatch.setattr(module.meter, "record", lambda *a, **kw: None)
    pool = ai_client.process_with_gemini(feeds)
    assert [priority(c) for c in pool] == [40, 20]
    issue = cm.curate_with_gemini(pool)
    assert len(calls) == 2 and "reader_scores" in calls[0] and "40/100" in calls[1]
    assert not issue.get("_fallback")
    assert issue["articles"][0]["editor_reason"] == "記事2"
    assert [a["source"] for a in issue["articles"]] == ["2", "1"]
    assert not issue["morning_comment"]
    assert "reader_scores" not in json.dumps(issue)


def test_reject_unsupported_outcomes_and_strip_computed_fields():
    draft = row(1, title="ベンチマーク首位", why_important="開発時の費用を大幅に圧縮できる。",
                rank_reason="情報漏洩を確実に防げる", guide={"audience": "誤り"},
                decision={"label": "今すぐ試す"}, action_item="すぐに契約する", open_question="必ず成功するか？")
    final = review_one(draft, {}, [])
    assert not final["why_important"] and not final["rank_reason"] and not final["action_item"]
    assert "総費用" in final["unknown"]
    assert "guide" not in final and "open_question" not in final
    assert not valid_header(dict(articles=[draft], theme="実務の費用を削減できる"), [draft["url"]], [])
    assert not review_one(row(1, title="個人情報を確実に遮断できる"), {}, [])
    assert review_one(row(1, open_question="導入後の確認に何分かかるか？"), {}, [])["unknown"].endswith("？")


def test_official_terms_only_with_full_context():
    words = "Alpha for personal accounts is available now on Mac in Japan for free and supports Japanese."
    service = row(1, title="AlphaのPC操作", service="Alpha", access_quote=words, evidence_level="公式発表")
    source = dict(url="https://blog.google/news", _source_text=words)
    assert review_one(service, source, [])["decision"]["label"] == "今すぐ試す"
    for host in ("sites.google.com", "unrelated.example"):
        out = review_one(service, dict(source, url=f"https://{host}/blog"), [])
        assert out["evidence_level"] == "報道"
        assert out["decision"]["label"] == "該当する人は試す"
    out = review_one(dict(service, access_quote="not in original", action_item="契約する"), source, [])
    assert out["decision"]["label"] == "続報を待つ" and not out["action_item"]
    assert "料金" in out["unknown"]
    assert judgement(row(2, title="生成AIの提供終了"))[0] == "注意が必要"
    assert judgement(row(3, title="評価試験"))[0] == "知っておけば十分"


def test_case_based_guidance_and_one_hands_on():
    rows = [row(1, title="PC操作"), row(2, title="動画編集"), row(3, title="自治体"),
            row(4, title="議事録"), row(5, title="個人事業で想定外の費用"), row(6, title="AIの共有作業記録")]
    rows = [review_one(a, {}, []) for a in rows]
    add_exercise(rows)
    add_guides(rows)
    assert "予算" in rows[4]["lesson_from_case"]
    assert len([a for a in rows if a.get("guide")]) == 4
    assert rows[-1]["guide"]["audience"] == "チームでAIを使う方"
    lesson, = [a["mini_lesson"] for a in rows if "mini_lesson" in a]
    assert "見送った案と理由" in lesson["prompt"] and "金曜" in lesson["check"]
    assert "\n" in lesson["prompt"]
    add_exercise(rows, [dict(lesson=lesson["label"])])
    assert "mini_lesson" not in rows[-1]
    unverified = review_one(row(1, title="導入に失敗", evidence_level="未検証の主張"), {}, [])
    assert "lesson_from_case" not in unverified


@pytest.mark.parametrize("age,expected", [(-1, False), (0, False), (1, True), (30, True), (31, False)])
def test_perspective_uses_actual_date_and_avoids_repetition(age, expected):
    current = row(1, title="議事録の自動化")
    past = row(2, title="会議の議事録の確認", date=(DAY - dt.timedelta(days=age)).isoformat())
    add_perspective([current], [past], DAY)
    assert bool(current.get("perspective")) == expected
    if expected:
        assert current["perspective"]["title"] == past["title"]
        add_perspective([current], [past, dict(past, date="2026-12-15", angle=current["perspective"]["angle"])], DAY)
        assert not current.get("perspective")


def test_static_fields_are_escaped_and_script_uses_per_article_view(tmp_path):
    import build_pages
    base = Path(build_pages.__file__).parent / "docs"
    (tmp_path / "index.html").write_text((base / "index.html").read_text())
    item = row(1, unknown="<img src=x>", decision={"label": "<script>bad()", "reason": "詳細"})
    (tmp_path / "latest.json").write_text(json.dumps(dict(articles=[item])))
    build_pages.inject_ogp_and_prerender(tmp_path)
    page = (tmp_path / "index.html").read_text()
    assert "&lt;img src=x&gt;" in page and "<script>bad()" not in page
    js = (base / "editorial.js").read_text()
    assert "a.perspective" in js and "data.perspective" not in js
    assert ".innerHTML" not in js


def test_no_mixed_scale_promotion_or_repeated_primary_link():
    from reader_ranking import batch_priority
    one = row(1, title="議事録の自動化", _reader_scores=[4]*6)
    old = row(2, title="過去の議事録の自動化", primary_url=one["url"] + "?utm_source=abc",
              importance_score=10, date="2026-12-12")
    assert sorted([one, old], key=batch_priority([one, old]), reverse=True)[0] is one
    assert order_for_readers([old, one], {r["url"]: r for r in (old, one)}) == [one, old]
    add_perspective([one], [old], DAY)
    assert not one.get("perspective")


def test_deferred_article_does_not_reserve_reference():
    pool = [row(1, source="A"), row(2, source="A"), row(3, source="C", title="生産性が5倍", _source_text="1x"),
            row(4, source="A", url="https://lab.example.org/pub"), row(5, source="B", url="https://lab.example.org/pub/")]
    result = review_selection(pool[:3], pool, [], cm.sanitize_curated_articles)
    assert [a["source"] for a in result] == ["A", "A", "B"]


def test_prevention_is_not_a_recorded_incident():
    for title in ("AIがメールの誤送信を防止", "誤送信防止のための製品", "情報流出の可能性"):
        out = review_one(row(1, title=title), {}, [])
        assert not out.get("lesson_from_case") and not out.get("decision")
    out = review_one(row(1, title="誤送信を防ぐ機能の導入後に別部署で誤送信が発生"), {}, [])
    assert out["decision"]["label"] == "注意が必要" and "原文" in out["lesson_from_case"]


def test_missing_account_and_unverified_official_host():
    access = {"提供時期": "提供中", "日本": "対象地域に含む", "料金": "無料", "対象": "未確認"}
    assert judgement(row(1, service="A", access=access))[0] == "続報を待つ"
    for ref in ("https://unrelated.example/info", "https://openai.com.example.net/article"):
        out = review_one(row(1, primary_url=ref, evidence_level="公式発表"), row(1, primary_urls=[ref]), [])
        assert out["evidence_level"] == "報道"


@pytest.mark.parametrize("data", [
    {"title": "Alphaが提供を開始"},
    {"title": "Alphaが順次提供"},
    {"title": "Alphaの新機能", "service": "別製品", "access_quote": "Alpha is now available."},
    {"title": "Alphaの新機能", "service": "Alpha"},
])
def test_no_trial_when_product_cannot_be_confirmed(data):
    item = row(1, **data, action_item="すぐに契約して試してみよう", takeaway_type="try_prompt")
    source = {"_source_text": "Alpha is now available."} if data.get("access_quote") else {}
    reviewed = review_one(item, source, [])
    assert reviewed["decision"]["label"] == "続報を待つ"
    assert not reviewed.get("action_item") and reviewed["takeaway_type"] == "watch_point"
    assert not reviewed.get("service") and not reviewed.get("access_quote")
    other = review_one(row(2, title="会議の記録の作り方", action_item="担当者を明記する"), {}, [])
    assert other["action_item"] == "担当者を明記する"
