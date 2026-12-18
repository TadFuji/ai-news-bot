"""Save Stage 2 output without calling any generator or delivery API."""
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


def public_files(day):
    docs = Path("docs")
    if docs.is_symlink():
        raise ValueError("unexpected docs symlink")
    names = [f"{day}.json", "latest.json", "archive.json", "index.html",
             "feed.xml", "sitemap.xml", "ogp_latest.jpg", "columns.json", "global_latest.json"]
    # The site builder also refreshes weekly column pages. Only carry changed ones.
    changed = subprocess.check_output(
        ["git", "ls-files", "--modified", "--others", "--exclude-standard", "--",
         "docs/column_*.json"], text=True, timeout=30)
    names.extend(Path(p).name for p in changed.splitlines()
                 if re.fullmatch(r"docs/column_[0-9]{8}\.json", p))
    for name in names:
        path = docs / name
        if path.is_file() and not path.is_symlink():
            yield path


def snapshot(day):
    """Copy the issue before a possible rebase, outside the checkout."""
    paths = list(public_files(day))
    issue = Path("docs") / f"{day}.json"
    if issue not in paths:
        return
    dest = Path(os.environ["RUNNER_TEMP"]) / "morning-brief-recovery"
    dest.mkdir()
    include_image = json.loads(issue.read_text(encoding="utf-8")).get("has_infographic") is True
    for path in paths:
        if path.name == "ogp_latest.jpg" and not include_image:
            continue
        shutil.copyfile(path, dest / path.name)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print("ready=true", file=output)


def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, timeout=90).returncode


def ancestor(older, newer):
    status = git("merge-base", "--is-ancestor", older, newer, check=False)
    if status not in (0, 1):
        raise RuntimeError("cannot verify main history")
    return status == 0


def publish(day):
    paths = list(public_files(day))
    for path in (Path(f"usage/usage-{day[:7]}.jsonl"), Path(f"health/feeds-{day}.json"),
                 Path(f"automation/delivery-state/{day}.json")):
        if path.is_file() and not path.is_symlink():
            paths.append(path)
    if paths:
        git("add", "--", *map(str, paths))
    if git("diff", "--cached", "--quiet", check=False):
        git("-c", "user.name=github-actions[bot]", "-c",
            "user.email=github-actions[bot]@users.noreply.github.com",
            "commit", "-m", f"chore: save morning brief {day} [skip ci]")

    # An interrupted push can already be on main. Reconcile before trying again.
    # Never force a push, replay an unrelated history, or retry a conflicted rebase.
    for attempt, delay in enumerate((0, 5, 15), start=1):
        if delay:
            time.sleep(delay)
        try:
            git("fetch", "--no-tags", "origin", "main")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print(f"Fetch failed on save attempt {attempt}/3", flush=True)
            continue
        if ancestor("HEAD", "FETCH_HEAD"):
            return
        if not ancestor("FETCH_HEAD", "HEAD"):
            git("merge-base", "HEAD", "FETCH_HEAD")
            git("rebase", "FETCH_HEAD")
        try:
            git("push", "origin", "HEAD:main")
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print(f"Push failed on save attempt {attempt}/3", flush=True)

    # Resolve an ambiguous last response without a fourth write.
    git("fetch", "--no-tags", "origin", "main")
    if not ancestor("HEAD", "FETCH_HEAD"):
        raise RuntimeError("main does not contain the local commit; recover Pages only, do not resend")


if __name__ == "__main__":
    operation, requested_day = sys.argv[1:]
    if date.fromisoformat(requested_day).isoformat() != requested_day:
        raise ValueError("invalid request date")
    {"snapshot": snapshot, "publish": publish}[operation](requested_day)
