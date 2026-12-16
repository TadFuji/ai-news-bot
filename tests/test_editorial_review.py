import ai_client
from curate_morning_brief import sanitize_curated_articles
from editorial_review import supported, review_selection


def test_numbers_dates_and_subjects():
    raw = "Japan. English only. Usage rose 8.1x. Updated on December 15. $10, 25% faster."
    for claim in ["生産性が8.1倍", "日本語に対応", "新発売", "12月14日公開", "100ドル", "速度が25倍", "無料提供"]:
        assert not supported(claim, raw), claim
    for claim in ["利用が8.1倍", "12月15日更新", "10ドル", "25％向上", "日本で提供"]:
        assert supported(claim, raw)
    assert supported("日本で提供", "")  # 古い候補に原文がない場合は矛盾と断定しない
    assert not supported("日本で提供", "Japanese language")


def test_recheck_replacements_and_no_private_source():
    pool = [dict(url="https://example.com/" + str(i), title_ja="利用が8.1倍",
                 source=f"紙{i}", _source_text="Usage rose 8.1x") for i in range(4)]
    pool[1]["title_ja"] = "生産性が8.1倍"
    pool[2]["title_ja"] = "無料提供"
    pool[3]["primary_urls"] = ["https://other.org/"]
    selected = [dict(pool[0], primary_url="https://other.org/", action_item="無料提供"), pool[1]]
    final = review_selection(sanitize_curated_articles(selected, pool), pool, [], sanitize_curated_articles)
    assert [a["url"] for a in final] == [pool[0]["url"], pool[3]["url"]]
    assert not final[0]["primary_url"] and not final[0]["action_item"]
    assert all("_source_text" not in a for a in final)
    assert ai_client.source_excerpt(dict(title="title", full_text="x"*2000)) == "title\n"+"x"*1500
    assert ai_client.source_excerpt(dict(summary="RSS snippet")) == "RSS snippet"


def test_review_counterexamples():
    from editorial_review import valid_header
    assert not supported("日本で利用可能。無料で使える", "Acme is not free and is not available in Japan.")
    assert not supported("生産性が10倍", "Productivity rose 2x. Usage grew 10x.")
    assert supported("生産性が2倍、利用量が10倍", "Productivity rose 2x. Usage grew 10x.")
    issue = dict(articles=[{"url": "a"}], theme="話題", morning_comment="月額1ドル")
    assert not valid_header(issue, ["a", "b"], [])
    assert not valid_header(issue, ["a"], [{"url": "a", "_source_text": "$2"}])
    assert valid_header(issue, ["a"], [{"url": "a", "_source_text": "$1"}])


def test_empty_edition_is_a_presend_failure(monkeypatch):
    import pytest
    import curate_morning_brief as cm
    monkeypatch.setattr(cm, "already_delivered_today", lambda: False)
    monkeypatch.setattr(cm, "load_candidates", lambda: [{"url": "https://example.org"}])
    monkeypatch.setattr(cm, "collect_in_subprocess", lambda: None)
    monkeypatch.setattr(cm, "get_delivered_urls", lambda **kw: set())
    monkeypatch.setattr(cm, "get_recent_brief_articles", lambda **kw: [])
    monkeypatch.setattr(cm, "curate_with_gemini", lambda *a: {"articles": []})
    monkeypatch.setattr(cm, "save_morning_brief", lambda *a: pytest.fail("must not save"))
    with pytest.raises(SystemExit) as exc:
        cm.main()
    assert exc.value.code == 1


def test_editor_reason_follows_final_rank():
    rows = [dict(url="https://example.com/" + str(i), title_ja="試験記事",
                 rank_reason="編集理由" + str(i), _source_text="Some news") for i in range(3)]
    rows[0]["title_ja"] = "10倍の誤報"
    final = review_selection(sanitize_curated_articles(rows, rows), rows, [], sanitize_curated_articles)
    assert final[0]["editor_reason"] == "編集理由1"
    assert not final[1].get("editor_reason")
    assert all("rank_reason" not in r for r in final)


def test_punctuation_and_thousands():
    raw = "Productivity rose 2x, usage grew 10x. Plan costs $1,200."
    assert not supported("生産性が10倍", raw)
    assert supported("生産性が2倍、利用量が10倍、1200ドル", raw)
    assert not supported("生産性が10%向上", "Productivity rose 2%, usage grew 10%.")


def test_update_and_claimed_causation():
    from editorial_review import review_one
    source = {"_source_text": "HyperFrames v0.10.45 update. New timeline import format."}
    assert not review_one({"title_ja": "動画編集OSS「HyperFrames」公開"}, source, [])
    assert review_one({"title_ja": "HyperFramesが更新、取り込み形式を公開"}, source, [])
    assert not supported("AIの活用が格差の主因となった", "Higher output token usage was observed.")
    assert not supported("無料開放", "This feature is not free.")

def test_short_headline_needs_matching_archive_record():
    from editorial_review import review_one
    past = dict(url="https://ex.com/a", date="2026-12-10", title="OpenAI発表", summary="既報")
    article = dict(title_ja="OpenAI続報", follow_up_of="2026-12-10「OpenAI発表」からの進展: 更新")
    assert review_one(article, {"_past_match": past}, [past])["previous_summary"] == "既報"
    wrong = dict(past, url="https://ex.com/b")
    assert not review_one(article, {"_past_match": wrong}, [past])["follow_up_of"]

def test_verified_replacements_prioritize_diversity_then_fill():
    pool = [dict(title_ja="通常記事", url=f"https://example.org/{i}", source="A",
                 _source_text="Story") for i in range(6)]
    pool[1]["title_ja"] = "無料提供"
    pool[2]["title_ja"] = "生産性が5倍"
    pool[5]["source"] = "B"
    kept = review_selection(pool[:4], pool, [], sanitize_curated_articles)
    assert [a["url"][-1] for a in kept] == ["0", "3", "5", "4"]
