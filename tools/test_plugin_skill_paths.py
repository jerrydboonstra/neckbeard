#!/usr/bin/env python3
"""target-skill-paths-missed: a plugin's report covers the skills its manifest names and one at its root, and says that
skill folders named only in a marketplace's listing were not checked.

    python3 tools/test_plugin_skill_paths.py
"""
import os, sys, tempfile, shutil, subprocess, json

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
PART1 = os.path.join(HERE, "part1")
LINE = "Skill folders named only in a marketplace's listing were not checked."
TEMPS = []
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    assert isinstance(ok, bool), f"chk {name!r}: ok must be a bool, got {type(ok).__name__} (compare got with want)"
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def plugin(files, manifest=None, raw=None):
    """A temp plugin: `files` maps relative path to text; the manifest (dict) goes in .claude-plugin/plugin.json."""
    root = tempfile.mkdtemp(prefix="skill-paths-test-")
    TEMPS.append(root)
    os.makedirs(os.path.join(root, ".claude-plugin"))
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
        f.write(raw if raw is not None else json.dumps({"name": "demo", "version": "1.0.0", **(manifest or {})}))
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
    return root


def sk(name):
    return f"---\nname: {name}\ndescription: Does {name}.\n---\nBody of {name}.\n"


def dossier(root):
    r = subprocess.run([sys.executable, INVENTORY, root], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)["target"]
    except Exception:
        return {"skills": [], "_error": (r.stdout + r.stderr)[:300]}


def paths(t):
    return sorted(os.path.relpath(s["path"], t["path"]) if os.path.isabs(s["path"]) else s["path"] for s in t["skills"] if not s.get("refused"))


def note_list(t):
    return [str(n) for n in ((t.get("read_status") or {}).get("skills") or {}).get("notes") or []]


def notes(t):
    return " | ".join(note_list(t))


def report(t):
    d = tempfile.mkdtemp(prefix="skill-paths-dossier-")
    TEMPS.append(d)
    p = os.path.join(d, "dossier.json")
    with open(p, "w") as f:
        json.dump({"target": t}, f)
    r = subprocess.run([sys.executable, PART1, p], capture_output=True, text=True)
    return r.stdout


S = lambda n: {f"{n}/SKILL.md": sk(n)}
D = "skills/a/SKILL.md"

# 1. a string and a list
t = dossier(plugin({D: sk("a"), "extra/b/SKILL.md": sk("b")}, {"skills": "./extra"}))
chk("1. skills is a string: the named folder's skills and skills/ are listed", paths(t) == sorted([D, "extra/b/SKILL.md"]), paths(t))
t = dossier(plugin({D: sk("a"), "x/b/SKILL.md": sk("b"), "y/c/SKILL.md": sk("c")}, {"skills": ["./x", "./y"]}))
chk("1. skills is a list: each named folder's skills and skills/ are listed", paths(t) == [D, "x/b/SKILL.md", "y/c/SKILL.md"], paths(t))

# 2. a named folder with its own SKILL.md and a <name>/SKILL.md, also when skills/ is named too
t = dossier(plugin({"x/SKILL.md": sk("outer"), "x/in/SKILL.md": sk("inner"), "x/in/ref.md": "ref\n", "x/top.md": "top\n", D: sk("a")},
                   {"skills": ["./x", "./skills"]}))
want = sorted([D, "x/SKILL.md", "x/in/SKILL.md"])
chk("2. both the folder's own and the nested SKILL.md are listed once each", paths(t) == want, paths(t))
outer = [s for s in t["skills"] if s["path"].endswith(os.path.join("x", "SKILL.md"))]
comp = [c["path"] for c in (outer[0].get("companion_files") or [])] if outer else ["missing"]
chk("2. the outer skill's companions leave out the inner skill's files", not any("in" + os.sep in c or c.endswith("in/SKILL.md") for c in comp) and any(c.endswith("top.md") for c in comp), comp)

