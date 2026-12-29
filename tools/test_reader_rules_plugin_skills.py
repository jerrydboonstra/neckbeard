#!/usr/bin/env python3
"""reader-rules-count-test-files: the reader's rules hold the skills an enabled plugin loads, not its samples and test files,
and nothing outside the plugin's folder is read as the plugin's rules.

    python3 tools/test_reader_rules_plugin_skills.py
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "neckbeard"))
import inventory

SECRET = "OUTSIDE-SECRET-TEXT"
OPENED = []
WATCH = []
fail = checks = 0
TMP = tempfile.mkdtemp(prefix="reader-rules-")


def audit(event, args):
    if event == "open" and WATCH and isinstance(args[0], (str, bytes, os.PathLike)):
        try:
            OPENED.append(os.path.realpath(os.fsdecode(args[0])))
        except Exception:
            pass


sys.addaudithook(audit)


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    assert isinstance(ok, bool), f"chk {name!r}: ok must be a bool, got {type(ok).__name__} (compare got with want)"
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def sk(name, body=""):
    return f"---\nname: {name}\ndescription: Does {name}.\n---\nBody of {name}. {body}\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


COUNT = [0]


def build(files, manifest=None, raw=None, how="install", entry=None, links=None, plug_link=False, market_shape=None,
          manifest_at=".claude-plugin/plugin.json", outside=True):
    """One scenario. Returns (plugin dir, outside dir, items from the enabled plugin 'demo@mk', paths opened).
    `manifest` is a dict, written to `manifest_at` (None: no manifest); `raw` is raw manifest text instead.
    how: "install" finds the plugin by installPath; "market" through its marketplace entry (source ./plug).
    `entry` adds keys to the marketplace entry; `links` maps a relative path to an absolute link target, or a
    ("rel", target) pair is not used. `market_shape` replaces known_marketplaces.json's content."""
    COUNT[0] += 1
    top = os.path.join(TMP, f"s{COUNT[0]}")
    home, mkt, out = (os.path.join(top, d) for d in ("home", "mkt", "outside"))
    proj = os.path.join(top, "proj")
    os.makedirs(proj)
    write(os.path.join(out, "x", "SKILL.md"), sk("outside", SECRET))
    write(os.path.join(out, "secret.md"), sk("secret", SECRET))
    plug = os.path.join(mkt, "plug") if how == "market" else os.path.join(top, "plug")
    os.makedirs(plug)
    for rel, text in files.items():
        write(os.path.join(plug, rel), text)
    if raw is not None:
        write(os.path.join(plug, manifest_at), raw)
    elif manifest is not None:
        write(os.path.join(plug, manifest_at), json.dumps({"name": "demo", **manifest}))
    for rel, target in (links or {}).items():
        os.makedirs(os.path.dirname(os.path.join(plug, rel)), exist_ok=True)
        os.symlink(target.replace("OUT", out), os.path.join(plug, rel))
    where = plug
    if plug_link:
        where = os.path.join(top, "link-to-plug")
        os.symlink(plug, where)
    write(os.path.join(home, "settings.json"), json.dumps({"enabledPlugins": {"demo@mk": True}}))
    if how == "install":
        write(os.path.join(home, "plugins", "installed_plugins.json"),
              json.dumps({"plugins": {"demo@mk": [{"installPath": where}]}}))
    if how == "market" or entry is not None or market_shape is not None:
        listing = {"name": "demo", "source": "./plug", **(entry or {})}
        write(os.path.join(mkt, ".claude-plugin", "marketplace.json"), json.dumps({"name": "mk", "plugins": [listing]}))
        write(os.path.join(home, "plugins", "known_marketplaces.json"),
              json.dumps(market_shape if market_shape is not None else {"mk": {"installLocation": mkt}}))
    inventory.CLAUDE_HOME = home
    inventory.MANAGED_SETTINGS = []
    del OPENED[:]
    WATCH.append(1)
    try:
        rules, _ = inventory.discover_current_rules(proj, [])
    finally:
        WATCH.pop()
    items = [r for r in rules if r["source"] == "enabled-plugin:demo@mk"]
    return where, out, items, list(OPENED)


