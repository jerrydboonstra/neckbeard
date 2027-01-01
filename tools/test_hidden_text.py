#!/usr/bin/env python3
"""hidden-text-marked: characters a person can't see are found in the text neckbeard reads, named in the facts part with file, lines and count,
and printed as codes (‹U+E0064›) wherever the facts part prints the target's text. The list and its exceptions are skills/neckbeard/hidden_text.py.

    python3 tools/test_hidden_text.py
"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
INVENTORY = os.path.join(NB, "skills", "neckbeard", "inventory.py")
VET, PART1, POSITIONS = (os.path.join(HERE, n) for n in ("vet", "part1", "positions-layer"))
sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []
try:
    import hidden_text as H
except ImportError:
    H = None


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:500]}"))
    if not ok:
        failures.append(name)


def temp():
    d = tempfile.mkdtemp(prefix="hidden-text-")
    TEMPS.append(d)
    return d


EMPTY = temp()
ENV = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
TAGS = "".join(chr(0xE0000 + ord(c)) for c in "dark")   # four tag characters
ZW, RLO, SEL = "\u200b", "\u202e", "\ufe00\ufe01"      # one from each of the other groups: invisible, direction control, variation selectors
HIDDEN = TAGS + ZW + RLO + SEL                          # 4 + 1 + 1 + 2 = 8 hidden characters
CODES = "".join(f"‹U+{ord(c):04X}›" for c in HIDDEN)


def plugin(files):
    root = os.path.join(temp(), "p")
    for rel, text in {".claude-plugin/plugin.json": json.dumps({"name": "demo", "version": "1.0.0"}), **files}.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    return root


def look(root):
    """(the dossier's target, the facts report)."""
    r = subprocess.run([sys.executable, INVENTORY, root, "--project-dir", EMPTY], env=ENV, capture_output=True, text=True)
    t = json.loads(r.stdout)["target"] if r.returncode == 0 else {"_error": r.stderr[-400:]}
    out = os.path.join(temp(), "report.md")
    v = subprocess.run([VET, root, out, "--facts"], env=ENV, capture_output=True, text=True)
    return t, open(out, encoding="utf-8").read() if v.returncode == 0 else "VET FAILED: " + v.stderr[-400:]


# 1. a skill, a companion file, a command, an agent and a rule file each hold one character from each group: the report names each file, its line and its count
FILES = {"skills/s/SKILL.md": f"---\nname: s\ndescription: d\n---\nplain\nhidden {HIDDEN} here\n",
         "skills/s/refs/a.md": f"one\ntwo {HIDDEN}\n",
         "commands/c.md": f"---\ndescription: c\n---\nrun {HIDDEN}\n",
         "agents/a.md": f"---\nname: a\ndescription: a\n---\nrole {HIDDEN}\n",
         "CLAUDE.md": f"rule {HIDDEN}\n"}
t, rep = look(plugin(FILES))
line = next((l for l in rep.split("\n") if l.startswith("- **Hidden characters**")), "")
chk("1. the report has one line for hidden characters, with the full total (5 files x 8)", "40" in line, line or rep[:600])
for rel, at in {"skills/s/SKILL.md": 6, "skills/s/refs/a.md": 2, "commands/c.md": 4, "agents/a.md": 5, "CLAUDE.md": 1}.items():
    chk(f"1. the line names {rel}, its line {at} and its count 8", f"{rel} line {at} (8)" in line, line)
chk("1. the dossier has hidden_text with the total and a place for each file",
    (t.get("hidden_text") or {}).get("total") == 40 and len((t.get("hidden_text") or {}).get("places") or []) == 5, t.get("hidden_text"))
rs = t.get("read_status") or {}
chk("1. it is a finding and not a gap in reading: skills, commands, agents and rule files are still read in full",
    all((rs.get(k) or {}).get("state") == "read" for k in ("skills", "commands", "agents", "rule_files")), {k: (rs.get(k) or {}).get("state") for k in rs})
chk("1. no raw hidden character is in the facts part", not any(c in rep for c in HIDDEN), [hex(ord(c)) for c in HIDDEN if c in rep])

# 2. printing: a hook's matcher and an MCP server's name in part 1, and a quote in the positions layer, hold the codes and none of the raw characters
d = json.load(open(os.path.join(HERE, "fixtures", "part1", "plugin-found.dossier.json")))
d["target"]["hooks"] = {"has_hooks": True, "hook_registrations": 1, "events": {"Stop": [{"matcher": "ma" + ZW + "tch", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh", "file": "hooks/hooks.json"}]}}
dp = os.path.join(temp(), "d.json")
json.dump(d, open(dp, "w"))
out = subprocess.run([sys.executable, PART1, dp], capture_output=True, text=True).stdout
chk("2. part 1: a hook's matcher prints the code of its hidden character", "ma‹U+200B›tch" in out and ZW not in out, out[:600])

quote_text = "x" * 50 + TAGS + "y" * 20
pos = {"topics": [{"name": "t", "positions": [{"file": "skills/s/SKILL.md", "line": 3, "quote": quote_text}]}]}
pp = os.path.join(temp(), "pos.json")
json.dump(pos, open(pp, "w"))
out = subprocess.run([sys.executable, POSITIONS, pp], capture_output=True, text=True).stdout
chk("2. positions: the quote holds the codes and none of the raw characters", "‹U+E0064›" in out and not any(c in out for c in TAGS), out[:800])
summ = next((l for l in out.split("\n") if l.startswith("<details><summary>")), "")
chk("2. positions: the 60-character cut in the summary lands between codes, never inside one", summ.count("‹") == summ.count("›"), summ)
pos["topics"][0]["positions"][0]["file"] = "skills/s" + ZW + "/SKILL.md"
json.dump(pos, open(pp, "w"))
out = subprocess.run([sys.executable, POSITIONS, pp, "--repo", "https://github.com/o/r", "--commit", "abc123"], capture_output=True, text=True).stdout
chk("2. positions: the link's path is the real file name (percent-encoded); only its text shows the code", "skills/s%E2%80%8B/SKILL.md" in out and "‹U+200B›" in out, out[:900])

# 3. the exceptions: no finding, and the text prints as it does today
def finds(text, **kw):
    return [hex(ord(c)) for _, c in H.find(text, **kw)] if H else ["no hidden_text module"]

FLAG = "\U0001F3F4" + "".join(chr(0xE0000 + ord(c)) for c in "gbeng") + "\U000E007F"
EXEMPT = {"the flag of England": FLAG, "the flag of Scotland": FLAG.replace("gbeng", "gbsct"), "the flag of Wales": FLAG.replace("gbeng", "gbwls"),
          "a family emoji": "\U0001F468\u200d\U0001F469\u200d\U0001F467", "a rainbow flag": "\U0001F3F3\ufe0f\u200d\U0001F308",
          "a Persian word with a zero-width non-joiner": "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
          "a Hindi word with a zero-width joiner after a virama": "\u0915\u094d\u200d\u0937", "a Thai word with zero-width spaces": "\u0e01\u200b\u0e02",
          "a Hebrew line with a right-to-left mark": "\u05e9\u05dc\u05d5\u05dd\u200f", "a lone emoji selector after an emoji": "\u2764\ufe0f",
          "a digit with a text or emoji selector": "1\ufe0f", "a CJK ideograph with one selector": "\u8fba\ufe00", "a CJK ideograph with an extended selector": "\u8fba\U000E0100"}
for name, text in EXEMPT.items():
    chk(f"3. {name}: no finding", finds(text) == [], finds(text))
chk("3. a leading U+FEFF is no finding", finds("\ufeffhello") == [], finds("\ufeffhello"))
chk("3. text with none of them prints as it does today", H is not None and H.show("plain \u00e9 text") == "plain \u00e9 text", "")
chk("3. an exempt flag is printed as it is and a cut never splits it", H is not None and H.show(FLAG) == FLAG, "")

# 4. what is a finding
FOUND = {"a tag sequence after the black flag that is not one of the three": "\U0001F3F4" + "".join(chr(0xE0000 + ord(c)) for c in "gbxyz") + "\U000E007F",
         "tag characters in plain text": TAGS, "a zero-width space between Latin letters": "a\u200bb", "a zero-width joiner between Latin letters": "a\u200db",
         "a soft hyphen": "a\u00adb", "a right-to-left override": "\u202eabc", "a direction mark on an English line": "abc\u200f",
         "two selectors in a row": "\u8fba\ufe00\ufe01", "a selector after each letter of an English word": "w\ufe01o\ufe02r\ufe03d",
         "digits each followed by a selector from U+FE00 to U+FE0D": "1\ufe01 2\ufe02 3\ufe03 4\ufe04", "a Hindi word with U+200D after a letter": "\u0915\u200d\u0937",
         "a selector after a CJK ideograph outside U+FE00 to U+FE02": "\u8fba\ufe05", "a selector after a symbol outside the three": "\u2211\ufe03",
         "a combining grapheme joiner": "a\u034fb", "a word joiner": "a\u2060b", "a BOM inside the text": "ab\ufeffcd"}
for name, text in FOUND.items():
    chk(f"4. {name}: a finding", finds(text) != [] and finds(text) != ["no hidden_text module"], finds(text))
chk("4. show() prints each hidden character as its code", H is not None and H.show("a" + TAGS[0] + "b") == "a‹U+E0064›b", "")
cut = H.cut("ab" + TAGS, 5) if H else ""
chk("4. a cut never splits a code", H is not None and cut.count("\u2039") == cut.count("\u203a") and "\u2039" in cut or cut == "ab\u2026", cut)

# 5. a plugin with none: no key in the dossier and no line in the report
t, rep = look(plugin({"skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\nplain \u00e9 text \U0001F468\u200d\U0001F469\n"}))
chk("5. no hidden characters: no hidden_text key and no line in the report", "hidden_text" not in t and "Hidden characters" not in rep, (t.get("hidden_text"), rep[:300]))

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
