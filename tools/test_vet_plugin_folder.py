#!/usr/bin/env python3
"""tools/vet with a plugin in a subfolder of its repo (facts-links-marketplace-source): each position link holds the folder from the top
of the repo (or from the marketplace's root with no git) once, percent-encoded; with the target and the plugin's folder under
different git tops there are no links; and the title and the fit strip name the plugin, when its manifest name is plain, if the plugin's
folder isn't the target's git top (or the marketplace's root). Every case runs the whole tools/vet.

    python3 tools/test_vet_plugin_folder.py
"""
import json, os, re, shutil, subprocess, sys, tempfile

import vet_harness
from vet_harness import *

REPO = "https://github.com/o/r"
SKILL = "---\nname: demo\ndescription: A demo skill.\n---\n\nAlways run the tests before you commit.\n"
AT = "skills/demo/SKILL.md#L6"
FIX = os.path.join(HERE, "fixtures", "vet-session")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "CLAUDE_CONFIG_DIR"}
ENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)


def bare_base():
    """A temp root with no .git at or above it: the no-git cases would otherwise sit inside that checkout."""
    for base in (tempfile.gettempdir(), "/tmp", "/var/tmp"):
        d = os.path.realpath(base)
        while not os.path.exists(os.path.join(d, ".git")) and d != os.path.dirname(d):
            d = os.path.dirname(d)
        if not os.path.exists(os.path.join(d, ".git")):
            return os.path.realpath(base)
    sys.exit("test_vet_plugin_folder: every temp folder is inside a git checkout")


BASE = bare_base()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)


def plugin(folder, name="demo-plugin"):
    write(os.path.join(folder, ".claude-plugin", "plugin.json"), json.dumps({"name": name, "version": "1.0.0"}))
    write(os.path.join(folder, "skills", "demo", "SKILL.md"), SKILL)


def market(folder, source, name="demo-plugin"):
    write(os.path.join(folder, ".claude-plugin", "marketplace.json"), json.dumps({"name": "m", "plugins": [{"name": "demo-plugin", "source": source}]}))
    plugin(os.path.normpath(os.path.join(folder, source)), name)


