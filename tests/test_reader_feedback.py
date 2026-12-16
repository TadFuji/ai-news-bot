import json
import sqlite3
from datetime import date, timedelta

from reader_feedback import break_ties, private_report, vote, weekly_report

TODAY = date(2026, 12, 16)


def edition(folder, day):
    rows = [{"title": str(i), "category": "A" if i < 3 else "B"} for i in range(6)]
    (folder / f"{day}.json").write_text(json.dumps({"articles": rows}))


def test_private_counter_only_and_minimum_interaction(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    day = TODAY - timedelta(days=1)
    edition(tmp_path, day)
    db = sqlite3.connect(path)
    payload = dict(day=str(day), rank=1, choice="try")
    for bad in [dict(rank=7), dict(choice="other"), dict(day="9999-01-01"), dict(rank=True),
                dict(day="2026-12-09"), dict(day="invalid"), dict(user_id=1)]:
        assert not vote(db, tmp_path, TODAY, payload | bad)
    assert vote(db, tmp_path, TODAY, payload)
    assert db.execute("SELECT * FROM counts").fetchall() == [(str(day), 1, "try", 1)]
    assert not weekly_report(db, tmp_path, TODAY)[1]
    for rank in range(1, 7):
        for _ in range(5):
            assert vote(db, tmp_path, TODAY, payload | dict(rank=rank))
    db.close()
    monkeypatch.delenv("NEWS_FEEDBACK_DB", raising=False)
    assert not private_report(tmp_path, TODAY)[0]
    monkeypatch.setenv("NEWS_FEEDBACK_DB", str(path))
    totals, preferred = private_report(tmp_path, TODAY)
    assert totals == {"try": 31}
    assert preferred in {"A", "B"}
    assert not private_report(tmp_path, TODAY + timedelta(days=8))[0]


def test_only_adjacent_same_score_can_change():
    a, b, c = [dict(category=k, importance_score=n) for k, n in [("a", 4), ("b", 4), ("b", 2)]]
    assert break_ties([a,b,c], "b") == [b,a,c]
    assert break_ties([a,b,c], "") == [a,b,c]
    assert break_ties([a,c], "b") == [a,c]
