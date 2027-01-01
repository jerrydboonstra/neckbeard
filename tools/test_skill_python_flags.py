#!/usr/bin/env python3
"""The commands neckbeard's skill tells a session to run start Python without the user's Python path (skill-pythonpath-entry).

1. The two commands in skills/neckbeard/SKILL.md, taken from its text and run as written from inside a plugin folder that holds files of its own,
   run none of them under PYTHONPATH ".", an empty PYTHONPATH entry, or PYTHONUSERBASE, and write what they write with nothing set.
   The same commands with the flags cut off do run them, so "none ran" means something.
2. A Markdown file under skills/, tools/ or docs/, or a shell script under tools/, that starts one of neckbeard's scripts with python3 and no -E -s (or -I) is named
   by file and line. Reports and examples quote a plugin's text as it was, and are left out.
3. tools/neckbeard and tools/vet-repeat, run from inside a plugin folder that holds files of its own, under PYTHONPATH "." or an empty entry or
   PYTHONUSERBASE, run none of them; a copy of each with the flags cut off does (tools/vet-repeat runs a stand-in for vet, never a judged run).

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
SHELL_SCRIPT = re.compile(r"^\$|\$[{A-Za-z]|inventory\.py$|rule-units|vet-stability|skills/neckbeard/|(^|/)tools/")   # a shell script names its neighbours by a variable


def unflagged(text, script=SCRIPT):
    """The 1-based line numbers in TEXT where python3 starts one of neckbeard's scripts without both -E and -s, or -I."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.replace("<this skill's directory>", "<skilldir>")   # its name holds spaces
        for m in re.finditer(r"\bpython3?\b((?:\s+-[A-Za-z]+)*)\s+(\S+)", line):
            letters = set("".join(t[1:] for t in m.group(1).split()))
            if script.search(m.group(2).strip("`'\"")) and not ("I" in letters or {"E", "s"} <= letters):
                found.append(n)
    return found


def shell_scripts_under_tools(root=ROOT):
    """The shell scripts under tools/, found by their first line (they have no suffix), fixtures left out."""
    out = []
    for dirpath, dirs, files in os.walk(os.path.join(root, "tools")):
        rel = os.path.relpath(dirpath, root)
        dirs[:] = [d for d in dirs if os.path.join(rel, d) != os.path.join("tools", "fixtures") and d != "__pycache__"]
        for f in files:
            try:
                first = open(os.path.join(dirpath, f), encoding="utf-8").readline()
            except (OSError, UnicodeDecodeError):
                continue
            if re.match(r"#!.*\b(ba|da|z)?sh\b", first):
                out.append(os.path.join(rel, f))
    return sorted(out)


def markdown_under_the_three_folders(root=ROOT):
    out = []
    for top in ("skills", "tools", "docs"):
        for dirpath, dirs, files in os.walk(os.path.join(root, top)):
            rel = os.path.relpath(dirpath, root)
            dirs[:] = [d for d in dirs if os.path.join(rel, d) != os.path.join("tools", "fixtures") and d != "examples"]
            out += [os.path.join(rel, f) for f in files if f.endswith(".md") and os.path.join(rel, f) != os.path.join("docs", "neckbeard-report.md")]
    return sorted(out)


def scan(root=ROOT):
    """file:line of every line under ROOT's skills/, tools/ and docs/ that the guard names."""
    named = []
    for rel in markdown_under_the_three_folders(root):
        named += [f"{rel}:{n}" for n in unflagged(open(os.path.join(root, rel), encoding="utf-8").read())]
    for rel in shell_scripts_under_tools(root):
        named += [f"{rel}:{n}" for n in unflagged(open(os.path.join(root, rel), encoding="utf-8").read(), SHELL_SCRIPT)]
    return named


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
STUBBED = ("json", "re", "argparse", "hashlib", "fnmatch", "shlex", "csv", "glob", "pathlib", "subprocess", "shutil", "tempfile", "collections", "sitecustomize", "usercustomize")   # names the scripts import; each stub writes its name to the marker file when it runs


