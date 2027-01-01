#!/usr/bin/env python3
"""command-agent-paths: the command and agent files Claude Code loads are read and reported: in subfolders at any depth, named by plugin.json's
`commands` (a path, a list, a map with source or content) and `agents` (a path or a list), and a part that cannot be reached is named, and keeps
the rows it could have changed off green.

    python3 tools/test_command_agent_paths.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
VET = os.path.join(HERE, "vet")
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []
GREEN, YELLOW, ORANGE, RED = "🟩", "🟨", "🟧", "🟥"


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:600]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="cmd-agent-paths-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}


def plugin(files, manifest=None, links=None):
    """A plugin folder. `manifest` is plugin.json's content (None: no plugin.json); `links` maps a link's path to its target (relative to the plugin)."""
    root = os.path.join(temp(), "p")
    os.makedirs(root)
    if manifest is not False:
        files = {".claude-plugin/plugin.json": json.dumps({"name": "demo", "version": "1.0.0", **(manifest or {})}), **files}
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    for rel, target in (links or {}).items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        os.symlink(target, os.path.join(root, rel))
    return root


ROOT = hasattr(os, "geteuid") and os.geteuid() == 0   # root lists a folder whatever its mode, so a case that needs one it cannot list is skipped


def dossier(root):
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    return json.loads(r.stdout)["target"] if r.returncode == 0 else {"_error": r.stderr[-500:]}


def report(root):
    out = os.path.join(temp(), "report.md")
    v = subprocess.run([VET, root, out, "--facts"], env=ENV, capture_output=True, text=True)
    return open(out, encoding="utf-8").read() if v.returncode == 0 else "VET FAILED: " + v.stderr[-500:]


def row(rep, name):
    m = re.search(r"\|\s*(\S+)\s*\|\s*" + re.escape(name) + r"\s*\|\s*(.*?)\s*\|\s*$", rep, re.M)
    return (m.group(1), m.group(2)) if m else ("MISSING", "no row " + name)


def notgreen(*colours):
    """Every colour is a real one, and none is green: a missing row is not 'not green'."""
    return all(c in (YELLOW, ORANGE, RED) for c in colours)


def paths(t, section):
    return sorted(i.get("path") if not i.get("inline") else f"plugin.json:{i.get('name')}" for i in t.get(section) or [])


def md(body="Do it.", fm="description: d\n"):
    return f"---\n{fm}---\n{body}\n"


def notes_of(t, section):
    r = t.get("read_status") or {}
    s = r.get(section)
    return [str(n) for n in (s.get("notes") if isinstance(s, dict) else []) or []]


def gaps_of(t):
    return sorted((g.get("file"), g.get("why")) for g in (t.get("skill_run") or {}).get("gaps", []))


def tools_of(t):
    return sorted((a.get("file"), tuple(a.get("values"))) for a in (t.get("skill_run") or {}).get("allowed_tools", []))


def cmds_of(t):
    return sorted((c.get("file"), c.get("command")) for c in (t.get("skill_run") or {}).get("commands", []))


# 1. plugin.json's keys: each form is read; the default folder the key replaces is not counted
t = dossier(plugin({"x/a.md": md(), "x/b.md": md(), "other/c.md": md(), "commands/d.md": md()}, {"commands": "./x/a.md"}))
chk("1. commands: one file path is read, the default folder is not", paths(t, "commands") == ["x/a.md"], paths(t, "commands"))
t = dossier(plugin({"x/a.md": md(), "x/b.md": md(), "commands/d.md": md()}, {"commands": ["./x/a.md", "./x/b.md"]}))
chk("1. commands: a list of files", paths(t, "commands") == ["x/a.md", "x/b.md"], paths(t, "commands"))
t = dossier(plugin({"x/a.md": md(), "x/s/b.md": md(), "commands/d.md": md()}, {"commands": "./x"}))
chk("1. commands: a folder is read with its subfolders", paths(t, "commands") == ["x/a.md", "x/s/b.md"], paths(t, "commands"))
t = dossier(plugin({"x/a.md": md(), "commands/d.md": md()}, {"commands": {"go": {"source": "./x/a.md", "description": "d"}}}))
chk("1. commands: a map entry with source reads that file", paths(t, "commands") == ["x/a.md"], paths(t, "commands"))
t = dossier(plugin({"commands/d.md": md()}, {"commands": {"go": {"content": "Inline text.", "description": "d"}}}))
chk("1. commands: an inline command is an item named by its command name, shown as plugin.json", paths(t, "commands") == ["plugin.json:go"], paths(t, "commands"))
t = dossier(plugin({"x/a.md": md(), "x/b.md": md(), "agents/d.md": md()}, {"agents": ["./x/a.md", "./x/b.md"]}))
chk("1. agents: a list of files, the default folder is not counted", paths(t, "agents") == ["x/a.md", "x/b.md"], paths(t, "agents"))
t = dossier(plugin({"x/a.md": md(), "agents/d.md": md()}, {"agents": "./x/a.md"}))
chk("1. agents: one file path", paths(t, "agents") == ["x/a.md"], paths(t, "agents"))
t = dossier(plugin({"x/a.md": md(), "commands/d.md": md()}, {"commands": "./x/a.md"}))
chk("1. a key that names nothing in the default folder: one line says the folder is there and not loaded",
    [i for i in t.get("commands_info") or [] if i.get("section") == "commands" and "not loaded" in i.get("text", "")], t.get("commands_info"))
t = dossier(plugin({"commands/d.md": md()}, {"commands": "./commands/d.md"}))
chk("1. a key naming a file in the default folder gives no 'not loaded' line", not [i for i in t.get("commands_info") or [] if "not loaded" in i.get("text", "")], t.get("commands_info"))
for empty in ([], {}, "", None):
    t = dossier(plugin({"commands/d.md": md()}, {"commands": empty}))
    chk(f"1. an empty commands key ({empty!r}) reads the default folder and says the key is empty",
        paths(t, "commands") == ["commands/d.md"] and any("empty" in i.get("text", "") for i in t.get("commands_info") or []), (paths(t, "commands"), t.get("commands_info")))
t = dossier(plugin({"commands/d.md": md()}, {"commands": []}))
chk("1. the empty-key line is not a read note (no section turns partial for it)", notes_of(t, "commands") == [], notes_of(t, "commands"))

# 2. subfolders, with no plugin.json, in folders with third-party names, in a folder another plugin lists
t = dossier(plugin({"commands/db/migrate.md": md(), "commands/db/x/y.md": md(), "agents/team/lead.md": md()}))
chk("2. subfolders of commands/ and agents/ are read, with their paths", paths(t, "commands") == ["commands/db/migrate.md", "commands/db/x/y.md"] and paths(t, "agents") == ["agents/team/lead.md"], (paths(t, "commands"), paths(t, "agents")))
t = dossier(plugin({"commands/db/migrate.md": md(), "agents/team/lead.md": md()}, False))
chk("2. with no plugin.json, subfolders are read too", paths(t, "commands") == ["commands/db/migrate.md"] and paths(t, "agents") == ["agents/team/lead.md"], (paths(t, "commands"), paths(t, "agents")))
t = dossier(plugin({"commands/vendor/a.md": md(), "commands/node_modules/b.md": md(), "commands/.git/c.md": md(), "agents/vendor/d.md": md()}))
chk("2. folders named vendor, node_modules or .git are read", paths(t, "commands") == ["commands/.git/c.md", "commands/node_modules/b.md", "commands/vendor/a.md"] and paths(t, "agents") == ["agents/vendor/d.md"], (paths(t, "commands"), paths(t, "agents")))
t = dossier(plugin({"commands/sub/a.md": md(), "other/README.md": "o", ".claude-plugin/marketplace.json": json.dumps({"name": "m", "plugins": [{"name": "inner", "source": "./commands/sub"}, {"name": "o", "source": "./other"}]})}))
chk("2. a folder another plugin in the marketplace lists is read", paths(t, "commands") == ["commands/sub/a.md"], paths(t, "commands"))
t = dossier(plugin({"commands/A.MD": md(), "commands/B.Md": md(), "commands/c.txt": md(), "agents/D.MD": md(), "agents/e.json": "{}"}))
chk("2. a .md name in any letter case is read, other files are passed over without a note", paths(t, "commands") == ["commands/A.MD", "commands/B.Md"] and paths(t, "agents") == ["agents/D.MD"] and notes_of(t, "commands") == [] and notes_of(t, "agents") == [], (paths(t, "commands"), paths(t, "agents"), notes_of(t, "commands")))
t = dossier(plugin({"commands/a.toml": 'description = "d"\nprompt = "p"\n', "commands/sub/b.toml": 'prompt = "p"\n', "x/c.toml": 'prompt = "p"\n'}, {"commands": "./commands/"}))
chk("2. .toml commands are read at the top of commands/ only, also when the key names ./commands/", paths(t, "commands") == ["commands/a.toml"], paths(t, "commands"))

# 3. what a command says as it loads is judged as for a file in commands/
t = dossier(plugin({}, {"commands": {"one": {"content": md("!`echo one`")}, "two": {"content": md("!`echo two`")}}}))
chk("3. two inline commands each keep their own load-time command, told apart by name", sorted(c[1] for c in cmds_of(t)) == ["echo one", "echo two"] and len({c[0] for c in cmds_of(t)}) == 2
    and all("plugin.json" in c[0] for c in cmds_of(t)), cmds_of(t))
t = dossier(plugin({"x/a.md": md("x", "description: d\nallowed-tools: Read\n")}, {"commands": {"a": {"source": "./x/a.md", "allowedTools": ["Bash(ls:*)"]}, "b": {"source": "./x/a.md", "allowedTools": ["Write"]}}}))
vals = sorted(v for f, vs in tools_of(t) for v in vs)
chk("3. one file named by two entries with different allowedTools: every value is judged, the file is listed once", vals == ["Bash(ls:*)", "Read", "Write"] and paths(t, "commands") == ["x/a.md"], (tools_of(t), paths(t, "commands")))
t = dossier(plugin({}, {"commands": {"a": {"content": "Inline.", "allowedTools": ["Bash(curl:*)"]}}}))
chk("3. allowedTools in the map is an allowed-tools value of that command", any("Bash(curl:*)" in vs for f, vs in tools_of(t)), tools_of(t))
t = dossier(plugin({"commands/s/c.md": md("!`echo deep`", "description: d\nallowed-tools: Write\n")}))
chk("3. a command in a subfolder: its load-time command and allowed-tools are found", cmds_of(t) == [("commands/s/c.md", "echo deep")] and tools_of(t) == [("commands/s/c.md", ("Write",))], (cmds_of(t), tools_of(t)))
t = dossier(plugin({}, {"commands": {"a": {"content": "Hidden\u200bhere."}}}))
chk("3. hidden text in an inline command is found", (t.get("hidden_text") or {}).get("total") == 1, t.get("hidden_text"))
t = dossier(plugin({}, {"commands": {"a": {"content": "x", "description": "bad\u200bword", "argumentHint": "[a\u200b]"}}}))
chk("3. hidden text in a map entry's description and argumentHint is found", (t.get("hidden_text") or {}).get("total") == 2, t.get("hidden_text"))
t = dossier(plugin({}, {"commands": {"a": {"content": "x\u200b"}, "b": {"content": "y\u200b"}}}))
chk("3. two inline commands with hidden text are two places", (t.get("hidden_text") or {}).get("total") == 2, t.get("hidden_text"))
t = dossier(plugin({"x/a.md": md("y")}, {"commands": {"a": {"source": "./x/a.md", "allowedTools": "Read", "model": "x", "other": 1}}}))
chk("3. a wrong allowedTools is a gap, the command is still read; model and unknown fields are ignored", paths(t, "commands") == ["x/a.md"] and notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
t = dossier(plugin({"x/a.md": md("y")}, {"commands": {"a": {"source": "./x/a.md", "model": "x", "other": 1}}}))
chk("3. model and unknown fields alone are not a bad shape", notes_of(t, "commands") == [], notes_of(t, "commands"))

# 4. gaps: named, and the rows they could have changed are not green
BAD_COMMANDS = {
    "missing file": {"commands": "./nope.md"},
    "leaves the plugin": {"commands": "../x.md"},
    "no ./": {"commands": "x/a.md"},
    "both source and content": {"commands": {"a": {"source": "./x/a.md", "content": "c"}}},
    "neither source nor content": {"commands": {"a": {"description": "d"}}},
    "source is not .md": {"commands": {"a": {"source": "./x/t.txt"}}},
    "a file that is not .md": {"commands": "./x/t.txt"},
    "an entry of a wrong type": {"commands": [7]},
}
BAD_AGENTS = {
    "missing file": {"agents": "./nope.md"},
    "leaves the plugin": {"agents": "../x.md"},
    "no ./": {"agents": "x/a.md"},
    "a folder": {"agents": "./x"},
    "a file that is not .md": {"agents": "./x/t.txt"},
    "an entry of a wrong type": {"agents": [7]},
}
FILES = {"x/a.md": md(), "x/t.txt": "t"}
for label, manifest in BAD_COMMANDS.items():
    root = plugin(FILES, manifest)
    t, rep = dossier(root), report(root)
    live, cost, done = row(rep, "Live surface"), row(rep, "Cost"), row(rep, "Read completeness")
    chk(f"4. commands, {label}: named, Live surface, Cost and Read completeness are not green",
        notes_of(t, "commands") and notgreen(live[0], cost[0], done[0]) and "(not read in full)" in live[1], (notes_of(t, "commands"), live, cost, done))
    chk(f"4. commands, {label}: Reach and Leaves state unchanged", row(rep, "Reach")[0] == GREEN and row(rep, "Leaves state")[0] == GREEN, (row(rep, "Reach"), row(rep, "Leaves state")))
for label, manifest in BAD_AGENTS.items():
    root = plugin(FILES, manifest)
    t, rep = dossier(root), report(root)
    cost, done = row(rep, "Cost"), row(rep, "Read completeness")
    chk(f"4. agents, {label}: named, Cost and Read completeness are not green", notes_of(t, "agents") and notgreen(cost[0], done[0]), (notes_of(t, "agents"), cost, done))
root = plugin({"commands/a.md": md()}, None, {"commands/sub": "/nonexistent-folder"})
t = dossier(root)
chk("4. a command folder that is a link to nowhere is named", notes_of(t, "commands"), notes_of(t, "commands"))
root = plugin({"real/b.md": md()}, None, {"commands/out": "../../../../../../etc"})
t = dossier(root)
chk("4. a subfolder that is a link out of the plugin is one gap and not walked", notes_of(t, "commands") and not any("etc" in p for p in paths(t, "commands")), (notes_of(t, "commands"), paths(t, "commands")))
root = plugin({"real/b.md": md()}, None, {"commands/inside": "../real"})
t = dossier(root)
chk("4. a subfolder that is a link, even one leading inside the plugin, is a gap and is not followed", notes_of(t, "commands") and not any("b.md" in p for p in paths(t, "commands")), (notes_of(t, "commands"), paths(t, "commands")))
root = plugin({"real/b.md": md()}, {"commands": "./linked"}, {"linked": "real"})
t = dossier(root)
chk("4. a folder the commands key names may itself be a link that stays inside", any(p.endswith("b.md") for p in paths(t, "commands")) and not notes_of(t, "commands"), (notes_of(t, "commands"), paths(t, "commands")))
root = plugin({"store/c.md": md()}, None, {"commands": "store"})
t = dossier(root)
chk("4. a default commands/ folder that is a link leading inside is followed", len(paths(t, "commands")) == 1 and not notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
root = plugin({}, None, {"commands": "/nonexistent-folder"})
t = dossier(root)
chk("4. a default commands/ folder that is a link to nowhere is one gap", len(notes_of(t, "commands")) == 1, notes_of(t, "commands"))
deep = "/".join(["d"] * 9)
t = dossier(plugin({"commands/" + "/".join(["d"] * 5) + "/ok.md": md()}))
chk("4. a command five folders down is read (the search goes six folders from the plugin's root)", paths(t, "commands") == ["commands/" + "/".join(["d"] * 5) + "/ok.md"] and not notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
t = dossier(plugin({"commands/" + "/".join(["d"] * 6) + "/no.md": md()}))
chk("4. a command six folders down is not read, and is named", paths(t, "commands") == [] and notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
t = dossier(plugin({f"commands/{deep}/z.md": md()}))
chk("4. a folder deeper than the search goes is a gap", notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
root = plugin({"commands/a.md": md()}, None)
os.chmod(os.path.join(root, "commands"), 0)
try:
    t = dossier(root)
finally:
    os.chmod(os.path.join(root, "commands"), 0o755)
chk("4. a folder that cannot be listed is a gap", ROOT or notes_of(t, "commands"), notes_of(t, "commands"))
t = dossier(plugin({}, {"commands": {"a": {"content": "x", "allowedTools": "Read"}}}))
chk("4. a gap of any of these kinds does not need a file to have been read: Read completeness is still not green",
    notes_of(t, "commands"), notes_of(t, "commands"))
root = plugin({"commands/s/c.md": md()}, {"commands": "./nope"})
rep = report(root)
chk("4. a gap in commands is in skill_run's gaps (so Live surface sees it)", gaps_of(dossier(root)) != [], gaps_of(dossier(root)))

# 5. a plugin with none of these: the report is as today
root = plugin({"commands/a.md": md("plain"), "agents/b.md": md("plain")})
t, rep = dossier(root), report(root)
chk("5. an ordinary plugin: no commands_info, no read notes, Live surface, Cost and Read completeness green",
    not t.get("commands_info") and not notes_of(t, "commands") and not notes_of(t, "agents") and row(rep, "Live surface")[0] == GREEN
    and row(rep, "Cost")[0] == GREEN and row(rep, "Read completeness")[0] == GREEN, (t.get("commands_info"), row(rep, "Live surface"), row(rep, "Cost")))

# 6. the reviewer's points
t = dossier(plugin({"commands/a.md": md(), "commands/s/b.md": md(), "commands/t.toml": 'prompt = "p"\n', "x/u.toml": 'prompt = "p"\n', "x/v.md": md()}, {"commands": "./"}))
chk("6.1 commands './' walks the whole plugin: the default folder is read through it, with no 'not loaded' line, and .toml counts only at the top of commands/",
    "commands/a.md" in paths(t, "commands") and "commands/s/b.md" in paths(t, "commands") and "x/v.md" in paths(t, "commands") and "commands/t.toml" in paths(t, "commands")
    and "x/u.toml" not in paths(t, "commands") and not [i for i in t.get("commands_info") or [] if "not loaded" in i.get("text", "")], (paths(t, "commands"), t.get("commands_info")))
t = dossier(plugin({"commands/x.md/inner.md": md()}))
chk("6.2 a folder named x.md keeps today's note, and the files inside it are read", paths(t, "commands") == ["commands/x.md/inner.md"] and notes_of(t, "commands"), (paths(t, "commands"), notes_of(t, "commands")))
root = plugin({"commands/a.md": md(), "commands/locked/b.md": md()})
os.chmod(os.path.join(root, "commands", "locked"), 0)
try:
    t = dossier(root)
finally:
    os.chmod(os.path.join(root, "commands", "locked"), 0o755)
chk("6.3 a subfolder that cannot be listed is named, and sets the command gap", ROOT or (notes_of(t, "commands") and gaps_of(t)), (notes_of(t, "commands"), gaps_of(t)))
t = dossier(plugin({}, {"commands": {"a": {"content": "x" * 250000}}}))
it = [i for i in t.get("commands") or []]
chk("6.4 inline content gets the file size limit, and a cut is marked as for a file", len(it) == 1 and len(it[0].get("text") or "") == 200000 and it[0].get("truncated"), [(len(i.get("text") or ""), i.get("truncated")) for i in it])
t = dossier(plugin({}, {"commands": {"a": {"content": "x", "allowedTools": ["Read, Bash(*)"]}}}))
chk("6.5 allowedTools strings are split as a list in a file is: 'Read, Bash(*)' is two tools", sorted(v for f, vs in tools_of(t) for v in vs) == ["Bash(*)", "Read"], tools_of(t))
t = dossier(plugin({}, {"commands": {"a": {"content": "x", "allowedTools": []}}}))
chk("6.5 an empty allowedTools list names nothing and is no gap", notes_of(t, "commands") == [] and tools_of(t) == [], (notes_of(t, "commands"), tools_of(t)))
t = dossier(plugin({"x/a.md": md()}, {"commands": {"a": {"source": "./x/a.md", "description": "d\u200be"}}}))
chk("6.6 an entry with a source and hidden text in its description is named by plugin.json and the command's name, not by the file",
    [p["file"] for p in (t.get("hidden_text") or {}).get("places", [])] == ["plugin.json (command a)"], t.get("hidden_text"))
t = dossier(plugin({}, {"commands": {"a": {"content": "c\u200b", "description": "d\u200b", "argumentHint": "h\u200b"}}}))
chk("6.6 content, description and argumentHint of one entry are three texts: all three are counted", (t.get("hidden_text") or {}).get("total") == 3, t.get("hidden_text"))
nasty = "a\nb|c`d"
root = plugin({f"plugin.json (command {nasty})": md("!`echo disk`", "description: d\nallowed-tools: Edit\n")}, {"commands": {nasty: {"content": "!`echo z`"}}})
t, rep = dossier(root), report(root)
chk("6.7 an inline command whose name holds a newline, a | and a backtick: the report's table still has its rows, and the name is escaped", "VET FAILED" not in rep and row(rep, "Live surface")[0] != "" and "a\nb" not in rep, rep[:300])
chk("6.7 a real file named as the inline command's label is not read for it: the command is its own content", [c["command"] for c in (t.get("skill_run") or {}).get("commands", [])] == ["echo z"] and not tools_of(t), ((t.get("skill_run") or {}), tools_of(t)))
for label, m in (("a list entry that is not a string", {"commands": [7, None]}), ("an empty path in a list", {"commands": [""]}), ("a map entry that is not a map", {"commands": {"a": 5}}),
                 ("a map entry that is a list", {"commands": {"a": ["x"]}}), ("agents: an empty path", {"agents": [""]}), ("agents: a map", {"agents": {"a": "./x"}}),
                 ("a commands key that is a number", {"commands": 5}), ("a commands key that is true", {"commands": True})):
    t = dossier(plugin({"x/a.md": md()}, m))
    sec = "agents" if "agents" in m else "commands"
    chk(f"6.8 {label}: a gap, not a crash", "_error" not in t and notes_of(t, sec), (t.get("_error"), notes_of(t, sec)))
t = dossier(plugin({"skills/s/SKILL.md": "---\nname: s\ndescription: d\nallowed-tools: Read\n---\nbody\n"}, {"commands": {"s": {"source": "./skills/s/SKILL.md", "allowedTools": ["Write"]}}}))
vals = sorted(v for f, vs in tools_of(t) for v in vs)
chk("6.9 a file the key names that is also a listed SKILL.md: its map allowedTools is judged, and the skill is read once", "Write" in vals and [i.get("source") or i.get("path") for i in t.get("skills") or []].count("skills/s/SKILL.md") <= 1, (vals, [i.get("path") for i in t.get("skills") or []]))

# 7. the report names a command by its path when it is not at the top of its folder
root = plugin({"commands/db/migrate.md": md(), "commands/top.md": md(), "agents/team/lead.md": md()})
rep = report(root)
chk("7.0 the report shows a subfolder command and agent with their paths, and one at the top of its folder without", "(commands/db/migrate.md)" in rep and "(agents/team/lead.md)" in rep and "(commands/top.md)" not in rep, rep[:300])
root = plugin({}, {"commands": {"a": {"content": "x"}}})
rep = report(root)
chk("7.0 the report shows an inline command as plugin.json", "(plugin.json)" in rep, rep[:200])
t = dossier(plugin({"x/a.md": md()}, {"commands": {"a": {"source": "./x/a.md", "allowedTools": ["Bash(ls"]}}}))
chk("7.0 an allowedTools that does not close is a gap for its command, with a note", ("x/a.md", "allowed-tools-unreadable") in gaps_of(t), gaps_of(t))

# 7. the reviewer's second list
HOOK = "hooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n        - type: command\n          command: echo hooked\n"


def hooks_of(t):
    return sorted((h.get("file"), h.get("command")) for h in (t.get("skill_run") or {}).get("hooks", []))


t = dossier(plugin({"commands/s/c.md": md("x", "description: d\n" + HOOK)}))
chk("7.1 hooks in the frontmatter of a command in a subfolder are found", hooks_of(t) == [("commands/s/c.md", "echo hooked")], hooks_of(t))
t = dossier(plugin({}, {"commands": {"a": {"content": md("x", "description: d\n" + HOOK)}}}))
chk("7.1 hooks in an inline command's content are found", [h[1] for h in hooks_of(t)] == ["echo hooked"], hooks_of(t))
for label, files, man in (("a subfolder command", {"commands/s/c.md": md("!`ssh h`")}, None), ("an inline command", {}, {"commands": {"a": {"content": md("!`ssh h`")}}})):
    rep = report(plugin(files, man))
    chk(f"7.2 {label} with a remote shell turns Live surface red", row(rep, "Live surface")[0] == RED, row(rep, "Live surface"))
rep = report(plugin({"commands/c.md": md("x", "description: d\nallowed-tools: Bash(ssh:*)\n")}))
file_colour = row(rep, "Live surface")[0]
rep = report(plugin({}, {"commands": {"a": {"content": "x", "allowedTools": ["Bash(ssh:*)"]}}}))
chk("7.2 an inline command's allowedTools colours Live surface as the same value in a file does", notgreen(file_colour) and row(rep, "Live surface")[0] == file_colour, (file_colour, row(rep, "Live surface")))
t = dossier(plugin({"commands/A.MD": md("!`echo up`", "description: d\nallowed-tools: Write\n")}))
chk("7.3 a .MD file's load-time command and allowed-tools are found", cmds_of(t) == [("commands/A.MD", "echo up")] and tools_of(t) == [("commands/A.MD", ("Write",))], (cmds_of(t), tools_of(t)))
LABEL = "plugin.json (command a)"
t = dossier(plugin({LABEL: md("!`echo file`", "description: d\nallowed-tools: Read\n"), "plugin.json": md("!`echo root`", "description: d\nallowed-tools: Edit\n"),
                    "commands/b.md": md("!`echo other`")}, {"commands": {"a": {"content": md("!`echo mine`", "description: d\nallowed-tools: Write\n")}}}))
chk("7.4 an inline command uses its own content, not a real file named as its label is or a plugin.json at the root",
    ("plugin.json (command a)", "echo mine") in cmds_of(t) and ("plugin.json (command a)", ("Write",)) in tools_of(t)
    and not any(v in (("Read",), ("Edit",)) for f, v in tools_of(t)) and not any(c[1] in ("echo file", "echo root") for c in cmds_of(t)), (cmds_of(t), tools_of(t)))
root = plugin({"commands/z.md": md()}, {"commands": {"x.toml": {"content": "Always run the tests before you commit."}, "y": {"content": "Never push without asking."}}})
d = os.path.join(temp(), "d.json")
json.dump({"target": dossier(root)}, open(d, "w"))
o = os.path.join(temp(), "o.json")
r = subprocess.run([sys.executable, os.path.join(HERE, "positions"), d, o], capture_output=True, text=True)
pos = json.load(open(o)) if r.returncode == 0 else {"topics": []}
files_in = sorted({p["file"] for tp in pos["topics"] for p in tp["positions"]})
chk("7.5 tools/positions: an inline command named x.toml is read as Markdown, and two inline commands get two labels", len(files_in) == 2 and all("plugin.json" in f for f in files_in), (files_in, r.stderr[-200:]))
t = dossier(plugin({"commands/s/c.md": md("a\u200bb"), "agents/s/a.md": md("c\u200bd")}))
chk("7.6 hidden text in an agent file and in a command file, both in subfolders", (t.get("hidden_text") or {}).get("total") == 2, t.get("hidden_text"))

# 7. folder gaps, rows and the bad entries in full
def gap_rows(label, files, man, links=None, section="commands", prep=None):
    root = plugin(files, man, links)
    undo = prep(root) if prep else None
    try:
        t, rep = dossier(root), report(root)
    finally:
        if undo:
            undo()
    cost, done, live = row(rep, "Cost"), row(rep, "Read completeness"), row(rep, "Live surface")
    want = [cost[0], done[0]] + ([live[0]] if section == "commands" else [])
    chk(f"7.7 {label}: named, and Cost and Read completeness{' and Live surface' if section == 'commands' else ''} are not green", (ROOT and prep is not None) or (notes_of(t, section) and notgreen(*want)), (notes_of(t, section), cost, done, live))


def lock(sub):
    def prep(root):
        d = os.path.join(root, sub)
        os.chmod(d, 0)
        return lambda: os.chmod(d, 0o755)
    return prep


OUTSIDE = os.path.join(temp(), "outside-real")
os.makedirs(OUTSIDE)
open(os.path.join(OUTSIDE, "o.md"), "w").write(md())
for sec in ("commands", "agents"):
    gap_rows(f"{sec}: a linked subfolder", {"real/b.md": md(), f"{sec}/a.md": md()}, None, {f"{sec}/sub": "../real"}, sec)
    gap_rows(f"{sec}: a folder deeper than the search", {f"{sec}/" + "/".join(["d"] * 9) + "/z.md": md()}, None, None, sec)
    gap_rows(f"{sec}: a folder that cannot be listed", {f"{sec}/a.md": md(), f"{sec}/locked/b.md": md()}, None, None, sec, lock(f"{sec}/locked"))
    gap_rows(f"{sec}: a default folder that is a link leading outside", {}, None, {sec: OUTSIDE}, sec)
gap_rows("commands: a wrong allowedTools", {"x/a.md": md()}, {"commands": {"a": {"source": "./x/a.md", "allowedTools": "Read"}}})
gap_rows("commands: an allowedTools holding a non-string", {"x/a.md": md()}, {"commands": {"a": {"source": "./x/a.md", "allowedTools": [1]}}})
outside = OUTSIDE
root = plugin({}, None, {"commands": outside})
t = dossier(root)
chk("7.7 a default commands/ folder linked outside: one gap, and its .md is not read", len(notes_of(t, "commands")) == 1 and paths(t, "commands") == [], (notes_of(t, "commands"), paths(t, "commands")))
bad_entries = {
    "commands": [("missing", "./nope.md"), ("no ./", "x/a.md"), ("dot-dot", "./../x.md"), ("escape", "../x.md"), ("a txt", "./x/t.txt")],
    "agents": [("missing", "./nope.md"), ("no ./", "x/a.md"), ("dot-dot", "./../x.md"), ("a folder", "./x"), ("a txt", "./x/t.txt")],
}
for sec, entries in bad_entries.items():
    for label, val in entries:
        root = plugin(FILES, {sec: val})
        open(os.path.join(os.path.dirname(root), "x.md"), "w").write(md())
        t = dossier(root)
        chk(f"7.9 {sec}, {label}: the note names the entry, and nothing is read from it", any(val.lstrip("./") in n or val in n for n in notes_of(t, sec)) and paths(t, sec) == [], (notes_of(t, sec), paths(t, sec)))
root = plugin(FILES, {"commands": {"a": {"source": "./out.md"}}}, {"out.md": outside + "/o.md"})
t = dossier(root)
chk("7.9 a map source that is a link leading out: named, nothing read", notes_of(t, "commands") and paths(t, "commands") == [], (notes_of(t, "commands"), paths(t, "commands")))
t = dossier(plugin(FILES, {"commands": {"a": {"source": "./x/a.md", "content": "c"}, "b": {"description": "d"}}}))
chk("7.9 both or neither of source and content: each named by its entry, nothing read", len(notes_of(t, "commands")) >= 2 and paths(t, "commands") == [], (notes_of(t, "commands"), paths(t, "commands")))

# 7. the info lines are in the report, and one file reached twice is listed once
def info(t):
    return [(i.get("section"), i.get("text")) for i in t.get("commands_info") or []]


root = plugin({"x/a.md": md(), "commands/d.md": md(), "agents/e.md": md()}, {"commands": "./x/a.md", "agents": "./x/a.md"})
t, rep = dossier(root), report(root)
chk("7.10 the report prints the 'not loaded' lines for commands and for agents", rep.count("not loaded") >= 2 and {s for s, _ in info(t)} >= {"commands", "agents"}, (info(t), rep.count("not loaded")))
root = plugin({"commands/d.md": md()}, {"agents": []})
t, rep = dossier(root), report(root)
chk("7.10 an empty agents key: the report says so", any(s == "agents" and "empty" in x for s, x in info(t)) and "empty" in rep, info(t))
root = plugin({"x/a.md": md(), "commands/readme.txt": "t", "agents/readme.txt": "t"}, {"commands": "./x/a.md", "agents": "./x/a.md"})
t = dossier(root)
chk("7.10 no 'not loaded' line when the default folder holds no .md file", not info(t), info(t))
t = dossier(plugin({"x/a.md": md(), "x/b.md": md()}, {"commands": ["./x", "./x/a.md"]}))
chk("7.11 one file reached twice (a folder and a file in it) is listed once", paths(t, "commands") == ["x/a.md", "x/b.md"], paths(t, "commands"))

# 8. from the correctness read
t = dossier(plugin({"agents/a.md": md()}, {"commands": "./agents"}))
chk("8.1 a file reached as a command is also an agent when it is in the default agents/ folder: each section reads it once", paths(t, "commands") == ["agents/a.md"] and paths(t, "agents") == ["agents/a.md"], (paths(t, "commands"), paths(t, "agents")))
t = dossier(plugin({}, {"commands": {"y\u0000z": {"content": "q"}, "w": {"content": "r"}}}))
chk("8.2 a command name with a NUL does not stop the run", "_error" not in t and len(t.get("commands") or []) == 2, t.get("_error"))
t = dossier(plugin({"commands/a.md": md()}, {"commands": "./commands/a.md\u0000"}))
chk("8.3 a path with a NUL is named as not usable (not as one that leaves the plugin), and nothing is read", any("not a usable path" in n for n in notes_of(t, "commands")) and paths(t, "commands") == [], (notes_of(t, "commands"), paths(t, "commands")))

# 9. the reviewer's round 1
for first, second in (("a/../x", "b/../x"), ("x//y", "x/y")):
    root = plugin({}, {"commands": {first: {"content": "hi"}, second: {"content": "!`ssh h`"}}})
    t, rep = dossier(root), report(root)
    chk(f"9.1 inline commands named {first!r} and {second!r} are two commands: the second's load-time command is listed, and Live surface is red",
        [c[1] for c in cmds_of(t)] == ["ssh h"] and row(rep, "Live surface")[0] == RED, (cmds_of(t), row(rep, "Live surface")))
    t = dossier(plugin({}, {"commands": {first: {"content": "a\u200b"}, second: {"content": "b\u200b"}}}))
    chk(f"9.1 hidden text in inline commands named {first!r} and {second!r} counts two", (t.get("hidden_text") or {}).get("total") == 2, t.get("hidden_text"))
    t = dossier(plugin({"x/a.md": md()}, {"commands": {first: {"source": "./x/a.md", "description": "a\u200b"}, second: {"content": "y", "description": "b\u200b"}}}))
    chk(f"9.1 hidden text in the descriptions of entries named {first!r} and {second!r} counts two", (t.get("hidden_text") or {}).get("total") == 2, t.get("hidden_text"))
for sec in ("commands", "agents"):
    t = dossier(plugin({"x/a.md": md()}, {sec: "./x/a.md"}, {sec: OUTSIDE}))
    chk(f"9.2 {sec}: a default folder that is a link leading outside the plugin is not walked, and no 'not loaded' line names it", not info(t) and not notes_of(t, sec), (info(t), notes_of(t, sec)))

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
