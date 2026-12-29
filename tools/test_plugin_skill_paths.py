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
for what in ("7", "./missing", "./empty", "../x", "./linkout"):
    chk(f"6. a read note names {what}", any(what in x for x in note_list(t)), n)
t = dossier(plugin({D: sk("a")}, {"skills": ""}))
chk('6. skills "" gets a read note', len(note_list(t)) > 0, notes(t))

# 7. the fixed line
for label, files, man in (("skills only", {D: sk("a")}, None), ("no skills", {"README.md": "x\n"}, None)):
    t = dossier(plugin(files, man))
    rep = report(t)
    chk(f"7. {label}: the fixed line appears once in the report", rep.count(LINE) == 1, rep[:400])
t = dossier(plugin({D: sk("a")}))
rep = report(t)
chk("7. the fixed line changes no read state: skills still read in full", "Skills:" in rep and "partly read" not in rep.split("Skills:")[1].split("\n")[0], rep[:400])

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
chk("9. a linked-out SKILL.md is one refused entry", len(refused) == 1 and not any("secret" in (s.get("text") or "") for s in t["skills"]), [s["path"] for s in t["skills"]])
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

for d in TEMPS:
    shutil.rmtree(d, ignore_errors=True)
print(f"{checks - fail}/{checks} passed")
sys.exit(1 if fail else 0)
