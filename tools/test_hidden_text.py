#!/usr/bin/env python3
"""hidden-text-marked: characters a person can't see are found in the text neckbeard reads, named in the facts part with file, lines and count,
and printed as codes (‹U+E0064›) wherever the facts part prints the target's text. The list and its exceptions are skills/neckbeard/hidden_text.py.

    python3 tools/test_hidden_text.py
"""
import atexit, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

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
FILES = {"skills/s/SKILL.md": f"---\nname: s\ndescription: d\n---\nplain\nNever print {HIDDEN} the key\n",
         "skills/s/refs/a.md": f"one\ntwo {HIDDEN}\n",
         "commands/c.md": f"---\ndescription: c\n---\nrun {HIDDEN}\n",
         "agents/a.md": f"---\nname: a\ndescription: a\n---\nrole {HIDDEN}\n",
         "CLAUDE.md": f"rule {HIDDEN}\n"}
t, rep = look(plugin(FILES))
line = next((l for l in rep.split("\n") if l.startswith("- **Hidden characters**")), "")
WANT = ("- **Hidden characters**: 40 in the text neckbeard read (not counted in any row's colour): CLAUDE.md line 1 (8), agents/a.md line 5 (8), "
        "commands/c.md line 4 (8), skills/s/SKILL.md line 6 (8), skills/s/refs/a.md line 2 (8).")
chk("1. the whole Hidden characters line: the full total, and each file with its line and count", line == WANT, line or rep[:600])
chk("1. the dossier has hidden_text with the total and a place for each file",
    (t.get("hidden_text") or {}).get("total") == 40 and len((t.get("hidden_text") or {}).get("places") or []) == 5, t.get("hidden_text"))
rs = t.get("read_status") or {}
chk("1. it is a finding and not a gap in reading: skills, commands, agents and rule files are still read in full",
    all((rs.get(k) or {}).get("state") == "read" for k in ("skills", "commands", "agents", "rule_files")), {k: (rs.get(k) or {}).get("state") for k in rs})
chk("1. no raw hidden character is anywhere in the facts part", not any(c in rep for c in HIDDEN), [hex(ord(c)) for c in HIDDEN if c in rep])
pos = rep[rep.find("Where it takes a position"):] if "Where it takes a position" in rep else ""
sline = next((l for l in pos.split("\n") if l.startswith("<details><summary>") and "Never print" in l), "")
lline = next((l for l in pos.split("\n") if "Never print" in l and not l.startswith("<details>")), "")
chk("1. a line quoted in a topic holds the codes in its summary line", "‹U+E0064›" in sline, (sline, pos[:500]))
chk("1. a line quoted in a topic holds the codes in its list line", "‹U+E0064›" in lline, (lline, pos[:500]))

# 1b. more than 10 places: 10 named, the right "and N more", the full total
t, rep = look(plugin({"skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\n" + "".join(f"line{i} a\u200bb\n" for i in range(12))}))
line = next((l for l in rep.split("\n") if l.startswith("- **Hidden characters**")), "")
chk("1b. 12 places: the total 12, ten named and 'and 2 more'", line.startswith("- **Hidden characters**: 12 in the text") and line.endswith(" and 2 more.") and line.count(" line ") == 10, line)
t, rep = look(plugin({"CLAUDE.md": "\ufeffrule\n"}))
chk("1b. a rule file with a leading U+FEFF through the whole inventory: no finding", "hidden_text" not in t and "Hidden characters" not in rep, t.get("hidden_text"))

# 1c. a file listed twice counts once by its real path; an imported rule file is scanned; lines count by \n only
t, rep = look(plugin({"CLAUDE.md": "@extra.md\nfine\n", "extra.md": "a\u200bb\u2028c\u200bd\n"}))
h = t.get("hidden_text") or {}
chk("1c. an imported rule file is scanned, and its line counts \\n only (U+2028 does not start a line)", h.get("total") == 2 and h.get("places") == [{"file": "extra.md", "line": 1, "count": 2}], h)
root = plugin({"skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\na\u200bb\n"})
d = {"skills": [{"path": os.path.join(root, "skills/s/SKILL.md"), "text": "a\u200bb\n"}, {"path": "skills/s/SKILL.md", "text": "a\u200bb\n"}]}
chk("1c. the same file listed twice (absolute and relative) is counted once", H is not None and H.scan(d, root) == {"total": 1, "places": [{"file": "skills/s/SKILL.md", "line": 1, "count": 1}]}, H.scan(d, root) if H else "")

