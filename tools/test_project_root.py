#!/usr/bin/env python3
"""Project roots and reader rules when inventory starts below the top of a checkout."""
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "neckbeard"))
import inventory


def stop(signum, _frame):
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.SIG_IGN)
    raise SystemExit(128 + signum)


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)


def git(cwd, *args):
    # A caller's GIT_DIR or worktree settings must never redirect fixture writes.
    env = {"PATH": os.environ["PATH"], "HOME": str(cwd), "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, timeout=15)


failures = []
for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, stop)

with tempfile.TemporaryDirectory(prefix="project-root-") as tmp:
    root = Path(tmp).resolve()
    inventory.CLAUDE_HOME = str(root / "home")
    inventory.MANAGED_SETTINGS = []
    plain = root / "plain"
    plain.mkdir()
    # TMPDIR itself can be inside a checkout. Simulate a walk with no markers at any level.
    with patch("inventory_core.os.path.isfile", return_value=False):
        check("outside a repo the working folder is the root", inventory.find_project_root(plain) == str(plain))

    repo = root / "repo"
    git(root, "init", "-q", str(repo))
    nested = repo / "nested"
    start = nested / "sub"
    start.mkdir(parents=True)
    check("an ordinary repo is the root", inventory.find_project_root(start) == str(repo))
    (nested / ".git").mkdir()
    check("an empty .git folder does not hide the repo", inventory.find_project_root(start) == str(repo))
    marker = repo / "marker"
    marker.mkdir()
    (marker / ".git").write_text("other text\ngitdir: ignored\n")
    check("only the first line of a .git file counts", inventory.find_project_root(marker) == str(repo))
    (marker / ".git").write_text("gitdir: missing\n")
    check("a gitdir marker needs no existing destination", inventory.find_project_root(marker) == str(marker))

    worktree = root / "worktree"
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org",
        "commit", "-q", "--allow-empty", "--no-gpg-sign", "-m", "base")
    git(repo, "worktree", "add", "-q", "--detach", str(worktree))
    skill = worktree / ".claude" / "skills" / "example" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: example\ndescription: Example rule.\n---\nRead the project notes.\n")
    sub = worktree / "sub"
    sub.mkdir()
    rules, project = inventory.discover_current_rules(str(sub), [])
    check("a linked worktree is the root from a subfolder", project == str(worktree))
    check("the worktree skill reaches the reader's rules",
          any(rule["source"] == "project-skill" and rule["path"] == str(skill) for rule in rules))

sys.exit(1 if failures else 0)
