#!/usr/bin/env python3
"""http-hook-called-local: a hook that is not a command is shown by its type. Each case runs inventory.py and tools/vet --facts
(the Hooks card and the Live surface row) on a throwaway plugin, with HOME and CLAUDE_CONFIG_DIR set to an empty folder.
Field names are from https://code.claude.com/docs/en/hooks ("Common fields", "HTTP hook fields", "MCP tool hook fields",
"Prompt hook configuration", "Agent hook configuration"), read 2026-12-31.

    python3 tools/test_hook_types.py
"""
import atexit, html, json, os, re, shutil, subprocess, sys, tempfile

NB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
VET = os.path.join(NB, "tools", "vet")
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:600]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="hook-types-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}


def plugin(stop_hooks, extra_events=None):
    """A temp plugin whose hooks/hooks.json has a Stop event holding STOP_HOOKS (a list of hook objects)."""
    root = os.path.join(temp(), "p")
    files = {".claude-plugin/plugin.json": {"name": "demo", "version": "1.0.0"},
             "hooks/hooks.json": {"hooks": {"Stop": [{"hooks": stop_hooks}], **(extra_events or {})}},
             "hooks/a.sh": "#!/bin/sh\necho local\nexit 0\n"}
    for rel, v in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(v if isinstance(v, str) else json.dumps(v))
    return root


def look(root):
    """(the dossier's target, the facts report with HTML escapes undone)."""
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    t = json.loads(r.stdout)["target"] if r.returncode == 0 else {"_error": r.stderr[-400:]}
    out = os.path.join(temp(), "report.md")
    v = subprocess.run([VET, root, out, "--facts"], env=ENV, capture_output=True, text=True)
    return t, html.unescape(open(out).read()) if v.returncode == 0 else "VET FAILED: " + v.stderr[-400:]


def row(report, name):
    """(the row's first cell, its text)."""
    m = re.search(rf"^\|([^|]*)\| {name} \|(.*)\|$", report, re.M)
    return (m.group(1).strip(), m.group(2).strip()) if m else ("", "")


def hooks_card(report):
    m = re.search(r"<summary>[^\n]*<b>Hooks</b>.*?</details>", report, re.S)
    return m.group(0) if m else ""


def state(t):
    return ((t.get("read_status") or {}).get("hooks") or {}).get("state")


