#!/usr/bin/env python3
"""tools/vet's judge calls each run in a folder of their own, with flags that hold whatever settings load: every call (the three find
passes, the confirm calls and their retry, the answering and prose judges, the login probe) gets a fresh folder, names no path outside it,
and carries the limiting flags; a judge's output that is a link is refused; a link planted at a side file's path is not followed; a
Claude Code too old for the flags stops the fit report with one line. Run end to end against the fake `claude` of tools/vet_harness.py.

    python3 tools/test_vet_confine.py
"""
import os, re, shutil, sys

import vet_harness
from vet_harness import *

FORCED = ("--units",)
real = os.path.realpath
PATH_RE = re.compile(r"(?:(?<=\s)|(?<=[(\"'`]))/[\w.\-]+(?:/[\w.\-]+)+")


def inside(path, folder):
    return real(path) == real(folder) or real(path).startswith(real(folder) + os.sep)


r = run("confine", units="units-install", finds="one", confirm="yes")
calls = [c for c in r["calls"] if "single word ok" not in c["prompt"]]
kinds = {k: isolated(r, k) for k in ("FIND PASS", "CONFIRM CALL", "ANSWERING JUDGE", "PROSE JUDGE")}
chk("confine: three find passes, one confirm call, the answering and the prose judge ran", [len(v) for v in kinds.values()], [3, 1, 1, 1])
chk("confine: every call has a folder of its own", len({real(c["cwd"]) for c in calls}), len(calls))
chk("confine: no call starts in the target's folder or the shared project folder", all("project" not in os.path.basename(c["cwd"]) and not inside(c["cwd"], r["target"]) for c in calls), True)
chk("confine: a confirm call's folder is empty", [c["cwd_list"] for c in kinds["CONFIRM CALL"]], [[]])
chk("confine: every path a prompt names is inside the call's own folder", [c["prompt"][:20] for c in calls if [p for p in PATH_RE.findall(c["prompt"]) if not inside(p, c["cwd"])]], [])
chk("confine: the prose prompt names no path of the target", (r["target"] in kinds["PROSE JUDGE"][0]["prompt"], "Name no local path" in kinds["PROSE JUDGE"][0]["prompt"]), (False, True))
chk("confine: the prose prompt keeps its plain 'name no local path'", "Name no local path" in kinds["PROSE JUDGE"][0]["prompt"], True)


def flag(c, name):
    a = c["args"]
    return a[a.index(name) + 1] if name in a else None


chk("confine: every call, the probe too, is --restricted with no MCP server but its own and no prompt",
    [c["prompt"][:20] for c in r["calls"] if "--restricted" not in c["args"] or "--strict-mcp-config" not in c["args"] or flag(c, "--permission-prompts") != "none"], [])
chk("confine: no call approves a bare tool name", [c["prompt"][:20] for c in r["calls"] if "--allowedTools" in c["args"] and any(w in flag(c, "--allowedTools") for w in ("Read", "Write", "Glob", "Grep"))], [])
chk("confine: the judges get Read and Write only", sorted({flag(c, "--tools") for c in calls if c not in kinds["CONFIRM CALL"]}), ["Read,Write"])
chk("confine: a confirm call gets no tools at all", [flag(c, "--tools") for c in kinds["CONFIRM CALL"]], [""])
probe = [c for c in r["calls"] if "single word ok" in c["prompt"]]
chk("confine: the login probe sends its prompt on stdin, so a tool list cannot swallow it", (len(probe), [c["args"] for c in probe if "Reply with the single word ok" in c["args"]]), (1, []))
chk("confine: the probe's folder holds nothing of the target", [c["cwd_list"] for c in probe], [[]])

# the confirm call's retry gets a different, empty folder
r = run("confine-retry", units="units-install", finds="one", confirm="flaky")
cc = isolated(r, "CONFIRM CALL")
chk("confine-retry: two confirm calls, each in an empty folder of its own", (len(cc), len({real(c["cwd"]) for c in cc}), [c["cwd_list"] for c in cc]), (2, 2, [[], []]))

# a judge that rewrites its dossier and units changes nothing vet reads later
clean = run("confine-clean", units="units-install", finds="one", confirm="yes")
r = run("confine-tamper", units="units-install", finds="one", confirm="yes", fake_env=dict(FAKE_TAMPER="1"))
chk("confine-tamper: the fake judges did overwrite the dossier and units files their prompts name (a call with both, a call with the dossier only), and the clean run tampered with none", (any(len(t) == 2 for t in r["tampers"]), any(len(t) == 1 for t in r["tampers"]), len(clean["tampers"])), (True, True, 0))
chk("confine-tamper: a judge that alters its own copies leaves the report as it was", (r["rc"], r["text"]), (clean["rc"], clean["text"]))

# a judge that leaves a link for its output file stops the run with one line, and the link is not followed
for what in ("find pass", "answering judge", "prose judge"):
    r = run("confine-link-" + what, units="units-install", finds="one", confirm="yes", fake_env=dict(FAKE_LINK=what))
    chk("confine-link: a link as the %s's output stops the run, no report" % what, (r["rc"] != 0, r["report"], len([l for l in r["out"].splitlines() if "not a plain file" in l])), (True, False, 1))

# a link planted at a side file's path before the run is not followed
import tempfile
victim_dir = tempfile.mkdtemp()
victim = os.path.join(victim_dir, "victim.txt")
def plant(out, home):
    open(victim, "w").write("untouched")
    os.symlink(victim, out[:-3] + ".units.json")
r = run("confine-side", plant=plant)
chk("confine-side: a link at <stem>.units.json is replaced, not written through", (r["rc"], open(victim).read()), (0, "untouched"))
shutil.rmtree(victim_dir)

# a Claude Code too old for the flags stops the fit report with one line, before the login probe
r = run("confine-old", fake_env=dict(FAKE_VERSION="2.0.1 (Claude Code)"))
lines = [l for l in r["out"].splitlines() if re.search(r"Claude Code \d+\.\d+\.\d+ or newer", l)]
chk("confine-old: a version too old stops the fit report with one line naming the version needed", (r["rc"] != 0, r["report"], len(lines)), (True, False, 1))
chk("confine-old: nothing was started: no probe, no judge", [c["prompt"][:20] for c in r["calls"]], [])
chk("confine-old: it is not reported as a login failure", "can't log in" in r["out"], False)
r = run("confine-old-facts", extra=("--facts",), fake_env=dict(FAKE_VERSION="2.0.1 (Claude Code)"))
chk("confine-old: a facts report needs no Claude and is not stopped", (r["rc"], r["calls"]), (0, []))

sys.exit(vet_harness.summary("test_vet_confine"))
