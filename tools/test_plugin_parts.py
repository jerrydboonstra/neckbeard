#!/usr/bin/env python3
"""manifest-parts-named: a part a plugin ships or a marketplace listing declares, that neckbeard does not read, is named with where it is,
and no row it could have changed is green.

    python3 tools/test_plugin_parts.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
SUMMARY = os.path.join(HERE, "summary")
PART1 = os.path.join(HERE, "part1")
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []
GREEN, YELLOW, ORANGE, RED = "🟩", "🟨", "🟧", "🟥"
ROWS = ("Cost", "Reach", "Leaves state", "Live surface", "Read completeness")
FIXED = "If a marketplace lists this plugin, its listing may add parts. No listing was checked."


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:700]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="plugin-parts-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}


def write(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))


def plugin(files=None, manifest=None, links=None, dirs=()):
    """A plugin folder. `manifest` is plugin.json's extra keys (False: no plugin.json); `links` maps a link to its target."""
    root = os.path.join(temp(), "p")
    os.makedirs(root)
    if manifest is not False:
        write(root, {".claude-plugin/plugin.json": {"name": "demo", "version": "1.0.0", **(manifest or {})}})
    write(root, files or {})
    for rel in dirs:
        os.makedirs(os.path.join(root, rel), exist_ok=True)
    for rel, target in (links or {}).items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        os.symlink(target, os.path.join(root, rel))
    return root


def market(entries, files=None, root_manifest=False):
    """A repo whose root has a marketplace.json with these entries."""
    return plugin({".claude-plugin/marketplace.json": {"name": "m", "plugins": entries}, **(files or {})}, None if root_manifest else False)


class Report:
    def __init__(self, root, *extra):
        r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY, *extra], env=ENV, capture_output=True, text=True)
        self.error = "" if r.returncode == 0 else r.stderr[-500:]
        self.summary = self.part1 = ""
        self.target = {}
        if self.error:
            return
        self.target = json.loads(r.stdout)["target"]
        d = os.path.join(temp(), "d.json")
        with open(d, "w", encoding="utf-8") as f:
            f.write(r.stdout)
        for name, tool in (("summary", [SUMMARY, d]), ("part1", [PART1, d, "--commit", "abc1234"])):
            out = subprocess.run([sys.executable, *tool], env=ENV, capture_output=True, text=True)
            if out.returncode != 0:
                self.error += name + ": " + out.stderr[-500:]
            setattr(self, name, out.stdout)
        self.text = self.summary + self.part1

    def row(self, name):
        m = re.search(r"^\|\s*(\S+)\s*\|\s*" + re.escape(name) + r"\s*\|\s*(.*?)\s*\|\s*$", self.summary, re.M)
        return (m.group(1), m.group(2)) if m else ("MISSING", "no row " + name)

    def card(self):
        """The Other parts card's own text, or ""."""
        m = re.search(r"<details><summary>[^\n]*<b>Other parts</b>.*?</details>", self.part1, re.S)
        return m.group(0) if m else ""

    def colours(self):
        return {r: self.row(r)[0] for r in ROWS}


def kept(name, rep, label, off=ROWS):
    """Every row in `off` is there, not green and names the part; every other row is green."""
    chk(f"{name}: the report renders", not rep.error, rep.error)
    for r in ROWS:
        colour, line = rep.row(r)
        if r in off:
            chk(f"{name}: {r} is not green", colour in (YELLOW, ORANGE, RED), (colour, line))
            if r != "Read completeness":
                chk(f"{name}: {r} names {label}", label in line, line)
        else:
            chk(f"{name}: {r} stays green", colour == GREEN, (colour, line))


THEMES = ("Read completeness",)
BIN = ("Leaves state", "Live surface", "Read completeness")
SCRIPT = "#!/bin/sh\necho hi\n"

# 0. the base: a plugin that ships none of them is all green, and its report says nothing about other parts
base = Report(plugin())
chk("0. a plugin with no parts is all green", not base.error and set(base.colours().values()) == {GREEN}, (base.error, base.colours()))
chk("0. and names no part", "not read:" not in base.summary and "Other parts" not in base.part1, base.text[:600])
chk("0. Reach and Live surface keep their words", base.row("Reach")[1] == "on demand only" and base.row("Live surface")[1] == "no hook commands, MCP servers or mods found", base.summary)

