#!/usr/bin/env python3
"""The report links to the plugin's repo only when the address is a plain address: https://github.com/<owner>/<repo>, each part ASCII letters,
digits, dot, dash or underscore, neither part "." or "..". An address that isn't plain counts as no address in the title and header
(the plain name, no link), in the position links (none) and in "How it affects you" (its fixed sentence). The address comes from the
checkout's origin or from --repo; a --repo that isn't plain never falls back to origin. Run end to end against the fake harness in
tools/vet_harness.py.

    python3 tools/test_vet_header_link.py
"""
import os, re, subprocess, sys

import vet_harness
from vet_harness import *

UNKNOWN = "Use neckbeard to vet this plugin against my rules: <the plugin's folder or URL>."
PLAIN = "git@github.com:o/plain.git"


def report(origin=None, repo=None):
    return run("header-link", commit=True, remote=origin, extra=("--facts", *(("--repo", repo) if repo is not None else ())), fake_body=NO_CLAUDE)


def parts(r):
    lines = r["text"].split("\n")
    header = lines[2] if len(lines) > 2 else ""
    pos = r["text"].split("## Where it takes a position", 1)[-1]
    you = r["text"].split("## How it affects you", 1)[-1].split("\n\n---\n\n", 1)[0]
    return r["title"], header, pos, you


def unlinked(label, origin=None, repo=None):
    """No link built from the address: the plain name in the title and header, no position link, the fixed sentence."""
    r = report(origin, repo)
    title, header, pos, you = parts(r)
    chk(f"{label}: the report is written", r["rc"], 0)
    chk(f"{label}: the title names the folder", title, "# \U0001F50D demo")
    chk(f"{label}: the header names the folder, with no link", ("demo" in header, "](" in header, "github.com" in header), (True, False, False))
    chk(f"{label}: the positions hold no link", ("github.com" in pos, "/blob/" in pos), (False, False))
    chk(f"{label}: How it affects you holds the fixed sentence", (UNKNOWN in you, "github.com" in you), (True, False))
    return r


def linked(label, origin=None, repo=None, name="a/b"):
    r = report(origin, repo)
    title, header, pos, you = parts(r)
    url = "https://github.com/" + name
    chk(f"{label}: the title names the repo", title, "# \U0001F50D " + name.split("/")[1])
    chk(f"{label}: the header links the plain address", f"[{name}]({url})" in header, True)
    chk(f"{label}: the position links use it", f"]({url}/blob/{r['sha']}/" in pos, True)
    chk(f"{label}: How it affects you names it", f"vet this plugin against my rules: {url}" in you, True)


# a plain address, from origin in either form or from --repo, with or without .git: the report is as before
for form in ("git@github.com:a/b.git", "git@github.com:a/b", "https://github.com/a/b.git", "https://github.com/a/b"):
    linked(f"a plain origin {form}", origin=form)
for form in ("https://github.com/a/b", "https://github.com/a/b.git"):
    linked(f"a plain --repo {form}", origin=PLAIN, repo=form)
linked("a plain --repo, in a checkout with no origin", repo="https://github.com/a/b.git")
linked("a plain --repo beats a plain origin", origin=PLAIN, repo="https://github.com/a/b")
linked("a plain --repo with a trailing newline", repo="https://github.com/a/b\n")
linked("a plain --repo with parts of dots, dashes and underscores", repo="https://github.com/x-y/z_1.2", name="x-y/z_1.2")

# the same endings are dropped from both sources, in one order: a newline, a slash, then .git, each at most once
for form in ("https://github.com/a/b/", "https://github.com/a/b.git/", "git@github.com:a/b.git/"):
    linked(f"an origin {form} has its endings dropped", origin=form)
for form in ("https://github.com/a/b/", "https://github.com/a/b.git/", "https://github.com/a/b/\n", "https://github.com/a/b.git/\n"):
    linked(f"a --repo {form!r} has its endings dropped", origin=PLAIN, repo=form)