def fill(command, target, dossier, units, out=None):
    """The command as written, its placeholders filled in and its optional parts reduced to the one the test needs; python3 is this Python."""
    text = (command.replace("<this skill's directory>", SKILL_DIR).replace("<tools>", HERE).replace("<target>", target)
                   .replace("[--project-dir DIR] [--extra-rules PATH] [--out FILE]", "--out " + (out or dossier))
                   .replace("<stem>.dossier.json", dossier).replace("<stem>.units.json", units))
    argv = shlex.split(text)
    assert argv[0] == "python3", argv
    return [sys.executable] + argv[1:]


class Plugin:
    """A plugin folder under TMP with files of its own, each writing its name to MARK (outside the plugin) when it runs, and a user folder inside it."""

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
        self.last = subprocess.run(argv, cwd=self.root, env={**ENV, **extra_env}, capture_output=True, text=True, timeout=120)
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
         ("PYTHONPATH empty last entry", lambda pl: {"PYTHONPATH": "/nonexistent:"}), ("PYTHONUSERBASE set", lambda pl: {"PYTHONUSERBASE": pl.userbase}))
for number, (label, env_of) in enumerate(CASES):
    if label.startswith("PYTHONUSERBASE") and not USER_SITE:
        print(f"skip the checks with {label}: this Python has no user site, so they would pass with nothing to load")
        continue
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
        control = Plugin(f"{slug}-{which}")
        cdossier = os.path.join(TMP, f"{slug}-{which}.dossier.json")
        open(cdossier, "wb").write(D0)
        seen = control.run(cut_flags(fill(command, control.root, cdossier, os.path.join(TMP, f"{slug}-{which}.units.json"))), env_of(control))
        chk(f"control: the {which} command without the flags, with {label}: a marker runs", seen != [], seen)

# --- part 2 ---------------------------------------------------------------------------------------------------------------------------------------------------------
files = markdown_under_the_three_folders()
shells = shell_scripts_under_tools()
chk("the walk finds Markdown in each of skills/, tools/ and docs/", all(any(f.startswith(top + os.sep) for f in files) for top in ("skills", "tools", "docs")),
    sorted({f.split(os.sep)[0] for f in files}))
chk("the walk finds SKILL.md", os.path.join("skills", "neckbeard", "SKILL.md") in files)
chk("the walk finds the shell scripts tools/neckbeard, tools/vet and tools/vet-repeat", {os.path.join("tools", n) for n in ("neckbeard", "vet", "vet-repeat")} <= set(shells), shells)
named = scan()
chk("no Markdown or shell script under skills/, tools/ or docs/ starts neckbeard's scripts with python3 and no -E -s or -I", named == [], named)
PLANTED = os.path.join(TMP, "planted")   # a tree with one offender in each place the guard reads, and some it must leave alone
for rel, text in (("tools/helper", '#!/usr/bin/env bash\npython3 "$here/y"\n'), ("tools/fixtures/bad", '#!/bin/sh\npython3 "$here/y"\n'), ("tools/notes.md", "run python3 tools/vet\n"),
                  ("tools/tool.py", "#!/usr/bin/env python3\n"), ("docs/n.md", "ok\npython3 <tools>/rule-units a b\n"), ("docs/neckbeard-report.md", "python3 <tools>/rule-units a b\n"),
                  ("skills/neckbeard/s.md", "python3 -I <tools>/rule-units a b\n"), ("skills/neckbeard/t.md", "python3 <this skill's directory>/inventory.py x\n")):
    os.makedirs(os.path.dirname(os.path.join(PLANTED, rel)), exist_ok=True)
    open(os.path.join(PLANTED, rel), "w").write(text)
