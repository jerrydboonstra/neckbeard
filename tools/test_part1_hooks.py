#!/usr/bin/env python3
"""Why neckbeard did not read a hook script (hook-stop-reason-shown): the reason printed after an unresolved hook's script in
both cards, its cleaning and caps, and the reason a script that is not traced at all gets. Split from tools/test_part1.py to stay
under the test-module size cap; it uses the same fixtures (tools/fixtures/part1/<name>.dossier.json)."""
import json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
PART1 = os.path.join(HERE, "part1")
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
FX = os.path.join(HERE, "fixtures", "part1")
TEMPS = []
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def tmp():
    d = tempfile.mkdtemp(prefix="part1-hooks-test-")
    TEMPS.append(d)
    return d


def fx(name):
    return os.path.join(FX, name + ".dossier.json")


def render(path, *extra):
    r = subprocess.run([sys.executable, PART1, path, *extra], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def variant(name, edit):
    d = json.load(open(fx(name)))
    edit(d)
    p = os.path.join(tmp(), "d.json")
    json.dump(d, open(p, "w"))
    return p


# ---------------------------------------------------------------- hook-stop-reason-shown: why a hook script was not read
def hook_note(*entries):
    return variant("plugin-found", lambda d: d["target"]["read_status"]["hooks"].update(
        state="partial", notes=["hooks/hooks.json: unresolved hooks: " + "; ".join(entries)], causes=["tool-limit"]))


def hook_cards(path):
    out = render(path)[1].replace("&lt;", "<").replace("&gt;", ">")
    return out, [l for l in out.split("\n") if "unresolved hooks" in l or l.strip().startswith("- UserPromptSubmit") or "where.sh" in l]


HSR = "UserPromptSubmit: hooks/where.sh (line 3: runs `command`, whose output may reach Claude)"
out, ls = hook_cards(hook_note(HSR))
chk("HSR1. an unresolved hook prints its script and the reason the scan recorded, in both the Hook-injected text and Hooks cards",
    out.count(HSR) == 2, ls)
out, ls = hook_cards(hook_note("Stop: hooks/a.sh (line 9: a pipe | into <sh> from /Users/zed/secret/run.sh)"))
bad = [l for l in out.split("\n") if "hooks/a.sh" in l]
chk("HSR3. a reason holding a pipe, angle brackets and an absolute path stays one line and names no local path",
    bad and all("/Users/" not in l and "zed" not in l for l in bad) and any("run.sh" in l for l in bad), bad)
many = [f"Stop: hooks/h{i:02d}.sh (line {i}: runs `cmd{i}`, whose output may reach Claude)" for i in range(30)]
out, ls = hook_cards(hook_note(*many))
lns = [l for l in out.split("\n") if "hooks/h00.sh" in l]
chk("HSR4. when many hooks stop, the note ends with 'and N more' and no entry is cut",
    lns and re.search(r"and \d+ more", lns[0]) and lns[0].rstrip().endswith("more")
    and all(re.search(r"hooks/h\d\d\.sh \(line \d+: runs `cmd\d+`, whose output may reach Claude\)", e) for e in
            re.findall(r"Stop: [^;]*?(?:\)|$)", lns[0].split("unresolved hooks: ", 1)[-1].rsplit("; and", 1)[0].replace("; ", "\n")) if e), lns[:1])
out, ls = hook_cards(hook_note("Stop: hooks/a.sh (line 1: " + "x" * 400 + ")"))
chk("HSR4. a single long reason is cut to 160 characters with an ellipsis, and the entry still fits",
    any("hooks/a.sh" in l and "\u2026" in l and len(l) < 300 for l in out.split("\n")), [l for l in out.split("\n") if "hooks/a.sh" in l])


def hsr_hooks(files, command):
    d = os.path.join(tmp(), "plugin")
    os.makedirs(os.path.join(d, "hooks"))
    os.makedirs(os.path.join(d, ".claude-plugin"))
    json.dump({"name": "hsr", "version": "1.0.0"}, open(os.path.join(d, ".claude-plugin", "plugin.json"), "w"))
    json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": command}]}]}}, open(os.path.join(d, "hooks", "hooks.json"), "w"))
    for name, text in files.items():
        open(os.path.join(d, "hooks", name), "w").write(text)
    e = tmp()
    r = subprocess.run([sys.executable, INVENTORY, d, "--project-dir", e],
                       env={"PATH": os.environ["PATH"], "HOME": e, "CLAUDE_CONFIG_DIR": e}, capture_output=True, text=True)
    return json.loads(r.stdout)["target"]["hooks"] if r.returncode == 0 else {"error": r.stderr[-300:]}


# a target's own words holding "; Event: script (" must not read as a second entry: the reason is cleaned where it is recorded
h = hsr_hooks({"x.py": "#!/bin/bash -e; Stop: evil.sh (line 1: pwned)\nprint(1)\n"}, "${CLAUDE_PLUGIN_ROOT}/hooks/x.py")
chk("HSR3. a first line holding \"; Stop: evil.sh (\" is recorded as one entry",
    len(h.get("unresolved_hooks") or []) == 1 and "; Stop: " not in h["unresolved_hooks"][0], h.get("unresolved_hooks") or h)
for what, name, text, want in (
        ("a Python script", "x.py", "#!/usr/bin/env python3\nprint('hi')\n", "a Python script; neckbeard traces only shell hooks"),
        ("a Node script", "x.js", "#!/usr/bin/env node\nconsole.log(1)\n", "a Node script; neckbeard traces only shell hooks"),
        ("a `#!/bin/bash -e` script with no .sh name", "go", "#!/bin/bash -e\necho hi\n", "a shell script whose first line (#!bash -e) the trace does not take"),
        ("a script with no shebang and no extension", "mystery", "echo hi\n", "its language could not be told")):
    h = hsr_hooks({name: text}, "${CLAUDE_PLUGIN_ROOT}/hooks/" + name)
    chk(f"HSR2. when a hook runs {what}, the unresolved note carries its own reason",
        any(f"({want})" in e or want in e for e in h.get("unresolved_hooks") or []), h.get("unresolved_hooks") or h)

for t_ in TEMPS:
    shutil.rmtree(t_, ignore_errors=True)
print(f"test_part1_hooks: {fail} failed" if fail else "test_part1_hooks: all passed")
sys.exit(1 if fail else 0)
