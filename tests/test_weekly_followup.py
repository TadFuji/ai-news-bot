import json
from datetime import date, timedelta
from weekly_followup import followup_section


def test_weekly_uses_true_dates_chains_and_ignores_unrelated(tmp_path):
    today = date(2026, 12, 20)
    assert not followup_section(tmp_path, today)

    def put(age, title, old=None, old_title=None):
        article = dict(title=title)
        if old:
            article.update(follow_up_of=f"{today - timedelta(days=old)}「{old_title}」からの進展: 提供開始")
        (tmp_path / f"{today-timedelta(days=age)}.json").write_text(json.dumps({"articles": [article]}))

    put(90, "A社の発表")
    put(30, "B社の発売予告")
    put(25, "B社の発売延期", 30, "B社の発売予告")
    put(21, "B社の発売開始", 25, "B社の発売延期")
    put(7, "C社の新製品")
    put(1, "A社の買収", 7, "C社の別製品")
    put(-1, "未来の話", 7, "C社の新製品")
    section = followup_section(tmp_path, today)
    assert all(f"{n}日前" in section for n in [7, 30, 90])
    assert "B社の発売開始" in section and "B社の発売延期" not in section
    assert section.count("続報はありません") == 2
    assert "A社の買収" not in section and "未来の話" not in section