chk("the guard names the offenders in a planted tree, and only those", sorted(scan(PLANTED)) == ["docs/n.md:2", "skills/neckbeard/t.md:1", "tools/helper:2", "tools/notes.md:1"], sorted(scan(PLANTED)))
chk("the guard skips the reports and the fixtures", not any(f.startswith(os.path.join("tools", "fixtures")) or f.endswith("neckbeard-report.md") for f in files + shells))

for name, line, want in (
        ("a shell script: exec with a variable path", 'exec python3 "$HERE/../skills/neckbeard/inventory.py" "$@"', [1]),
        ("a shell script: the same with the flags", 'exec python3 -E -s "$HERE/../skills/neckbeard/inventory.py" "$@"', []),
        ("a shell script: a neighbour by $here", 'python3 "$here/vet-stability" "${reports[@]}"; rc=$?', [1]),
        ("a shell script: a neighbour with the flags", 'python3 -E -s "$here/vet-stability" "${reports[@]}"; rc=$?', []),
        ("a shell script: a prefix variable", 'CLAUDE_CONFIG_DIR=$r python3 "$nb/skills/neckbeard/inventory.py"', [1]),
        ("a shell script: a helper found only by its variable", 'python3 "$here/other-helper" "$@"', [1]),
        ("a shell script: that helper with the flags", 'python3 -E -s "$here/other-helper" "$@"', []),
        ("a shell script: a check that python3 exists", 'command -v python3 >/dev/null || die "no python3 on PATH"', []),
        ("a shell script: python3 -I reading stdin", "python3 -I - <<'EOF'", []),
    ):
    chk(f"the guard, {name}", unflagged(line, SHELL_SCRIPT) == want, unflagged(line, SHELL_SCRIPT))
for name, line, want in (

        ("bare, in a fence", "python3 <this skill's directory>/inventory.py <target>", [1]),
        ("bare, in a code span", "- **Units.** `python3 <tools>/rule-units a.json b.json` writes", [1]),
        ("a repo path", "run python3 tools/vet --check R T", [1]),
        ("with -E -s", "python3 -E -s <this skill's directory>/inventory.py <target>", []),
        ("with -sE in the other order", "python3 -sE <tools>/rule-units a b", []),
        ("with -I", "python3 -I <tools>/rule-units a b", []),
        ("with -Es in one word", "python3 -Es <tools>/rule-units a b", []),
        ("a path found only by <tools>/", "python3 <tools>/vet-stability a b", [1]),
        ("that path with the flags", "python3 -E -s <tools>/vet-stability a b", []),
        ("a quoted path found only by its script name", 'python3 "./inventory.py" a', [1]),
        ("a quoted path, without the flags", 'python3 "<tools>/rule-units" a b', [1]),
        ("a quoted path, with the flags", 'python3 -E -s "<tools>/rule-units" a b', []),
        ("with only -E", "python3 -E <tools>/rule-units a b", [1]),
        ("with only -s", "python3 -s <tools>/rule-units a b", [1]),
        ("a version check", "Check that python3 --version is 3.11 or later.", []),
        ("prose naming python3", "it runs `inventory.py` with `python3` in your session", []),
        ("a heredoc", "python3 <<EOF", []),
        ("another program's script", "python3 manage.py migrate", [])):
    chk(f"the guard, {name}", unflagged(line) == want, unflagged(line))

# --- part 3: tools/neckbeard and tools/vet-repeat -------------------------------------------------------------------------------------------------------------------
NB, VR = os.path.join(HERE, "neckbeard"), os.path.join(HERE, "vet-repeat")
REPORT = os.path.join(TMP, "report.md")   # a report tools/vet-stability reads; the stand-in for vet copies it to where vet would write
open(REPORT, "w", encoding="utf-8").write("> **\U0001F7E9 KEEP IT** \u00b7 a\n\n| \u2b1b | **conflicts** | **0** |\n| \u2b1b | **already covered** | **0** |\n"
                                           "| \u2b1b | **new, standing rule** | **0** |\n| \u2b1b | **new, on-demand skill** | **0** |\n| \u2b1b | **dropped** | **0** |\n")