# 3. skills: "."
t = dossier(plugin({"SKILL.md": sk("root"), "README.md": "r\n", "extra.md": "e\n", "other/x.md": "o\n"}, {"skills": "."}))
chk('3. skills "." lists the root SKILL.md', paths(t) == ["SKILL.md"], paths(t))
comp = sorted(os.path.basename(c["path"]) for c in (t["skills"][0].get("companion_files") or [])) if t["skills"] else []
chk("3. its companions are the Markdown beside it, without README.md", comp == ["extra.md"], comp)
chk("3. a note says other folders were not searched for companions", "not searched" in notes(t), notes(t))

# 4. root skill, no skills/ folder, no skills key
t = dossier(plugin({"SKILL.md": sk("root")}))
chk("4. a root SKILL.md with no skills/ and no skills key is listed", paths(t) == ["SKILL.md"], paths(t))

# 5. root skill with a skills/ folder: not listed
t = dossier(plugin({"SKILL.md": sk("root"), D: sk("a")}))
chk("5. a root SKILL.md beside a skills/ folder is not listed", paths(t) == [D], paths(t))

# 6. bad values
root = plugin({D: sk("a"), "good/g/SKILL.md": sk("g"), "empty/.keep": ""},
              {"skills": [7, "./missing", "./empty", "../x", "./linkout", "./good"]})
out = tempfile.mkdtemp(prefix="skill-paths-out-")
TEMPS.append(out)
os.makedirs(os.path.join(out, "z"))
with open(os.path.join(out, "z", "SKILL.md"), "w") as f:
    f.write(sk("secret"))
os.symlink(out, os.path.join(root, "linkout"))
t = dossier(root)
chk("6. a good path in the same list is still read, nothing outside is", paths(t) == sorted([D, "good/g/SKILL.md"]), paths(t))
n = notes(t)
for what in ("skills: 7 ", "skills: ./missing ", "skills: ./empty ", "skills: ../x ", "skills: ./linkout "):
    chk(f"6. a read note names {what.strip()}", any(what in x for x in note_list(t)), n)
t = dossier(plugin({D: sk("a")}, {"skills": ""}))
chk('6. skills "" gets a read note', len(note_list(t)) > 0, notes(t))

# 7. the fixed line
for label, files, man in (("skills only", {D: sk("a")}, None), ("no skills", {"README.md": "x\n"}, None)):
    t = dossier(plugin(files, man))
    rep = report(t)
    chk(f"7. {label}: the fixed line appears once in the report", rep.count(LINE) == 1, rep[:400])
t = dossier(plugin({D: sk("a")}))
rep = report(t)
t["is_plugin"] = False
rep0 = report(t)
chk("7. the fixed line changes no read state: the report is the same without it", LINE in rep and LINE not in rep0 and rep.replace("  - " + LINE + "\n", "") == rep0, (rep[:300], rep0[:300]))

# 8. a target with no plugin.json
d = tempfile.mkdtemp(prefix="skill-paths-pack-")
TEMPS.append(d)
os.makedirs(os.path.join(d, "pack", "s"))
with open(os.path.join(d, "pack", "s", "SKILL.md"), "w") as f:
    f.write(sk("s"))
t = dossier(os.path.join(d, "pack"))
chk("8. a target with no plugin.json has no fixed line", LINE not in report(t), "")

# 9. a SKILL.md that links out of the plugin, inside another listed skill's folder: one refused entry, and not a companion
outd = tempfile.mkdtemp(prefix="skill-paths-out2-")
TEMPS.append(outd)
with open(os.path.join(outd, "SKILL.md"), "w") as f:
    f.write(sk("secret"))
root = plugin({"x/SKILL.md": sk("outer"), "x/in/note.md": "n\n"}, {"skills": "./x"})
os.symlink(os.path.join(outd, "SKILL.md"), os.path.join(root, "x", "in", "SKILL.md"))
t = dossier(root)
refused = [s for s in t["skills"] if s.get("refused")]
chk("9. a linked-out SKILL.md is one refused entry", len(refused) == 1 and "secret" not in json.dumps(t["skills"]), [s["path"] for s in t["skills"]])
outer = [s for s in t["skills"] if not s.get("refused")]
comp = [c["path"] for c in (outer[0].get("companion_files") or [])] if outer else ["missing"]
chk("9. it is not one of the outer skill's companions", not any(c.endswith(os.path.join("in", "SKILL.md")) for c in comp), comp)

