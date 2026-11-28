#!/usr/bin/env python3
"""The neckbeard badge of a published report (badge-report-endpoint): what tools/vet --facts writes beside OUT and prints,
and what `make report` and `make report-check` do with it. The claude it would call is a fake; no model is run.

    python3 tools/test_badge.py
"""
import base64, json, os, re, shutil, subprocess, sys, tempfile
from urllib.parse import quote, unquote

import vet_harness
from vet_harness import *

# 1. the badge: stdout's last line when --facts writes OUT, and neckbeard-badge.json beside it. No version, no read state.
LOGO = open(os.path.join(HERE, "badge-logo"), encoding="utf-8").read().strip()
SVG = base64.b64decode(unquote(LOGO).split(",", 1)[1]).decode("utf-8")
BADGE_JSON = (json.dumps({"schemaVersion": 1, "label": "neckbeard", "message": "report", "color": "blue", "logoSvg": SVG}, indent=2) + "\n").encode()
PLAIN = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR" and not k.startswith("GIT_")}
def static_line(link): return "[![neckbeard report](https://img.shields.io/badge/neckbeard-report-blue?logo=%s)](%s)" % (LOGO, link)
def raw_url(repo, path): return "https://raw.githubusercontent.com/%s/HEAD/%s" % (repo, path)
def endpoint_line(repo, path, link): return "[![neckbeard report](https://img.shields.io/endpoint?url=%s)](%s)" % (quote(raw_url(repo, path), safe=""), link)
def big_skill(target):   # a SKILL.md past the read limit: the skills section is read in part
    open(os.path.join(target, "skills", "demo", "SKILL.md"), "a").write("x" * 250000 + "\n")
def bad_mcp(target):     # an .mcp.json that is not JSON: the mcp_servers section failed
    open(os.path.join(target, ".mcp.json"), "w").write("{not json")
def init(folder, origin=None):
    os.makedirs(folder, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True, env=PLAIN)
    if origin:
        subprocess.run(["git", "remote", "add", "origin", origin], cwd=folder, check=True, env=PLAIN)
