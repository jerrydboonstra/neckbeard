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
body = lns[0].split("unresolved hooks: ", 1)[-1] if lns else ""
ents = body.split("; ")
shown = [e for e in ents if e.startswith("Stop: ")]
more = re.fullmatch(r"and (\d+) more", ents[-1].strip()) if ents else None
want = 0
size = 0
for e in many:
    if want and size + len(e) + 2 > 1200:
        break
    want += 1
    size += len(e) + 2
chk("HSR4. when many hooks stop, the note keeps whole entries up to 1,200 characters and ends 'and N more' with N the entries dropped",
    bool(more) and len(shown) == want and int(more.group(1)) == 30 - want and 0 < want < 30 and shown == many[:want], (want, len(shown), ents[-1:]))
for n, label in ((160, "a 160-character reason is kept whole"), (161, "a 161-character reason is cut to 160 with an ellipsis")):
    reason = "line 1: " + "x" * (n - len("line 1: "))
    out, ls = hook_cards(hook_note(f"Stop: hooks/a.sh ({reason})"))
    got = [l for l in out.split("\n") if "hooks/a.sh" in l]
    want_txt = f"Stop: hooks/a.sh ({reason})" if n == 160 else f"Stop: hooks/a.sh ({reason[:159]}\u2026)"
    chk(f"HSR4. {label}", len(got) == 2 and all(want_txt in l for l in got), got)
out, ls = hook_cards(hook_note("Stop: hooks/a.sh (line 1: `x`\n\t<b>y</b>\n| z)"))
got = [l for l in out.split("\n") if "hooks/a.sh" in l]
chk("HSR3. a reason holding a newline, tab, backtick, angle brackets and a pipe stays on one line", len(got) == 2 and all("`x` <b>y</b> | z)" in l for l in got), got)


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


h = hsr_hooks({"run.sh": "#!/bin/sh\necho a\ncat\n"}, "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh")
chk("HSR1. a shell hook whose trace stops is recorded with its script, line and reason",
    (h.get("unresolved_hooks") or [""])[0].startswith("Stop: hooks/run.sh (line 3: runs `cat`"), h.get("unresolved_hooks") or h)
# 40 stopping hooks through the whole path: the scan's own note, then the report
d = os.path.join(tmp(), "plugin")
os.makedirs(os.path.join(d, "hooks"))
os.makedirs(os.path.join(d, ".claude-plugin"))
json.dump({"name": "many", "version": "1.0.0"}, open(os.path.join(d, ".claude-plugin", "plugin.json"), "w"))
json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": f"${{CLAUDE_PLUGIN_ROOT}}/hooks/h{i:02d}.sh"}]} for i in range(40)]}},
          open(os.path.join(d, "hooks", "hooks.json"), "w"))
for i in range(40):
    open(os.path.join(d, "hooks", f"h{i:02d}.sh"), "w").write("#!/bin/sh\ncat\n")
e = tmp()
dos = os.path.join(e, "dossier.json")
r = subprocess.run([sys.executable, INVENTORY, d, "--project-dir", e], env={"PATH": os.environ["PATH"], "HOME": e, "CLAUDE_CONFIG_DIR": e},
                   capture_output=True, text=True)
open(dos, "w").write(r.stdout)
out = render(dos)[1].replace("&lt;", "<").replace("&gt;", ">")
ln = [l for l in out.split("\n") if "unresolved hooks:" in l]
body = ln[0].split("unresolved hooks: ", 1)[-1] if ln else ""
ents = [x.strip() for x in body.split("; ")]
at = next((i for i, x in enumerate(ents) if re.fullmatch(r"and \d+ more", x)), -1)
ok_ents = [x for x in ents[:at] if re.fullmatch(r"Stop: hooks/h\d\d\.sh \(line 2: runs `cat`, whose output may reach Claude\)", x)]
more = re.fullmatch(r"and (\d+) more", ents[at]) if at > 0 else None
chk("HSR4. 40 stopping hooks read by the scan end in 'and N more' with no entry cut, more than four entries kept, N the entries dropped",
    bool(more) and len(ok_ents) == at > 4 and int(more.group(1)) == 40 - len(ok_ents), (len(ents), ents[-2:], r.stderr[-200:]))
def scan_report(files, commands):
    """inventory.py on a temp plugin with one Stop hook per command, then the report's lines holding hook notes."""
    d = os.path.join(tmp(), "plugin")
    os.makedirs(os.path.join(d, "hooks"))
    os.makedirs(os.path.join(d, ".claude-plugin"))
    json.dump({"name": "lim", "version": "1.0.0"}, open(os.path.join(d, ".claude-plugin", "plugin.json"), "w"))
    json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": c}]} for c in commands]}}, open(os.path.join(d, "hooks", "hooks.json"), "w"))
    for name, text in files.items():
        open(os.path.join(d, "hooks", name), "w").write(text)
    e = tmp()
    r = subprocess.run([sys.executable, INVENTORY, d, "--project-dir", e], env={"PATH": os.environ["PATH"], "HOME": e, "CLAUDE_CONFIG_DIR": e},
                       capture_output=True, text=True)
    p = os.path.join(e, "dossier.json")
    open(p, "w").write(r.stdout)
    return [l for l in render(p)[1].replace("&lt;", "<").replace("&gt;", ">").split("\n") if "hooks:" in l and "unknown behaviour" not in l.split("hooks:")[0]]