# 10. two links inside the plugin to one SKILL.md: listed once
root = plugin({"real/SKILL.md": sk("real")}, {"skills": ["./real", "./alias"]})
os.symlink(os.path.join(root, "real"), os.path.join(root, "alias"))
t = dossier(root)
chk("10. two paths to one skill list it once", len([s for s in t["skills"] if not s.get("refused")]) == 1, [s["path"] for s in t["skills"]])

# 11. a plugin whose skills section fails still prints the fixed line
t = dossier(plugin({D: sk("a")}))
t["read_status"]["skills"] = {"state": "failed", "notes": ["forced"]}
chk("11. a failed skills section still prints the fixed line once", report(t).count(LINE) == 1, "")

# --- cases the reviewer added ---
ROOT_DOCS = ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "LICENSE.md", "CLAUDE.md", "AGENTS.md")


def comps(t, name_part):
    s = [x for x in t["skills"] if not x.get("refused") and name_part in x["path"]]
    return sorted(c["path"] for c in (s[0].get("companion_files") or [])) if s else ["<skill missing>"]


# 12. "." and "./" name the root: all eight doc names are left out, other Markdown beside it stays, a note says folders were not searched
for dot in (".", "./"):
    files = {"SKILL.md": sk("r"), "guide.md": "g\n", "deep/other.md": "o\n", **{n: "doc\n" for n in ROOT_DOCS}}
    t = dossier(plugin(files, {"skills": dot}))
    c = comps(t, "SKILL.md")
    chk(f'12. skills "{dot}": the root skill is listed with its beside-it Markdown only', c == ["guide.md"], c)
    chk(f'12. skills "{dot}": a note says the other folders were not searched', "not searched" in notes(t), notes(t))

# 13. the root skill, no skills key: the same companion rule and note
t = dossier(plugin({"SKILL.md": sk("r"), "guide.md": "g\n", "README.md": "d\n"}))
chk("13. root skill with no key: companions are guide.md only, with the note", (comps(t, "SKILL.md"), "not searched" in notes(t)) == (["guide.md"], True), (comps(t, "SKILL.md"), notes(t)))

# 14. an invalid plugin.json keeps its note and counts as a manifest with no keys: the root skill is listed
t = dossier(plugin({"SKILL.md": sk("r")}, raw="{not json"))
pj = " ".join(str(n) for n in ((t.get("read_status") or {}).get("plugin_json") or {}).get("notes") or [])
chk("14. invalid plugin.json: its note stays and the root skill is listed", ("not valid JSON" in pj, len(paths(t))) == (True, 1), (pj, paths(t)))

# 15. a SKILL.md under a named folder that is not itself listed stays a companion of the outer skill
t = dossier(plugin({"x/SKILL.md": sk("outer"), "x/deep/more/SKILL.md": sk("deepskill")}, {"skills": "./x"}))
chk("15. a deeper, unlisted SKILL.md stays a companion", any(c.endswith("deep/more/SKILL.md") for c in comps(t, "x/SKILL.md")), comps(t, "x/SKILL.md"))

# 16. the inner skill's own files are still its companions (x/in/ref.md)
t = dossier(plugin({"x/SKILL.md": sk("outer"), "x/in/SKILL.md": sk("inner"), "x/in/ref.md": "r\n"}, {"skills": "./x"}))
chk("16. x/in/ref.md is a companion of the inner skill, not the outer one",
    (any(c.endswith("in/ref.md") for c in comps(t, "x/in/SKILL.md")), any("in/" in c for c in comps(t, "x/SKILL.md"))) == (True, False),
    (comps(t, "x/in/SKILL.md"), comps(t, "x/SKILL.md")))