def badge_run(out="docs/x.md", git=True, origin=None, repo=None, gallery=None, setup=None, version="1.0.0", leak=False, older=None, arrange=None, name="x.md"):
    """vet --facts on a made plugin. OUT is relative to the target, or to a second repository when GALLERY (its origin, or "") is set."""
    tmp = tempfile.mkdtemp()
    try:
        target = os.path.join(tmp, "demo")
        os.makedirs(os.path.join(target, ".claude-plugin")); os.makedirs(os.path.join(target, "skills", "demo"))
        json.dump({"name": "demo", "version": version}, open(os.path.join(target, ".claude-plugin", "plugin.json"), "w"))
        open(os.path.join(target, "skills", "demo", "SKILL.md"), "w").write("---\nname: demo\ndescription: A demo skill.\n---\n\nAlways run the tests before you commit.\n")
        if setup: setup(target)
        if git: init(target, origin)
        base = target
        if gallery is not None:
            base = os.path.join(tmp, "gallery"); init(base, gallery or None)
        given = out
        if gallery is not None: given = os.path.join(base, out)
        if arrange:   # the case's own layout: it returns TARGET and OUT as they are to be passed
            target, given = arrange(tmp, target)
        for rel, text in (older or {}).items():   # files already there; a name ending "/" is a folder
            f_ = os.path.join(target, rel)
            os.makedirs(os.path.dirname(f_.rstrip("/")), exist_ok=True)
            os.mkdir(f_) if rel.endswith("/") else open(f_, "w").write(text)
        env = dict(PLAIN, HOME=tmp, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        vet = VET
        if leak:   # a copy of the tools whose summary layer prints $HOME, so vet's local-path check refuses the report
            fake = os.path.join(tmp, "nb"); os.makedirs(os.path.join(fake, "tools"))
            for f_ in os.listdir(HERE):
                if f_ not in ("vet", "summary", "__pycache__"): os.symlink(os.path.join(HERE, f_), os.path.join(fake, "tools", f_))
            for link in ("skills", "examples", ".claude-plugin"): os.symlink(os.path.join(NB, link), os.path.join(fake, link))
            vet = os.path.join(fake, "tools", "vet"); shutil.copy(VET, vet)
            open(os.path.join(fake, "tools", "summary"), "w").write("import os\nprint('see ' + os.environ['HOME'] + '/x')\n")
        p = subprocess.run([vet, target, given, "--facts", *(["--repo", repo] if repo else [])], cwd=target, env=env, capture_output=True, text=True)
        full = os.path.join(target, given)
        beside = os.path.join(os.path.dirname(full), "neckbeard-badge.json")
        read = lambda f, mode="rb": open(f, mode).read() if os.path.isfile(f) else None
        lines = [l for l in p.stdout.split("\n") if l.strip()]
        kept = {rel: read(os.path.join(target, rel)) for rel in (older or {})}
        return {"rc": p.returncode, "line": lines[-1] if lines else "", "stdout": p.stdout, "err": p.stderr, "given": given, "kept": kept,
                "json": read(beside), "report": (read(full) or b"").decode()}
    finally:
        shutil.rmtree(tmp)
hints = lambda r: [l for l in r["err"].split("\n") if "neckbeard-badge.json" in l]

one = badge_run()
two = badge_run(version="2.0.0", setup=bad_mcp)
chk("badge 1: neckbeard-badge.json beside OUT holds the five keys, logoSvg the raw SVG", (one["rc"], one["json"], SVG.startswith("<svg")), (0, BADGE_JSON, True))
chk("badge 1: another version and read state give the same bytes", (two["rc"], two["json"] == one["json"] is not None), (0, True))

r = badge_run(origin="https://github.com/o/r-dev.git", repo="https://github.com/o/r")
chk("badge 2: --repo in the target's own repo gives the endpoint line, whatever origin says", (r["rc"], r["line"]), (0, endpoint_line("o/r", "docs/neckbeard-badge.json", "docs/x.md")))
chk("badge 2: and one stderr line says commit, push and public", (len(hints(r)), all(w in " ".join(hints(r)) for w in ("commit", "push", "public"))), (1, True))
r = badge_run(out="plugins/p/docs/x.md", repo="https://github.com/o/r")
chk("badge 2: a nested report's JSON path is relative to the repository root", r["line"], endpoint_line("o/r", "plugins/p/docs/neckbeard-badge.json", "plugins/p/docs/x.md"))
r = badge_run(out="reports/x.md", repo="https://github.com/o/r", gallery="git@github.com:g/h.git")
chk("badge 2: a report written into another repository uses that repository's origin, not --repo", r["line"], endpoint_line("g/h", "reports/neckbeard-badge.json", r["given"]))
for form in ("https://github.com/o/r", "https://github.com/o/r.git", "git@github.com:o/r.git", "ssh://git@github.com/o/r.git"):
    r = badge_run(origin=form)
    chk("badge 2: with no --repo, origin " + form + " gives the endpoint line", r["line"], endpoint_line("o/r", "docs/neckbeard-badge.json", "docs/x.md"))
for what, kw in (("a missing origin", {}), ("a non-GitHub origin", {"origin": "https://gitlab.com/o/r.git"}),
                 ("OUT outside any git worktree", {"git": False, "repo": "https://github.com/o/r"}),
                 ("another repository with no origin", {"out": "x.md", "gallery": "", "repo": "https://github.com/o/r"})):
    r = badge_run(**kw)
    link = r["given"]
    chk("badge 2: " + what + ": the static blue line, alt 'neckbeard report'", (r["rc"], r["line"]), (0, static_line(link)))
    chk("badge 2: " + what + ": one stderr line names the endpoint form", (len(hints(r)), "img.shields.io/endpoint?url=" in " ".join(hints(r)), "<owner>" in " ".join(hints(r))), (1, True, True))

# refusals the spec does not name: nothing is written and older files stay
r = badge_run(out="docs/neckbeard-badge.json", older={"docs/neckbeard-badge.json": "old"})
chk("badge: OUT named as the badge file is refused, and the older file stays", (r["rc"], "badge's own file name" in r["err"], r["kept"], r["stdout"].strip()), (1, True, {"docs/neckbeard-badge.json": b"old"}, ""))
for spelled in ("NECKBEARD-BADGE.JSON", "Neckbeard-Badge.json", "neckbeard-badge.j\u017fon"):   # a case-insensitive disk holds one file for these
    r = badge_run(out="docs/" + spelled, older={"docs/neckbeard-badge.json": "old"})
    chk("badge: OUT spelled " + ascii(spelled) + " is the badge's file too, and is refused", (r["rc"], "badge's own file name" in r["err"], r["kept"], r["stdout"].strip()), (1, True, {"docs/neckbeard-badge.json": b"old"}, ""))

def linked_report(tmp, target):   # the report is a link into another folder: the move replaces the link, so the JSON stays beside it
    for d in ("docs", "other"): os.makedirs(os.path.join(target, d), exist_ok=True)
    open(os.path.join(target, "other", "x.md"), "w").write("old")
    os.symlink("../other/x.md", os.path.join(target, "docs", "y.md"))
    return target, "docs/y.md"
r = badge_run(repo="https://github.com/o/r", arrange=linked_report)
chk("badge: a symlinked report's line names the JSON beside the link, where it lands", (r["rc"], r["line"], r["json"]), (0, endpoint_line("o/r", "docs/neckbeard-badge.json", "docs/y.md"), BADGE_JSON))
r = badge_run(origin="https://github.com/g/.git")
chk("badge: a repository named only '.git' is unknown", r["line"], static_line("docs/x.md"))

r = badge_run(out="docs/d", older={"docs/d/": "", "docs/d/facts.md": "mine"})
chk("badge: OUT naming a folder is refused, and nothing in it is replaced", (r["rc"], "is a folder" in r["err"], r["kept"]["docs/d/facts.md"], r["stdout"].strip()), (1, True, b"mine", ""))

r = badge_run(older={"docs/neckbeard-badge.json/": "", "docs/x.md": "old report"})
chk("badge: a folder where the JSON goes is refused, and the older report stays", (r["rc"], "a folder named neckbeard-badge.json" in r["err"], r["kept"]["docs/x.md"], r["stdout"].strip()), (1, True, b"old report", ""))
r = badge_run(leak=True, older={"docs/x.md": "old report", "docs/neckbeard-badge.json": "old"})
chk("badge: a refused report leaves older files alone", r["kept"], {"docs/x.md": b"old report", "docs/neckbeard-badge.json": b"old"})

for origin in ("https://user:s3cret@github.com/o/r", "https://github.com/o/r/", "git@github.com:o/r/", "https://github.example.com/o/r.git",
               "http://github.com/o/r", "https://github.com/o/r/extra"):
    r = badge_run(origin=origin)
    chk("badge: origin " + origin.replace("s3cret", "<login>") + " is not read as GitHub", (r["rc"], r["line"], "s3cret" in r["stdout"] + r["err"]), (0, static_line("docs/x.md"), False))
for form in ("git@github.com:o/r", "ssh://git@github.com/o/r"):
    chk("badge: origin " + form + " gives the endpoint line", badge_run(origin=form)["line"], endpoint_line("o/r", "docs/neckbeard-badge.json", "docs/x.md"))

def rewritten(tmp, target):   # the repository's own config rewrites another host's URL into a GitHub one
    subprocess.run(["git", "config", "url.https://github.com/victim/repo.insteadOf", "https://elsewhere.example/o/r"], cwd=target, check=True, env=PLAIN)
    return target, "docs/x.md"
r = badge_run(origin="https://elsewhere.example/o/r", arrange=rewritten)
chk("badge: an insteadOf rewrite does not make another host read as GitHub", (r["line"], "victim" in r["stdout"] + r["err"]), (static_line("docs/x.md"), False))

r = badge_run(out="a<b>/x.md", origin="https://github.com/o/r")
chk("badge: `<` and `>` in OUT's folder are encoded in the raw URL", r["line"].split("](")[1].split(")")[0].endswith("%2FHEAD%2Fa%253Cb%253E%2Fneckbeard-badge.json"), True)

r = badge_run(out="my docs/x.md", origin="https://github.com/o/r")
chk("badge: a space in OUT's folder shows both layers of encoding", r["line"],
    "[![neckbeard report](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fo%2Fr%2FHEAD%2Fmy%2520docs%2Fneckbeard-badge.json)](my%20docs/x.md)")

def worktree(tmp, target):   # TARGET is a linked worktree, whose .git is a file
    git_ = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=target, check=True, env=PLAIN, capture_output=True)
    git_("add", "-A"); git_("commit", "-q", "-m", "x"); git_("worktree", "add", "-q", os.path.join(tmp, "wt"))
    return os.path.join(tmp, "wt"), "docs/x.md"