# only one .git is dropped, and what is left is still a plain address
linked("an origin with two .git endings keeps one in the name", origin="https://github.com/a/b.git.git", name="a/b.git")
linked("a --repo with two .git endings keeps one in the name", origin=PLAIN, repo="https://github.com/a/b.git.git", name="a/b.git")

# an address with more after the repo name is not plain, from either source
EXTRA = "https://github.com/a/b)[x](https://example.invalid/)"
unlinked("an origin with extra Markdown after the repo name", origin=EXTRA)
r = unlinked("a --repo with extra Markdown after the repo name, a plain origin", origin=PLAIN, repo=EXTRA)
chk("a --repo that isn't plain does not fall back to origin: its address is nowhere in the report", "o/plain" in r["text"], False)
r = unlinked("a --repo that isn't plain, no origin", repo=EXTRA)
for bad, why in (("https://github.com/a/b/c", "more than owner and repo"), ("https://github.com/a/b//", "two trailing slashes"),
                 ("https://github.com/a/b%29", "a percent sign"),
                 ("https://github.com/a/b c", "a space"), ("https://github.com/a/b\u00e9", "a letter outside ASCII"),
                 ("https://github.com/a\u00e9/b", "a letter outside ASCII in the owner"),
                 ("https://github.com/a/b\nhttps://github.com/c/d", "a newline in the middle"),
                 ("https://github.com/./b", "owner ."), ("https://github.com/../b", "owner .."),
                 ("https://github.com/a/.", "repo ."), ("https://github.com/a/..", "repo .."),
                 ("https://github.com/a/b ", "a trailing space"),
                 ("https://github.com//b", "an empty owner"), ("https://github.com/a/", "an empty repo")):
    unlinked(f"a --repo with {why}, a plain origin", origin=PLAIN, repo=bad)
    unlinked(f"an origin with {why}", origin=bad)
# --repo itself must start https://github.com/, so these two forms are only an origin's
for bad, why in (("http://github.com/a/b", "http and not https"), ("ssh://git@github.com/a/b.git", "an ssh:// address")):
    unlinked(f"an origin with {why}", origin=bad)

# uppercase letters and a leading dash are allowed in a part
linked("an origin with uppercase letters", origin="https://github.com/A/B", name="A/B")
linked("a --repo with a leading dash in the owner", origin=PLAIN, repo="https://github.com/-a/b", name="-a/b")

# the badge takes --repo as given, so a --repo that isn't plain never makes it name origin's repo (a report written inside the target)
def badge_line(origin, repo):
    import shutil, tempfile
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        top = os.path.join(tmp, "target")
        os.makedirs(os.path.join(top, ".claude-plugin"))
        with open(os.path.join(top, ".claude-plugin", "plugin.json"), "w") as f:
            f.write('{"name": "sample", "version": "0.1.0"}\n')
        for a in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "one"], ["remote", "add", "origin", origin]):
            subprocess.run(["git", *a], cwd=top, env=env, capture_output=True, text=True, check=True)
        r = subprocess.run([vet_harness.VET, top, os.path.join(top, "docs", "r.md"), "--facts", "--repo", repo], env=env, capture_output=True, text=True, timeout=300)
        chk("the badge run ends well", r.returncode, 0)
        return r.stdout.rstrip("\n").split("\n")[-1]
    finally:
        shutil.rmtree(tmp)


chk("OUT inside the target, a plain --repo: the badge names it", "%2Fa%2Fb%2F" in badge_line(PLAIN, "https://github.com/a/b"), True)
line = badge_line(PLAIN, EXTRA)
chk("OUT inside the target, a --repo that isn't plain: the badge is still written", "badge" in line.lower() or "img.shields.io" in line, True)
chk("OUT inside the target, a --repo that isn't plain: the badge does not name origin's repo", "%2Fo%2Fplain%2F" in line, False)
chk("OUT inside the target, a plain --repo with a trailing slash: the badge names it", "%2Fa%2Fb%2F" in badge_line(PLAIN, "https://github.com/a/b/"), True)