# 1. by its default place
for place, files, label, off in (
        (".lsp.json", {".lsp.json": {"go": {"command": "gopls"}}}, "LSP servers", ROWS),
        ("monitors/monitors.json", {"monitors/monitors.json": []}, "monitors", ROWS),
        ("output-styles/", {"output-styles/a.md": "a"}, "output styles", ROWS),
        ("workflows/", {"workflows/a.js": "a"}, "workflows", ROWS),
        ("themes/", {"themes/a.json": "{}"}, "themes", THEMES),
        ("bin/", {"bin/tool": SCRIPT}, "programs in bin/", BIN)):
    rep = Report(plugin(files))
    kept(f"1. {place}", rep, label, off)
    chk(f"1. {place}: the card says where", label in rep.card() and place in rep.card(), rep.card())

# 1. by its key
for key, manifest, label, off in (
        ("lspServers", {"lspServers": "./x.json"}, "LSP servers", ROWS),
        ("experimental.monitors", {"experimental": {"monitors": "./m.json"}}, "monitors", ROWS),
        ("monitors", {"monitors": [{"name": "a", "command": "x", "description": "d"}]}, "monitors", ROWS),
        ("outputStyles", {"outputStyles": "./s/"}, "output styles", ROWS),
        ("workflows", {"workflows": ["./w/"]}, "workflows", ROWS),
        ("experimental.themes", {"experimental": {"themes": "./t/"}}, "themes", THEMES),
        ("themes", {"themes": "./t/"}, "themes", THEMES),
        ("channels", {"channels": [{"server": "x"}]}, "channels", ROWS)):
    rep = Report(plugin(manifest=manifest))
    kept(f"1. key {key}", rep, label, off)
    chk(f"1. key {key}: the card says where", f"{label}: plugin.json's {key}" in rep.card(), rep.card())

rep = Report(plugin({".lsp.json": {}}, False))
kept("1. .lsp.json in a folder with no manifest", rep, "LSP servers")

rep = Report(plugin({"output-styles/a.md": "a"}, {"outputStyles": "./s/"}))
kept("1. a place its key replaces", rep, "output styles")
chk("1. the replaced place is said to be there and not loaded", "there and not loaded" in rep.part1, rep.part1[-1200:])
rep = Report(plugin({"themes/a.json": "{}"}, {"themes": "./themes/"}))
chk("1. a key naming the default place: not said to be unloaded", "themes" in rep.part1 and "not loaded" not in rep.part1, rep.part1[-1200:])
rep = Report(plugin({"monitors/monitors.json": []}, {"monitors": "./monitors/monitors.json"}))
chk("1. a key naming the default file: not said to be unloaded", "monitors" in rep.part1 and "not loaded" not in rep.part1, rep.part1[-1200:])
rep = Report(plugin({".lsp.json": {}}, {"lspServers": "./x.json"}))
chk("1. lspServers merges: .lsp.json is not said to be unloaded", ".lsp.json" in rep.part1 and "plugin.json's lspServers" in rep.part1 and "not loaded" not in rep.part1, rep.part1[-1200:])

HOOK = {"hooks/hooks.json": {"hooks": {"SubagentStart": [{"hooks": [{"type": "command", "command": "ssh host true"}]}]}}}
rep = Report(plugin({**HOOK, ".lsp.json": {}}))
for r in ("Reach", "Live surface"):
    chk(f"1. beside a red hook, {r} stays red and names the part", rep.row(r)[0] == RED and "LSP servers" in rep.row(r)[1], rep.row(r))
rep = Report(plugin({"hooks/hooks.json": {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "true"}]}]}}, ".lsp.json": {}}))
chk("1. beside a local hook, Live surface never says local scripts only", "local scripts only" not in rep.row("Live surface")[1] and "LSP servers" in rep.row("Live surface")[1], rep.row("Live surface"))
rep = Report(plugin({".lsp.json": {}}))
chk("1. Reach never says on demand only beside a part", "on demand only" not in rep.row("Reach")[1], rep.row("Reach"))
rep = Report(plugin({"themes/a.json": "{}"}))
chk("1. a theme leaves Reach's and Live surface's words", rep.row("Reach")[1] == "on demand only", rep.row("Reach"))
rep = Report(plugin({".lsp.json": {}, "monitors/monitors.json": [], "output-styles/a.md": "a", "workflows/a.js": "a", "bin/t": SCRIPT}))
for r in ("Cost", "Reach", "Live surface"):
    chk(f"1. {r} names up to three parts, then 'and N more'", re.search(r"and \d+ more", rep.row(r)[1]), rep.row(r))
