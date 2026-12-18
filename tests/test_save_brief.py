"""Exercise the post-delivery workflow with disposable local Git remotes only."""
import json
from pathlib import Path
import subprocess

import pytest

from automation import save_brief


DAY = "2026-12-19"
ISSUE = f"docs/{DAY}.json"


def run_git(work, *args):
    return subprocess.check_output(["git", *args], cwd=work, text=True).strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    remote = tmp_path / "main.git"
    local = tmp_path / "local"
    run_git(tmp_path, "init", "--bare", "-b", "main", str(remote))
    run_git(tmp_path, "init", "-b", "main", str(local))
    monkeypatch.chdir(local)
    monkeypatch.setattr(save_brief.time, "sleep", lambda _: None)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "result"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    run_git(local, "config", "user.name", "Test")
    run_git(local, "config", "user.email", "test@example.org")
    run_git(local, "remote", "add", "origin", remote.as_uri())
    Path("docs").mkdir()
    Path("docs/latest.json").write_text("yesterday")
    run_git(local, "add", "docs/latest.json")
    run_git(local, "commit", "-m", "start")
    run_git(local, "push", "origin", "HEAD:main")
    Path(ISSUE).write_text('{"has_infographic":true}')
    Path("docs/latest.json").write_text(Path(ISSUE).read_text())
    Path("docs/ogp_latest.jpg").write_bytes(b"today")
    Path(".env").write_text("private")
    Path("docs/extra").write_text("unrelated")
    Path("docs/index.html").symlink_to("../.env")
    return remote


@pytest.mark.parametrize("failure", ["fetch", "push", "lost-response", "last-response", "outage"])
def test_retry_git_only(repo, monkeypatch, failure):
    real_git = save_brief.git
    pushes = []
    fetches = []

    def flaky(*args, **kwargs):
        if args[0] == "fetch":
            fetches.append(args)
            if failure == "fetch" and len(fetches) == 1:
                raise subprocess.CalledProcessError(128, args)
        if args[0] == "push":
            assert args == ("push", "origin", "HEAD:main")
            pushes.append(run_git(".", "rev-parse", "HEAD"))
            if failure == "lost-response" or (failure == "last-response" and len(pushes) == 3):
                real_git(*args, **kwargs)
                raise subprocess.TimeoutExpired(args, 90)
            if failure in ("outage", "last-response") or (failure == "push" and len(pushes) == 1):
                raise subprocess.TimeoutExpired(args, 90)
        return real_git(*args, **kwargs)

    monkeypatch.setattr(save_brief, "git", flaky)
    save_brief.snapshot(DAY)
    if failure == "outage":
        with pytest.raises(RuntimeError, match="do not resend"):
            save_brief.publish(DAY)
        assert run_git(repo, "rev-list", "--count", "main") == "1"
    else:
        save_brief.publish(DAY)
        assert run_git(repo, "rev-list", "--count", "main") == "2"
        assert run_git(repo, "show", "main:" + ISSUE) == Path(ISSUE).read_text()
        assert set(run_git(repo, "ls-tree", "-r", "--name-only", "main").splitlines()) == {
            ISSUE, "docs/latest.json", "docs/ogp_latest.jpg"}
    assert len(pushes) == {"fetch": 1, "push": 2, "lost-response": 1,
                           "last-response": 3, "outage": 3}[failure]
    assert len(set(pushes)) == 1
    saved = repo.parent / "morning-brief-recovery"
    assert sorted(p.name for p in saved.iterdir()) == [f"{DAY}.json", "latest.json", "ogp_latest.jpg"]
    assert (saved / "latest.json").read_text() == Path(ISSUE).read_text()
    assert (repo.parent / "result").read_text() == "ready=true\n"


@pytest.mark.parametrize("conflict", [True, False])
def test_concurrent_main(repo, conflict):
    save_brief.snapshot(DAY)
    other = repo.parent / "other"
    run_git(".", "clone", repo.as_uri(), str(other))
    target = "docs/latest.json" if conflict else "separate"
    (other / target).write_text("concurrent")
    run_git(other, "add", target)
    run_git(other, "-c", "user.name=Other", "-c", "user.email=other@example.org",
            "commit", "-m", "other work")
    run_git(other, "push", "origin", "main")
    if conflict:
        with pytest.raises(subprocess.CalledProcessError):
            save_brief.publish(DAY)
        assert run_git(repo, "rev-list", "--count", "main") == "2"
    else:
        save_brief.publish(DAY)
        assert run_git(repo, "rev-list", "--count", "main") == "3"
    assert run_git(repo, "show", "main:" + target) == "concurrent"
    assert (repo.parent / "morning-brief-recovery/latest.json").read_text() == '{"has_infographic":true}'


def test_related_public_pages_and_internal_records(repo):
    column = "column_20261219.json"
    Path("docs/columns.json").write_text(json.dumps({"columns": [{"path": column}]}))
    Path("docs", column).write_text("new column")
    Path("docs/column_private.json").write_text("unrelated")
    Path("docs/global_latest.json").write_text("global")
    internal = ["usage/usage-2026-12.jsonl", f"health/feeds-{DAY}.json",
                f"automation/delivery-state/{DAY}.json"]
    for name in internal:
        Path(name).parent.mkdir(parents=True)
        Path(name).write_text("record")
    save_brief.snapshot(DAY)
    save_brief.publish(DAY)
    saved = repo.parent / "morning-brief-recovery"
    referenced = json.loads((saved / "columns.json").read_text())["columns"][0]["path"]
    assert referenced == column
    for name in (column, "columns.json", "global_latest.json"):
        assert (saved / name).read_text() == run_git(repo, "show", "main:docs/" + name)
    assert not (saved / "column_private.json").exists()
    for name in internal:
        assert run_git(repo, "show", "main:" + name) == "record"
    assert (saved / f"{DAY}.json").read_text() == Path(ISSUE).read_text()
    assert all(p.read_bytes() != b"record" for p in saved.rglob("*") if p.is_file())


def test_no_issue_and_no_stale_image(repo):
    save_brief.snapshot("2026-12-20")
    assert not (repo.parent / "result").exists()
    Path(ISSUE).write_text('{"has_infographic":false}')
    save_brief.snapshot(DAY)
    assert not (repo.parent / "morning-brief-recovery/ogp_latest.jpg").exists()


def test_workflow_isolates_retries_and_failure_artifact():
    workflow = Path(".github/workflows/daily_rss_gemini.yml").read_text()
    assert workflow.count("curate_morning_brief.py") == 1
    save = workflow.split("curate_morning_brief.py")[1]
    assert "secrets." not in save
    assert save.index('snapshot "$DAY"') < save.index('publish "$DAY"') < save.index("actions/upload-artifact@")
    assert ("if: always() && steps.guard.outputs.run == 'true' && steps.save.outcome == 'failure' "
            "&& steps.recovery.outputs.ready == 'true'") in save
    assert "path: ${{ runner.temp }}/morning-brief-recovery" in save
    assert "retention-days: 7" in save