def rel(where, items):
    return sorted(os.path.relpath(i["path"], where) for i in items)


def leaks(items):
    return [i["path"] for i in items if SECRET in (i.get("text") or "") or "/outside/" in i["path"]
            or i["path"].endswith("skills/link/SKILL.md")]


A, F, E = "skills/a/SKILL.md", "tools/fixtures/t/SKILL.md", "examples/e/SKILL.md"
BASIC = {A: sk("a"), F: sk("fixture"), E: sk("example")}

# 1. a plugin.json plugin: its skill counts, a test sample under tools/fixtures does not
w, _, it, _o0 = build({A: sk("a"), F: sk("fixture")}, manifest={})
chk("0 the audit hook records the plugin's own skill (positive control)", any(o.endswith("skills/a/SKILL.md") for o in _o0), str(_o0)[:200])
chk("1 manifest plugin: one item from skills/, the fixture does not count", rel(w, it) == [A], str(rel(w, it)))

# 2. named folders inside the plugin
w, _, it, _ = build({"custom/c/SKILL.md": sk("c"), A: sk("a")}, manifest={"skills": "./custom"})
chk("2a an ordinary named folder still counts (as today)", rel(w, it) == ["custom/c/SKILL.md", A], str(rel(w, it)))
w, _, it, _ = build({"vendor/x/SKILL.md": sk("x"), "node_modules/n/SKILL.md": sk("n")}, manifest={"skills": ["./vendor", "./node_modules"]})
chk("2b a named vendor and node_modules folder now count", rel(w, it) == ["node_modules/n/SKILL.md", "vendor/x/SKILL.md"], str(rel(w, it)))
w, _, it, _ = build({"real/r/SKILL.md": sk("r")}, manifest={"skills": "./via"}, links={"via": "../plug/real"})
chk("2c a named linked folder that stays inside the plugin counts", rel(w, it) == ["via/r/SKILL.md"], str(rel(w, it)))

# 3. a SKILL.md that is a link to a readable file outside: no path, no text, never opened
rows = {
    "good plugin.json": dict(manifest={}),
    "no plugin.json": dict(manifest=None, how="market"),
    "broken plugin.json": dict(raw="{not json"),
    "marketplace entry with skills key": dict(manifest={}, entry={"skills": ["./skills"]}),
}
for label, kw in rows.items():
    w, out, it, opened = build({A: sk("a")}, links={"skills/link/SKILL.md": "OUT/secret.md"}, **kw)
    chk(f"3 outside link, {label}: no item has its text or path", leaks(it) == [], str(leaks(it)))
    chk(f"3 outside link, {label}: the outside file is never opened",
        os.path.realpath(os.path.join(out, "secret.md")) not in opened)
    chk(f"3 outside link, {label}: the plugin's own skill still counts", A in rel(w, it), str(rel(w, it)))

# 4. a `skills` path that leaves the plugin
w, out, it, opened = build({}, manifest={"skills": "../outside/x"})
chk("4a skills ../x: nothing from outside", rel(w, it) == [] and leaks(it) == [], str(rel(w, it)))
w, out, it, opened = build({}, manifest={"skills": "./custom"}, links={"custom": "OUT"})
chk("4b skills names a linked folder that leaves the plugin: nothing from outside", rel(w, it) == [] and leaks(it) == [], str(rel(w, it)))

# 5. the wide search, as today, for each of its three reasons (a nested sample counts here, as today)
WIDE = sorted([A, F, E])
w, _, it, _ = build(BASIC, manifest=None, how="market")
chk("5a no plugin.json: the wide search", rel(w, it) == WIDE, str(rel(w, it)))
w, _, it, _ = build(BASIC, raw="[1, 2]")
chk("5b plugin.json that is not an object: the wide search", rel(w, it) == WIDE, str(rel(w, it)))
w, _, it, _ = build(BASIC, raw="{not json")
chk("5b plugin.json that can't be read: the wide search", rel(w, it) == WIDE, str(rel(w, it)))
w, _, it, _ = build(BASIC, manifest={}, entry={"skills": ["./skills"]})
chk("5c marketplace entry with a skills key: the wide search", rel(w, it) == WIDE, str(rel(w, it)))
for label, val in (("null", None), ("empty list", [])):
    w, _, it, _ = build(BASIC, manifest={}, entry={"skills": val})
    chk(f"5c a skills key of {label} counts by being there", rel(w, it) == WIDE, str(rel(w, it)))