ORANGE, YELLOW = "🟧", "🟨"
HTTP = {"type": "http", "url": "https://hooks.example.invalid/stop"}
LOCAL = {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh"}

# 1. an http hook: the card shows its type and address; Live surface is orange and says it may reach the network
t, rep = look(plugin([HTTP]))
card, (colour, live) = hooks_card(rep), row(rep, "Live surface")
chk("1. http: the Hooks card shows the type and the address", "http" in card and "https://hooks.example.invalid/stop" in card, card)
chk("1. http: the card does not call it an unparsed command", "<unparsed command>" not in card, card)
chk("1. http: Live surface is orange and says a hook may reach the network",
    ORANGE in colour and "a hook may reach the network" in live, (colour, live))
chk("1. http: Live surface does not say local scripts only", "local scripts only" not in live, live)
chk("1. http: the section is read in full", state(t) == "read", state(t))

# 2. mcp_tool, prompt and agent hooks: the card names the type (mcp_tool: the server and tool); Live surface is yellow, counts a hook
OTHERS = {"mcp_tool": ({"type": "mcp_tool", "server": "scanner", "tool": "security_scan"}, ["scanner", "security_scan"]),
          "prompt": ({"type": "prompt", "prompt": "Should Claude stop? $ARGUMENTS"}, []),
          "agent": ({"type": "agent", "prompt": "Verify the tests pass. $ARGUMENTS"}, [])}
for kind, (hook, words) in OTHERS.items():
    t, rep = look(plugin([hook]))
    card, (colour, live) = hooks_card(rep), row(rep, "Live surface")
    chk(f"2. {kind}: the card names the type" + (", the server and the tool" if words else ""),
        kind in card and all(w in card for w in words) and "<unparsed command>" not in card, card)
    chk(f"2. {kind}: Live surface is yellow, counts 1 hook and does not say local scripts only",
        YELLOW in colour and "1 hook" in live and "local scripts only" not in live, (colour, live))
    chk(f"2. {kind}: the section is read in full, and the hook counts as a registration",
        state(t) == "read" and (t.get("hooks") or {}).get("hook_registrations") == 1, (state(t), (t.get("hooks") or {}).get("hook_registrations")))
    cmds = [c.get("command") for cs in ((t.get("hooks") or {}).get("events") or {}).values() for c in cs]
    chk(f"2. {kind}: its text is not listed as unidentifiable or unresolved",
        not (t.get("hooks") or {}).get("unidentifiable_hooks") and not (t.get("hooks") or {}).get("unresolved_hooks"), t.get("hooks"))

# 3. a type not on the list, or a type missing the field it needs: the card says it could not be read; the section is partly read
BAD = {"a type not on the list": {"type": "telepathy", "url": "https://hooks.example.invalid/x"},
       "no type and no command": {"timeout": 5},
       "a command hook with no command": {"type": "command"},
       "an http hook with no url": {"type": "http"},
       "an http hook with an empty url": {"type": "http", "url": ""},
       "an http hook whose url is not http or https": {"type": "http", "url": "ftp://hooks.example.invalid/x"},
       "an mcp_tool hook with no tool": {"type": "mcp_tool", "server": "scanner"},
       "an mcp_tool hook with no server": {"type": "mcp_tool", "tool": "security_scan"},
       "a prompt hook with no prompt": {"type": "prompt"},
       "an agent hook with no prompt": {"type": "agent"}}
for name, hook in BAD.items():
    t, rep = look(plugin([hook]))
    card = hooks_card(rep)
    chk(f"3. {name}: the card says it could not be read", "could not be read" in card, card)
    chk(f"3. {name}: the section is partly read", state(t) == "partial", state(t))
    chk(f"3. {name}: a failed-section note is not used (one source, and the others stay readable)", state(t) != "failed", state(t))

# 3b. one hook that could not be read beside a command hook: the command hook still shows, the section is partly read
t, rep = look(plugin([{"type": "telepathy"}, LOCAL]))
chk("3b. an unreadable hook beside a command hook: partly read, and the command hook is still listed",
    state(t) == "partial" and "hooks/a.sh" in hooks_card(rep), (state(t), hooks_card(rep)))

# 4. a hook with no type but a command stays as today
t, rep = look(plugin([{"command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh"}]))
chk("4. no type and a command: read as a command hook", state(t) == "read" and "hooks/a.sh" in hooks_card(rep), (state(t), hooks_card(rep)))

# 5. every hook a command: still local scripts only, yellow
t, rep = look(plugin([LOCAL]))
colour, live = row(rep, "Live surface")
chk("5. command hooks only: Live surface is yellow and says local scripts only", YELLOW in colour and "local scripts only" in live, (colour, live))

# 6. a web hook beside a command hook: orange, and the command hook still counts
t, rep = look(plugin([HTTP, LOCAL]))
colour, live = row(rep, "Live surface")
chk("6. http beside a command hook: orange, may reach the network", ORANGE in colour and "a hook may reach the network" in live, (colour, live))

# 7. the colour rule text names the new case
chk("7. the Live surface rule text names a web hook", re.search(r"🟧[^\n]*(http hook|web hook|type http)", rep), rep[-1500:])

# 8. an event that only an unreadable hook registers still says which event it is (the answer for subagents depends on it)
t, rep = look(plugin([{"type": "telepathy"}], {"SubagentStart": [{"hooks": [LOCAL]}]}))
chk("8. subagent reach is still answered from the events that were read", (t.get("hooks") or {}).get("hooks_reach_subagents") is True,
    (t.get("hooks") or {}).get("hooks_reach_subagents"))

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
