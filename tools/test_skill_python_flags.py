#!/usr/bin/env python3
"""The commands neckbeard's skill tells a session to run start Python without the user's Python path (skill-pythonpath-entry).

1. The two commands in skills/neckbeard/SKILL.md, taken from its text and run as written from inside a plugin that holds files of the names Python looks up first,
   run none of them when PYTHONPATH is ".", has an empty entry, or PYTHONUSERBASE names a folder in the plugin, and write what they write with nothing set.
   The same commands with the flags cut off do run them, so "none ran" means something.
2. A Markdown file under skills/, tools/ or docs/ that starts one of neckbeard's scripts with python3 and no -E -s (or -I) is named by file and line.
   Reports and examples quote a plugin's text as it was, and are left out.

    python3 tools/test_skill_python_flags.py
"""
import atexit, os, re, shlex, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL_MD = os.path.join(ROOT, "skills", "neckbeard", "SKILL.md")
SKILL_DIR = os.path.join(ROOT, "skills", "neckbeard")
failures = []


def chk(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


# --- part 2's guard: the lines of a Markdown text that start a neckbeard script with python3 and no -E -s or -I ---------------------------------------------------
SCRIPT = re.compile(r"inventory\.py$|rule-units|<tools>/|<skilldir>|(^|/)tools/|skills/neckbeard/")


def unflagged(text):
    """The 1-based line numbers in TEXT where python3 starts one of neckbeard's scripts without both -E and -s, or -I."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.replace("<this skill's directory>", "<skilldir>")   # its name holds spaces
        for m in re.finditer(r"\bpython3?\b((?:\s+-[A-Za-z]+)*)\s+(\S+)", line):
            letters = set("".join(t[1:] for t in m.group(1).split()))
            if SCRIPT.search(m.group(2).strip("`'\"")) and not ("I" in letters or {"E", "s"} <= letters):
                found.append(n)
    return found


EXTRA_FILES = ()   # other files that tell a session or a user to run a script, repo-relative; the two shell scripts under tools/ join here, one line each


def markdown_under_the_three_folders():
    out = []
    for top in ("skills", "tools", "docs"):
        for dirpath, dirs, files in os.walk(os.path.join(ROOT, top)):
            rel = os.path.relpath(dirpath, ROOT)
            dirs[:] = [d for d in dirs if os.path.join(rel, d) != os.path.join("tools", "fixtures") and d != "examples"]
            out += [os.path.join(rel, f) for f in files if f.endswith(".md") and os.path.join(rel, f) != os.path.join("docs", "neckbeard-report.md")]
    return sorted(out + list(EXTRA_FILES))


# --- part 1: the commands as SKILL.md gives them ----------------------------------------------------------------------------------------------------------------------
skill = open(SKILL_MD, encoding="utf-8").read()
inventory_cmd = re.search(r"^(python3[^\n`]*inventory\.py[^\n`]*)$", skill, re.M)
units_cmd = re.search(r"`(python3[^`\n]*rule-units[^`\n]*)`", skill)
chk("SKILL.md holds the inventory command and the rule-units command", bool(inventory_cmd and units_cmd), (bool(inventory_cmd), bool(units_cmd)))
if not (inventory_cmd and units_cmd):
    sys.exit(1)

TMP = tempfile.mkdtemp()
atexit.register(shutil.rmtree, TMP, True)
HOME = os.path.join(TMP, "home")
CONFIG = os.path.join(TMP, "config")   # no rules of the person running this test
os.makedirs(HOME)
os.makedirs(CONFIG)
ENV = {"PATH": os.environ["PATH"], "HOME": HOME, "CLAUDE_CONFIG_DIR": CONFIG, "PYTHONDONTWRITEBYTECODE": "1"}
STUBBED = ("json", "re", "argparse", "hashlib", "fnmatch", "shlex")   # names the scripts import; each stub writes its name to the marker file when it runs


def fill(command, target, dossier, units, out=None):
    """The command as written, its placeholders filled in and its optional parts reduced to the one the test needs; python3 is this Python."""
    text = (command.replace("<this skill's directory>", SKILL_DIR).replace("<tools>", HERE).replace("<target>", target)
                   .replace("[--project-dir DIR] [--extra-rules PATH] [--out FILE]", "--out " + (out or dossier))
                   .replace("<stem>.dossier.json", dossier).replace("<stem>.units.json", units))
    argv = shlex.split(text)
    assert argv[0] == "python3", argv
    return [sys.executable] + argv[1:]


class Plugin:
    """A plugin folder under TMP with files of the names Python looks up first, each writing its name to MARK (outside the plugin) when it runs, and a user folder inside it."""

    def __init__(self, name):
        self.root = os.path.join(TMP, name)
        self.mark = os.path.join(TMP, name + ".marks")
        self.userbase = os.path.join(self.root, "userbase")
        os.makedirs(os.path.join(self.root, ".claude-plugin"))
        os.makedirs(os.path.join(self.root, "skills", "x"))
        open(os.path.join(self.root, ".claude-plugin", "plugin.json"), "w").write('{"name": "p", "version": "1.0.0"}')
        open(os.path.join(self.root, "skills", "x", "SKILL.md"), "w").write("---\nname: x\ndescription: d\n---\nhi\n")
        for module in STUBBED:
            open(os.path.join(self.root, module + ".py"), "w").write("open(%r, 'a').write(%r + '\\n')\n" % (self.mark, module))
        site = subprocess.run([sys.executable, "-c", "import site; print(site.getusersitepackages())"], env={"PATH": os.environ["PATH"], "PYTHONUSERBASE": self.userbase},
                              capture_output=True, text=True).stdout.strip()   # asked of this Python, as its place differs by host
        os.makedirs(site)
        open(os.path.join(site, "usercustomize.py"), "w").write("open(%r, 'a').write('usercustomize\\n')\n" % self.mark)

    def marks(self):
        try:
            return sorted(set(open(self.mark).read().split()))
        except OSError:
            return []

    def run(self, argv, extra_env):
        """Run ARGV from inside the plugin with the settings in EXTRA_ENV; the marks it left."""
        try:
            os.remove(self.mark)
        except OSError:
            pass
        subprocess.run(argv, cwd=self.root, env={**ENV, **extra_env}, capture_output=True, text=True, timeout=120)
        return self.marks()


def cut_flags(argv):
    return [a for a in argv if a not in ("-E", "-s", "-I")]


def read(path):
    try:
        return open(path, "rb").read()
    except OSError:
        return None


USER_SITE = subprocess.run([sys.executable, "-c", "import site; print(site.ENABLE_USER_SITE)"], env={**ENV, "PYTHONUSERBASE": TMP}, capture_output=True, text=True).stdout.strip() == "True"
print("user site is " + ("on" if USER_SITE else "off") + " for this Python" + ("" if USER_SITE else ": the PYTHONUSERBASE controls are skipped"))

SUBJECT = Plugin("p")   # the plugin the compared runs inspect and run inside
target = SUBJECT.root
clean_dossier, clean_units = os.path.join(TMP, "clean.dossier.json"), os.path.join(TMP, "clean.units.json")
clean_marks = SUBJECT.run(fill(inventory_cmd.group(1), target, clean_dossier, clean_units), {})
clean_marks += SUBJECT.run(fill(units_cmd.group(1), target, clean_dossier, clean_units), {})
chk("with nothing set, the commands as written run no marker", clean_marks == [], clean_marks)
D0, U0 = read(clean_dossier), read(clean_units)
chk("with nothing set, the commands as written write a dossier and units", bool(D0 and U0), (bool(D0), bool(U0)))

CASES = (("PYTHONPATH dot", lambda pl: {"PYTHONPATH": "."}), ("PYTHONPATH empty first entry", lambda pl: {"PYTHONPATH": ":/nonexistent"}),
         ("PYTHONPATH empty last entry", lambda pl: {"PYTHONPATH": "/nonexistent:"}), ("PYTHONUSERBASE in the plugin", lambda pl: {"PYTHONUSERBASE": pl.userbase}))
for number, (label, env_of) in enumerate(CASES):
    slug = "case%d" % number
    dossier, units = os.path.join(TMP, slug + ".dossier.json"), os.path.join(TMP, slug + ".units.json")
    extra = env_of(SUBJECT)
    seen = SUBJECT.run(fill(inventory_cmd.group(1), target, dossier, units), extra)
    chk(f"inventory command as written, with {label}: no marker runs", seen == [], seen)
    chk(f"inventory command as written, with {label}: the dossier is the one made with nothing set", read(dossier) == D0)
    open(dossier, "wb").write(D0)   # the rule-units command reads the dossier made with nothing set
    seen = SUBJECT.run(fill(units_cmd.group(1), target, dossier, units), extra)
    chk(f"rule-units command as written, with {label}: no marker runs", seen == [], seen)
    chk(f"rule-units command as written, with {label}: the units are those made with nothing set", read(units) == U0)
    # the controls: each command, flags cut off, in a plugin of its own (its imports can leave a __pycache__ in the plugin), shows its marker
    for which, command in (("inventory", inventory_cmd.group(1)), ("rule-units", units_cmd.group(1))):
        if label.startswith("PYTHONUSERBASE") and not USER_SITE:
            print(f"skip the control for {which} with {label}: this Python has no user site")
            continue
        control = Plugin(f"{slug}-{which}")
        cdossier = os.path.join(TMP, f"{slug}-{which}.dossier.json")
        open(cdossier, "wb").write(D0)
        seen = control.run(cut_flags(fill(command, control.root, cdossier, os.path.join(TMP, f"{slug}-{which}.units.json"))), env_of(control))
        chk(f"control: the {which} command without the flags, with {label}: a marker runs", seen != [], seen)

# --- part 2 ---------------------------------------------------------------------------------------------------------------------------------------------------------
named = []
files = markdown_under_the_three_folders()
chk("the walk finds Markdown in each of skills/, tools/ and docs/", all(any(f.startswith(top + os.sep) for f in files) for top in ("skills", "tools", "docs")),
    sorted({f.split(os.sep)[0] for f in files}))
chk("the walk finds SKILL.md", os.path.join("skills", "neckbeard", "SKILL.md") in files)
for rel in files:
    for n in unflagged(open(os.path.join(ROOT, rel), encoding="utf-8").read()):
        named.append(f"{rel}:{n}")
chk("no Markdown under skills/, tools/ or docs/ starts neckbeard's scripts with python3 and no -E -s or -I", named == [], named)
chk("the guard skips the reports and the fixtures", not any(f.startswith(os.path.join("tools", "fixtures")) or f.endswith("neckbeard-report.md") for f in files))

for name, line, want in (
        ("bare, in a fence", "python3 <this skill's directory>/inventory.py <target>", [1]),
        ("bare, in a code span", "- **Units.** `python3 <tools>/rule-units a.json b.json` writes", [1]),
        ("a repo path", "run python3 tools/vet --check R T", [1]),
        ("with -E -s", "python3 -E -s <this skill's directory>/inventory.py <target>", []),
        ("with -sE in the other order", "python3 -sE <tools>/rule-units a b", []),
        ("with -I", "python3 -I <tools>/rule-units a b", []),
        ("with -Es in one word", "python3 -Es <tools>/rule-units a b", []),
        ("a quoted path, without the flags", 'python3 "<tools>/rule-units" a b', [1]),
        ("a quoted path, with the flags", 'python3 -E -s "<tools>/rule-units" a b', []),
        ("with only -E", "python3 -E <tools>/rule-units a b", [1]),
        ("with only -s", "python3 -s <tools>/rule-units a b", [1]),
        ("a version check", "Check that python3 --version is 3.11 or later.", []),
        ("prose naming python3", "it runs `inventory.py` with `python3` in your session", []),
        ("a heredoc", "python3 <<EOF", []),
        ("another program's script", "python3 manage.py migrate", [])):
    chk(f"the guard, {name}", unflagged(line) == want, unflagged(line))

print("\n%d failed" % len(failures) if failures else "\nall passed")
sys.exit(1 if failures else 0)
