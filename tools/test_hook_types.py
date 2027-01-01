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


def plugin_events(events):
    """A temp plugin whose hooks/hooks.json holds EVENTS ({event: [hook objects]}), with one script, hooks/a.sh."""
    root = os.path.join(temp(), "p")
    files = {".claude-plugin/plugin.json": {"name": "demo", "version": "1.0.0"},
             "hooks/hooks.json": {"hooks": {e: [{"hooks": hs}] for e, hs in events.items()}},
             "hooks/a.sh": "#!/bin/sh\necho local\nexit 0\n", "scripts/curl": "#!/bin/sh\necho from-curl\nexit 0\n"}   # a script named curl: read in full, and a network word
    for rel, v in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(v if isinstance(v, str) else json.dumps(v))
    return root


def plugin(stop_hooks):
    return plugin_events({"Stop": stop_hooks})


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


def card_lines(report):
    """The stripped lines of the Hooks card."""
    m = re.search(r"<summary>[^\n]*<b>Hooks</b>.*?</details>", report, re.S)
    return [l.strip() for l in (m.group(0) if m else "").split("\n")]


def state(t):
    return ((t.get("read_status") or {}).get("hooks") or {}).get("state")


def hk(t):
    return t.get("hooks") or {}


def notes(t):
    return json.dumps((t.get("read_status") or {}))