# ---------------------------------------------------------------- the version and the folder name are checked before they are printed
import json, shutil, tempfile

HEADER = r"`\d{4}-\d\d-\d\d` · %s @ `%s` · made by neckbeard %s"
EVIL = "[x](https://example.invalid/)"


def header_of(r):
    lines = r["text"].split("\n")
    return lines[2] if len(lines) > 2 else ""


def whole(label, r, shown="demo"):
    """The header is the whole line, with SHOWN where the name and any version go."""
    chk(f"{label}: the report is written", r["rc"], 0)
    chk(f"{label}: the header", bool(re.fullmatch(HEADER % (re.escape(shown), r["sha"], re.escape(NBV)), header_of(r))), True)


def versioned(version, facts=True, origin=None):
    def put(target):
        with open(os.path.join(target, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "demo", "version": version}, f)
    return run("header-version", commit=True, remote=origin, setup=put, **({"extra": ("--facts",), "fake_body": NO_CLAUDE} if facts else {}))


for label, version in (("a Markdown link", EVIL), ("a line break", "1.0\n.0"), ("www.example.com", "www.example.com"),
                       ("WWW. in capitals", "WWW.example.com"), ("a letter outside ASCII", "1.0\u00e9"), ("a space", "1.0 beta"),
                       ("an underscore", "1.0_1"), ("null", None)):
    r = versioned(version)
    whole(f"--facts, a version with {label}", r)
    r = versioned(version, facts=False)
    whole(f"judged, a version with {label}", r)
    prompts = [c["prompt"] for c in r["calls"] if "Write the prose to" in c["prompt"]]
    chk(f"judged, a version with {label}: the prose prompt names no version", ["TARGET: demo. " in x for x in prompts], [True])
for version in ("1.2.3-rc.1+b7", 1.5):
    for facts in (True, False):
        whole(f"a plain version {version}, facts={facts}", versioned(version, facts), f"demo {version}")
whole("a version with a line break at its end is trimmed, as before", versioned("1.0.0\n"), "demo 1.0.0")

# a repo name holding www. is turned into a link by GitHub in the title: the short name gets dashes, the header's own link keeps it
r = report("https://github.com/o/www.x")
chk("a repo named www.x: the title", r["title"], "# \U0001F50D www-x")
chk("a repo named www.x: the header's link keeps the name", "[o/www.x](https://github.com/o/www.x)" in header_of(r), True)


