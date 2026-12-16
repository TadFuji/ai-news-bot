from daily_extras import add_exercise


def test_one_exercise_bound_to_relevant_item():
    articles = [{"title": t} for t in ("一般記事", "議事録", "動画")]
    add_exercise(articles)
    assert ["mini_lesson" in a for a in articles] == [False, True, False]
    assert "佐藤" in articles[1]["mini_lesson"]["prompt"]
    add_exercise(articles[:1])
    assert "一般記事" in articles[0]["mini_lesson"]["prompt"]
    add_exercise([])


def test_compare_only_matching_service_tasks_and_fields():
    from daily_extras import add_comparison
    a = dict(title="MacのPC操作を開始", service="AppA", url="https://a.example", access={"端末": "Mac"})
    b = dict(title="MacのPC操作を開始", service="AppB", url="https://b.example", access={"端末": "Mac"}, date="2026-12-15")
    for x in [dict(b, service="AppA"), dict(b, title="動画生成"), dict(b, access={"端末": "未確認"}), dict(b, url="javascript:alert()")]:
        add_comparison([a], [x], "2026-12-16")
        assert "comparison" not in a
    add_comparison([a], [b], "2026-12-16")
    assert [r["date"] for r in a["comparison"]["rows"]] == ["2026-12-16", "2026-12-15"]