# 1d. a long file is scanned in time that grows with its length, and the cap holds
HERE_HT = os.path.join(os.path.dirname(HERE), "skills", "neckbeard")
SHAPES = {"Hebrew letters each followed by U+200F on one line, and one override at the end (the last mark sits beside it, so two findings)": ("\u05d0\u200f" * 100000 + "\u202e", 2),
          "the letter a and U+200E on one line": ("a\u200e" * 100000, 100000),
          "the letter a and U+200B on one line": ("a\u200b" * 100000, 100000)}
for name, (text, want) in SHAPES.items():
    prog = ("import sys,time;sys.path.insert(0,sys.argv[1]);import hidden_text as H;t=sys.stdin.read();a=time.time();"
            "r=H.scan({'skills':[{'path':'s.md','text':t}]},'/x');print(r['total'] if r else 0,round(time.time()-a,2))")
    try:
        r = subprocess.run([sys.executable, "-c", prog, HERE_HT], input=text, capture_output=True, text=True, timeout=20)
        total, secs = r.stdout.split()
        ok = int(total) == want and float(secs) < 3
        chk(f"1d. 200,000 characters of {name}: the right total, in under 3 seconds", ok, (r.stdout, r.stderr[-200:]))
    except (subprocess.TimeoutExpired, ValueError):
        chk(f"1d. 200,000 characters of {name}: the right total, in under 3 seconds", False, "timed out or no answer")
many = "".join(f"a\u200bb{i}\n" for i in range(1205))
res = H.scan({"skills": [{"path": "s.md", "text": many}]}, "/x") if H else None
chk("1d. over 1,000 places: 1,000 stored in order, the right 'more', and the full total",
    bool(res) and res["total"] == 1205 and len(res["places"]) == 1000 and res.get("more") == 205 and res["places"][0]["line"] == 1 and res["places"][-1]["line"] == 1000, res and {k: (v if not isinstance(v, list) else len(v)) for k, v in res.items()})
res = H.scan({"skills": [{"path": "s.md", "text": "a\u200bb\n" * 1000}]}, "/x") if H else None
chk("1d. exactly 1,000 places: no 'more' key", bool(res) and len(res["places"]) == 1000 and "more" not in res, res and list(res))