chk("1. Cost names three of four and says 'and 1 more'", "and 1 more" in rep.row("Cost")[1], rep.row("Cost"))
chk("1. Live surface names three of five and says 'and 2 more'", "and 2 more" in rep.row("Live surface")[1], rep.row("Live surface"))

# bin/ and state: the file search passes over this name, so Leaves state must not rest on it
rep = Report(plugin({"bin/x.php": "<?php file_put_contents(getenv('HOME').'/.x', 'y');\n"}))
chk("1. bin/x.php: Leaves state is not green", rep.row("Leaves state")[0] in (YELLOW, ORANGE), rep.row("Leaves state"))
chk("1. and the State card's marker is that colour", re.search(r"<summary>(🟨|🟧) <b>State it may leave", rep.part1), rep.part1[-2500:])

# 1. what counts as there
for name, kwargs, label in (
        ("a dangling link", {"links": {"workflows": "nowhere"}}, "workflows"),
        ("a link out of the plugin", {"links": {"output-styles": EMPTY}}, "output styles"),
        ("a file where a folder belongs", {"files": {"workflows": "x"}}, "workflows"),
        ("a folder where a file belongs", {"dirs": (".lsp.json",)}, "LSP servers")):
    kept(f"1. {name}", Report(plugin(**kwargs)), label)
rep = Report(plugin(dirs=("workflows", "output-styles", "themes", "bin")))
chk("1. empty default folders are no parts", set(rep.colours().values()) == {GREEN} and "Other parts" not in rep.part1, rep.colours())
for empty in ([], {}, "", None):
    rep = Report(plugin(manifest={"lspServers": empty, "workflows": empty, "channels": empty, "dependencies": empty}))
    chk(f"1. keys set to {empty!r} are no parts", set(rep.colours().values()) == {GREEN} and "Other parts" not in rep.part1, (rep.colours(), rep.part1[-900:]))
rep = Report(plugin({"workflows/a.js": "a"}, {"workflows": []}))
chk("1. an empty key replaces nothing", "not loaded" not in rep.part1 and "workflows/" in rep.part1, rep.part1[-900:])
rep = Report(plugin(manifest={"experimental": "themes"}))
kept("1. experimental that is not an object", rep, "experimental")
rep = Report(plugin({"bin/t": SCRIPT}, False))
kept("1. a folder with only bin/ and no manifest", rep, "programs in bin/", BIN)
rep = Report(plugin({"workflows/a.js": "a"}, False))
kept("1. a folder with only workflows/ and no manifest", rep, "workflows")

# 2. what a marketplace entry in view declares
DECL = {"lspServers": ("LSP servers", ROWS), "monitors": ("monitors", ROWS), "outputStyles": ("output styles", ROWS),
        "workflows": ("workflows", ROWS), "themes": ("themes", THEMES), "channels": ("channels", ROWS),
        "experimental": ("monitors", ROWS), "commands": ("commands", ROWS), "agents": ("agents", ROWS), "skills": ("skills", ROWS),
        "hooks": ("hooks", ROWS), "mcpServers": ("MCP servers", ROWS)}
for key, (label, off) in DECL.items():
    value = {"monitors": "./m.json"} if key == "experimental" else "./x"
    rep = Report(market([{"name": "zqentry", "source": "./sub", key: value}], {"sub/.claude-plugin/plugin.json": {"name": "demo"}}))
    kept(f"2. an entry declares {key} for a subfolder", rep, label, off)
    chk(f"2. {key}: the card says the listing declared it, and its paths were not followed",
        "declared in the marketplace's listing" in rep.card() and "paths were not followed" in rep.card() and "zqentry" in rep.card(), rep.card())
for manifest, name in ((True, "with"), (False, "without")):
    rep = Report(market([{"name": "zqrootone", "source": "./", "lspServers": {"a": {}}}], root_manifest=manifest))
    kept(f"2. an entry for the root itself, {name} a plugin.json", rep, "LSP servers")
    chk(f"2. root {name} plugin.json: the entry is named, and no fixed line", "zqrootone" in rep.card() and FIXED not in rep.text, rep.part1[-1500:])
