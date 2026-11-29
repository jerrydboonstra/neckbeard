#!/usr/bin/env python3
"""tools/report-fresh (ci-report-check): the release's CI run says when the committed report and badge are not what this tree's
own tools/vet makes. Each case runs the script in a git copy of this repository whose report `make report` has just written;
the script reads HEAD, so each case commits its change first. No model is run.

    python3 tools/test_report_fresh.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
REPORT, BADGE = "docs/neckbeard-report.md", "docs/neckbeard-badge.json"
MATCH = "report-fresh: report and badge match a fresh run"
PUSH = ("push", "refs/heads/release/v9.1.0")
fail = checks = 0


def chk(name, got, want):
    global fail, checks
    checks += 1
    ok = got == want
    fail += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f": {got!r}, wanted {want!r}"))


home = tempfile.mkdtemp(prefix="report-fresh-home-")
atexit.register(shutil.rmtree, home, True)
ENV = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR" and not k.startswith(("GIT_", "GITHUB_", "MAKE"))}
ENV.update(HOME=home, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)


def git(tree, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tree, env=ENV,
                          capture_output=True, text=True, check=True).stdout.strip()


def commit(tree, *add):
    git(tree, "add", "-A", *add)
    git(tree, "commit", "-q", "--allow-empty", "-m", "case")
    return git(tree, "rev-parse", "HEAD")


def world(version=None):
    """A git copy of the tracked files, its plugin.json at VERSION when given, with the report and badge made here."""
    tree = tempfile.mkdtemp(prefix="report-fresh-")
    atexit.register(shutil.rmtree, tree, True)
    names = subprocess.run(["git", "ls-files", "-z"], cwd=NB, capture_output=True, check=True).stdout.decode().split("\0")
    for rel in filter(None, names):
        os.makedirs(os.path.dirname(os.path.join(tree, rel)), exist_ok=True)
        shutil.copy2(os.path.join(NB, rel), os.path.join(tree, rel), follow_symlinks=False)
    if version:
        manifest = os.path.join(tree, ".claude-plugin", "plugin.json")
        data = json.load(open(manifest))
        data["version"] = version
        json.dump(data, open(manifest, "w"), indent=2)
    git(tree, "init", "-q")
    commit(tree, "-f")   # a tracked file that .gitignore matches is part of the tree too
    made = subprocess.run(["make", "report", f"PYTHON={sys.executable}"], cwd=tree, env=ENV, capture_output=True, text=True)
    if made.returncode:
        sys.exit(f"make report failed in the copy:\n{made.stdout}{made.stderr}")
    return tree, commit(tree)


def edit(tree, rel, change):
    path = os.path.join(tree, rel)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(change(text))
    commit(tree)


def line6(text):
    lines = text.split("\n")
    lines[5] += " changed"
    return "\n".join(lines)


def run(tree, event=None, ref=None, args=()):
    env = dict(ENV, **({"GITHUB_EVENT_NAME": event, "GITHUB_REF": ref} if event else {}))
    p = subprocess.run([sys.executable, os.path.join(tree, "tools", "report-fresh"), *args], cwd=home, env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def warnings(out):
    return [re.sub(r"^(::warning [^:]*)::.*", r"\1", l) for l in out.splitlines() if l.startswith("::warning")]


minor, minor_made = world("9.1.0")
point, point_made = world("9.1.1")


def reset(tree, ref):
    git(tree, "reset", "-q", "--hard", ref)


# 1 and 4: only the header date differs; the tree is left as it was
edit(minor, REPORT, lambda t: re.sub(r"^`\d{4}-\d{2}-\d{2}`", "`2001-02-03`", t, count=1, flags=re.M))
chk("the case holds: the committed header date was changed", "`2001-02-03`" in open(os.path.join(minor, REPORT)).read(), True)
open(os.path.join(minor, "untracked"), "w").write("x\n")
before = git(minor, "status", "--porcelain", "--ignored")
rc, out = run(minor, *PUSH)
chk("1. only the date differs: the match line, exit 0, no warning", (rc, out.strip()), (0, MATCH))
chk("4. git status is the same before and after", git(minor, "status", "--porcelain", "--ignored"), before)
os.remove(os.path.join(minor, "untracked"))
chk("1. TREE may be given", run(minor, args=(minor,))[0], 0)

# 2: one report line differs. Exit 1 only for X.Y.0 on a push to release/**
LINE = f"::warning file={REPORT},line=6"
for tree, made, label in ((minor, minor_made, "9.1.0"), (point, point_made, "9.1.1")):
    reset(tree, made)
    edit(tree, REPORT, line6)
for label, tree, event, ref, want in (("9.1.0, push to release/**", minor, *PUSH, 1),
                                      ("9.1.1, push to release/**", point, *PUSH, 0),
                                      ("9.1.0, pull request", minor, "pull_request", "refs/pull/7/merge", 0),
                                      ("9.1.1, pull request", point, "pull_request", "refs/pull/7/merge", 0),
                                      ("9.1.0, push elsewhere", minor, "push", "refs/heads/main", 0),
                                      ("9.1.0, no GitHub variables", minor, None, None, 0)):
    rc, out = run(tree, event, ref)
    chk(f"2. a changed report line, {label}: one warning naming line 6", (rc, warnings(out), MATCH in out), (want, [LINE], False))

# 3: the badge differs
for tree, made, want in ((minor, minor_made, 1), (point, point_made, 0)):
    reset(tree, made)
    edit(tree, BADGE, lambda t: t.replace('"blue"', '"red"'))
    rc, out = run(tree, *PUSH)
    chk(f"3. a changed badge, exit {want}: one warning naming the badge file", (rc, warnings(out)), (want, [f"::warning file={BADGE}"]))

# a committed copy that is not there is a mismatch
for rel in (REPORT, BADGE):
    reset(minor, minor_made)
    os.remove(os.path.join(minor, rel))
    commit(minor)
    rc, out = run(minor, *PUSH)
    chk(f"a missing {rel} is a mismatch", (rc, len(warnings(out)), rel in out, MATCH in out), (1, 1, True, False))

# nothing compared is never a pass, whatever the release or the event
reset(point, point_made)
edit(point, "tools/vet", lambda t: "#!/bin/sh\necho 'vet: broken here' >&2\nexit 3\n")
rc, out = run(point, "pull_request", "refs/pull/7/merge")
chk("a vet that cannot make the report exits 2, even on a point release's pull request",
    (rc, "vet: broken here" in out, MATCH in out), (2, True, False))
for rel in (REPORT, BADGE):
    reset(point, point_made)
    name = os.path.basename(rel)
    edit(point, "tools/vet", lambda t: f"""#!/bin/sh\nfor f in neckbeard-report.md neckbeard-badge.json; do [ "$f" = {name} ] || echo x >"$(dirname "$2")/$f"; done\n""")
    rc, out = run(point, "pull_request", "refs/pull/7/merge")
    chk(f"a vet that exits 0 without writing {name} exits 2", (rc, warnings(out), MATCH in out, "Traceback" in out), (2, [], False, False))
rc, out = run(minor, args=(home,))
chk("a TREE that is not a git repository exits 2", (rc, MATCH in out), (2, False))

print(f"\n{checks - fail} passed, {fail} failed")
sys.exit(1 if fail else 0)
