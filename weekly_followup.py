"""Track dated editions using only local articles and explicit links between them."""
import json
import re
from datetime import timedelta
from pathlib import Path


def read_issue(folder, day):
    try:
        data = json.loads((Path(folder) / f"{day}.json").read_text(encoding="utf-8"))
        articles = data.get("articles", []) if isinstance(data, dict) else data
        return [a for a in articles if isinstance(a, dict) and isinstance(a.get("title"), str) and a["title"].strip()]
    except (OSError, ValueError, TypeError):
        return []


def short(text, limit=46):
    text = re.sub(r"[\r\n\t<>]", " ", text).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def followup_section(folder, today):
    """Find the newest explicit follow-up to a story from each anniversary issue."""
    editions = {today - timedelta(days=i): read_issue(folder, today - timedelta(days=i))
                for i in range(91)}
    lines = []
    for age in (7, 30, 90):
        old = today - timedelta(days=age)
        items = editions[old]
        if not items:
            continue
        # Follow a chain of explicit links, never infer events from shared brand names.
        pick = None
        for a in items:
            anchor, current = old, a
            for delta in range(age - 1, -1, -1):
                date = today - timedelta(days=delta)
                prefix = f"{anchor}「{current['title']}」からの進展"
                for newer in editions[date]:
                    follow = newer.get("follow_up_of")
                    if isinstance(follow, str) and follow.startswith(prefix) and newer["title"] != current["title"]:
                        anchor, current = date, newer
                        break
            if anchor != old:
                pick = f"{short(a['title'])} → {anchor:%m/%d}掲載「{short(current['title'])}」"
                break
        if not pick:
            pick = f"{short(items[0]['title'])}。本紙で明示した続報はありません。"
        lines.append(f"{age}日前（{old:%m/%d}）　{pick}")
    return "あのニュース、その後\n" + "\n".join(lines) if lines else ""