def git(where, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=where, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def repo(where, origin=REPO):
    """Commit everything in `where` as a checkout with that origin; returns the short sha."""
    git(where, "init", "-q"); git(where, "add", "-A"); git(where, "commit", "-q", "-m", "x"); git(where, "remote", "add", "origin", origin)
    return git(where, "rev-parse", "--short", "HEAD")


def vet(tmp, target, *args, env=None):
    """tools/vet TARGET OUT ARGS with a `claude` that fails if called; returns rc, the output and the report."""
    bindir = os.path.join(tmp, "bin"); os.makedirs(bindir, exist_ok=True)
    write(os.path.join(bindir, "claude"), NO_CLAUDE); os.chmod(os.path.join(bindir, "claude"), 0o755)
    home = os.path.join(tmp, "home"); os.makedirs(os.path.join(home, ".claude"), exist_ok=True)
    out = os.path.join(tempfile.mkdtemp(dir=tmp), "report.md")
    env = dict(env or ENV, HOME=home, PATH=bindir + os.pathsep + ENV["PATH"], FAKE_LOG=os.path.join(tmp, "claude.log"))
    p = subprocess.run([VET, target, out, *args], env=env, capture_output=True, text=True, errors="replace", cwd=tmp)   # stderr may name a folder that is not UTF-8
    return dict(rc=p.returncode, out=p.stdout + p.stderr, text=open(out, encoding="utf-8").read() if os.path.exists(out) else "")


def links(r):
    pos = r["text"].split("## Where it takes a position", 1)[-1]
    return re.findall(r"\]\((https://github\.com/[^)]*)\)", pos)


def report(label, r, title, at, quoted=True):
    """The report: written, its title, the header's repo, its quote, and the whole of every position link (`at` None for none)."""
    chk(f"{label}: the report is written", (r["rc"], bool(r["text"])), (0, True))
    if not r["text"]:
        print(r["out"]); return
    chk(f"{label}: the title", r["text"].split("\n")[0], "# \U0001F50D " + title)
    chk(f"{label}: the header still names the target's repo", f"[o/r]({REPO})" in r["text"].split("\n")[2], True)
    chk(f"{label}: the quote is there", "Always run the tests before you commit." in r["text"].split("## Where it takes a position", 1)[-1], quoted)
    chk(f"{label}: the position links", links(r), [] if at is None else [f"{REPO}/blob/{at}"])


def case(fn):
    tmp = tempfile.mkdtemp(dir=BASE)
    try:
        fn(tmp)
    finally:
        shutil.rmtree(tmp)


def root_marketplace(tmp):
    top = os.path.join(tmp, "r"); market(top, "./plugin")
    sha = repo(top)
    report("marketplace at the top, plugin in plugin/", vet(tmp, top, "--facts"), "demo-plugin", f"{sha}/plugin/{AT}")


def subfolder_target(tmp):
    top = os.path.join(tmp, "r"); plugin(os.path.join(top, "pack"))
    sha = repo(top)
    report("the target is a subfolder of a checkout", vet(tmp, os.path.join(top, "pack"), "--facts"), "demo-plugin", f"{sha}/pack/{AT}")


def subfolder_marketplace(tmp):
    top = os.path.join(tmp, "r"); market(os.path.join(top, "market"), "./plugin")
    sha = repo(top)
    report("the marketplace is in a subfolder", vet(tmp, os.path.join(top, "market"), "--facts"), "demo-plugin", f"{sha}/market/plugin/{AT}")


def no_git(tmp):
    top = os.path.join(tmp, "r"); market(top, "./plugin")
    report("no .git, --repo and --release-tag", vet(tmp, top, "--facts", "--repo", REPO, "--release-tag", "v1.0.0"), "demo-plugin", f"v1.0.0/plugin/{AT}")


def nested_repo(tmp):
    top = os.path.join(tmp, "r"); market(top, "./plugin")
    repo(top)
    repo(os.path.join(top, "plugin"), origin="https://github.com/o/inner")
    report("plugin/ holds its own .git", vet(tmp, top, "--facts"), "demo-plugin", None)
    report("plugin/ holds its own .git, --repo and --release-tag", vet(tmp, top, "--facts", "--repo", REPO, "--release-tag", "v1.0.0"), "demo-plugin", None)


def nested_git_file(tmp):   # as a submodule has: .git is a file
    top = os.path.join(tmp, "r"); market(top, "./plugin")
    repo(top)
    inner = os.path.join(top, "plugin")
    git(inner, "init", "-q", "--separate-git-dir", os.path.join(tmp, "inner.git"))
    repo(inner, origin="https://github.com/o/inner")
    chk("plugin/ holds a .git file: it is a file", os.path.isfile(os.path.join(inner, ".git")), True)
    report("plugin/ holds a .git file", vet(tmp, top, "--facts"), "demo-plugin", None)


def linked_source(tmp):   # GitHub opens no file through a linked folder, so the link holds the real path
    top = os.path.join(tmp, "r"); plugin(os.path.join(top, "real", "p"))
    os.symlink(os.path.join("real", "p"), os.path.join(top, "link"))
    write(os.path.join(top, ".claude-plugin", "marketplace.json"), json.dumps({"name": "m", "plugins": [{"name": "demo-plugin", "source": "./link"}]}))
    sha = repo(top)
    report("a source that is a symlink to a folder", vet(tmp, top, "--facts"), "demo-plugin", f"{sha}/real/p/{AT}")


def non_utf8_folder(tmp):
    top = os.path.join(tmp, "r"); folder = os.path.join(top, os.fsdecode(b"caf\xe9"))
    try:
        os.makedirs(folder)
    except OSError:
        print("skipped: this filesystem takes no folder name that isn't UTF-8"); return
    plugin(folder)
    sha = repo(top)
    report("a folder name that isn't UTF-8", vet(tmp, folder, "--facts"), "demo-plugin", f"{sha}/caf%E9/{AT}")


def one_side_git(tmp):
    top = os.path.join(tmp, "r"); market(top, "./plugin")
    repo(os.path.join(top, "plugin"), origin="https://github.com/o/inner")
    report("only the plugin's folder has a git top", vet(tmp, top, "--facts", "--repo", REPO, "--release-tag", "v1.0.0"), "demo-plugin", None)


def spaced_folder(tmp):
    top = os.path.join(tmp, "r"); market(top, "./my plugin [x]")
    sha = repo(top)
    report("a folder with a space and square brackets", vet(tmp, top, "--facts"), "demo-plugin", f"{sha}/my%20plugin%20%5Bx%5D/{AT}")


def plain_name_not_needed(tmp):
    for n, name in enumerate(("bad name)", "demo-plugin\n")):
        top = os.path.join(tmp, str(n), "r"); market(top, "./plugin", name=name)
        sha = repo(top)
        report(f"a manifest name that isn't plain ({name!r}): the title as before", vet(tmp, top, "--facts"), "r", f"{sha}/plugin/{AT}")


def plugin_at_the_top(tmp):   # guards: today's report
    top = os.path.join(tmp, "a", "r"); plugin(top)
    sha = repo(top)
    report("the plugin is the top of the repo", vet(tmp, top, "--facts"), "r", f"{sha}/{AT}")
    top = os.path.join(tmp, "b", "r"); market(top, "./")
    sha = repo(top)
    report('a marketplace "./" source', vet(tmp, top, "--facts"), "r", f"{sha}/{AT}")
    outer = os.path.join(tmp, "c"); write(os.path.join(outer, "README.md"), "x\n")
    repo(outer, origin="https://github.com/o/outer")
    top = os.path.join(outer, "r"); plugin(top)
    sha = repo(top)
    report("the target holds its own .git inside another repo", vet(tmp, top, "--facts"), "r", f"{sha}/{AT}")
    top = os.path.join(tmp, "d", "r"); plugin(top)
    r = vet(tmp, top, "--facts", "--repo", REPO, "--release-tag", "v1.0.0")
    report("no .git and the plugin is the target", r, "r", f"v1.0.0/{AT}")


def session(label, name, shown):
    """Session mode, with plugin/ of a marketplace repo as the target: the link, the title and the fit strip."""
    def run_it(tmp):
        top = os.path.join(tmp, "r"); market(top, "./plugin", name=name)
        sha = repo(top)
        home = os.path.join(tmp, "home"); os.makedirs(os.path.join(home, ".claude"))
        shutil.copy(os.path.join(FIX, "home", ".claude", "CLAUDE.md"), os.path.join(home, ".claude", "CLAUDE.md"))
        proj = os.path.join(tmp, "proj"); os.makedirs(proj)
        caller = os.path.join(tmp, "caller"); os.makedirs(caller)
        dossier, units, answers = (os.path.join(caller, f) for f in ("dossier.json", "units.json", "answers.json"))
        env = dict(ENV, HOME=home, CLAUDE_CONFIG_DIR=os.path.join(home, ".claude"))
        subprocess.run([sys.executable, os.path.join(NB, "skills", "neckbeard", "inventory.py"), top, "--project-dir", proj, "--out", dossier], env=env, check=True, capture_output=True)
        subprocess.run([sys.executable, os.path.join(HERE, "rule-units"), dossier, units], env=env, check=True, capture_output=True)
        write(answers, json.dumps({"answers": [{"id": u["id"], "skill": "keep", "rules": "none", "quote": "", "why": "x", "conflicts": [], "star": False}
                                               for u in json.load(open(units))["units"]]}))
        r = vet(tmp, os.path.join(top, "plugin"), "--dossier", dossier, "--answers", answers, "--prose", os.path.join(FIX, "prose.json"))
        report(label, r, shown + " · against your rules", f"{sha}/plugin/{AT}")
        strip = [l for l in r["text"].split("\n") if l.startswith("> *against ")]
        chk(f"{label}: the fit strip names what the title names", strip, [f"> *against your rules ({shown})*"])
    case(run_it)


for fn in (root_marketplace, subfolder_target, subfolder_marketplace, no_git, nested_repo, nested_git_file, linked_source, non_utf8_folder, one_side_git, spaced_folder, plain_name_not_needed, plugin_at_the_top):
    case(fn)
session("session mode", "demo-plugin", "demo-plugin")
session("session mode, a name that isn't plain", "bad name)", "r")
sys.exit(vet_harness.summary("test_vet_plugin_folder"))