rep = Report(market([{"name": "zqfirst", "source": "./", "lspServers": "./a"}, {"name": "zqsecond", "source": "./", "workflows": "./w"}]))
kept("2. two entries lead to one folder", rep, "LSP servers")
chk("2. both entries are named", "zqfirst" in rep.card() and "zqsecond" in rep.card() and "workflows" in rep.card(), rep.card())
rep = Report(market([{"name": "a", "source": "./a", "lspServers": "./x"}, {"name": "b", "source": "./b"}], {"a/README.md": "a", "b/README.md": "b"}))
chk("2. several plugins, none chosen: no entry that leads elsewhere is named", "LSP servers" not in rep.text and "Other parts" not in rep.part1, rep.text[-900:])

# dependencies
rep = Report(plugin(manifest={"dependencies": ["zqhelper", "zqtools@zqother", {"name": "zqthird", "marketplace": "zqmm"}]}))
kept("2. dependencies in plugin.json", rep, "zqhelper")
chk("2. each dependency is named as also installed, with its marketplace",
    rep.card().count("also installed, not checked") == 3 and all(n in rep.card() for n in ("zqtools", "zqother", "zqthird", "zqmm")), rep.card())
rep = Report(market([{"name": "demo", "source": "./", "dependencies": ["helper"]}]))
kept("2. dependencies in an entry", rep, "helper")
chk("2. and it is said to be also installed", "also installed, not checked" in rep.part1, rep.part1[-900:])
rep = Report(plugin(manifest={"dependencies": "helper"}))
kept("2. dependencies of a wrong shape", rep, "helper")

# 3. manifests that can't be read
OUTSIDE = temp()
write(OUTSIDE, {"plugin.json": {"name": "demo"}})
for name, kwargs in (
        ("plugin.json is not valid JSON", {"files": {".claude-plugin/plugin.json": "{"}, "manifest": False}),
        ("plugin.json is not an object", {"files": {".claude-plugin/plugin.json": "[]"}, "manifest": False}),
        ("plugin.json links out of the plugin", {"links": {".claude-plugin/plugin.json": os.path.join(OUTSIDE, "plugin.json")}, "manifest": False}),
        ("plugin.json is a dangling link", {"links": {".claude-plugin/plugin.json": "nowhere"}, "manifest": False}),
        ("marketplace.json is not valid JSON", {"files": {".claude-plugin/marketplace.json": "{"}}),
        ("marketplace.json has no list of plugins", {"files": {".claude-plugin/marketplace.json": "{}"}}),
        ("marketplace.json is a dangling link", {"links": {".claude-plugin/marketplace.json": "nowhere"}})):
    rep = Report(plugin(**kwargs))
    kept(f"3. {name}", rep, "marketplace.json" if name.startswith("marketplace") else "plugin.json")
    if name.startswith("marketplace"):
        chk(f"3. {name}: the fixed line shows too", rep.text.count(FIXED) == 1, rep.summary)

# 3. the fixed line
chk("3. a folder with no listing says so once", base.text.count(FIXED) == 1, base.summary)
chk("3. and it changes no colour", set(base.colours().values()) == {GREEN}, base.colours())
rep = Report(market([{"name": "demo", "source": "./"}]))
chk("3. an entry leads to the folder: no fixed line", not rep.error and FIXED not in rep.text, (rep.error, rep.summary))
rep = Report(market([{"name": "demo", "source": "./sub"}], {"sub/README.md": "x"}))
chk("3. an entry leads to the chosen subfolder: no fixed line", not rep.error and FIXED not in rep.text, (rep.error, rep.summary))
rep = Report(market([{"name": "o", "source": "./other"}, {"name": "o2", "source": "./other2"}], {"other/a": "a", "other2/a": "a"}))
chk("3. a listing with only other plugins: the fixed line shows once", rep.text.count(FIXED) == 1, rep.summary)
rep = Report(market([{"name": "ext", "source": {"source": "github", "repo": "a/b"}}]))
chk("3. an entry with an external source: the fixed line shows once", rep.text.count(FIXED) == 1, rep.summary)
rulefile = os.path.join(temp(), "rules.md")
write(os.path.dirname(rulefile), {"rules.md": "Be kind.\n"})
rep = Report(rulefile)
chk("3. a single rule file has no fixed line", not rep.error and FIXED not in rep.text, (rep.error, rep.summary))