STAND_IN = os.path.join(TMP, "stand-in-vet")
open(STAND_IN, "w").write('#!/bin/sh\ncp %s "$2"\n' % shlex.quote(REPORT))
os.chmod(STAND_IN, 0o755)
OUTDIR = os.path.join(TMP, "vr-out")


def flagless_copy(script, where, with_siblings=()):
    """A copy of SCRIPT with its -E -s cut off, in WHERE/tools/ beside symlinks to what it finds relative to itself."""
    tools = os.path.join(where, "tools")
    os.makedirs(tools)
    text = open(script, encoding="utf-8").read().replace("python3 -E -s ", "python3 ")
    dest = os.path.join(tools, os.path.basename(script))
    open(dest, "w", encoding="utf-8").write(text)
    os.chmod(dest, 0o755)
    os.symlink(os.path.join(ROOT, "skills"), os.path.join(where, "skills"))
    for sibling in with_siblings:
        shutil.copy(os.path.join(HERE, sibling), os.path.join(tools, sibling))
    return dest


def neckbeard_argv(script, target, dossier):
    return [script, target, "--out", dossier]


def repeat_argv(script, target):
    shutil.rmtree(OUTDIR, ignore_errors=True)
    return [script, target, OUTDIR, "2"]


REPEAT_ENV = {"VET_SCRIPT": STAND_IN}
nb_clean_dossier = os.path.join(TMP, "nb-clean.dossier.json")
SUBJECT.run(neckbeard_argv(NB, target, nb_clean_dossier), {})
NB0 = read(nb_clean_dossier)
chk("tools/neckbeard with nothing set runs no marker and writes the dossier", SUBJECT.marks() == [] and bool(NB0), SUBJECT.marks())
SUBJECT.run(repeat_argv(VR, target), REPEAT_ENV)
VR0 = (SUBJECT.last.returncode, SUBJECT.last.stdout, SUBJECT.last.stderr)
chk("tools/vet-repeat with nothing set runs no marker and ends 0 with the stand-in", SUBJECT.marks() == [] and VR0[0] == 0, (SUBJECT.marks(), VR0))
for number, (label, env_of) in enumerate(CASES):
    if label.startswith("PYTHONUSERBASE") and not USER_SITE:
        print(f"skip the script checks with {label}: this Python has no user site")
        continue
    slug = "script%d" % number
    extra = env_of(SUBJECT)
    dossier = os.path.join(TMP, slug + ".dossier.json")
    seen = SUBJECT.run(neckbeard_argv(NB, target, dossier), extra)
    chk(f"tools/neckbeard, with {label}: no marker runs", seen == [], seen)
    chk(f"tools/neckbeard, with {label}: the dossier is the one made with nothing set", read(dossier) == NB0)
    seen = SUBJECT.run(repeat_argv(VR, target), {**extra, **REPEAT_ENV})
    chk(f"tools/vet-repeat, with {label}: no marker runs", seen == [], seen)
    chk(f"tools/vet-repeat, with {label}: it ends and prints what it did with nothing set", (SUBJECT.last.returncode, SUBJECT.last.stdout, SUBJECT.last.stderr) == VR0)
    for which, script, siblings in (("tools/neckbeard", NB, ()), ("tools/vet-repeat", VR, ("vet-stability",))):
        control = Plugin(f"{slug}-{os.path.basename(script)}")
        copy = flagless_copy(script, os.path.join(TMP, f"{slug}-{os.path.basename(script)}-copy"), siblings)
        if script == NB:
            seen = control.run(neckbeard_argv(copy, control.root, os.path.join(TMP, slug + "-ctl.dossier.json")), env_of(control))
        else:
            seen = control.run(repeat_argv(copy, control.root), {**env_of(control), **REPEAT_ENV})
        chk(f"control: {which} without the flags, with {label}: a marker runs", seen != [], seen)

print("\n%d failed" % len(failures) if failures else "\nall passed")
sys.exit(1 if failures else 0)
