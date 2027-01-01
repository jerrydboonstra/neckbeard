#!/usr/bin/env python3
"""tools/vet started in a plugin's own folder behaves as it does from anywhere else (facts, judged and --check here; session mode in
tools/test_vet_session.py), and the form of the vet's own calls. Run end to end against the fake harness in tools/vet_harness.py.

    python3 tools/test_vet_calls.py
"""
import json, os, re, shutil, subprocess, sys, tempfile

import vet_harness
from vet_harness import *

# 1. the form of the vet's own calls: a program given in the call itself takes -I; a script started by path takes -E and -s (no -I: it would lose the modules beside the script)
CALL = re.compile(r"""(?<![\w.-])python3(?:\.\d+)?["']?((?:[ \t]+-[A-Za-z]*)*)""")
OWN = re.compile(r"""(?:^|[$(;&|`!]|=\S*|\b(?:if|then|do|else|while|until))[ \t]*["']?\$\w+/(?:tools|skills/neckbeard)/[a-z0-9-]+["']?(?=[ \t]|$|\))""")   # "$nb/tools/badge" line: the script's own first line starts Python


def bare_calls(text):
    found = []
    for number, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("#"):
            continue
        bad = False
        for call in CALL.finditer(line):
            flags = call.group(1).split()
            letters = "".join(f[1:] for f in flags if f != "-")
            inline = any(f == "-" or f.endswith(("c", "m")) for f in flags) or line[call.end():].lstrip().startswith("<<")
            if inline:
                bad = bad or "I" not in letters
            elif re.match(r"""[ \t]+["']?[$/]""", line[call.end():]):   # a script given by path; `command -v python3` names none
                bad = bad or not ("E" in letters and "s" in letters) or "I" in letters
        bad = bad or bool(OWN.search(line))
        if bad:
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
        ("a script by path with no flag", 'python3 "$nb/tools/part1" "$1"', [1]),
        ("a script by path with -E alone", 'python3 -E "$nb/tools/part1" "$1"', [1]),
        ("a script by path with -s alone", 'python3 -s "$nb/tools/part1" "$1"', [1]),
        ("a script by path with -I", 'python3 -I "$nb/tools/part1" "$1"', [1]),
        ("a script by path behind env", 'env python3 "$nb/tools/part1" "$1"', [1]),
        ("a script by path behind a variable", 'CLAUDE_CONFIG_DIR=$reader python3 "$nb/skills/neckbeard/inventory.py" "$t"', [1]),
        ("a script started by its own path", 'badge=$("$nb/tools/badge" line "$a")', [1]),
        ("a script started by its own path, at the line's start", '"$nb/tools/badge" json "$a"', [1]),
        ("a versioned name", 'python3.12 "$nb/tools/part1" "$1"', [1]),
        ("a script started by its own path after then", 'if "$nb/tools/badge" json x; then :; fi', [1]),
        ("a script by path with -E -s", 'python3 -E -s "$nb/tools/part1" "$1"', []),
        ("a script by path with -s -E", 'python3 -s -E "$nb/tools/part1" "$1"', []),
        ("a script by path with -Es", 'python3 -Es "$nb/tools/part1" "$1"', []),
        ("a script by path with -Es behind a variable", 'CLAUDE_CONFIG_DIR=$reader python3 -Es "$nb/skills/neckbeard/inventory.py" "$t"', []),
        ("a text file by path, read", 'test_text=$(cat "$nb/tools/vet-conflict-test.md")', [])):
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
    chk("facts, from inside the plugin: the report names the plugin", "demo" in (inside or ""), True)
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

    # the stubs are in place and do run when Python is pointed at the plugin's folder, so "no marker" below means something
    if os.path.exists(mark):
        os.remove(mark)
    subprocess.run([sys.executable, "-c", "import json"], cwd=target, env={**env, "PYTHONPATH": "."}, capture_output=True)
    chk("the planted markers run when Python is pointed at the plugin's folder", marks(mark), ["json"])
    os.remove(mark)
    # 4. the user's Python path, whatever form: no marker runs, and the report is the one made with none set
    userbase = os.path.join(tmp, "userbase")
    usersite = subprocess.run([sys.executable, "-c", "import site; print(site.getusersitepackages())"], env={**env, "PYTHONUSERBASE": userbase}, capture_output=True, text=True).stdout.strip()
    os.makedirs(usersite)
    open(os.path.join(usersite, "usercustomize.py"), "w").write("open(%r, 'a').write('usercustomize\\n')\n" % mark)   # what a user site runs at every start
    enabled = subprocess.run([sys.executable, "-c", "import site; print(site.ENABLE_USER_SITE)"], env={**env, "PYTHONUSERBASE": userbase}, capture_output=True, text=True).stdout.strip()
    chk("this Python reads a user site, or the PYTHONUSERBASE cases show nothing", enabled, "True")
    ONLY = "/nonexistent-neckbeard"
    for label, extra_env in (("PYTHONPATH .", {"PYTHONPATH": "."}),
                             ("an empty entry at the start", {"PYTHONPATH": ":" + ONLY}),
                             ("an empty entry in the middle", {"PYTHONPATH": ONLY + "::" + ONLY}),
                             ("an empty entry at the end", {"PYTHONPATH": ONLY + ":"}),
                             ("the plugin's own path", {"PYTHONPATH": target}),
                             ("PYTHONUSERBASE", {"PYTHONUSERBASE": userbase})):
        saved = dict(env)
        env.update(extra_env)
        try:
            if os.path.exists(mark):
                os.remove(mark)
            rc, text = facts(target, ".")
            chk("facts with " + label + ": no marker", marks(mark), [])
            chk("facts with " + label + ": the report made with nothing set", (rc, text), (0, inside))
            if os.path.exists(mark):
                os.remove(mark)
            chk("--check with " + label + ": exit code", vet(target, "--check", stored, "."), 0)
            chk("--check with " + label + ": no marker", marks(mark), [])
        finally:
            env.clear(); env.update(saved)