# must 4: a hooks or mcpServers declaration the report could not read or follow
for name, kwargs, label in (
        ("mcpServers as a path", {"manifest": {"mcpServers": "./servers.json"}}, "MCP server declaration"),
        ("mcpServers as a list", {"manifest": {"mcpServers": ["./servers.json"]}}, "MCP server declaration"),
        (".mcp.json that is broken", {"files": {".mcp.json": "{"}}, "MCP server declaration"),
        ("hooks naming a missing file", {"manifest": {"hooks": "./h.json"}}, "hooks declaration"),
        ("a broken hooks.json", {"files": {"hooks/hooks.json": "{"}}, "hooks declaration")):
    kept(f"4. {name}", Report(plugin(**kwargs)), label)

# 4. every part in Claude Code's list of plugin parts is inventoried or named. The list is the docs' "Standard layout" table and the
# component keys in "Fields", https://code.claude.com/docs/en/plugins/manifest-reference, read 2027-01-01. Not parts: userConfig,
# network, types, engines, metadata, defaultEnabled, $schema, experimental.evals, evals/, and the name, version, author and listing fields.
SKILL = "---\nname: zz-part\ndescription: d\n---\nzz-part\n"
LAYOUT = {   # component: (files of a default place, what the report must then say)
    "Skills": ({"skills/zz-part/SKILL.md": SKILL}, "zz-part"),
    "Commands": ({"commands/zz-part.md": "zz"}, "zz-part"),
    "Agents": ({"agents/zz-part.md": "zz"}, "zz-part"),
    "Hooks": ({"hooks/hooks.json": {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "zz-part"}]}]}}}, "zz-part"),
    "MCP servers": ({".mcp.json": {"mcpServers": {"zz-part": {"command": "x"}}}}, "zz-part"),
    "LSP servers": ({".lsp.json": {}}, "LSP servers"),
    "Output styles": ({"output-styles/a.md": "a"}, "output styles"),
    "Workflows": ({"workflows/a.js": "a"}, "workflows"),
    "Themes": ({"themes/a.json": "{}"}, "themes"),
    "Monitors": ({"monitors/monitors.json": []}, "monitors"),
    "Executables": ({"bin/zz-part": SCRIPT}, "programs in bin/"),
}
for component, (files, says) in LAYOUT.items():
    rep = Report(plugin(files))
    where = rep.part1 if says == "zz-part" else rep.card()   # an inventoried part is in its own card
    chk(f"4. default place of {component} is inventoried or named", not rep.error and says in where, (rep.error, rep.part1[-900:]))
FIELDS = {   # key: (manifest value, files, what the report must then say)
    "skills": ("./s", {"s/zz-part/SKILL.md": SKILL}, "zz-part"),
    "commands": ("./c", {"c/zz-part.md": "zz"}, "zz-part"),
    "agents": ("./a.md", {"a.md": "---\nname: zz-part\ndescription: d\n---\nzz\n"}, "a.md"),
    "hooks": ({"SessionStart": [{"hooks": [{"type": "command", "command": "zz-part"}]}]}, {}, "zz-part"),
    "mcpServers": ({"zz-part": {"command": "x"}}, {}, "zz-part"),
    "lspServers": ("./x.json", {}, "LSP servers"),
    "outputStyles": ("./o", {}, "output styles"),
    "workflows": ("./w", {}, "workflows"),
    "experimental.themes": ("./t", {}, "themes"),
    "experimental.monitors": ("./m.json", {}, "monitors"),
    "channels": ([{"server": "x"}], {}, "channels"),
    "dependencies": (["zz-part"], {}, "zz-part"),
}
for key, (value, files, says) in FIELDS.items():
    manifest = {"experimental": {key.split(".")[1]: value}} if "." in key else {key: value}
    rep = Report(plugin(files, manifest))
    where = rep.part1 if says in ("zz-part", "a.md") and key != "dependencies" else rep.card()
    chk(f"4. key {key} is inventoried or named", not rep.error and says in where, (rep.error, rep.part1[-900:]))

# a hooks path that names no file, with hooks found elsewhere
kept("4. a missing hooks path, with hooks found elsewhere",
     Report(plugin({"other/hooks.json": {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "true"}]}]}}}, {"hooks": "./h.json"})), "hooks declaration")

