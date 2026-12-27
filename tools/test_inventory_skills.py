#!/usr/bin/env python3
"""skip-disabled-skill-cost: the inventory records, for each skill, whether Claude Code puts its description in every session.
A skill whose frontmatter sets `disable-model-invocation: true` (YAML true, or the string "true" in any case) loads only when the
user calls it by name, so its dossier entry has model_invocable false; with the key absent or false it is true.

    python3 tools/test_inventory_skills.py
"""
import os, sys, tempfile, shutil, subprocess, json

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
TEMPS = []
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def skill_entries(frontmatter_lines, plugin=True):
    """The dossier's skills for one SKILL.md with these frontmatter lines, read by running the inventory on a temp target."""
    root = tempfile.mkdtemp(prefix="inv-skills-test-")
    TEMPS.append(root)
    if plugin:
        os.makedirs(os.path.join(root, ".claude-plugin"))
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "demo", "version": "1.0.0"}, f)
    os.makedirs(os.path.join(root, "skills", "x"))
    with open(os.path.join(root, "skills", "x", "SKILL.md"), "w") as f:
        f.write("---\nname: x\ndescription: Does x.\n" + "".join(l + "\n" for l in frontmatter_lines) + "---\nBody.\n")
    r = subprocess.run([sys.executable, INVENTORY, root], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)["target"]["skills"]
    except Exception:
        return [{"error": (r.stdout + r.stderr)[:300]}]


CASES = [
    ("key true (YAML)", ["disable-model-invocation: true"], False),
    ('key "True" (string)', ['disable-model-invocation: "True"'], False),
    ('key "TRUE" (string)', ['disable-model-invocation: "TRUE"'], False),
    ("key false", ["disable-model-invocation: false"], True),
    ("key absent", [], True),
]
for plugin in (True, False):
    for name, fm, want in CASES:
        got = skill_entries(fm, plugin)
        chk(f"3. {'a plugin' if plugin else 'a plain pack'}, {name}: model_invocable is {want}",
            len(got) == 1 and got[0].get("model_invocable") is want, got)

# 4. skill-link-misses-tools: the script's first stderr line names the tools folder, found from its own real path.
SKILL_DIR = os.path.join(NB, "skills", "neckbeard")


def tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    TEMPS.append(d)
    return os.path.realpath(d)


def small_target(extra=None):
    root = tmp("inv-target-")
    os.makedirs(os.path.join(root, ".claude-plugin"))
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
        json.dump({"name": "demo", "version": "1.0.0"}, f)
    os.makedirs(os.path.join(root, "skills", "x"))
    with open(os.path.join(root, "skills", "x", "SKILL.md"), "w") as f:
        f.write("---\nname: x\ndescription: Does x.\n---\nBody.\n" + (extra or ""))
    return root


def fake_tools(root):
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    for n in ("vet", "rule-units", "vet-units.md"):
        open(os.path.join(root, "tools", n), "w").write("x\n")


def clone_layout(name="neckbeard"):
    """A neckbeard-shaped root: plugin.json, tools/, and the real skill folder copied in."""
    root = tmp("inv-clone-")
    os.makedirs(os.path.join(root, ".claude-plugin"))
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
        json.dump({"name": name, "version": "1.0.0"}, f)
    fake_tools(root)
    shutil.copytree(SKILL_DIR, os.path.join(root, "skills", "neckbeard"), ignore=shutil.ignore_patterns("__pycache__"))
    return root


def run_inv(script, target):
    r = subprocess.run([sys.executable, script, target], capture_output=True, text=True, cwd=tmp("inv-cwd-"))
    first = r.stderr.split("\n", 1)[0]
    return r, first


clone = clone_layout()
home = tmp("inv-home-")
os.makedirs(os.path.join(home, "skills"))
os.symlink(os.path.join(clone, "skills", "neckbeard"), os.path.join(home, "skills", "neckbeard"))
r, first = run_inv(os.path.join(home, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. a linked skill folder: the first stderr line names the clone's real tools folder",
    first == "tools: " + os.path.join(clone, "tools"), repr(first))

home2 = tmp("inv-home-")
os.makedirs(os.path.join(home2, "skills"))
shutil.copytree(SKILL_DIR, os.path.join(home2, "skills", "neckbeard"), ignore=shutil.ignore_patterns("__pycache__"))
fake_tools(home2)   # an unrelated tools/vet two folders up
r, first = run_inv(os.path.join(home2, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. a copied skill folder with an unrelated tools/vet two up: tools: none", first == "tools: none", repr(first))

home3 = tmp("inv-home-")
os.makedirs(os.path.join(home3, "skills"))
shutil.copytree(SKILL_DIR, os.path.join(home3, "skills", "neckbeard"), ignore=shutil.ignore_patterns("__pycache__"))
r, first = run_inv(os.path.join(home3, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. a copied skill folder with nothing two up: tools: none", first == "tools: none", repr(first))

wrong = clone_layout(name="other")
r, first = run_inv(os.path.join(wrong, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. a root whose plugin.json is not neckbeard: tools: none", first == "tools: none", repr(first))

partial = clone_layout()
os.remove(os.path.join(partial, "tools", "vet-units.md"))
r, first = run_inv(os.path.join(partial, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. a root missing tools/vet-units.md: tools: none", first == "tools: none", repr(first))

r, first = run_inv(INVENTORY, small_target())
chk("4. run from the repo: the line names the repo's tools", first == "tools: " + os.path.join(os.path.realpath(NB), "tools"), repr(first))
r, first = run_inv(os.path.join(clone, "skills", "neckbeard", "inventory.py"), small_target())
chk("4. run from a plugin folder: the line names that folder's tools", first == "tools: " + os.path.join(clone, "tools"), repr(first))

r, first = run_inv(INVENTORY, small_target())
try:
    json.loads(r.stdout)
    ok = True
except Exception:
    ok = False
chk("4. without --out, stdout still parses as JSON", ok, r.stdout[:200])

r, first = run_inv(os.path.join(home3, "skills", "neckbeard", "inventory.py"), small_target("tools: /somewhere\n"))
chk("4. a target line 'tools: /somewhere' does not become the first line", first == "tools: none", repr(first))
r, first = run_inv(INVENTORY, small_target("tools: /somewhere\n"))
bad = subprocess.run([sys.executable, INVENTORY], capture_output=True, text=True, cwd=tmp("inv-cwd-"))   # no target: argparse refuses
chk("4. a usage error still starts with the tools line", bad.returncode != 0 and bad.stderr.split("\n", 1)[0] == "tools: " + os.path.join(os.path.realpath(NB), "tools"), repr(bad.stderr[:120]))
chk("4. target text is never echoed to stderr", "/somewhere" not in r.stderr, r.stderr[:200])
chk("4. a look-alike line in the target leaves the repo's own line first", first == "tools: " + os.path.join(os.path.realpath(NB), "tools"), repr(first))

for t_ in TEMPS:
    shutil.rmtree(t_, ignore_errors=True)
print(f"test_inventory_skills: {fail} failed" if fail else "test_inventory_skills: all passed")
sys.exit(1 if fail else 0)