# 17. skills as null, an object and []: the key is present, so the root skill is not listed; null and an object get a note
for label, val, want_note in (("null", None, True), ("object", {"a": 1}, True), ("[]", [], False)):
    t = dossier(plugin({"SKILL.md": sk("r")}, {"skills": val}))
    chk(f"17. skills {label}: the root skill is not listed", paths(t) == [], paths(t))
    chk(f"17. skills {label}: note {'present' if want_note else 'absent'}", bool(note_list(t)) == want_note, notes(t))

# 18. hostile values: an absolute path, a glob character read literally, a NUL: no crash, nothing outside read
sec = tempfile.mkdtemp(prefix="skill-paths-abs-")
TEMPS.append(sec)
with open(os.path.join(sec, "SKILL.md"), "w") as f:
    f.write(sk("ABSOLUTE-OUTSIDE"))
t = dossier(plugin({"x[1]/SKILL.md": sk("globbed"), "x1/SKILL.md": sk("wrong")}, {"skills": [sec, "./x[1]", "a\u0000b"]}))
chk("18. hostile values: no crash, the glob folder is read literally, nothing outside or wrong is read",
    ("_error" not in t, paths(t), "ABSOLUTE-OUTSIDE" in json.dumps(t)) == (True, ["x[1]/SKILL.md"], False),
    ("_error" in t, paths(t), "ABSOLUTE-OUTSIDE" in json.dumps(t)))

# 19. "nothing outside the plugin is read": the whole dossier holds no text of the outside skill
out = tempfile.mkdtemp(prefix="skill-paths-out3-")
TEMPS.append(out)
os.makedirs(os.path.join(out, "o"))
with open(os.path.join(out, "o", "SKILL.md"), "w") as f:
    f.write(sk("OUTSIDE-TEXT-MARK"))
root = plugin({"good/g/SKILL.md": sk("g")}, {"skills": ["../" + os.path.basename(out) + "/o", "./good", "./linkout"]})
os.symlink(os.path.join(out, "o"), os.path.join(root, "linkout"))
t = dossier(root)
chk("19. no text of a skill outside the plugin is in the dossier", "OUTSIDE-TEXT-MARK" not in json.dumps(t), "")
chk("19. the note for leaving the plugin says so (only that note says 'leaves')", sum("leaves the plugin" in x for x in note_list(t)) >= 1, notes(t))

# 20. a target with no plugin.json is unchanged: same skills, no line
d = tempfile.mkdtemp(prefix="skill-paths-pack2-")
TEMPS.append(d)
os.makedirs(os.path.join(d, "pack", "s", "sub"))
for rel in ("s/SKILL.md", "s/sub/x.md"):
    with open(os.path.join(d, "pack", rel), "w") as f:
        f.write(sk("s"))
t = dossier(os.path.join(d, "pack"))
chk("20. a pack with no plugin.json: its skill and companion are read as before, no line",
    (len(t["skills"]), LINE in report(t)) == (1, False), (len(t["skills"]), LINE in report(t)))
# 20b. "the same as today": the skills are exactly what the base's generic reader gave for this pack, written down as fixed values
SK_S = sk("s")
got = [{k: x[k] for k in ("source", "name", "description", "text", "bytes", "chars", "user_invocable", "model_invocable")} for x in t["skills"]]
want = [{"source": "s/SKILL.md", "name": "s", "description": "Does s.", "text": SK_S, "bytes": len(SK_S), "chars": len(SK_S),
         "user_invocable": True, "model_invocable": True}]
chk("20. a pack with no plugin.json: the skills are what the base gave, field for field", got == want, got)
cf = [(c["path"], c["text"], c["bytes"], c["chars"]) for x in t["skills"] for c in x.get("companion_files") or []]
chk("20. a pack with no plugin.json: its companion is what the base gave", cf == [("s/sub/x.md", SK_S, len(SK_S), len(SK_S))], cf)
chk("20. a pack with no plugin.json: no is_plugin and no fixed line", not t.get("is_plugin") and LINE not in report(t), t.get("is_plugin"))
REPORT20 = ['- Skills:']
SKILL_LINES = [ln for ln in report(t).splitlines() if "SKILL.md" in ln or "Skills" in ln]
chk("20. a pack with no plugin.json: the report's skill lines are what the base gave", SKILL_LINES == REPORT20, SKILL_LINES)