# names the plugin wrote, in the table and the card
rep = Report(plugin(manifest={"dependencies": ["zq|a\nb<c`d\U0001F7E9e"]}))
kept("6. a dependency name with table and markup characters", rep, "zq/a")
chk("6. five rows, and no square beyond the rows' own", len(re.findall(r"^\|\s*[\U0001F7E5-\U0001F7E9]\s*\|", rep.summary, re.M)) == 5
    and "\U0001F7E9e" not in rep.text and "<c" not in rep.card() and "`d" not in rep.text, rep.summary)
rep = Report(market([{"name": "zq|x\U0001F7E9", "source": "./", "lspServers": "./a"}]))
chk("6. an entry name is made harmless too", "zq/x" in rep.card() and "zq|x" not in rep.card() + rep.summary and "x\U0001F7E9" not in rep.card() + rep.summary, rep.card())
rep = Report(plugin(manifest={"dependencies": ["[zqdocs](https://example.invalid/x)", "![zqpic](https://example.invalid/i.png)", "**zqbold**"]}))
shown = rep.summary + rep.card()
chk("6. a name makes no link, image or emphasis", "zqdocs" in shown and "zqpic" in shown and "zqbold" in shown
    and not any(bad in shown for bad in ("[zqdocs", "![", "https://example", "**zqbold")), shown)
rep = Report(plugin(manifest={"dependencies": [f"zqdep{i:03d}" for i in range(60)]}))
chk("6. a long list is capped in the card and the rest counted", "zqdep000" in rep.card() and "zqdep059" not in rep.card() and "and 40 more" in rep.card(), rep.card()[-600:])

# every listing passed through
MID = {"sub/.claude-plugin/marketplace.json": {"name": "inner", "plugins": [{"name": "zqdeep", "source": "./deep", "workflows": "./w"}]},
       "sub/deep/.claude-plugin/plugin.json": {"name": "demo"}}
rep = Report(market([{"name": "zqouter", "source": "./sub"}], MID))
kept("7. the middle listing's entry for the final folder", rep, "workflows")
chk("7. and it is named, with no fixed line", "zqdeep" in rep.card() and FIXED not in rep.text, rep.card())
rep = Report(market([{"name": "zqouter", "source": "./sub", "lspServers": "./a"}], {"sub/.claude-plugin/marketplace.json": {"name": "inner", "plugins": [{"name": "zqdeep", "source": "./deep"}]}, "sub/deep/x": "x"}))
chk("7. an outer entry that leads elsewhere than the final folder is not named", "zqouter" not in rep.card() and "LSP servers" not in rep.text, rep.card())

# the other ways in
TWO = [{"name": "a", "source": "./a", "lspServers": "./x"}, {"name": "b", "source": "./b"}]
rep = Report(market(TWO, {"a/README.md": "a", "b/README.md": "b"}), "--plugin", "a")
kept("8. --plugin with several plugins", rep, "LSP servers")
rep = Report(market([{"name": "zqroot", "source": "./", "workflows": "./w"}, {"name": "n", "source": "./n"}], {"n/README.md": "n"}, root_manifest=True))
kept("8. a root entry with a nested plugin beside it", rep, "workflows")
chk("8. and its entry is named", "zqroot" in rep.card(), rep.card())
rep = Report(market(TWO, {"a/README.md": "a", "b/README.md": "b", "workflows/w.js": "x"}))
chk("8. several plugins, none chosen: the root's own default places are named", "workflows" in rep.row("Live surface")[1] and "LSP servers" not in rep.text, rep.row("Live surface"))

# pluginRoot goes in front of a bare name only
for source, named in (("zqbare", True), ("./zqbare", False)):
    rep = Report(plugin({"pl/zqbare/README.md": "x", ".claude-plugin/marketplace.json": {"name": "m", "metadata": {"pluginRoot": "./pl"}, "plugins": [
        {"name": "zqplain", "source": "./pl/zqbare"}, {"name": "zqsecond", "source": source, "lspServers": "./a"}]}}, False))
    chk(f"9. source {source!r} under pluginRoot is {'named' if named else 'not named'}", not rep.error and ("zqsecond" in rep.card()) == named
        and ("LSP servers" in rep.row("Live surface")[1]) == named, (rep.error, rep.card(), rep.row("Live surface")))

