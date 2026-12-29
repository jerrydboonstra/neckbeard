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

sys.exit(vet_harness.summary("test_vet_header_link"))
