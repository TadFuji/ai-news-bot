"""Private, opt-in feedback experiment. No endpoint, database or read by default."""
import os
import sqlite3
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from weekly_followup import read_issue

REACTIONS = ("useful", "try", "more")
DB_SCHEMA = """CREATE TABLE IF NOT EXISTS counts(
    day TEXT, rank INTEGER, choice TEXT, n INTEGER NOT NULL,
    PRIMARY KEY(day, rank, choice))"""


def vote(db, folder, today, payload):
    if not isinstance(payload, dict) or set(payload) != {"day", "rank", "choice"}:
        return False
    day, rank, choice = (payload[k] for k in ("day", "rank", "choice"))
    try:
        posted = date.fromisoformat(day)
    except (ValueError, TypeError):
        return False
    if (str(posted) != day or not 0 <= (today - posted).days < 7 or choice not in REACTIONS
            or type(rank) is not int or not 1 <= rank <= min(10, len(read_issue(folder, posted)))):
        return False
    with db:
        db.execute(DB_SCHEMA)
        db.execute("DELETE FROM counts WHERE day < ?", (str(today - timedelta(days=20)),))
        db.execute("""INSERT INTO counts VALUES (?, ?, ?, 1)
                      ON CONFLICT(day,rank,choice) DO UPDATE SET n=min(n+1, 1000)""", (day, rank, choice))
    return True


def weekly_report(db, folder, today):
    """Use seven completed JST days, including the zero-response articles."""
    dates = [today - timedelta(days=i) for i in range(1, 8)]
    rows = {str(day): read_issue(folder, day)[:10] for day in dates}
    published = Counter(a.get("category") for edition in rows.values() for a in edition)
    counts, totals, breadth = Counter(), Counter(), set()
    for day, rank, choice, n in db.execute(
            "SELECT day,rank,choice,n FROM counts WHERE day BETWEEN ? AND ?", (str(dates[-1]), str(dates[0]))):
        if day not in rows or not 1 <= rank <= len(rows[day]) or choice not in REACTIONS:
            continue
        category = rows[day][rank - 1].get("category")
        if not category or type(n) is not int or n <= 0:
            continue
        totals[choice] += n
        counts[category] += min(n, 5)
        breadth.add((category, day, rank))
    enough = [c for c in counts if counts[c] >= 15 and sum(1 for k in breadth if k[0] == c) >= 3]
    preferred = ""
    if sum(counts.values()) >= 30 and enough:
        preferred = max(enough, key=lambda c: counts[c] / published[c])
    return totals, preferred


def private_report(folder, today):
    """Read local counters only if explicitly configured. Never create a database on the runner."""
    path = os.environ.get("NEWS_FEEDBACK_DB")
    if not path:
        return Counter(), ""
    try:
        db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=.3)
        try:
            return weekly_report(db, folder, today)
        finally:
            db.close()
    except (OSError, ValueError, sqlite3.Error, TypeError):
        return Counter(), ""


def break_ties(candidates, category):
    """A small tie-break only. Do not change scores or reorder different scores."""
    if not category:
        return candidates
    ordered = list(candidates)
    for i, a in enumerate(ordered):
        if i and a.get("category") == category and ordered[i-1].get("category") != category:
            if a.get("importance_score") is not None and a.get("importance_score") == ordered[i-1].get("importance_score"):
                ordered[i-1], ordered[i] = ordered[i], ordered[i-1]
    return ordered