finally:
    shutil.rmtree(tmp)

# 5. judged, the same values (the plugin's own path is not among them: its folder is made inside run()). The fake claude runs with -I so it cannot run a marker itself; it logs the PYTHONPATH it was given, which must be the user's own
FAKE = FAKE_CLAUDE.replace("#!/usr/bin/env python3", "#!/usr/bin/env -S python3 -I", 1).replace('"cfg": cfg, "args": args,', '"cfg": cfg, "pythonpath": os.environ.get("PYTHONPATH"), "userbase": os.environ.get("PYTHONUSERBASE"), "args": args,', 1)
chk("the fake claude takes the form above", ("-S python3 -I" in FAKE, '"pythonpath"' in FAKE), (True, True))
for label, extra_env in (("PYTHONPATH .", {"PYTHONPATH": "."}),
                         ("an empty entry at the start", {"PYTHONPATH": ":/nonexistent-neckbeard"}),
                         ("an empty entry at the end", {"PYTHONPATH": "/nonexistent-neckbeard:"}),
                         ("PYTHONUSERBASE", {"PYTHONUSERBASE": "@USERBASE@"})):
    tmp = tempfile.mkdtemp()
    try:
        mark = os.path.join(tmp, "marks")

        def setup(target):
            plant_markers(target, mark)
            userbase = os.path.join(tmp, "userbase")
            site = subprocess.run([sys.executable, "-c", "import site; print(site.getusersitepackages())"], env={**os.environ, "PYTHONUSERBASE": userbase}, capture_output=True, text=True).stdout.strip()
            os.makedirs(site)
            open(os.path.join(site, "usercustomize.py"), "w").write("open(%r, 'a').write('usercustomize\\n')\n" % mark)
        want_env = {k: v.replace("@USERBASE@", os.path.join(tmp, "userbase")) for k, v in extra_env.items()}
        r = run("judged-" + label, setup=setup, fake_body=FAKE, fake_env={"PYTHONDONTWRITEBYTECODE": "1", **want_env})
        chk("judged with " + label + ": no marker", marks(mark), [])
        chk("judged with " + label + ": exit code and report", (r["rc"], r["report"]), (0, True))
        chk("judged with " + label + ": the judge was given the user's value", sorted({(c["pythonpath"], c["userbase"]) for c in judge(r)}), [(want_env.get("PYTHONPATH"), want_env.get("PYTHONUSERBASE"))])
    finally:
        shutil.rmtree(tmp)

sys.exit(summary("test_vet_calls"))