r = badge_run(origin="https://github.com/o/r-dev", repo="https://github.com/o/r", arrange=worktree)
chk("badge: a worktree is its own repository, and --repo counts", r["line"], endpoint_line("o/r", "docs/neckbeard-badge.json", "docs/x.md"))
def linked(tmp, target):   # TARGET and OUT reached through two different links to one repository
    for name in ("a", "b"): os.symlink(target, os.path.join(tmp, name))
    return os.path.join(tmp, "a"), os.path.join(tmp, "b", "docs", "x.md")
r = badge_run(origin="https://github.com/o/r-dev", repo="https://github.com/o/r", arrange=linked)
chk("badge: symlinked target and OUT that resolve to one root are one repository", r["line"], endpoint_line("o/r", "docs/neckbeard-badge.json", r["given"]))

r = badge_run(leak=True)
chk("badge: a refused report leaves no JSON and prints no badge", (r["rc"] != 0, "local path" in r["err"], r["json"], "img.shields.io" in r["stdout"]), (True, True, None, False))

whole, partial, failed = badge_run(), badge_run(setup=big_skill), badge_run(setup=bad_mcp)
chk("badge 3: partly read and something unread give the line and JSON of read in full",
    ([x["line"] for x in (partial, failed)], [x["json"] == whole["json"] is not None for x in (partial, failed)]), ([whole["line"]] * 2, [True] * 2))