def folder(name, version="1.0.0", check=False, manifest="p", in_repo=False):
    """--facts on a folder called NAME outside any checkout; with CHECK, then --check on the report."""
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        target = os.path.join(tmp, *(["repo"] if in_repo else []), name)
        os.makedirs(os.path.join(target, ".claude-plugin"))
        with open(os.path.join(target, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": manifest, "version": version}, f)
        if in_repo:   # a plugin below the repo's top takes the title from its manifest's name
            subprocess.run(["git", "init", "-q"], cwd=os.path.join(tmp, "repo"), check=True)
        home, out = os.path.join(tmp, "home"), os.path.join(tmp, "out", "r.md")
        os.makedirs(home)
        env = dict(os.environ, HOME=home, CLAUDE_CONFIG_DIR=home, GIT_CEILING_DIRECTORIES=tmp)
        r = subprocess.run([VET, target, out, "--facts"], env=env, capture_output=True, text=True)
        lines = open(out, encoding="utf-8").read().split("\n") if os.path.exists(out) else ["", "", ""]
        checked = subprocess.run([VET, "--check", out, target], env=env, capture_output=True, text=True) if check else None
        return r.returncode, lines[0], lines[2], checked
    finally:
        shutil.rmtree(tmp)


for name, shown in (("[a](b)", "-a--b-"), ("www.example.com", "www-example.com"), ("a b\u00e9", "a-b-"), ("my_plugin-1.0", "my_plugin-1.0")):
    rc, title, header, _ = folder(name)
    chk(f"a folder named {name!r}: the title", (rc, title), (0, f"# \U0001F50D {shown}"))
    chk(f"a folder named {name!r}: the header", bool(re.fullmatch(r"`\d{4}-\d\d-\d\d` · %s 1\.0\.0 · made by neckbeard %s" % (re.escape(shown), re.escape(NBV)), header)), True)
for version in (EVIL, "www.example.com"):
    checked = folder("p", version, check=True)[3]
    chk(f"--check, version {version!r}: exit 1, and it says the version isn't plain",
        (checked.returncode, "isn't plain" in checked.stderr), (1, True))
checked = folder("p", "1.2.3-rc.1+b7", check=True)[3]
chk("--check, a plain version: current", (checked.returncode, "is current (1.2.3-rc.1+b7)" in checked.stdout), (0, True))
checked = folder("p", None, check=True)[3]
chk("--check, a null version: says there is no version", (checked.returncode, "no version" in checked.stderr), (1, True))

# the whole value must match, not its start
whole("--facts, a version that only starts plain", versioned("1.0](x"))
# facts has no fit strip, so the judged report
r = run("header-strip", commit=True, remote="https://github.com/o/www.x")
chk("a repo named www.x: the fit strip", ("(www-x)" in r["text"], "(www.x)" in r["text"]), (True, False))
r = run("header-prompt", commit=True, folder="[a](b)")
chk("a folder named '[a](b)': the prose prompt", ["TARGET: -a--b- 1.0.0. " in c["prompt"] for c in r["calls"] if "Write the prose to" in c["prompt"]], [True])
rc, title, header, _ = folder("sub", manifest="www.x", in_repo=True)
chk("a manifest name of www.x in the title", (rc, title), (0, "# \U0001F50D www-x"))
for name, shown in (("WWW.Example", "WWW-Example"), ("a.www.b", "a.www-b")):
    rc, title, _, _ = folder(name)
    chk(f"a folder named {name!r}: the title", (rc, title), (0, f"# \U0001F50D {shown}"))


def two_files(first):
    def put(target):
        with open(os.path.join(target, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "demo", "version": first}, f)
        with open(os.path.join(target, "package.json"), "w") as f:
            json.dump({"version": "1.2.3"}, f)
    return run("header-files", commit=True, setup=put, extra=("--facts",), fake_body=NO_CLAUDE)


whole("a null version falls to package.json", two_files(None), "demo 1.2.3")

def check_two(first, reported):
    """--check on a target whose plugin.json says FIRST and package.json 1.2.3, against a report that names REPORTED. It needs no
    inventory, which cannot write a lone surrogate into its dossier."""
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        os.makedirs(os.path.join(tmp, "demo", ".claude-plugin"))
        with open(os.path.join(tmp, "demo", ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "demo", "version": first}, f)
        with open(os.path.join(tmp, "demo", "package.json"), "w") as f:
            json.dump({"version": "1.2.3"}, f)
        with open(os.path.join(tmp, "r.md"), "w", encoding="utf-8") as f:
            f.write(f"`2026-01-01` \u00b7 demo {reported} \u00b7 made by neckbeard {NBV}\n" if reported else "no header line\n")
        return subprocess.run([VET, "--check", os.path.join(tmp, "r.md"), os.path.join(tmp, "demo")], capture_output=True, text=True)
    finally:
        shutil.rmtree(tmp)


c = check_two("\ud800", "1.2.3")
chk("a version that can't be printed does not fall to package.json", (c.returncode, "isn't plain" in c.stderr), (1, True))
c = check_two("1.0 beta", "")
chk("--check, a report with no header line: the version is checked first", (c.returncode, "isn't plain" in c.stderr), (1, True))
checked = folder("p", "1.0\nINJECTED", check=True)[3]
chk("--check, a version with a line break: its text is in neither stream",
    (checked.returncode, "isn't plain" in checked.stderr, "INJECTED" in checked.stdout + checked.stderr), (1, True, False))

sys.exit(vet_harness.summary("test_vet_header_link"))