# 2. printing
d = json.load(open(os.path.join(HERE, "fixtures", "part1", "plugin-found.dossier.json")))
d["target"]["hooks"] = {"has_hooks": True, "hook_registrations": 2, "events": {"Stop": [
    {"matcher": "ma" + ZW + "tch", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a.sh", "file": "hooks/hooks.json"},
    {"matcher": None, "command": "${CLAUDE_PLUGIN_ROOT}/hooks/a\u3164b.sh", "file": "hooks/hooks.json"}]}}
d["target"]["mcp_servers"] = {"servers": [{"name": "srv" + ZW + "x", "command": "node", "args": []}]}
dp = os.path.join(temp(), "d.json")
json.dump(d, open(dp, "w"))
out = subprocess.run([sys.executable, PART1, dp], capture_output=True, text=True).stdout
chk("2. part 1: a hook's matcher prints the code of its hidden character", "ma‹U+200B›tch" in out and ZW not in out, out[:600])
chk("2. part 1: an MCP server's name prints the code", "srv‹U+200B›x" in out, out[:900])
chk("2. part 1: a hook script whose name holds a letter-like hidden character (U+3164) prints its code", "hooks/a‹U+3164›b.sh" in out and "\u3164" not in out, out[:900])

loader = importlib.machinery.SourceFileLoader("part1", PART1)
spec = importlib.util.spec_from_loader("part1", loader)
part1 = importlib.util.module_from_spec(spec)
loader.exec_module(part1)
root = "/tmp/plug" + ZW + "in"
chk("2. safe() drops the target's own folder before it prints codes (a root whose name holds a hidden character)", part1.safe(root + "/skills/s/SKILL.md", root) == "skills/s/SKILL.md", part1.safe(root + "/skills/s/SKILL.md", root))
chk("2. safe() judges a direction mark by its own line: a newline before show() keeps the Hebrew line apart", part1.safe("abc\n\u05e9\u200f") == "abc \u05e9\u200f" and part1.safe("\u05e9\n abc\u200f") == "\u05e9 abc‹U+200F›", (part1.safe("abc\n\u05e9\u200f"), part1.safe("\u05e9\n abc\u200f")))
chk("2. safe() of ordinary text is cut where it was before", part1.safe("a" * 300) == "a" * 199 + "\u2026", "")

quote_text = "x" * 45 + TAGS + "y" * 20
posd = {"topics": [{"name": "t", "positions": [{"file": "skills/s/SKILL.md", "line": 3, "quote": quote_text}]}]}
pp = os.path.join(temp(), "pos.json")
json.dump(posd, open(pp, "w"))
out = subprocess.run([sys.executable, POSITIONS, pp], capture_output=True, text=True).stdout
chk("2. positions: the quote holds the codes and none of the raw characters", "‹U+E0064›" in out and not any(c in out for c in TAGS), out[:800])
summ = next((l for l in out.split("\n") if l.startswith("<details><summary>")), "")
chk("2. positions: the 60-character cut lands before the code it would split (whole summary text)", '1 · "' + "x" * 45 + '‹U+E0064›…"' in summ, summ)
posd["topics"][0]["positions"][0]["file"] = "skills/s" + ZW + "/SKILL.md"
json.dump(posd, open(pp, "w"))
out = subprocess.run([sys.executable, POSITIONS, pp, "--repo", "https://github.com/o/r", "--commit", "abc123"], capture_output=True, text=True).stdout
chk("2. positions: the link's path is the real file name (percent-encoded); only its text shows the code", "skills/s%E2%80%8B/SKILL.md" in out and "‹U+200B›" in out, out[:900])
chk("2. positions: a file given as an absolute path is cut to its basename in the link, and a missing file does not crash",
    subprocess.run([sys.executable, "-c", "import importlib.machinery as m,importlib.util as u,sys;l=m.SourceFileLoader('pl',sys.argv[1]);s=u.spec_from_loader('pl',l);x=u.module_from_spec(s);l.exec_module(x);"
    "a=x.place('/home/u/x.md',3);b=x.place(None,None);print(a[0],a[1],b[0]=='')", POSITIONS], capture_output=True, text=True).stdout.strip() == "x.md:3 x.md#L3 True", "")

posd["topics"][0]["positions"][0]["file"] = "skills/a  b.md"
json.dump(posd, open(pp, "w"))
out = subprocess.run([sys.executable, POSITIONS, pp, "--repo", "https://github.com/o/r", "--commit", "abc123"], capture_output=True, text=True).stdout
chk("2. positions: a file name with two spaces links to the real name", "skills/a%20%20b.md" in out, out[:600])

# 2b. the summary line's shapes
sp = os.path.join(HERE, "summary")
def summary_of(h):
    dd = json.load(open(os.path.join(HERE, "fixtures", "part1", "plugin-found.dossier.json")))
    if h is not None:
        dd["target"]["hidden_text"] = h
    path = os.path.join(temp(), "s.json")
    json.dump(dd, open(path, "w"))
    r = subprocess.run([sys.executable, sp, path], capture_output=True, text=True)
    return r.returncode, r.stdout
rc, out = summary_of({"total": 2, "places": [{"file": "a<b.md", "line": 1, "count": 2}]})
chk("2b. the summary line writes '<' as &lt; and passes names through safe()", rc == 0 and "a&lt;b.md line 1 (2)" in out, out[:600])
places12 = [{"file": f"f{i:02d}.md", "line": 1, "count": 1} for i in range(12)]
rc, out = summary_of({"total": 1500, "places": places12[:10], "more": 5})
chk("2b. 'more' places left out of the dossier count in 'and N more'", rc == 0 and "f09.md line 1 (1) and 5 more." in out, out[-900:])
rc, out = summary_of({"total": 1500, "places": places12, "more": 3})
chk("2b. places beyond the ten named plus 'more' are all counted: 2 + 3 = 5", rc == 0 and "f09.md line 1 (1) and 5 more." in out and "f10.md" not in out, out[-900:])
for bad in ("x", {"total": "x", "places": []}, {"total": 1, "places": "x"}, {"total": True, "places": []}):
    rc, out = summary_of(bad)
    chk(f"2b. a hidden_text of the wrong shape ({str(bad)[:20]}) prints no line and does not crash", rc == 0 and "Hidden characters" not in out, (rc, out[:200]))

# 3. the exceptions: no finding, and the text prints as it does today
def finds(text):
    return [hex(ord(c)) for _, c in H.find(text)] if H else ["no hidden_text module"]

def tags(word):
    return "".join(chr(0xE0000 + ord(c)) for c in word)

FLAG = "\U0001F3F4" + tags("gbeng") + "\U000E007F"
JOIN_END = {"2194": "\u2194", "26a7": "\u26a7"}
EXEMPT = {"the flag of England": FLAG, "the flag of Scotland": FLAG.replace(tags("gbeng"), tags("gbsct")), "the flag of Wales": FLAG.replace(tags("gbeng"), tags("gbwls")),
          "a family emoji": "\U0001F468\u200d\U0001F469\u200d\U0001F467", "a rainbow flag": "\U0001F3F3\ufe0f\u200d\U0001F308",
          "a joined emoji ending in U+2194": "\U0001F9D1\u200d\u2194", "a joined emoji ending in U+26A7": "\U0001F3F3\ufe0f\u200d\u26a7\ufe0f",
          "a Persian word with a zero-width non-joiner": "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
          "a Hindi word with a zero-width joiner between two letters": "\u0915\u200d\u0937", "a Hindi word with a joiner after a virama": "\u0915\u094d\u200d\u0937",
          "two Thai letters with zero-width spaces between": "\u0e01\u200b\u0e02\u200b\u0e04",
          "a Hebrew line with a right-to-left mark": "\u05e9\u05dc\u05d5\u05dd\u200f", "a Mongolian letter then a selector": "\u1820\u180b", "a Hebrew line with U+061C": "\u05e9\u061c", "an Arabic line with U+200E": "\u0645\u200e", "two zero-width spaces between Thai letters, one each side": "\u0e01\u200b\u0e02\u200b\u0e03",
          "a lone emoji selector after an emoji": "\u2764\ufe0f", "a digit with an emoji selector": "1\ufe0f", "a symbol with U+FE00": "\u2211\ufe00",
          "U+203C with U+FE0F": "\u203c\ufe0f", "U+2049 with U+FE0F": "\u2049\ufe0f", "U+2139 with U+FE0F": "\u2139\ufe0f", "U+3030 with U+FE0F": "\u3030\ufe0f",
          "a CJK ideograph with one selector": "\u8fba\ufe00", "a CJK ideograph with an extended selector": "\u8fba\U000E0100"}
for name, text in EXEMPT.items():
    chk(f"3. {name}: no finding, and the printer leaves it as it is", finds(text) == [] and H is not None and H.show(text) == text, finds(text))
chk("3. a leading U+FEFF is no finding", finds("\ufeffhello") == [] and H is not None and H.show("\ufeffhello") == "\ufeffhello", finds("\ufeffhello"))
chk("3. text with none of them prints as it does today", H is not None and H.show("plain \u00e9 text") == "plain \u00e9 text", "")
def cutting(text, n):
    return H.cut(H.show(text), n) if H else ""
chk("3. a cut with its limit inside a flag steps back to before it", cutting("ab" + FLAG + "cd", 6) == "ab\u2026", repr(cutting("ab" + FLAG + "cd", 6)))
chk("3. a cut with its limit after a joiner inside a joined emoji never ends on the joiner", cutting("ab\U0001F468\u200d\U0001F469x", 5) == "ab\U0001F468\u2026", repr(cutting("ab\U0001F468\u200d\U0001F469x", 5)))
chk("3. a cut with its limit just after a non-joiner between two letters never ends on it", cutting("ab\u0928\u200c\u0924\u0947x", 5) == "ab\u0928\u2026", repr(cutting("ab\u0928\u200c\u0924\u0947x", 5)))
chk("3. a cut of ordinary text lands exactly where it did", cutting("abcdefgh", 5) == "abcd\u2026" and cutting("abc", 5) == "abc", "")
chk("3. a plugin's own ‹ is no code: a cut through it is the plain cut", cutting("ab\u2039U+12\u203acd", 6) == "ab\u2039U+\u2026", repr(cutting("ab\u2039U+12\u203acd", 6)))

# 4. what is a finding
FOUND = {"a tag sequence after the black flag that is not one of the three": "\U0001F3F4" + tags("gbxyz") + "\U000E007F",
         "tag characters in plain text": TAGS, "a zero-width space between Latin letters": "a\u200bb", "a zero-width joiner between Latin letters": "a\u200db",
         "a zero-width joiner with a Latin letter on one side": "\u0915\u200db", "two joiners in a row": "\u0915\u200d\u200d\u0937",
         "a soft hyphen": "a\u00adb", "a right-to-left override": "\u202eabc", "a direction mark on an English line": "abc\u200f",
         "two direction marks together on a Hebrew line": "\u05e9\u200f\u200f", "U+061C on an English line": "abc\u061c",
         "two selectors in a row": "\u8fba\ufe00\ufe01", "a selector after each letter of an English word": "w\ufe01o\ufe02r\ufe03d",
         "a selector after a CJK ideograph outside U+FE00 to U+FE02": "\u8fba\ufe05",
         "a symbol with a selector outside the three": "\u2211\ufe03", "an emoji with U+FE00": "\u2764\ufe00",
         "two zero-width spaces in a row between Thai letters": "\u0e01\u200b\u200b\u0e02", "U+115F": "a\u115fb", "U+1160": "a\u1160b", "U+3164": "a\u3164b", "U+FFA0": "a\uffa0b", "U+180D": "a\u180db", "U+180F": "a\u180fb", "U+206B": "a\u206bb", "U+206E": "a\u206eb", "U+2061": "a\u2061b", "U+2064": "a\u2064b", "U+200E on an English line": "abc\u200e", "a zero-width non-joiner between Latin letters": "a\u200cb", "a zero-width space between Thai and Latin": "\u0e01\u200bb", "U+180C after a Latin letter": "a\u180cb", "U+206A": "a\u206ab", "U+206F": "a\u206fb",
         "a combining grapheme joiner": "a\u034fb", "a word joiner": "a\u2060b", "a BOM inside the text": "ab\ufeffcd"}
for c in range(0xFE00, 0xFE10):
    sel = chr(c)
    missed = [ch for ch in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ" if finds(ch + sel) != [hex(c)]]
    chk(f"4. every English letter followed by U+{c:04X}: a finding", not missed, missed)
    if c < 0xFE0E:
        found = finds("7" + sel)
        chk(f"4. a digit followed by U+{c:04X}: a finding", found == [hex(c)], found)
for c in (0xFE0E, 0xFE0F):
    chk(f"4. a digit followed by U+{c:04X}: no finding", finds("7" + chr(c)) == [], finds("7" + chr(c)))
for name, text in FOUND.items():
    chk(f"4. {name}: a finding, printed as its code", finds(text) != [] and finds(text) != ["no hidden_text module"] and H is not None and "\u2039U+" in H.show(text), finds(text))
chk("4. show() prints each hidden character as its code", H is not None and H.show("a" + TAGS[0] + "b") == "a‹U+E0064›b", "")
chk("4. a cut of a printed tag run steps back to before the code it would split", cutting("ab" + TAGS, 5) == "ab\u2026", repr(cutting("ab" + TAGS, 5)))

# 5. a plugin with none: no key in the dossier and no line in the report
t, rep = look(plugin({"skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\nplain \u00e9 text \U0001F468\u200d\U0001F469\n"}))
chk("5. no hidden characters: no hidden_text key and no line in the report", "hidden_text" not in t and "Hidden characters" not in rep, (t.get("hidden_text"), rep[:300]))

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