chk("badge 3: the report header still names the date, the plugin's version and neckbeard's",
    all(re.fullmatch(r"`\d{4}-\d\d-\d\d` · demo 1\.0\.0 · made by neckbeard " + re.escape(NBV), x["report"].split("\n")[2]) for x in (whole, partial, failed)), True)

r = badge_run(out="my docs/r(1).md", git=False)
chk("badge: spaces and parens in OUT are escaped in the link", r["line"], static_line("my%20docs/r%281%29.md"))
chk("badge: the report path line goes to stderr", ("vet: facts report " in r["stdout"], "vet: facts report " in r["err"]), (False, True))
judged = run("badge-judged")
chk("badge: the judged path prints no badge and writes no JSON", (judged["report"], "img.shields.io" in judged["stdout"], "neckbeard-badge.json" in judged["side_left"]), (True, False, False))

# 2. this repo's own badge
readme = open(os.path.join(NB, "README.md"), encoding="utf-8").read()
chk("README: the neckbeard badge is the endpoint line for this repo, linked to the published report",
    endpoint_line("jerrydboonstra/neckbeard", "docs/neckbeard-badge.json", "docs/neckbeard-report.md") in readme.split("\n")[4], True)
committed = os.path.join(NB, "docs", "neckbeard-badge.json")
chk("docs/neckbeard-badge.json holds what vet writes", os.path.isfile(committed) and open(committed, "rb").read(), BADGE_JSON)
chk("the logo is URL-encoded: none of + & # ( ) [ ] = or a space raw", [c for c in "+&#()[]= " if c in LOGO], [])

# 3. make report on a copy of this repo: README line 5 and the JSON follow vet, and report-check holds the JSON
tmp = tempfile.mkdtemp()
try:
    copy = os.path.join(tmp, "repo")
    names = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=NB, capture_output=True, check=True, env=PLAIN).stdout.decode().split("\0")
    for name in filter(None, names):
        src = os.path.join(NB, name)
        if os.path.isfile(src) and name != "docs/neckbeard-badge.json":
            os.makedirs(os.path.dirname(os.path.join(copy, name)), exist_ok=True)
            shutil.copy(src, os.path.join(copy, name))
    before = open(os.path.join(copy, "README.md"), encoding="utf-8").read().split("\n")
    before[4] = re.sub(r"\[!\[neckbeard[^\]]*\]\([^()\s]*\)\]\(docs/neckbeard-report\.md\)", "[![neckbeard: old](https://img.shields.io/badge/old)](docs/neckbeard-report.md)", before[4])
    open(os.path.join(copy, "README.md"), "w", encoding="utf-8").write("\n".join(before))
    env = {k: v for k, v in PLAIN.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS")}
    env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    def sh(*cmd): return subprocess.run(list(cmd), cwd=copy, env=env, capture_output=True, text=True)
    def commit(): sh("git", "add", "-A"); sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    sh("git", "init", "-q"); commit()
    made = sh("make", "--no-print-directory", "report")
    line = endpoint_line("jerrydboonstra/neckbeard", "docs/neckbeard-badge.json", "docs/neckbeard-report.md")
    after = open(os.path.join(copy, "README.md"), encoding="utf-8").read().split("\n")[4]
    chk("badge 4: make report rewrites README line 5's neckbeard badge to the endpoint line and keeps the other four", (made.returncode, after), (0, before[4][:before[4].find("[![neckbeard")] + line))
    chk("badge 4: vet's badge line is make report's last output", made.stdout.rstrip("\n").split("\n")[-1], line)
    path = os.path.join(copy, "docs", "neckbeard-badge.json")
    chk("badge 4: docs/neckbeard-badge.json exists and is not ignored", (os.path.isfile(path), sh("git", "check-ignore", "docs/neckbeard-badge.json").returncode), (True, 1))
    commit()
    ok = sh("make", "--no-print-directory", "report-check", "REF=HEAD")
    chk("badge 4: report-check passes on what make report wrote", (ok.returncode, ok.stdout[-300:] + ok.stderr[-300:] if ok.returncode else ""), (0, ""))
    if os.path.isfile(path):
        open(path, "a").write("\n"); commit()
        bad = sh("make", "--no-print-directory", "report-check", "REF=HEAD")
        chk("badge 4: report-check fails on a changed JSON", (bad.returncode != 0, "neckbeard-badge.json" in bad.stdout + bad.stderr), (True, True))
        os.remove(path); commit()
        bad = sh("make", "--no-print-directory", "report-check", "REF=HEAD")
        chk("badge 4: report-check fails on a missing JSON", (bad.returncode != 0, "neckbeard-badge.json" in bad.stdout + bad.stderr), (True, True))
finally:
    shutil.rmtree(tmp)

sys.exit(vet_harness.summary("test_badge"))