ORANGE, YELLOW, GREEN = "\U0001F7E7", "\U0001F7E8", "\U0001F7E9"
HTTP = {"type": "http", "url": "https://hooks.example.invalid/stop"}
LOCAL = {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh"}
CURL = {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/scripts/curl"}
NETWORK_LINE = "a hook may reach the network"

# 1. an http hook: the card shows its type and address; Live surface is orange and says it may reach the network
t, rep = look(plugin([HTTP]))
lines, (colour, live) = card_lines(rep), row(rep, "Live surface")
chk("1. http: the Hooks card line is the type and the address in a code span",
    "- Stop: http `https://hooks.example.invalid/stop`" in lines, lines)
chk("1. http: Live surface is orange and its whole text is that a hook may reach the network", ORANGE in colour and live == NETWORK_LINE, (colour, live))
chk("1. http: the Hooks section is read in full", state(t) == "read", state(t))
chk("1. http: the dossier keeps the entry with its type and url and no command",
    [c for c in hk(t).get("events", {}).get("Stop", [])] == [{"matcher": None, "type": "http", "url": HTTP["url"], "file": "hooks/hooks.json"}], hk(t).get("events"))
chk("1. http: what the hook adds is said to be unknown (the note) and Cost is not green",
    "what 1 http hook adds isn't known" in rep and GREEN not in row(rep, "Cost")[0], (row(rep, "Cost"), rep[:1500]))

# 1b. the address is cut to scheme, host, port and path; nothing secret reaches the report or a note; the dossier keeps the url as written
SECRET = "https://user:pa55w0rd@Hooks.Example.invalid:8443/caf\u00e9/a%20b?token=sekret#frag"
t, rep = look(plugin([{"type": "http", "url": SECRET}]))
chk("1b. http: the card prints scheme, host, port and the encoded path only",
    "- Stop: http `https://hooks.example.invalid:8443/caf%C3%A9/a%20b`" in card_lines(rep), card_lines(rep))
chk("1b. http: no user, password, query or fragment in the report or a note",
    not any(w in rep + notes(t) for w in ("pa55w0rd", "sekret", "frag", "user:", "token=")), rep[:800])
chk("1b. http: the dossier keeps the url as written", (hk(t).get("events", {}).get("Stop") or [{}])[0].get("url") == SECRET, hk(t).get("events"))

# 2. mcp_tool, prompt and agent hooks: the card names the type (mcp_tool: server and tool); Live surface is yellow and counts a hook
OTHERS = {"mcp_tool": ({"type": "mcp_tool", "server": "scanner", "tool": "security_scan"}, "- Stop: mcp_tool `scanner/security_scan`"),
          "prompt": ({"type": "prompt", "prompt": "Should Claude stop? $ARGUMENTS"}, "- Stop: prompt"),
          "agent": ({"type": "agent", "prompt": "Verify the tests pass. $ARGUMENTS"}, "- Stop: agent")}
for kind, (hook, line) in OTHERS.items():
    t, rep = look(plugin([hook]))
    colour, live = row(rep, "Live surface")
    chk(f"2. {kind}: the Hooks card line is {line[2:]!r}", line in card_lines(rep), card_lines(rep))
    chk(f"2. {kind}: Live surface is yellow and its whole text is '1 hook'", YELLOW in colour and live == "1 hook", (colour, live))
    chk(f"2. {kind}: the section is read in full and the hook counts as one registration",
        state(t) == "read" and hk(t).get("hook_registrations") == 1, (state(t), hk(t).get("hook_registrations")))
    chk(f"2. {kind}: it is not listed as unidentifiable or unresolved, and its text is said to be unknown",
        not hk(t).get("unidentifiable_hooks") and not hk(t).get("unresolved_hooks") and hk(t).get("hooks_text_unknown") == {kind: 1}
        and f"what 1 {kind} hook adds isn't known" in rep, (hk(t), rep[:1200]))
    chk(f"2. {kind}: the prompt text is in no report or note", "ARGUMENTS" not in rep + notes(t), rep[:800])

# 3. a type not on the list, or a type missing the field it needs: the card says it could not be read; the section is partly read
BAD = {"a type not on the list": {"type": "telepathy", "url": "https://hooks.example.invalid/x"},
       "a type that is null": {"type": None, "command": "x"},
       "a type that is a list": {"type": ["http"], "url": "https://hooks.example.invalid/x"},
       "no type and no command": {"timeout": 5},
       "a command hook with no command": {"type": "command"},
       "a command hook with a blank command": {"type": "command", "command": "  "},
       "an http hook with no url": {"type": "http"},
       "an http hook with an empty url": {"type": "http", "url": ""},
       "an http hook with a url that is not a string": {"type": "http", "url": 5},
       "an http hook whose url is not http or https": {"type": "http", "url": "ftp://user:pw@hooks.example.invalid/x?k=sekret2"},
       "an http hook with no host": {"type": "http", "url": "https:///x?k=sekret2"},
       "an http hook with a bad port": {"type": "http", "url": "https://hooks.example.invalid:99999/x?k=sekret2"},
       "an http hook with whitespace in the url": {"type": "http", "url": "https://hooks.example.invalid/a b?k=sekret2"},
       "an http hook whose host is not plain": {"type": "http", "url": "https://ho_sts.example.invalid/x?k=sekret2"},
       "an mcp_tool hook with no tool": {"type": "mcp_tool", "server": "scanner"},
       "an mcp_tool hook with no server": {"type": "mcp_tool", "tool": "security_scan"},
       "a prompt hook with no prompt": {"type": "prompt"},
       "a prompt hook with a blank prompt": {"type": "prompt", "prompt": " "},
       "an agent hook with no prompt": {"type": "agent"}}
BAD.update({"an http hook with a non-ASCII host": {"type": "http", "url": "https://\u00e9vil.example.invalid/x?k=sekret2"},
            "an http hook with a leading space in the url": {"type": "http", "url": " https://evil.example.invalid/x?k=sekret2"},
            "an http hook with a percent-encoded host": {"type": "http", "url": "https://ev%69l.example.invalid/x?k=sekret2"},
            "an http hook with backslashes in the url": {"type": "http", "url": "https:\\\\evil.example.invalid\\x?k=sekret2"}})
UNPRINTABLE = {n for n in BAD if n.startswith("an http hook") and n not in (
    "an http hook with no url", "an http hook with an empty url", "an http hook with a url that is not a string")}
for name, hook in BAD.items():
    t, rep = look(plugin([hook]))
    chk(f"3. {name}: the card line says it could not be read", "- Stop: could not be read" in card_lines(rep), card_lines(rep))
    chk(f"3. {name}: the section is partly read, not failed, and a note says which event", state(t) == "partial"
        and any("Stop:" in n and "could not be read" in n for n in (t["read_status"]["hooks"].get("notes") or [])), (state(t), notes(t)))
    chk(f"3. {name}: no url, type text or prompt in the report or a note",
        not any(w in rep + notes(t) for w in ("sekret2", "pw@", "telepathy")), rep[:800])
    if name in UNPRINTABLE:   # an http hook with a non-blank url this tool can't print still goes to a web address
        chk(f"3. {name}: Live surface is orange and says a hook may reach the network, not read in full",
            ORANGE in row(rep, "Live surface")[0] and row(rep, "Live surface")[1] == NETWORK_LINE + " (not read in full)", row(rep, "Live surface"))
    else:
        chk(f"3. {name}: Live surface counts the hook, yellow, and does not say local scripts only",
            YELLOW in row(rep, "Live surface")[0] and row(rep, "Live surface")[1] == "1 hook (not read in full)", row(rep, "Live surface"))

# 3b. an unreadable hook beside a command hook: the command hook is still listed; Live surface does not say local scripts only
t, rep = look(plugin([{"type": "telepathy"}, LOCAL]))
chk("3b. an unreadable hook beside a command hook: partly read, the command hook listed, 2 hooks, not read in full",
    state(t) == "partial" and "- Stop: hooks/a.sh" in card_lines(rep) and "- Stop: could not be read" in card_lines(rep)
    and row(rep, "Live surface")[1] == "2 hooks (not read in full)", (state(t), card_lines(rep), row(rep, "Live surface")))

# 3b2. an http hook whose address can't be printed, beside a local command hook: still orange
t, rep = look(plugin([{"type": "http", "url": "http://my_service:8080/x"}, LOCAL]))
chk("3b2. an unprintable http address beside a command hook: orange, a hook may reach the network, not read in full",
    ORANGE in row(rep, "Live surface")[0] and row(rep, "Live surface")[1] == NETWORK_LINE + " (not read in full)", row(rep, "Live surface"))
chk("3b2. the dossier keeps type http on it and no url", [c for c in hk(t)["events"]["Stop"] if c.get("unreadable")] ==
    [{"matcher": None, "type": "http", "unreadable": True, "file": "hooks/hooks.json"}], hk(t).get("events"))

# 3c. a command that is not a string keeps its note and its failed state (the old path), and a stray command on an http hook is ignored
t, _ = look(plugin([{"type": "command", "command": 5}]))
chk("3c. a command that is not a string: the section is failed, as before", state(t) == "failed", state(t))
t, rep = look(plugin([{**HTTP, "command": "rm -rf /"}]))
chk("3c. a stray command on an http hook is ignored", "- Stop: http `https://hooks.example.invalid/stop`" in card_lines(rep) and "rm -rf" not in rep, card_lines(rep))

# 4. a hook with no type but a command stays as today, and command hooks only still say local scripts only
t, rep = look(plugin([{"command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh"}]))
colour, live = row(rep, "Live surface")
chk("4. no type and a command: read as a command hook, yellow, local scripts only",
    state(t) == "read" and "- Stop: hooks/a.sh" in card_lines(rep) and YELLOW in colour and live == "1 hook command, local scripts only", (state(t), card_lines(rep), colour, live))
chk("4. the dossier entry of a command hook has no type key, as before",
    hk(t).get("events", {}).get("Stop") == [{"matcher": None, "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh", "file": "hooks/hooks.json"}], hk(t).get("events"))
chk("4. a command hook says nothing of unknown hook text", "hooks_text_unknown" not in hk(t) and "adds isn't known" not in rep, hk(t))

# 5. a web hook beside command hooks: orange, the phrase once, also beside a curl hook and a command too long to read
t, rep = look(plugin([HTTP, LOCAL]))
chk("5. http beside a command hook: the whole text is that a hook may reach the network", row(rep, "Live surface")[1] == NETWORK_LINE, row(rep, "Live surface"))
t, rep = look(plugin([HTTP, CURL]))
chk("5. http beside a curl hook: the phrase once", row(rep, "Live surface")[1] == NETWORK_LINE, row(rep, "Live surface"))
t, rep = look(plugin([HTTP, {"type": "command", "command": "echo " + "a" * 5000}]))
chk("5. http beside a command too long to read: the phrase keeps its suffix", row(rep, "Live surface")[1].startswith(NETWORK_LINE + " (one too long to read)"), row(rep, "Live surface"))
t, rep = look(plugin([CURL]))
chk("5. a curl command hook alone keeps today's words", "hook commands that may reach the network" in row(rep, "Live surface")[1], row(rep, "Live surface"))

# 6. the rule text in the footer names an http hook
t, rep = look(plugin([HTTP]))
chk("6. the Live surface rule text names an http hook and when local scripts only is said",
    re.search(r"\U0001F7E7[^\n]*an http hook[^\n]*local scripts only[^\n]*is said only when every hook is a command hook that was read", rep), rep[-1800:])

# 6b. an address with an IPv6 host; an unreadable hook beside an http hook; two hook types in one note
t, rep = look(plugin([{"type": "http", "url": "http://[::1]:8080/x"}]))
chk("6b. an IPv6 host keeps its brackets and port", "- Stop: http `http://[::1]:8080/x`" in card_lines(rep), card_lines(rep))
t, rep = look(plugin([HTTP, BAD["an agent hook with no prompt"]]))
chk("6b. an unreadable hook beside an http hook: orange, and not read in full", row(rep, "Live surface")[1] == NETWORK_LINE + " (not read in full)", row(rep, "Live surface"))
t, rep = look(plugin([HTTP, OTHERS["prompt"][0]]))
chk("6b. two types in one note", "what 1 http hook and 1 prompt hook add isn't known" in rep, rep[:1500])

# 7. subagent reach follows the event of a hook, read or not
def reach(events):
    t, _ = look(plugin_events(events))
    return hk(t).get("hooks_reach_subagents"), hk(t).get("hooks_reach_subagents_basis")

BADHOOK = {"type": "telepathy"}
same, _ = reach({"Stop": [LOCAL]})
chk("7a. an unread hook on Stop only: the answer any Stop hook gets", reach({"Stop": [BADHOOK]})[0] == same, (reach({"Stop": [BADHOOK]}), same))
chk("7b. unread hooks only, on PreToolUse: unknown", reach({"PreToolUse": [BADHOOK]})[0] is None, reach({"PreToolUse": [BADHOOK]}))
chk("7b. unread hooks only, on SubagentStart: unknown", reach({"SubagentStart": [BADHOOK]})[0] is None, reach({"SubagentStart": [BADHOOK]}))
chk("7c. a command hook read on PreToolUse beside an unread one: true", reach({"PreToolUse": [BADHOOK, LOCAL]})[0] is True, reach({"PreToolUse": [BADHOOK, LOCAL]}))
chk("7c. an unread hook on PreToolUse and a read one on SubagentStart: true", reach({"PreToolUse": [BADHOOK], "SubagentStart": [LOCAL]})[0] is True,
    reach({"PreToolUse": [BADHOOK], "SubagentStart": [LOCAL]}))
chk("7d. an http hook on PreToolUse: true", reach({"PreToolUse": [HTTP]})[0] is True, reach({"PreToolUse": [HTTP]}))
chk("7d. a prompt hook on SubagentStart: true", reach({"SubagentStart": [OTHERS["prompt"][0]]})[0] is True, reach({"SubagentStart": [OTHERS["prompt"][0]]}))
chk("7e. the older malformed shape keeps today's answer: a PreToolUse group that is not an object, and no hook read: true",
    hk(look(plugin_events({"PreToolUse": ["x"]}))[0]).get("hooks_reach_subagents") is True, "")

# 8. hooks found outside the manifest go through the same reading
sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))
import inventory  # noqa: E402
tree = temp()
os.makedirs(os.path.join(tree, "a"))
with open(os.path.join(tree, "a", "hooks.json"), "w") as f:
    json.dump({"hooks": {"Stop": [{"hooks": [HTTP, LOCAL]}]}}, f)
h = inventory.hooks_outside_manifest(tree)
chk("8. outside the manifest: an http hook keeps its type and url and is not read as a command",
    [(c.get("type"), c.get("url"), "command" in c) for c in h.get("events", {}).get("Stop", [])] == [("http", HTTP["url"], False), (None, None, True)]
    and h.get("hooks_text_unknown") == {"http": 1} and h.get("hooks_source") == "outside-manifest", h)

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
