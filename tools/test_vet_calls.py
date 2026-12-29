#!/usr/bin/env python3
"""tools/vet started in a plugin's own folder behaves as it does from anywhere else (facts, judged and --check here; session mode in
tools/test_vet_session.py), and the form of the vet's own calls. Run end to end against the fake harness in tools/vet_harness.py.

    python3 tools/test_vet_calls.py
"""
import json, os, re, shutil, subprocess, sys, tempfile

import vet_harness
from vet_harness import *

# 1. the form of the vet's own calls: the lines of a shell text that start Python on a program given in the call itself, without -I
CALL = re.compile(r"""(?<![\w.-])python3["']?((?:[ \t]+-[A-Za-z]*)*)""")


def bare_calls(text):
    found = []
    for number, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("#"):
            continue
        for call in CALL.finditer(line):
            flags = call.group(1).split()
            inline = any(f == "-" or f.endswith(("c", "m")) for f in flags) or line[call.end():].lstrip().startswith("<<")
            if inline and not any("I" in f for f in flags):
                found.append(number)
    return found


for label, sample, want in (
        ("-c", "python3 -c 'x'", [1]),
        ("-", 'python3 - "$a" <<EOF', [1]),
        ("by full path", "/usr/bin/python3 -c 'x'", [1]),
        ("the name in quotes", "\"python3\" -c 'x'", [1]),
        ("inside $( )", "v=$(python3 -c 'x' \"$1\")", [1]),
        ("inside <( )", 'read -r a < <(python3 - "$d" <<EOF', [1]),
        ("another flag first", "python3 -B -c 'x'", [1]),
        ("-m", "python3 -m json.tool", [1]),
        ("a here-document with no dash", "python3 <<EOF", [1]),
        ("the line a long call starts on", "a\nx=$(python3 -c 'import sys\nprint(1)')", [2]),
        ("-I first", "python3 -I -c 'x'", []),
        ("-I after another flag", "python3 -B -I - <<EOF", []),
        ("a comment", "  # python3 -c 'x'", []),
        ("command -v", "command -v python3 >/dev/null", []),
        ("a script by path", 'python3 "$nb/tools/part1" "$1"', [])):
    chk("the check on a sample, " + label, bare_calls(sample), want)
chk("tools/vet: the lines whose call lacks the form", bare_calls(open(VET, encoding="utf-8").read()), [])

# 2. judged, through the harness, which starts vet in the plugin's folder with TARGET "."
tmp = tempfile.mkdtemp()
try:
    mark = os.path.join(tmp, "marks")
    r = run("judged-inside", setup=lambda target: plant_markers(target, mark), fake_env={"PYTHONDONTWRITEBYTECODE": "1"})
    chk("judged, from inside the plugin: no marker", marks(mark), [])
    chk("judged, from inside the plugin: exit code and report", (r["rc"], r["report"]), (0, True))
finally:
    shutil.rmtree(tmp)

# 3. --facts and --check, on one plugin, from inside and from outside; OUT stays outside the plugin
tmp = tempfile.mkdtemp()
try:
    target, home, scratch, mark = (os.path.join(tmp, n) for n in ("demo", "home", "t", "marks"))
    for folder in (os.path.join(target, ".claude-plugin"), os.path.join(target, "skills", "demo"), os.path.join(home, ".claude"), scratch):
        os.makedirs(folder)
    json.dump({"name": "demo", "version": "1.0.0"}, open(os.path.join(target, ".claude-plugin", "plugin.json"), "w"))
    open(os.path.join(target, "skills", "demo", "SKILL.md"), "w").write("---\nname: demo\ndescription: A demo skill.\n---\n\nAlways run the tests.\n")
    plant_markers(target, mark)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR" and not k.startswith("GIT_CONFIG")}
    env.update(HOME=home, TMPDIR=scratch, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONDONTWRITEBYTECODE="1")
    out = os.path.join(tmp, "out", "report.md")
    os.makedirs(os.path.dirname(out))

    def vet(cwd, *args):
        return subprocess.run([VET, *args], cwd=cwd, env=env, capture_output=True, text=True).returncode

    def facts(cwd, where):
        rc = vet(cwd, where, out, "--facts")
        text = open(out, encoding="utf-8").read() if os.path.exists(out) else None
        if text is not None:
            os.remove(out)
        return rc, text and re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", text)

    rc, inside = facts(target, ".")
    chk("facts, from inside the plugin: no marker", marks(mark), [])
    chk("facts, from inside the plugin: exit code and report", (rc, inside is not None), (0, True))
    outside = facts(tmp, target)
    chk("facts, from outside: exit code and report", (outside[0], outside[1] is not None), (0, True))
    chk("facts: the same report from inside as from outside, the date aside", inside, outside[1])

    if os.path.exists(mark):
        os.remove(mark)
    stored = os.path.join(tmp, "out", "stored.md")
    open(stored, "w", encoding="utf-8").write("# demo\n\n`2026-01-01` · demo 1.0.0 · made by neckbeard %s\n" % NBV)
    rc = vet(target, "--check", stored, ".")
    chk("--check, from inside the plugin: no marker", marks(mark), [])
    chk("--check, from inside the plugin: exit code", rc, 0)
finally:
    shutil.rmtree(tmp)

sys.exit(summary("test_vet_calls"))