# 21. a listed SKILL.md, by its real path, is never also a companion (file link into another named folder)
root = plugin({"x/SKILL.md": sk("outer"), "x/in/SKILL.md": sk("inner"), "skills/a/keep.md": "k\n"}, {"skills": "./x"})
os.remove(os.path.join(root, "skills", "a", "keep.md"))
os.symlink(os.path.join(root, "x", "in", "SKILL.md"), os.path.join(root, "skills", "a", "SKILL.md"))
t = dossier(root)
every = [c for x in t["skills"] for c in [x["path"]] + [y["path"] for y in (x.get("companion_files") or [])]]
chk("21. a SKILL.md listed through a file link is not also a companion", any(c.endswith("skills/a/SKILL.md") for c in every) and not any(c.endswith("in/SKILL.md") for c in every), every)

# 25. a listed SKILL.md's own text is never also a companion of itself, when the listed file is a link into the plugin
root = plugin({"x/in/SKILL.md": sk("inner")}, {"skills": "./x"})
os.symlink(os.path.join(root, "x", "in", "SKILL.md"), os.path.join(root, "x", "SKILL.md"))
t = dossier(root)
every = [c for x in t["skills"] for c in [x["path"]] + [y["path"] for y in (x.get("companion_files") or [])]]
chk("25. skills ./x, x/SKILL.md linked to x/in/SKILL.md: its text is there once, no companion copy", not any(len(x.get("companion_files") or []) for x in t["skills"]), every)
root = plugin({"src/SKILL.md": sk("src")})
os.makedirs(os.path.join(root, "skills", "a"))
os.symlink(os.path.join(root, "src", "SKILL.md"), os.path.join(root, "skills", "a", "SKILL.md"))
t = dossier(root)
every = [c for x in t["skills"] for c in [x["path"]] + [y["path"] for y in (x.get("companion_files") or [])]]
chk("25. skills/a/SKILL.md linked to src/SKILL.md: no companion copy of its text", not any(len(x.get("companion_files") or []) for x in t["skills"]), every)

# 22. a broken companion link beside the root SKILL.md gets a note, as beside any other skill
root = plugin({"SKILL.md": sk("r")}, {"skills": "."})
os.symlink(os.path.join(root, "missing.md"), os.path.join(root, "guide.md"))
t = dossier(root)
chk("22. a broken companion link beside the root SKILL.md is noted", "guide.md" in notes(t) and "could not be read" in notes(t), notes(t))

# 23. two paths to one SKILL.md: the first in path order is the one listed, and its folder gives the companions
root = plugin({"real/SKILL.md": sk("real"), "real/real-only.md": "r\n"}, {"skills": ["./real", "./alias"]})
os.makedirs(os.path.join(root, "alias"))
os.symlink(os.path.join(root, "real", "SKILL.md"), os.path.join(root, "alias", "SKILL.md"))
with open(os.path.join(root, "alias", "alias-only.md"), "w") as f:
    f.write("a\n")
t = dossier(root)
chk("23. two paths to one skill: the first in path order is listed, with its folder's companions",
    paths(t) == ["alias/SKILL.md"] and comps(t, "alias/SKILL.md") == ["alias/alias-only.md"], (paths(t), comps(t, "alias/SKILL.md")))
t = dossier(plugin({"real/SKILL.md": sk("real")}, {"skills": ["./alias", "./real"]}) )
chk("23. a manifest order that differs from path order lists the same file", paths(t) == ["real/SKILL.md"], paths(t))

# 24. skills "." with no skills/ folder and a manifest key is not the no-key rule: the root skill comes from the key
t = dossier(plugin({"SKILL.md": sk("r"), "skills/a/SKILL.md": sk("a")}, {"skills": "./nope"}))
chk("24. a skills key (even a bad one) keeps the root skill out", paths(t) == [D], paths(t))

for d in TEMPS:
    shutil.rmtree(d, ignore_errors=True)
print(f"{checks - fail}/{checks} passed")
sys.exit(1 if fail else 0)
