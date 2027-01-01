#!/usr/bin/env python3
"""tools-value-reserved-start: an unquoted allowed-tools value, or list item, that starts with a character YAML reserves is not read.

    python3 tools/test_skill_run_values.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
VET = os.path.join(HERE, "vet")
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:500]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="skill-run-values-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
GREEN, YELLOW, ORANGE, RED = "🟩", "🟨", "🟧", "🟥"
SK = "skills/s/SKILL.md"


def plugin(files):
    root = os.path.join(temp(), "p")
    for rel, text in {".claude-plugin/plugin.json": json.dumps({"name": "demo", "version": "1.0.0"}), **files}.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    return root


def look(root):
    """(the dossier's target, the facts report, the Live surface row as (colour, text))."""
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    t = json.loads(r.stdout)["target"] if r.returncode == 0 else {"_error": r.stderr[-400:]}
    out = os.path.join(temp(), "report.md")
    v = subprocess.run([VET, root, out, "--facts"], env=ENV, capture_output=True, text=True)
    rep = open(out, encoding="utf-8").read() if v.returncode == 0 else "VET FAILED: " + v.stderr[-400:]
    row = next((l for l in rep.split("\n") if "| Live surface |" in l), "")
    m = re.match(r"\|\s*(\S+)\s*\|\s*Live surface\s*\|\s*(.*?)\s*\|\s*$", row)
    return t, rep, (m.group(1), m.group(2)) if m else ("", row)


def skill(body, fm="", name="s"):
    return {f"skills/{name}/SKILL.md": f"---\nname: {name}\ndescription: d\n{fm}---\n{body}\n"}


def cmd(body, fm="", name="c"):
    return {f"commands/{name}.md": f"---\ndescription: d\n{fm}---\n{body}\n"}


def run(files):
    return look(plugin(files))


def tools_of(t):
    return [(a.get("file"), a.get("values")) for a in (t.get("skill_run") or {}).get("allowed_tools", [])]


def gaps_of(t):
    return sorted((g.get("file"), g.get("why")) for g in (t.get("skill_run") or {}).get("gaps", []))


sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))
import inventory_skillrun as SR


# 8. an unquoted value or item that starts with a character YAML reserves is a gap, never a list of tools
def value_of(fm):
    return SR.allowed_tools(f"---\nname: s\n{fm}---\nx\n")


for odd in ("|-#", ">#", "|x", "|2x", "> Read", "@Read", "`Read`", "%Read", "}Read", "]Read", ",Read", "? Read", "- Read", ": Read", "* Read"):
    got = value_of(f"allowed-tools: {odd}\n  # Bash(*)\n")
    chk(f"8. a value {odd!r} is a gap", got[0] == "unreadable", got)
for odd in ("@Read", "- Read", "|", "> x"):
    got = value_of(f"allowed-tools:\n  - Read\n  - {odd}\n")
    chk(f"8. a list item {odd!r} is a gap", got[0] == "unreadable", got)
got = value_of("allowed-tools: [Read, @x]\n")
chk("8. an item of an inline list is a gap", got[0] == "unreadable", got)
for odd in ("-\tRead", "?\tRead", ":\tRead", "*\tRead", "-", "?", ":", "- # x"):
    got = value_of(f"allowed-tools: {odd}\n")
    chk(f"8. a value {odd!r} is a gap", got[0] == "unreadable", got)
for odd in ("-\tRead", "?\tRead", "-", "?", ":"):
    got = value_of(f"allowed-tools:\n  - Read\n  - {odd}\n")
    chk(f"8. a list item {odd!r} is a gap", got[0] == "unreadable", got)
for ordinary in ("-x", "?x", ":x", "* # c"):
    got = value_of(f"allowed-tools: {ordinary}\n")
    chk(f"8. an ordinary value {ordinary!r} is read", got[0] not in ("unreadable", "none") and got[1], got)
t, rep, live = run(skill("x", "allowed-tools: '@Read'\n"))
chk("8. a quoted value reads as a list", tools_of(t) == [(SK, ["@Read"])] and not gaps_of(t), (tools_of(t), gaps_of(t)))
t, rep, live = run(skill("x", "allowed-tools: @Read\n"))
chk("8. the report's Live surface is not green", (SK, "allowed-tools-unreadable") in gaps_of(t) and live[0] not in ("", GREEN), (gaps_of(t), live))
for ordinary in ("Read", "Bash(git *)", "*", '"- Read"', "'|x'", '"@a Read"', "[Read, '@x']"):
    got = value_of(f"allowed-tools: {ordinary}\n")
    chk(f"8. an ordinary value {ordinary!r} is read", got[0] not in ("unreadable", "none") and got[1], got)
for head in ("|", ">", "|-", ">-", "|2"):
    got = value_of(f"allowed-tools: {head}\n  Read\n")
    chk(f"8. a block under {head!r} is read", got == value_of("allowed-tools: Read\n"), got)

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
