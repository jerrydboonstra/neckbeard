#!/usr/bin/env python3
"""hook-quoted-root-split: the script a hook command runs is named when only part of its path is quoted, such as
"${CLAUDE_PLUGIN_ROOT}"/hooks/where.sh, and the first word that names a plugin file still wins."""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(os.path.dirname(HERE), "skills", "neckbeard")
INVENTORY = os.path.join(SKILL, "inventory.py")
sys.path.insert(0, SKILL)
import inventory_hooks  # noqa: E402

TEMPS = []
fail = 0


def chk(name, ok, detail=""):
    global fail
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def plugin(command, folder="plugin"):
    """A plugin tree with every file the commands below mention, and one SessionStart hook running `command`."""
    d = tempfile.mkdtemp(prefix="hqi-test-")
    TEMPS.append(d)
    root = os.path.join(d, folder)
    for rel in ("hooks/where.sh", "hooks/x.sh", "hooks/y.sh", "bin/run", "config.json"):
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        with open(os.path.join(root, rel), "w") as f:
            f.write("#!/bin/sh\necho hi\nexit 0\n")  # output and a clean exit, so the inventory lists the script under injected_content
    os.makedirs(os.path.join(root, ".claude-plugin"))
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
        json.dump({"name": "hqi"}, f)
    with open(os.path.join(root, "hooks", "hooks.json"), "w") as f:
        json.dump({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": command}]}]}}, f)
    return root


def hooks_read(command, folder="plugin"):
    root = plugin(command, folder)
    home = os.path.dirname(root)
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", home],
                       env={"PATH": os.environ["PATH"], "HOME": home, "CLAUDE_CONFIG_DIR": home}, capture_output=True, text=True)
    return json.loads(r.stdout)["target"]["hooks"] if r.returncode == 0 else {"error": r.stderr[-300:]}


def named(command, folder="plugin"):
    root = plugin(command, folder)
    found = inventory_hooks._identify_hook_script(command, root)
    return found and os.path.relpath(found, root)


R = "${CLAUDE_PLUGIN_ROOT}"
POCKET = f'"{R}"/hooks/where.sh'
for what, folder in (("", "plugin"), (" and the plugin root's path holds a space", "my plugin"),
                     (" and the plugin root's path holds an apostrophe", "jerry's plugin")):
    h = hooks_read(POCKET, folder)
    chk(f"when the quotes close right after the variable{what}, the inventory names hooks/where.sh and no hook is unidentifiable",
        not h.get("unidentifiable_hooks") and [e["file"] for e in h.get("injected_content") or []] == ["hooks/where.sh"], h)

# The order of the words: the first that names a plugin file wins, as before. These pass without the fix too: they guard
# against the fix changing which script is named.
for what, cmd in (("sits in a bash -c word with an argument and a second file follows", f'bash -c "{R}/hooks/x.sh arg" "{R}/hooks/y.sh"'),
                  ("is followed by an unclosed brace", f'"{R}/hooks/x.sh" ${{CLAUDE_PLUGIN_ROOT:-${{X}}'),
                  ("is followed by an unclosed quote", f'"{R}/hooks/x.sh" "{R}/hooks/y.sh')):
    got = named(cmd)
    chk(f"when the script {what}, the first script is named", got == "hooks/x.sh", got)

h = hooks_read(f'"{R}"/bin/run "{R}/config.json"')
chk("when a partly quoted program takes a fully quoted file argument, the program is named",
    h.get("unresolved_hooks") == ["SessionStart: bin/run (the hook command runs more than the script)"], h)

for t in TEMPS:
    shutil.rmtree(t, ignore_errors=True)
print(f"test_hook_identify: {fail} failed" if fail else "test_hook_identify: all passed")
sys.exit(1 if fail else 0)