# one long reason first, 39 plain hooks after: the long one is cut to 160 and the others still print
files = {f"h{i:02d}.sh": "#!/bin/sh\ncat\n" for i in range(1, 40)}
for what, first in (("a redirect target", "#!/bin/sh\necho a >&" + "x" * 1500 + "\n"), ("a mkdir flag", "#!/bin/sh\nmkdir --" + "y" * 1500 + "\n")):
    files["h00.sh"] = first
    ls = scan_report(files, [f"${{CLAUDE_PLUGIN_ROOT}}/hooks/h{i:02d}.sh" for i in range(40)])
    ln = next((l for l in ls if "unresolved hooks:" in l), "")
    first_entry = re.search(r"Stop: hooks/h00\.sh \((.*?)\)(?:; Stop: |; and \d+ more)", ln)
    more = re.search(r"; and (\d+) more", ln)
    shown = len(re.findall(r"Stop: hooks/h\d\d\.sh", ln))
    chk(f"HSR4. {what} 1,500 characters long is cut to 160 with '...' and the other hooks still print, ending 'and N more'",
        bool(first_entry) and len(first_entry.group(1)) <= 162 and first_entry.group(1).endswith("\u2026") and bool(more)
        and shown + int(more.group(1)) == 40 and shown > 4, ln[:300])
# a target's command cannot write the scan's "and N more"
ls = scan_report({}, ["nosuch; and 9 more"])
chk("HSR4. a hook command holding '; and 9 more' is never printed as the scan's count, for a plugin with one hook",
    bool(ls) and "; and 9 more" not in " ".join(ls), ls)
# a target's own words holding "; Event: script (" must not read as a second entry: the reason is cleaned where it is recorded
h = hsr_hooks({"x.py": "#!/bin/bash -e; Stop: evil.sh (line 1: pwned)\nprint(1)\n"}, "${CLAUDE_PLUGIN_ROOT}/hooks/x.py")
chk("HSR3. a first line holding \"; Stop: evil.sh (\" is recorded as one entry",
    len(h.get("unresolved_hooks") or []) == 1 and "; Stop: " not in h["unresolved_hooks"][0], h.get("unresolved_hooks") or h)
h = hsr_hooks({"r.sh": "#!/bin/sh\n\"a; Stop: evil.sh (b\" x\n"}, "${CLAUDE_PLUGIN_ROOT}/hooks/r.sh")
chk("HSR3. a command word holding ';' is recorded with no ';' in its reason, so it cannot start another entry",
    len(h.get("unresolved_hooks") or []) == 1 and ";" not in h["unresolved_hooks"][0].split(" (", 1)[-1], h.get("unresolved_hooks") or h)
h = hsr_hooks({"e.x": "#!/usr/bin/env -S bash -euo pipefail\necho hi\n"}, "${CLAUDE_PLUGIN_ROOT}/hooks/e.x")
chk("HSR2. an env shebang keeps the shell's own options in the reason",
    any("(#!bash -euo pipefail)" in e for e in h.get("unresolved_hooks") or []), h.get("unresolved_hooks") or h)
for what, name, text, want in (
        ("a Python script", "x.py", "#!/usr/bin/env python3\nprint('hi')\n", "a Python script; neckbeard traces only shell hooks"),
        ("a Node script", "x.js", "#!/usr/bin/env node\nconsole.log(1)\n", "a Node script; neckbeard traces only shell hooks"),
        ("a `#!/bin/bash -e` script with no .sh name", "go", "#!/bin/bash -e\necho hi\n", "a shell script whose first line (#!bash -e) the trace does not take"),
        ("a script with no shebang and no extension", "mystery", "echo hi\n", "its language could not be told")):
    h = hsr_hooks({name: text}, "${CLAUDE_PLUGIN_ROOT}/hooks/" + name)
    chk(f"HSR2. when a hook runs {what}, the unresolved note carries its own reason",
        any(e.startswith(f"Stop: hooks/{name} (") and f"({want}" in e for e in h.get("unresolved_hooks") or []), h.get("unresolved_hooks") or h)

for t_ in TEMPS:
    shutil.rmtree(t_, ignore_errors=True)
print(f"test_part1_hooks: {fail} failed" if fail else "test_part1_hooks: all passed")
sys.exit(1 if fail else 0)