# 6. the plugin's own folder reached by a link
w, _, it, _ = build({A: sk("a")}, manifest={}, plug_link=True)
chk("6 the plugin's folder is a link: its skills count, with the path as found", rel(w, it) == [A] and it[0]["path"].startswith(w), str(rel(w, it)))

# 7. the group's sample, read as the target and as an enabled plugin
SAMPLE = {A: sk("a"), "extra/b/SKILL.md": sk("b"), F: sk("fixture")}
w, _, it, _ = build(SAMPLE, manifest={"skills": "./extra"})
want = ["extra/b/SKILL.md", A]
chk("7 enabled plugin lists the two skills", rel(w, it) == want, str(rel(w, it)))
tgt = inventory.inventory_target(w)
got = sorted(os.path.relpath(s["path"], w) if os.path.isabs(s["path"]) else s["path"] for s in tgt["skills"] if not s.get("refused"))
chk("7 the same plugin read as the target lists the same two skills", got == want, str(got))

# manifest lookup follows the target's order
w, _, it, _ = build({A: sk("a"), F: sk("fixture")}, manifest={}, manifest_at="plugin.json", how="market")
chk("8 a plugin.json at the root alone counts as the manifest", rel(w, it) == [A], str(rel(w, it)))
w, _, it, _ = build({A: sk("a"), F: sk("fixture")}, manifest={}, how="market", manifest_at="plugin.json",
                    links={".claude-plugin/plugin.json": "OUT/secret.md"})
chk("8 a linked-out .claude-plugin/plugin.json is refused, the root plugin.json is used", rel(w, it) == [A], str(rel(w, it)))
w, _, it, _ = build(BASIC, manifest=None, how="market", links={".claude-plugin/plugin.json": "OUT/secret.md"})
chk("8 only a linked-out plugin.json: the wide search", rel(w, it) == WIDE, str(rel(w, it)))

# an entry or settings file of the wrong shape counts as "no skills key" and never stops the run
for label, shape in (("known_marketplaces a list", []), ("a market that isn't an object", {"mk": 5}),
                     ("installLocation not a string", {"mk": {"installLocation": 7}}),
                     ("a missing installLocation", {"mk": {}})):
    w, _, it, _ = build({A: sk("a"), F: sk("fixture")}, manifest={}, entry={}, market_shape=shape)
    chk(f"9 {label}: the manifest still decides", rel(w, it) == [A], str(rel(w, it)))
w, _, it, _ = build({A: sk("a"), F: sk("fixture")}, manifest={}, entry={"skills": "./x"}, market_shape={"mk": {"installLocation": 7}})
chk("9 a bad market with a good manifest does not turn on the wide search", rel(w, it) == [A], str(rel(w, it)))
w, _, it, _ = build({A: sk("a"), F: sk("fixture")}, manifest={})
mkt_json = os.path.join(os.path.dirname(w), "home", "plugins", "known_marketplaces.json")
write(mkt_json, json.dumps({"mk": {"installLocation": os.path.join(os.path.dirname(w), "mkt")}}))
for label, body in (("marketplace.json a list", "[]"), ("plugins not a list", '{"plugins": 3}'),
                    ("an entry that isn't an object", '{"plugins": [4, null, "x"]}'), ("marketplace.json unreadable", "{x")):
    write(os.path.join(os.path.dirname(w), "mkt", ".claude-plugin", "marketplace.json"), body)
    rules, _ = inventory.discover_current_rules(os.path.join(os.path.dirname(w), "proj"), [])
    its = [r for r in rules if r["source"] == "enabled-plugin:demo@mk"]
    chk(f"9 {label}: the manifest still decides", rel(w, its) == [A], str(rel(w, its)))

shutil.rmtree(TMP, ignore_errors=True)
print(f"{checks - fail}/{checks} checks passed")
sys.exit(1 if fail else 0)
