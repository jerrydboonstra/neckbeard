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
    chk(f"{label}: the header holds no link", ("](" in header, "github.com" in header), (False, False))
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

# an address with more after the repo name is not plain, from either source
EXTRA = "https://github.com/a/b)[x](https://example.invalid/)"
unlinked("an origin with extra Markdown after the repo name", origin=EXTRA)
r = unlinked("a --repo with extra Markdown after the repo name, a plain origin", origin=PLAIN, repo=EXTRA)
chk("a --repo that isn't plain does not fall back to origin: its address is nowhere in the report", "o/plain" in r["text"], False)
r = unlinked("a --repo that isn't plain, no origin", repo=EXTRA)
for bad, why in (("https://github.com/a/b/c", "more than owner and repo"), ("https://github.com/a/b//", "two trailing slashes"),
                 ("https://github.com/a/b.git.git", "two .git endings"), ("https://github.com/a/b%29", "a percent sign"),
                 ("https://github.com/a/b c", "a space"), ("https://github.com/a/b\u00e9", "a letter outside ASCII"),
                 ("https://github.com/a\u00e9/b", "a letter outside ASCII in the owner"),
                 ("https://github.com/a/b\nhttps://github.com/c/d", "a newline in the middle"),
                 ("https://github.com/./b", "owner ."), ("https://github.com/../b", "owner .."),
                 ("https://github.com/a/.", "repo ."), ("https://github.com/a/..", "repo ..")):
    unlinked(f"a --repo with {why}, a plain origin", origin=PLAIN, repo=bad)
    unlinked(f"an origin with {why}", origin=bad)

sys.exit(vet_harness.summary("test_vet_header_link"))