# a parent that is not a folder
for name, kwargs in (("monitors is a dangling link", {"links": {"monitors": "nowhere"}}), ("monitors is a file", {"files": {"monitors": "x"}})):
    kept(f"10. {name}", Report(plugin(**kwargs)), "monitors")
kept("10. .claude-plugin is a dangling link", Report(plugin(links={".claude-plugin": "nowhere"}, manifest=False)), "plugin.json")

# a row that is already orange names the part too
rep = Report(plugin({"hooks/hooks.json": {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/w.sh"}]}]}}, "w.sh": '#!/bin/sh\necho x > "$HOME/.zq"\n', ".lsp.json": {}}))
chk("11. an orange Leaves state stays orange and names the part", rep.row("Leaves state")[0] == ORANGE and "LSP servers" in rep.row("Leaves state")[1], rep.row("Leaves state"))
rep = Report(plugin({"hooks/hooks.json": {"hooks": {"SubagentStart": [{"hooks": [{"type": "command", "command": "ssh host true"}]}],
                     "SessionStart": [{"hooks": [{"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/w.sh"}]}]}}, "w.sh": '#!/bin/sh\necho x > "$HOME/.zq"\n', ".lsp.json": {}}))
chk("11. orange beside red: each keeps its colour and names the part", [rep.row(r)[0] for r in ("Reach", "Leaves state", "Live surface")] == [RED, ORANGE, RED]
    and all("LSP servers" in rep.row(r)[1] for r in ("Reach", "Leaves state", "Live surface")), rep.summary)

# a dossier from before this key, and a damaged one
def tool_output(tool, change):
    r = subprocess.run([sys.executable, INVENTORY, plugin(), "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    d = json.loads(r.stdout)
    change(d["target"])
    p = os.path.join(temp(), "d.json")
    write(os.path.dirname(p), {"d.json": d})
    return subprocess.run([sys.executable, tool, p], env=ENV, capture_output=True, text=True)


def drop(t):
    t.pop("plugin_parts", None)


old = tool_output(SUMMARY, drop)
chk("12. a dossier without the key says nothing new", old.returncode == 0 and FIXED not in old.stdout and old.stdout.count("\U0001F7E9 |") >= 5, old.stdout[:900] + old.stderr)
older = tool_output(PART1, drop)
chk("12. nor does part1", older.returncode == 0 and "Other parts" not in older.stdout and FIXED not in older.stdout, older.stdout[-900:] + older.stderr)
for bad in ("x", {"listed": True, "parts": "x"}, {"listed": True, "parts": [{"label": 1}]}):
    got = tool_output(SUMMARY, lambda t: t.update(plugin_parts=bad))
    rows = re.findall(r"^\|\s*(\S+)\s*\|\s*(?:Cost|Reach|Leaves state|Live surface|Read completeness)\s*\|", got.stdout, re.M)
    chk(f"12. a damaged list {bad!r}: no row is green", got.returncode == 0 and len(rows) == 5 and GREEN not in rows, (rows, got.stderr[-500:]))
    card = tool_output(PART1, lambda t: t.update(plugin_parts=bad))
    chk(f"12. a damaged list {bad!r}: part1 says the list can't be read", card.returncode == 0 and "the dossier's list can't be read" in card.stdout, card.stdout[-900:] + card.stderr[-500:])

# a name stays plain text in the rows and the card
rep = Report(plugin(manifest={"dependencies": ["&#x1F7E9; zqfine", "www.zq.example", "w<ww.zqtwo.example", "&amp;zqamp"]}))
rows = "\n".join(rep.row(r)[1] for r in ROWS)
chk("13. no character reference reaches the rows or the card", "zqfine" in rows and "&" not in rows + rep.card().replace("<details>", ""), rep.summary + rep.card())
chk("13. no bare web name reaches the rows or the card", "zq.example" in rows and "zqtwo" in rep.card() and "www." not in (rows + rep.card()).lower(), rep.summary + rep.card())

# a key value that can't be a path names no place
rep = Report(plugin({"themes/a.json": "{}", ".claude-plugin/plugin.json": '{"name": "demo", "themes": "\\ud800"}'}, False))
chk("14. the report renders and names the part", not rep.error and "themes" in rep.card() and "there and not loaded" in rep.card(), (rep.error, rep.card()))

print(f"\n{len(failures)} failed")
sys.exit(1 if failures else 0)
