#!/usr/bin/env python3
"""badge-root-needs-real-git: a repo's top is the folder whose .git is a folder holding HEAD, or a file starting "gitdir:". A stray .git
changes neither the badge's address nor the report, and one place holds the walk.

    python3 tools/test_repo_top.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
VET = os.path.join(HERE, "vet")
sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))
try:
    from repo_top import repo_top
except ImportError:
    repo_top = None
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "CLAUDE_CONFIG_DIR"}
ENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
REPO = "https://github.com/o/r"


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:600]}"))
    if not ok:
        failures.append(name)


def temp():
    d = os.path.realpath(tempfile.mkdtemp(prefix="repo-top-"))
    TEMPS.append(d)
    return d


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def git(where, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=where, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def checkout():
    """A clean repo with a plugin at sub/plug."""
    top = os.path.join(temp(), "r")
    write(os.path.join(top, "sub", "plug", ".claude-plugin", "plugin.json"), json.dumps({"name": "demo", "version": "1.0.0"}))
    write(os.path.join(top, "sub", "plug", "skills", "demo", "SKILL.md"), "---\nname: demo\ndescription: A demo skill.\n---\n\nAlways run the tests before you commit.\n")
    git(top, "init", "-q"); git(top, "add", "-A"); git(top, "commit", "-q", "-m", "x"); git(top, "remote", "add", "origin", REPO)
    return top


def vet(target, *args, out_dir=None):
    """(the report without its date, the badge line); a report written beside the target's files is removed again."""
    home = temp()
    folder = out_dir or temp()
    out = os.path.join(folder, "report.md")
    p = subprocess.run([VET, target, out, "--facts", *args], env=dict(ENV, HOME=home), capture_output=True, text=True, cwd=home)
    text = open(out, encoding="utf-8").read() if p.returncode == 0 else "VET FAILED: " + p.stderr[-600:]
    for name in ("report.md", "neckbeard-badge.json"):
        if os.path.exists(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
    return re.sub(r"`\d{4}-\d\d-\d\d`", "DATE", text), (p.stdout.strip().split("\n") or [""])[-1]


def header(report):
    return (report.split("\n") + ["", "", ""])[2]


def same(label, base, got):
    diff = [(a, b) for a, b in zip(base.split("\n"), got.split("\n")) if a != b]
    chk(label, base == got, diff[:3] or (len(base), len(got), got[:300]))


# the walk itself
d = temp()
os.makedirs(os.path.join(d, "a", "b", ".git"))
write(os.path.join(d, "a", ".git", "config"), "x")
chk("1. the shared walk exists", repo_top is not None)
top_of = repo_top or (lambda p: "missing")
chk("1. an empty .git and one with no HEAD are passed over: None", top_of(os.path.join(d, "a", "b")) is None, top_of(os.path.join(d, "a", "b")))
write(os.path.join(d, ".git"), "hello\n")
chk("1. a .git file without gitdir: is passed over", top_of(os.path.join(d, "a", "b")) is None)
write(os.path.join(d, ".git"), "gitdir: /nowhere\n")
chk("1. a .git file with gitdir: counts, its path not followed", top_of(os.path.join(d, "a", "b")) == d, top_of(os.path.join(d, "a", "b")))
os.remove(os.path.join(d, ".git"))
write(os.path.join(d, ".git", "HEAD"), "ref: refs/heads/main\n")
chk("1. a .git folder with HEAD counts", top_of(os.path.join(d, "a", "b")) == d)

# a stray .git changes nothing
top = checkout()
plug = os.path.join(top, "sub", "plug")
sha = git(top, "rev-parse", "--short", "HEAD")
git(top, "tag", "v1")
base, base_badge = vet(plug, out_dir=plug)
base_tag, _ = vet(plug, "--release-tag", "v1")
chk("2. with no stray folder: clean, and the link holds sub/plug", "uncommitted" not in header(base) and f"{REPO}/blob/{sha}/sub/plug/skills/demo/SKILL.md" in base, base[:600])
chk("2. with no stray folder: the badge path holds sub/plug", "sub/plug/neckbeard-badge.json" in base_badge.replace("%2F", "/"), base_badge)
for where in ("sub", os.path.join("sub", "plug")):
    for label, made in (("an empty .git", []), ("a .git folder with no HEAD", ["config"])):
        stray = os.path.join(top, where, ".git")
        os.makedirs(stray)
        for name in made:
            write(os.path.join(stray, name), "x")
        got, badge = vet(plug, out_dir=plug)
        chk(f"3. {label} in {where}: the badge's whole address", badge == base_badge, (badge, base_badge))
        chk(f"3. {label} in {where}: no uncommitted changes", "uncommitted" not in header(got), header(got))
        same(f"3. {label} in {where}: title, links and How it affects you", base, got)
        same(f"3. {label} in {where}: with --release-tag", base_tag, vet(plug, "--release-tag", "v1")[0])
        shutil.rmtree(stray)

# below a .git file that is no gitdir: line, git stops, so name the repo and the tag
args = ("--repo", REPO, "--release-tag", "v1")
base_args, _ = vet(plug, *args)
for where in ("sub", os.path.join("sub", "plug")):
    write(os.path.join(top, where, ".git"), "hello\n")
    got, _ = vet(plug, *args)
    same(f"4. a stray .git file in {where} is passed over", base_args.replace(f" @ `v1`", ""), got.replace(f" @ `v1`", ""))
    os.remove(os.path.join(top, where, ".git"))

# a worktree's .git file still counts
tree = os.path.join(temp(), "wt")
git(top, "worktree", "add", "-q", tree)
got, badge = vet(os.path.join(tree, "sub", "plug"), out_dir=os.path.join(tree, "sub", "plug"))
chk("5. a worktree: clean, link and badge path hold sub/plug", "uncommitted" not in header(got) and "/sub/plug/skills/demo/SKILL.md" in got
    and "sub/plug/neckbeard-badge.json" in badge.replace("%2F", "/") and "the demo plugin in this repo" in got, (header(got), badge))
with open(os.path.join(tree, "sub", "plug", "skills", "demo", "SKILL.md"), "a", encoding="utf-8") as f:
    f.write("more\n")
chk("5. a worktree: a changed file is still said", "+ uncommitted changes" in header(vet(os.path.join(tree, "sub", "plug"))[0]))

# a top whose name ends in a newline, the target below it: the change is still compared and said (the git folder elsewhere, so that
# no other rule says "changed" for the name)
top = os.path.join(temp(), "r\n")
write(os.path.join(top, "sub", "plug", ".claude-plugin", "plugin.json"), json.dumps({"name": "demo"}))
write(os.path.join(top, "sub", "plug", "notes.md"), "one\n")
git(os.path.dirname(top), "init", "-q", "--separate-git-dir", os.path.join(temp(), "g"), top)
git(top, "add", "-A"); git(top, "commit", "-q", "-m", "x")
clean = header(vet(os.path.join(top, "sub", "plug"))[0])
write(os.path.join(top, "sub", "plug", "notes.md"), "two\n")
got = header(vet(os.path.join(top, "sub", "plug"))[0])
chk("5. a top ending in a newline: clean says nothing, a change is said", "uncommitted" not in clean and "+ uncommitted changes" in got, (clean, got))

# one place walks up looking for .git
WALK = re.compile(r"""join\(.*["']\.git["']|\$\{?\w+\}?/\.git\b|[}"']/\.git(?![\w.])|/ ["']\.git["']""")
SHARED = os.path.join("skills", "neckbeard", "repo_top.py")
for sample in ('while not os.path.exists(os.path.join(d, ".git")):', 'while [ ! -e "$top/.git" ]; do', 'if (Path(d) / ".git").exists():',
               'os.path.isfile(os.path.join(d, ".git", "HEAD"))', 'os.path.exists(f"{d}/.git")', 'os.path.exists(d + "/.git")'):
    chk(f"6. the check sees {sample!r}", bool(WALK.search(sample)))
chk("6. a walk down that skips .git is not one", not WALK.search('dirnames[:] = [d for d in dirnames if d not in (".git",)]'))
found = []
for folder in ("tools", os.path.join("skills", "neckbeard")):
    for name in sorted(os.listdir(os.path.join(NB, folder))):
        rel = os.path.join(folder, name)
        if name.startswith("test_") or rel in (SHARED, os.path.join("tools", "deploy-host.sh")) or not os.path.isfile(os.path.join(NB, rel)):
            continue
        with open(os.path.join(NB, rel), encoding="utf-8", errors="replace") as f:
            found += [f"{rel}:{n}" for n, line in enumerate(f, 1) if WALK.search(line)]
chk("6. no file but the shared one walks up looking for .git", not found, found)

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
