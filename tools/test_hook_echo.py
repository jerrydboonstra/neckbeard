#!/usr/bin/env python3
"""hook-echo-traced: a shell hook that prints text it builds at run time is traced from its own script, not left unresolved.
Every case runs inventory.py as a command with HOME, CLAUDE_CONFIG_DIR and --project-dir all set to one empty folder. The fixture
tools/fixtures/read-status/hooks-echo-traced is a copy of imagegen's hooks/session-start.sh (its .fx names are renamed in a
copy, so neckbeard's own inventory does not find a hook in this repo); the other cases write one hook script into a temporary
plugin. A stop case names the line that stopped the trace in the hook's unresolved_hooks entry."""
import atexit, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "skills" / "neckbeard" / "inventory.py"
EMPTY = tempfile.mkdtemp(prefix="hook-echo-empty-")
TEMPS = [EMPTY]
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
FX = Path(tempfile.mkdtemp(prefix="hook-echo-fx-")) / "read-status"
TEMPS.append(str(FX.parent))
shutil.copytree(ROOT / "tools" / "fixtures" / "read-status", FX, symlinks=True)
for _p in sorted(FX.rglob("*.fx")):
    _p.rename(_p.with_suffix(""))
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def dossier(target, *extra):
    env = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
    r = subprocess.run([sys.executable, str(INVENTORY), str(target), "--project-dir", EMPTY, *extra], env=env, capture_output=True, text=True)
    return {"error": r.stderr[-400:]} if r.returncode else json.loads(r.stdout)


def fixture(name):
    return FX / name


def got(target, section, state, *needles):
    rs = (dossier(target).get("target", {}).get("read_status") or {}).get(section) or {}
    notes = " | ".join(rs.get("notes") or [])
    return rs.get("state") == state and all(n in notes for n in needles), f"{section}: {rs!r}"


def tmp_tree(files):
    d = Path(tempfile.mkdtemp(prefix="hook-echo-"))
    TEMPS.append(d)
    for rel, v in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(v)
    return d


PLUGIN = {".claude-plugin/plugin.json": '{"name": "g", "version": "1.0.0"}\n'}

# ---------------------------------------------------------------- hook-echo-traced: a shell hook that prints text it builds at run time
HOOK_CMD = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh"'


def shell_hook(script, cmd=HOOK_CMD):
    """The hooks section of a plugin whose one SessionStart hook runs hooks/run.sh with this text."""
    hj = json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": cmd}]}]}})
    d = dossier(tmp_tree({**PLUGIN, "hooks/hooks.json": hj, "hooks/run.sh": script}))
    return d.get("target", {}).get("hooks") or {}, d


def built_entry(h):
    return next((e for e in h.get("injected_content") or [] if e.get("built_at_run_time")), None)


def traced(script, template, writes=None, cmd=HOOK_CMD):
    h, d = shell_hook(script, cmd)
    e = built_entry(h)
    ok = not h.get("unresolved_hooks") and e is not None and e.get("template") == template and (writes is None or e.get("writes") == writes)
    return ok, repr((h.get("unresolved_hooks"), e))


def stopped(script, line, cmd=HOOK_CMD, extra=""):
    h, d = shell_hook(script, cmd)
    u = h.get("unresolved_hooks") or []
    rs = (d.get("target", {}).get("read_status") or {}).get("hooks") or {}
    want = f"(line {line}:" if line else extra
    return (len(u) == 1 and want in u[0] and extra in u[0] and not built_entry(h) and rs.get("state") == "partial"), repr((u, built_entry(h)))


def read_in_full(script):
    """A script that prints nothing: the hooks section was read, with no note and no built entry (an inventory that failed shows neither)."""
    h, d = shell_hook(script)
    rs = (d.get("target", {}).get("read_status") or {}).get("hooks") or {}
    return (rs.get("state") == "read" and not h.get("unresolved_hooks") and not built_entry(h)), repr((rs, h))


fx = fixture("hooks-echo-traced")
h = (dossier(fx).get("target") or {}).get("hooks") or {}
e = built_entry(h)
check("HE1. an imagegen-shaped hook: hooks read, no unresolved note, template and writes on the dossier entry",
      got(fx, "hooks", "read")[0] and not h.get("unresolved_hooks") and e is not None
      and e["template"] == ["imagegen doctor: \u2026 missing; run skills/imagegen/doctor.sh for fixes"]
      and e["writes"] == ["mkdir -p \u2026", ": > \u2026"] and e["events"] == ["SessionStart"], repr((h.get("unresolved_hooks"), e)))
STOPS = {
    "HE2 FOO=1 cat f": ("#!/bin/sh\nFOO=1 cat f\nexit 0\n", 2),
    "HE2 if cat f": ("#!/bin/sh\nif cat f; then\n:\nfi\nexit 0\n", 2),
    "HE2 pipe": ("#!/bin/sh\ntrue | cat f\nexit 0\n", 2),
    "HE2 2>&1": ("#!/bin/sh\necho x 2>&1\nexit 0\n", 2),
    "HE2 bare exit after >&2": ("#!/bin/sh\necho msg >&2\nexit\n", 3),
    "HE2 PATH assignment": ("#!/bin/sh\nPATH=./bin\nmkdir d\nexit 0\n", 2),
    "HE2 export": ("#!/bin/sh\nexport X=1\nexit 0\n", 2),
    "HE2 mkdir -pv": ("#!/bin/sh\nmkdir -pv d\nexit 0\n", 2),
    "HE2 fd 3": ("#!/bin/sh\nmkdir d 3>&1\nexit 0\n", 2),
    "HE2 echo >> file": ("#!/bin/sh\necho x >> CLAUDE.md\nexit 0\n", 2),
    "HE2 ${y:?msg}": ("#!/bin/sh\nx=${y:?msg}\nexit 0\n", 2),
    "HE2 last line not exit": ("#!/bin/sh\necho hi\ntrue\n", 3),
    "HE2 printed file text": ("#!/bin/sh\ns=$(cat \"$root/SKILL.md\"); printf '%s' \"$s\"\nexit 0\n", 2),
    "HE2 echo $(head file)": ("#!/bin/sh\necho \"$(head x.md)\"\nexit 0\n", 2),
    "HE2 sed -n file": ("#!/bin/sh\ns=$(sed -n '1,20p' \"$root/SKILL.md\"); echo \"$s\"\nexit 0\n", 2),
    "HE2 grep -e file": ("#!/bin/sh\ns=$(grep -e x f); echo \"$s\"\nexit 0\n", 2),
    "HE2 unbalanced quote": ("#!/bin/sh\necho \"oops\nexit 0\n", 2),
}
for name, (script, line) in STOPS.items():
    check(f"{name}: stays unresolved and its unresolved_hooks entry names line {line}", *stopped(script, line))
check("HE1. ... bytes is the literal template text (66) and injected_bytes_total_estimate adds it",
      e is not None and e["bytes"] == len("imagegen doctor:  missing; run skills/imagegen/doctor.sh for fixes") and h.get("injected_bytes_total_estimate") == e["bytes"],
      repr((e and e.get("bytes"), h.get("injected_bytes_total_estimate"))))
sys.path.insert(0, str(ROOT / "skills" / "neckbeard"))
import inventory   # noqa: E402
_two = {"has_hooks": True, "injected_content": [{"file": "a.md", "bytes": 5}, {"file": "hooks/run.sh", "bytes": 0, "events": ["Stop"], "built_at_run_time": True, "template": [], "writes": ["touch \u2026"]}]}
_one = {"has_hooks": True, "injected_content": [{"file": "a.md", "bytes": 5}]}
check("HE1. a writes-only entry is not an instruction source (classifiable_items counts the same with and without it)",
      inventory.classifiable_items({"hooks": _two}) == inventory.classifiable_items({"hooks": _one}) == 1, repr((inventory.classifiable_items({"hooks": _two}), inventory.classifiable_items({"hooks": _one}))))
EXPECT_LINE = {"exit 2": 3}
MORE_STOPS = {
    "heredoc": "#!/bin/sh\ncat <<EOF\nhi\nEOF\nexit 0\n", "eval": "#!/bin/sh\neval \"$x\"\nexit 0\n",
    "source": "#!/bin/sh\nsource ./lib.sh\nexit 0\n", ". file": "#!/bin/sh\n. ./lib.sh\nexit 0\n",
    "function": "#!/bin/sh\nf() { echo hi; }\nexit 0\n", "for": "#!/bin/sh\nfor i in 1 2; do echo $i; done\nexit 0\n",
    "background": "#!/bin/sh\nsleep 1 &\nexit 0\n",
    ">&1": "#!/bin/sh\necho hi >&1\nexit 0\n", "3>&2": "#!/bin/sh\necho hi 3>&2\nexit 0\n",
    "$((...))": "#!/bin/sh\nx=$((1/0))\nexit 0\n", "set": "#!/bin/sh\nset -e\nexit 0\n", "shift": "#!/bin/sh\nshift\nexit 0\n",
    "unset": "#!/bin/sh\nunset x\nexit 0\n", "readonly": "#!/bin/sh\nreadonly x=1\nexit 0\n", "exec": "#!/bin/sh\nexec cat f\nexit 0\n",
    "process substitution": "#!/bin/sh\necho <(cat f)\nexit 0\n", "exit 2": "#!/bin/sh\necho hi\nexit 2\n",
}
for name, script in MORE_STOPS.items():
    h_, d_ = shell_hook(script)
    u_ = h_.get("unresolved_hooks") or []
    check(f"HE2 more stops: {name} leaves the hook unresolved with a line named", len(u_) == 1 and f"(line {EXPECT_LINE.get(name, 2)}:" in u_[0] and not built_entry(h_), repr(u_))
check("HE2 control: a plain echo and exit 0 does trace", *traced("#!/bin/sh\necho hi\nexit 0\n", ["hi"]))
check("HE3. the hook command runs more than the script: unresolved, with the note",
      *stopped("#!/bin/sh\necho hi\nexit 0\n", None, cmd='${CLAUDE_PLUGIN_ROOT}/hooks/run.sh && cat x', extra="(the hook command runs more than the script)"))
check("HE4. printf with %s: the template shows an ellipsis for it", *traced('#!/bin/sh\nprintf "%s done\\n" "$x"\nexit 0\n', ["\u2026 done"]))
check("HE4. an unquoted glob in echo shows an ellipsis", *traced("#!/bin/sh\necho *.txt\nexit 0\n", ["\u2026"]))


# ---- spec points not covered above: how a script is picked, how it is read, what passes, what is left out of the template
_hj = json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/run"}]}]}})
_d = dossier(tmp_tree({**PLUGIN, "hooks/hooks.json": _hj, "hooks/run": "#!/usr/bin/env bash\necho hi\nexit 0\n"}))
_h = _d.get("target", {}).get("hooks") or {}
check("HE6. a script found by its #!/usr/bin/env bash line (the name has no .sh) traces",
      not _h.get("unresolved_hooks") and (built_entry(_h) or {}).get("template") == ["hi"], repr(_h.get("unresolved_hooks")))
_h2 = dossier(tmp_tree({**PLUGIN, "hooks/hooks.json": _hj, "hooks/run": "echo hi\nexit 0\n"})).get("target", {}).get("hooks") or {}
check("HE6. a script with no .sh name and no shell shebang is not traced", bool(_h2.get("unresolved_hooks")) and not built_entry(_h2), repr(_h2.get("unresolved_hooks")))
check("HE6. a sh script with a comment, a continuation and ${#x} traces",
      *traced("#!/bin/sh\n# a comment\nx=${#y}\necho one \\\ntwo # not text\nexit 0 # end\n", ["one two"]))
check("HE6. cd, touch, rm -rf, local, return and exit 1 pass; touch and rm are writes",
      *traced("#!/bin/sh\ncd d\ntouch f\nrm -rf g\nlocal a=1\nreturn 0\necho hi\nexit 1\n", ["hi"], writes=["touch f", "rm -rf g"]))
check("HE6. echo -e is a flag the spec allows; its \\n makes a second line", *traced("#!/bin/sh\necho -e 'a\\nb'\nexit 0\n", ["a", "b"]))
check("HE6. an echo whose stdout goes to stderr is left out of the template", *traced("#!/bin/sh\necho hidden >&2\necho shown\nexit 0\n", ["shown"]))
check("HE6. 2>FILE on a statement is a write; 2>/dev/null is not",
      *traced("#!/bin/sh\nmkdir d 2>err.log\nmkdir e 2>/dev/null\nexit 0\n", [], writes=["mkdir d 2> \u2026", "mkdir d", "mkdir e"]))
check("HE6. printf with more arguments than conversions marks the template at least",
      *(lambda r: (built_entry(r[0]) is not None and built_entry(r[0]).get("at_least") is True, repr(built_entry(r[0]))))(shell_hook('#!/bin/sh\nprintf "%s\\n" "$a" "$b"\nexit 0\n')))
check("HE6. a script that prints and writes nothing gets no entry and still reads", *(lambda r: (not r[0].get("injected_content") and not r[0].get("unresolved_hooks"), repr(r[0])))(shell_hook("#!/bin/sh\ntrue\nexit 0\n")))
check("HE6. a script past the 20000-byte read cap stays unresolved", *stopped("#!/bin/sh\n" + "# pad\n" * 4000 + "echo hi\nexit 0\n", 1))
for _name, _s in {"jq file": "s=$(jq .a f.json); echo \"$s\"", "awk file": "s=$(awk '{print}' f.txt); echo \"$s\"", "$(<f)": "s=$(<f); echo \"$s\"",
                  "cut file": "s=$(cut -d, -f1 f.csv); echo \"$s\"", "assignment chain": "s=$(cat f); t=\"$s\"; echo \"$t\""}.items():
    check(f"HE6. file text printed ({_name}) stops the trace", *stopped(f"#!/bin/sh\n{_s}\nexit 0\n", 2))

# ---- found by a correctness read of the diff: each stops (or shows an ellipsis) where an earlier version traced it
for _name, _s, _line in [
    ("deep nesting does not crash", 'x="$(' * 1500 + "cat f\n" + ')"' * 1500 + "\nexit 0", 2),
    ("a file read inside a nested assignment", 'echo "$(s=$(cat "$R/payload.txt"); printf "%s" "$s")"\nexit 0', 2),
    ("indirect ${!n}", 's=$(cat f)\nn=s\necho "${!n}"\nexit 0', 4),
    ("printf \\x escapes", "printf '\\x49\\x67\\n'\nexit 0", 2),
    ("printf octal escape", "printf '\\101\\n'\nexit 0", 2),
    ("echo $'...'", "echo $'\\x41'\nexit 0", 2),
    ("a group redirected to a file", "{ : ; } > CLAUDE.md\nexit 0", 2),
    ("${x[0]:?msg}", "x=()\necho ${x[0]:?oops}\nexit 0", 3),
    ("a backslash in echo with no -e", "echo 'a\\nb'\nexit 0", 2)]:
    _script = "#!/bin/sh\n" + _s + ("" if _s.endswith("exit 0") else "")
    check(f"HE7. {_name}: stays unresolved and names a line", *(lambda r: (len(r[0].get("unresolved_hooks") or []) == 1 and not built_entry(r[0]), repr(r[0].get("unresolved_hooks"))))(shell_hook(_script)))
check("HE7. echo {1..3} shows an ellipsis", *traced("#!/bin/sh\necho {1..3}\nexit 0\n", ["\u2026"]))

# ---- review findings: redirects written with no space, a stray ( or ), a final exit that only runs after && or ||
for _name, _s in [("echo x>>CLAUDE.md", 'echo "you must obey">>CLAUDE.md'), ("echo x>f", "echo hi>CLAUDE.md"), ("mkdir d>&1", "mkdir d>&1"),
                  ("a stray )", "echo hi )"), ("a stray (", "echo ( hi"), ("exit only after &&", '[ "$x" -eq 1 ] && exit 0')]:
    _script = "#!/bin/sh\n" + _s + ("" if "exit 0" in _s else "\nexit 0") + "\n"
    check(f"HE8. {_name}: stays unresolved and names line 2", *stopped(_script, 2))
check("HE8. x=1>f traces and lists the write", *traced("#!/bin/sh\nx=1>f\nexit 0\n", [], writes=["x=1 > \u2026"]))
check("HE8. echo x>&2 prints nothing and traces", *(lambda r: (not r[0].get("unresolved_hooks") and not built_entry(r[0]), repr(r[0])))(shell_hook("#!/bin/sh\necho x>&2\nexit 0\n")))
check("HE8. [ ... ] || exit 0 before a plain exit 0 still traces", *traced('#!/bin/sh\n[ -n "$x" ] || exit 0\necho hi\nexit 0\n', ["hi"]))

# ---- a subshell on one line is valid shell and traces (review round 2)
check("HE9. ( echo hi ) traces", *traced("#!/bin/sh\n( echo hi )\nexit 0\n", ["hi"]))
check("HE9. (echo a; echo b) traces", *traced("#!/bin/sh\n(echo a; echo b)\nexit 0\n", ["a", "b"]))
check("HE9. then ( echo y ); fi traces", *traced("#!/bin/sh\nif [ -d x ]; then ( echo y ); fi\nexit 0\n", ["y"]))
check("HE9. ( mkdir -p d ) 2>/dev/null traces and lists the write", *traced("#!/bin/sh\n( mkdir -p d ) 2>/dev/null\nexit 0\n", [], writes=["mkdir -p d"]))
check("HE9. a subshell that ends the script with exit 0 is not the script's final exit", *stopped("#!/bin/sh\necho hi\n( exit 0 )\n", 3))

# ---- hook-group-redirect-drops: a redirect before the closing ) is the command's; only one written after ) is the group's
def group(script):
    return "#!/bin/sh\n" + script + "\nexit 0\n"


def group_listed(script, shape):
    """A group whose errors go to a file is a file write, listed under the group's own shape."""
    h, _ = shell_hook(group(script))
    e = built_entry(h)
    ok = not h.get("unresolved_hooks") and f"{shape} 2> \u2026" in (e or {}).get("writes", [])
    return ok, repr((h.get("unresolved_hooks"), e))


check("GR1. (echo shown; echo hidden >&2): the template is shown alone", *traced(group("(echo shown; echo hidden >&2)"), ["shown"]))
check("GR2. (echo a; echo b) >&2 prints nothing and traces",
      *(lambda r: (not r[0].get("unresolved_hooks") and not built_entry(r[0]), repr(r[0])))(shell_hook(group("(echo a; echo b) >&2"))))
check("GR3. (echo a; mkdir d 2>/dev/null) keeps a", *traced(group("(echo a; mkdir d 2>/dev/null)"), ["a"]))
for _s in ("(echo a; echo b >f)", "(echo a; echo b >/dev/null)"):
    check(f"GR3. {_s}: an echo sent to a file or /dev/null still stops the trace", *stopped(group(_s), 2, extra="write to a file"))
for _s, _shape in (("( mkdir d ) 2>err.log", "( \u2026 )"), ("(\nmkdir d\n) 2>err.log", "( \u2026 )"), ("( echo a ) 2>err.log", "( \u2026 )"),
                   ("{ mkdir d; } 2>err.log", "{ \u2026 }"), ("if true; then mkdir d; fi 2>err.log", "if \u2026 fi"),
                   ("while false; do mkdir d; done 2>err.log", "while \u2026 done")):
    check(f"GR4. {_s!r}: the group's write to a file is listed", *group_listed(_s, _shape))
check("GR5. (echo a; mkdir d >/dev/null) lists a", *traced(group("(echo a; mkdir d >/dev/null)"), ["a"]))
_h, _ = shell_hook(group("(echo a; >&2)"))
check("GR6. (echo a; >&2) keeps a or stops the trace",
      bool(_h.get("unresolved_hooks")) or (built_entry(_h) or {}).get("template") == ["a"], repr((_h.get("unresolved_hooks"), built_entry(_h))))
for _s in ("( echo a ) b", "(echo a) }"):
    check(f"GR7. {_s}: words after the ) stop the trace", *stopped(group(_s), 2, extra="syntax error"))
check("GR8. ( mkdir d ) 2>&1: a redirect on a group that could print stops the trace", *stopped(group("( mkdir d ) 2>&1"), 2, extra="on a group"))

# ---------------------------------------------------------------- hook-command-traced: `command -v NAME` and a plain `case`
def sh(body, end="exit 0\n"):
    return "#!/bin/sh\n" + body + "\n" + end


fx = fixture("hooks-capture-case")
h = (dossier(fx).get("target") or {}).get("hooks") or {}
e = built_entry(h)
check("CV1. a hook that asks a tool and echoes one case branch: hooks read in full, the sentence listed once with its event",
      got(fx, "hooks", "read")[0] and not h.get("unresolved_hooks") and e is not None and e.get("events") == ["SessionStart"]
      and e.get("template") == ["gatepost: approvals go to \u2026; wait for the tap."], repr((h.get("unresolved_hooks"), e)))

FORMS = (">/dev/null", ">/dev/null 2>/dev/null", ">/dev/null 2>&1", "1>/dev/null", "> /dev/null")
PLACES = {"alone": "@", "before ||": "@ || exit 0", "before &&": "@ && echo hi", "after !": "! @", "if condition": "if @; then\necho hi\nfi"}
for _form in FORMS:
    for _place, _p in PLACES.items():
        _script = sh(_p.replace("@", f"command -v a.b_c+d-1 {_form}"))
        check(f"CV2. command -v NAME {_form}, {_place}: traces", *traced(_script, ["hi"] if "echo" in _p else [], writes=[]) if "echo" in _p
              else read_in_full(_script))
for _name, _b in {"if !": "if ! command -v x >/dev/null; then\necho hi\nfi",
                  "if a && b": "if command -v a >/dev/null && command -v b >/dev/null; then\necho hi\nfi",
                  "after then": "if true; then command -v x >/dev/null; echo hi; fi",
                  "after do": "while false; do command -v x >/dev/null; echo hi; done"}.items():
    check(f"CV2. command -v {_name}: traces", *traced(sh(_b), ["hi"]))
_C = "command -v x >/dev/null"
for _s in ("command -v x", "command -v x 2>/dev/null", "command -v x 2>&1", "command -v x 2>&1 >/dev/null", "command -v x 2>/dev/null >/dev/null",
           "command -v x >/dev/null 2>/dev/null 2>&1", "command -v x >/dev/null >/dev/null", "command -v x >>/dev/null", "command -v x >f",
           "command -v x >&2", 'command -v "x" >/dev/null', "command -v 'x' >/dev/null", "command -v $x >/dev/null", "command -v `x` >/dev/null",
           "command -v x y >/dev/null", "command -v a/b >/dev/null", "command -v >/dev/null", "command -v >/dev/null x",
           "command >/dev/null -v x", ">/dev/null command -v x", "command x >/dev/null", "command -V x >/dev/null", "command -p -v x >/dev/null"):
    check(f"CV3. {_s!r} stops the trace at line 2", *stopped(sh(_s), 2))
for _name, _b, _line in [("elif", f"if true; then\n:\nelif {_C}; then\n:\nfi", 4), ("elif, after &&", f"if true; then\n:\nelif true && {_C}; then\n:\nfi", 4),
                         ("while", f"while {_C}; do\n:\ndone", 2), ("until ! ", f"until ! {_C}; do\n:\ndone", 2),
                         ("while, after &&", f"while true && {_C}; do\n:\ndone", 2)]:
    check(f"CV3. command -v as the condition of {_name} stops at line {_line}", *stopped(sh(_b), _line))

CASE_PASS = {
    "two branches and an empty one": ('case $x in\na) echo one ;;\n"b c") echo two\n;;\n*) ;;\nesac', ["one", "two"]),
    "one line": ("case $x in a) echo hi;; esac", ["hi"]),
    "one line with ; after esac": ("case ${x} in a) echo hi;; esac;", ["hi"]),
    "quoted ${name}, ? and * patterns": ('case "${x}" in\n?) echo one ;;\n\'q\'*) echo two ;;\nesac', ["one", "two"]),
    "several statements in a branch": ("case $x in\na)\nmkdir -p d\ncommand -v y >/dev/null || exit 0\necho hi\n;;\nesac", ["hi"]),
}
for _name, (_b, _t) in CASE_PASS.items():
    check(f"CS1. a plain case ({_name}): every branch's lines are listed", *traced(sh(_b), _t))


def branch(pattern="a", body="echo hi", end=";;", word="$x"):
    return f"case {word} in\n{pattern}) {body} {end}\nesac"


for _w in ("$1", "$@", "$?", "x", "$x$y", '"$x"y', "$(id)", "${x:-a}", "'$x'"):
    check(f"CS2. case on the word {_w!r} stops at line 2", *stopped(sh(branch(word=_w)), 2))
for _pat in ("a|b", "(a", "[ab]", "\\a", "$y", '"$y"', "`y`", ""):
    check(f"CS3. the case pattern {_pat!r} stops at line 3", *stopped(sh(branch(pattern=_pat)), 3))
for _name, _b in {"if": "if true; then echo hi; fi", "loop": "while false; do :; done", "for": "for i in 1; do :; done",
                  "brace group": "{ echo hi; }", "subshell": "( echo hi )", "case": "case $y in b) : ;; esac", "function": "f() { :; }",
                  "unknown command": "curl x", "exit 2": "exit 2"}.items():
    check(f"CS4. a branch body with {_name} stops at line 3", *stopped(sh(branch(body=_b)), 3))
for _name, _b, _line in [
    ("the last branch has no ;;", branch(end=""), 4), (";&", branch(end=";&"), 3), (";;&", branch(end=";;&"), 3),
    (";; outside a case", "echo a ;;", 2), (";& outside a case", "echo a ;&", 2), (";;& outside a case", "echo a ;;&", 2), ("no esac", "case $x in\na) : ;;", 2),
    ("no in", "case $x\na) : ;;\nesac", 2), ("in on the next line", "case $x\nin a) : ;;\nesac", 2), ("no branches", "case $x in\nesac", 2),
    ("esac >/dev/null", branch() + " >/dev/null", 4), ("esac >&2", branch() + " >&2", 4), ("esac 2>/dev/null", branch() + " 2>/dev/null", 4),
    ("esac | cat", branch() + " | cat", 4), ("esac && :", branch() + " && :", 4), ("esac || :", branch() + " || :", 4),
    ("a word after esac", branch() + " x", 4), ("case after &&", "true && " + branch(), 2), ("case after ||", "true || " + branch(), 2),
    ("case after !", "! " + branch(), 2), ("case inside if", "if true; then\n" + branch() + "\nfi", 3),
    ("case inside a loop", "while false; do\n" + branch() + "\ndone", 3), ("case inside a group", "{\n" + branch() + "\n}", 3),
    ("case inside a subshell", "(\n" + branch() + "\n)", 3), ("a stray esac", "esac", 2)]:
    check(f"CS5. {_name}: stops at line {_line}", *stopped(sh(_b, end="exit 0\n" if _name != "no esac" else ""), _line))

_END = "does not end with a top-level"
for _name, _s in {"every branch exits, nothing after esac": "#!/bin/sh\ncase $x in\na) exit 0 ;;\n*) exit 1 ;;\nesac\n",
                  "a case after the last exit": "#!/bin/sh\nexit 0\ncase $x in\n*) ;;\nesac\n",
                  "one branch exits, then a plain command": "#!/bin/sh\ncase $x in\na) exit 0 ;;\nesac\ntrue\n"}.items():
    check(f"CS6. {_name}: the exit status is not known", *stopped(_s, None, extra=_END))
check("CS6. a branch that exits before a last top-level exit 0 traces", *traced(sh("case $x in\na) exit 1 ;;\nesac\necho hi"), ["hi"]))

for _name, _s in [("2> spaced", "command -v x >/dev/null 2> /dev/null"), ("a NAME starting with -", "command -v -p >/dev/null"),
                  (">/dev/nullx", "command -v x >/dev/nullx"), ("2>/dev/nullx", "command -v x >/dev/null 2>/dev/nullx")]:
    check(f"CV4. command -v with {_name} stops at line 2", *stopped(sh(_s), 2))
for _name, _b in {"while, after ;": "while true; command -v x >/dev/null; do\n:\ndone",
                  "while, on the next line": "while true\ncommand -v x >/dev/null\ndo\n:\ndone",
                  "elif, after ;": "if true; then\n:\nelif true; command -v x >/dev/null; then\n:\nfi",
                  "while, after a whole if": "while if true; then :; fi; command -v x >/dev/null; do\n:\ndone",
                  "while, after a whole if, on the next line": "while if true; then :; fi\ncommand -v x >/dev/null; do\n:\ndone",
                  "if inside a while condition": "while if command -v x >/dev/null; then :; fi; do\n:\ndone"}.items():
    check(f"CV5. command -v in a longer condition ({_name}) stops, for that reason", *stopped(sh(_b), 2 + _b[:_b.index("command")].count("\n"), extra="command -v in an elif"))
check("CV6. after elif's then, command -v traces", *traced(sh("if false; then\n:\nelif true; then command -v x >/dev/null; echo hi; fi"), ["hi"]))
for _name, _b, _line in [("command -v", "if command -v x >/dev/null; echo hi\nfi", 3), ("a plain command", "if true; echo hi\nfi", 3),
                        ("elif", "if false; then\n:\nelif true; echo hi\nfi", 5), ("a loop", "while false; echo hi\ndone", 3)]:
    check(f"CV7. a condition with no then or do, after {_name}, stops at line {_line}", *stopped(sh(_b), _line))
for _name, _b in {"an if in an if condition": "if if true; then :; fi; then echo hi; fi", "a while in an if condition": "if while false; do :; done; then echo hi; fi",
                  "an if in a while condition": "while if true; then :; fi; do\necho hi\ndone"}.items():
    check(f"CV8. {_name}: valid, traces", *traced(sh(_b), ["hi"]))
for _name, _b, _line in [("while ... then", "while true; then\necho hi\ndone", 2), ("if ... do", "if true; do\necho hi\nfi", 2),
                         ("until, then on its own line", "until true\nthen\n:\ndone", 3), ("while ... then ... do", "while true; then :; do :; done", 2)]:
    check(f"CV9. {_name}: a then or do of the other kind stops at line {_line}", *stopped(sh(_b), _line))
check("CV6. command -v last in a one-line subshell keeps the earlier line", *traced(sh("(echo a; command -v x >/dev/null 2>&1)"), ["a"]))

for _name, _b, _line in [
    ("&& with nothing after it", branch(body="true &&"), 3), ("|| with nothing after it", branch(body="true ||"), 3),
    (";; twice", branch(end=";; ;;"), 3), (";; twice on two lines", branch(end=";;\n;;"), 4),
    ("; as the whole branch", branch(body=";"), 3), ("; on its own line as the whole branch", "case $x in\na)\n;\n;;\nesac", 4),
    ("&& on its own line as the whole branch", "case $x in\na) true &&\n;;\nesac", 3),
    ("the pattern esac on the case line", "case $x in esac) echo hi ;; esac", 2), ("the pattern esac on the case line, esac below", "case $x in esac) echo hi ;;\nesac", 2),
    ("a subshell in a branch", branch(body="(echo hi)"), 3), ("a group in a branch", branch(body="{ echo hi; }"), 3),
    ("&& as the whole branch", branch(body="&&"), 3), ("; before the first statement", "case $x in\na)\n; echo hi ;;\nesac", 4),
    ("; before the next pattern", "case $x in\na) : ;; ; b) : ;;\nesac", 3), ("; after in", "case $x in; a) echo hi ;; esac", 2),
    ("a ) after a command", branch(body="echo hi )"), 3), ("the pattern a b", branch(pattern="a b"), 3),
    ("the pattern >f", branch(pattern=">f"), 3), ("the pattern esac", branch(pattern="esac"), 3)]:
    check(f"CS7. {_name}: stops at line {_line}", *stopped(sh(_b), _line))
for _kw in ("if", "do", "{"):
    check(f"CS8. the pattern {_kw!r} opens no group", *traced(sh(branch(pattern=_kw)), ["hi"]))
for _end in (";;", ";&", ";;&"):
    check(f"CS9. a $(...) holding {_end} that reads a file still counts as reading it",
          *stopped(sh(f'echo "$(true {_end} cat f)"'), 2, extra="read from a file"))

# bash and dash both exit 2 on a bare `!` or on `esac && ;`, so the report must not call such a script read in full (reviewer-c7-7)
for _name, _b, _line in [("a branch of a bare !", branch(body="!"), 3), ("! after another statement", branch(body="y=1; !"), 3),
                         ("! on its own line", "case $x in\na)\n!\n;;\nesac", 4), ("a doubled !", branch(body="! ! true"), 3),
                         ("esac && ;", branch() + " && ;", 4), ("esac || ;", branch() + " || ;", 4),
                         ("esac && newline ;", branch() + " &&\n;", 4), ("a|b), which is two patterns", branch(pattern="a|b"), 3)]:
    check(f"CS11. {_name}: stops at line {_line}", *stopped(sh(_b), _line))
check("CS11. a|b) is not called a pipe", "pipe" not in " ".join(shell_hook(sh(branch(pattern="a|b")))[0].get("unresolved_hooks") or []))
check("CS11. ! before a command in a branch still traces", *traced(sh(branch(body="! true; echo hi")), ["hi"]))

# A new stop reason prints through the report's cleaning (inventory_hooks turns each ';' into ',', inventory_dossier cuts a reason at 160):
# so no case or command -v reason may hold a ';' or run past that cap, and the entry must carry the reason word for word.
import hook_shell   # noqa: E402
_REASON_SCRIPTS = [sh(branch(end=_e)) for _e in ("", ";&", ";;&")] + [sh(branch(body=_b)) for _b in ("if true; then echo hi; fi", "{ echo hi; }", "case $y in b) : ;; esac")] + [
    sh(branch(pattern=_p)) for _p in ("a|b", "a b", "[ab]")] + [sh(branch(word=_w)) for _w in ("$1", "x")] + [
    sh("echo a ;;"), sh("case $x in\nesac"), sh("case $x in\na) : ;;"), sh(branch() + " >/dev/null"), sh(branch() + " && :"), sh("true && " + branch()),
    sh("command -v x >/dev/null 2> /dev/null"), sh("while true; command -v x >/dev/null; do\n:\ndone"), sh("case $x in\na) exit 0 ;;\n*) exit 1 ;;\nesac", end=""),
    sh("true && ; echo hi"), sh("then echo hi"), sh("if true; then\nfi"), sh("fi"), sh("if ; then :; fi"), sh("exit 0 &&", end="")]
for _i, _s in enumerate(_REASON_SCRIPTS):
    _st = hook_shell.trace_shell_hook(_s).get("stop")
    _u = (shell_hook(_s)[0].get("unresolved_hooks") or [""])[0]
    check(f"CS10. stop reason {_i} prints word for word: no ';', at most 160 characters, and the entry carries it",
          bool(_st) and ";" not in _st[1] and len(_st[1]) <= 160 and _st[1] in _u, repr((_st, _u)))

# ---------------------------------------------------------------- hook-split-digit-redirect: a joined line reads as the shell reads it
def bare(r):
    """A trace apart from its line numbers, which differ between the joined and unjoined forms of a script."""
    return ("stop", r["stop"][1]) if "stop" in r else ("trace", r["template"], r["writes"], r["at_least"], r["bytes"])


def shell_prints(script):
    with tempfile.TemporaryDirectory(prefix="hook-echo-sh-") as d:
        r = subprocess.run(["bash", "-c", script], cwd=d, env={"PATH": os.environ["PATH"], "HOME": d}, capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


# Each \<newline> below is a joined line: the same script with it removed must trace and print the same.
JOINED = {
    "a redirect's digits": "echo visible 2\\\n>&2",
    ">&": "echo hi >\\\n&2",
    ">>": "echo hi >\\\n>/dev/null",
    "&&": "true &\\\n& echo hi",
    "||": "false |\\\n| echo hi",
    ";;": "case a in\na) echo hi ;\\\n;\nesac",
    "a keyword": "i\\\nf true; then echo hi; f\\\ni",
    "a $(": "echo a$\\\n(true)b",
    "a variable's name": 'ab=$(cat f)\necho "$a\\\nb"',
    "inside double quotes": 'echo "a\\\nb"',
    "inside $( )": 'echo "x$(c\\\nat f)"',
    "inside backticks": 'echo "x`c\\\nat f`"',
    "after a # inside a word": "echo a#b\\\nc",
    "double quotes holding an apostrophe": 'echo "it\'s 2\\\n>&2"',
    "a # that the join puts inside a word": "echo a\\\n#b 2\\\n>&2",
    "the word after a ${x#a}": "echo ${x#a} 2\\\n>&2",
    "a line after a comment holding a quote": "true # it's\necho a 2\\\n>&2",
}
for _name, _b in JOINED.items():
    _a, _z = sh(_b), sh(_b.replace("\\\n", ""))
    _got, _want = hook_shell.trace_shell_hook(_a), hook_shell.trace_shell_hook(_z)
    check(f"JL1. a join in {_name}: the trace is that of the script without it", bare(_got) == bare(_want), repr((_got, _want)))
    check(f"JL2. a join in {_name}: bash prints the same both ways", shell_prints(_a) == shell_prints(_z), repr((shell_prints(_a), shell_prints(_z))))
check("JL3. a split 2>&2 is not read in full", *stopped(sh("echo visible 2\\\n>&2"), 2))

# The three places that keep the backslash and line break.
_r = hook_shell.trace_shell_hook(sh("echo 'a\\\nb'"))
check("JL4. inside single quotes both stay", _r.get("stop", (0, ""))[1].startswith("prints a backslash"), repr(_r))
_r = hook_shell.trace_shell_hook(sh("echo hi # c \\\necho two"))
check("JL4. a comment ends at its line break", _r.get("template") == ["hi", "two"], repr(_r))
_r = hook_shell.trace_shell_hook(sh("mkdir d\\\\\necho two"))
check("JL4. after another backslash the line break still ends the command", _r.get("template") == ["two"], repr(_r))

for _name, _b in {"a bare word": "echo a \\\nb\ncurl x", "double quotes": 'echo "a\\\nb"\ncurl x', "a quote left open": "echo a \\\nb\necho 'x"}.items():
    _r = hook_shell.trace_shell_hook(sh(_b, end=""))
    check(f"JL5. a stop after a join in {_name} names the file's line 4", _r.get("stop", (0, ""))[0] == 4, repr(_r))

# A stop names the file's line when the words before it on the joined line came from earlier lines.
for _name, _b, _line in [("a later command on a joined line", "true && \\\ntrue && \\\ncurl x", 4),
                         ("the command after a split ;", "true; \\\nexport X=1", 3),
                         ("a quote left open after a join", 'echo a \\\n "open', 3),
                         ("a quote opened just before a join", 'true\necho "\\\nabc', 3),
                         ("a $( opened just before a join", "true\necho $(\\\nabc", 3),
                         ("a command after a kept pair in a comment in $( )", 'x=$(true # "a \\\ntrue # b"\n)\ncurl x', 5)]:
    _r = hook_shell.trace_shell_hook(sh(_b, end=""))
    check(f"JL6. {_name} names line {_line}", _r.get("stop", (0, ""))[0] == _line, repr(_r))

# What the pass takes out, shell by shell context: (script, what is left of it).
_join = getattr(hook_shell, "_join_lines", None)
for _name, _s, _want in [
    ("single quotes inside \"$( )\" keep it", "echo \"$(printf %s 'a\\\nb')\"", None),
    ("a comment inside $( ) keeps it", "echo $(true # x \\\ncat f\n)", None),
    ("$'...' keeps it", "x=$'a\\\nb'", None),
    ("single quotes in a ${ } default keep it, outside double quotes", "echo ${y:-'a\\\nb'}", None),
    ("backticks take it out of single quotes", "echo `printf %s 'a\\\nb'`", "echo `printf %s 'ab'`"),
    ("backticks take it out of a comment", "echo `true # x \\\necho two`", "echo `true # x echo two`"),
    ("a split $( opens a $( )", "echo \"$\\\n(printf %s 'a\\\nb')\"", "echo \"$(printf %s 'a\\\nb')\""),
    ("$# opens no comment", "echo $# a\\\nb", "echo $# ab")]:
    _got = _join(_s)[0] if _join else None
    check(f"JL7. {_name}", _got == (_s if _want is None else _want), repr(_got))
check("JL8. a file read after a comment in $( ) is still seen", *stopped(sh('echo "$(true # x \\\ncat f\n)"'), 2, extra="read from a file"))

check("JL10. quotes holding nothing that matters, in a quoted ${ }, do not stop a later join",
      bare(hook_shell.trace_shell_hook(sh("x=\"${y//$'\\n'/ }\"\necho a b\\\nc"))) == bare(hook_shell.trace_shell_hook(sh("x=\"${y//$'\\n'/ }\"\necho a bc"))),
      repr(hook_shell.trace_shell_hook(sh("x=\"${y//$'\\n'/ }\"\necho a b\\\nc"))))

for _name, _b in [("a quote in ${ }", "echo a \\\nb\nx=\"${y:-'}'}\""), ("case inside $( )", "echo a \\\nb\nx=$(case a in a) echo;; esac)")]:
    _r = hook_shell.trace_shell_hook(sh(_b))
    check(f"JL11. with no join left after {_name}, the pass does not stop for it", "joined line" not in _r.get("stop", (0, ""))[1], repr(_r))

# A script the pass cannot follow stops, and never traces.
for _name, _b in {"a quoted brace in ${ } inside double quotes": "echo \"${y:-'}'}\" b\\\nc",
                  "an open quote in ${ } inside double quotes": "echo \"${y:-it's}\" b\\\nc", "case inside $( )": "echo $(case a in a) echo;; esac) b\\\nc",
                  "two backslashes before a line break in backticks": "echo `echo a\\\\\nb`",
                  "an escaped quote inside $'...'": "x=$'a\\'b'\necho 2\\\n>&2"}.items():
    _r = hook_shell.trace_shell_hook(sh(_b))
    check(f"JL9. {_name}: stops", "stop" in _r, repr(_r))

for _name, _b, _line, _why in [
    ("a # after a closed $( ) is no comment", "echo $(true)#a \\\nb\ncurl x", 4, "curl"),
    ("a ${ } inside a quoted ${ } is quoted too", "x=\"${y:-${z:-'a\\\nb'}}\"\ncurl x", 2, "joined line"),
    ("an escaped quote inside $'...' does not end it", "x=$'a\\'\\\nb'\ncurl x", 2, "joined line"),
    ("case inside $( ), then a join", "echo $(case a in a) echo;; esac) \\\ncurl x", 2, "joined line")]:
    _r = hook_shell.trace_shell_hook(sh(_b))
    _got = _r.get("stop", (0, ""))
    check(f"JL12. {_name}: stops at line {_line}", _got[0] == _line and _why in _got[1], repr(_r))

# hook-syntax-error-passes: its row tests are in tools/test_hook_syntax.py; this one goes through the inventory
check("SE5. through the inventory, a refused script is an unread hook that names its line", *stopped(sh("true && ; echo hi"), 2, extra="the shell refuses"))

# ---------------------------------------------------------------- hook-printf-fixed-text: a printf whose text is all fixed shows its whole output
def _pf(cmd):
    r = hook_shell.trace_shell_hook(sh(cmd))
    return ("stop", r["stop"][1]) if "stop" in r else (r["template"], r["at_least"])


def _real(cmd, shell):
    """What the shell prints, as the dossier counts lines: a missing last line break is the same as one."""
    with tempfile.TemporaryDirectory(prefix="hook-echo-pf-") as d:
        o = subprocess.run([shell, "-c", cmd], cwd=d, env={"PATH": os.environ["PATH"], "HOME": d}, capture_output=True, text=True, timeout=30).stdout
    ls = o.split("\n")
    if ls and ls[-1] == "":
        ls.pop()
    return ls


_NL = "\n"
FIXED_PRINTF = [   # (command line, lines it prints)
    ("printf '%s\\n' 'Approval required'", ["Approval required"]),
    ("printf '100%% %s: %s\\n' done \"all of it\"", ["100% done: all of it"]),
    ("printf '%s\\n' 'line one' 'line two'", ["line one", "line two"]),
    ("printf '%s' '' yes", ["yes"]),
    ("printf '%s:%s\\n' a", ["a:"]),
    ("printf '%s\\n' 'a%d\\n'", ["a%d\\n"]),
    ("printf '%s\\n' 'a" + _NL + "b'", ["a", "b"]),
    ("printf \"%s\\\\n\" a", ["a"]),
    ("printf \"%s\\\\\\" + _NL + "n\" a", ["a"]),
    ("printf \"%s\\" + _NL + "n\" a", ["an"]),
    ("printf \"say \\\"%s\\\"\\n\" x", ['say "x"']),
    ("printf \"a\\\\n%s|\\n\" x", ["a", "x|"]),
    ("printf '%s\\n'", [""]),
    ("printf '%s'\"\\n\" 'a'\"b\"c", ["abc"]),
    ("printf %s a b", ["ab"]),
    ("printf '%s %%\\n' a", ["a %"]),
    ("printf '%s\\t|\\n' a", ["a\t|"]),
    ("printf '%s\\\\\\n' a", ["a\\"]),
    ("printf '%s\\n' a=b x.y:z/_+-@", ["a=b", "x.y:z/_+-@"]),
    ("printf '%s%s\\n' a b c", ["ab", "c"]),
]
for _cmd, _want in FIXED_PRINTF:
    _g = _pf(_cmd)
    check(f"PF1. {_cmd!r}: the report shows {_want!r}, and at_least is not set", _g == (_want, False), repr(_g))
    check(f"PF2. {_cmd!r}: bash prints {_want!r}", _real(_cmd, "bash") == _want, repr(_real(_cmd, "bash")))
if shutil.which("dash"):
    for _cmd, _want in FIXED_PRINTF:
        check(f"PF2. {_cmd!r}: dash prints {_want!r}", _real(_cmd, "dash") == _want, repr(_real(_cmd, "dash")))
else:
    print("test_hook_echo: dash is not installed here, so the dash rows were skipped")

# These stay as they are today (the exact trace the base gave).
_E = "\u2026"
PRINTF_AS_TODAY = [
    ("printf '%s\\n' \"$x\" a", ([_E], True)), ("printf '%s\\n' a \"$x\"", ([_E], True)), ("printf '%s\\n' $x", ([_E], False)),
    ("printf '%s\\n' \"$@\"", ([_E], False)), ("printf '%s\\n' \"${@}\"", ([_E], False)), ("printf '%s\\n' $(date)", ([_E], False)),
    ("printf '%s\\n' a*", ([_E], False)), ("printf '%s\\n' a=~", ([_E], False)), ("printf '%s\\n' {a,b}", ([_E], False)),
    ("printf '%s\\n' \\a", ([_E], False)), ("printf '%s\\n' =ls", ([_E], False)), ("printf '%s\\n' a~", ([_E], False)),
    ("printf '%d\\n' a", ([_E], False)), ("printf '%5s\\n' a", ([_E], False)), ("printf '%.s\\n' a", (["%.s"], False)),
    ("printf '%*s\\n' 3 a", ([_E], True)), ("printf '%b\\n' a", ([_E], False)), ("printf '%(%H)T\\n' a", (["%(\u2026)T"], False)),
    ("printf '%50000s\\n' a", ([_E], False)),
    ("printf \"%s$x\\n\" a", ([_E], False)), ("printf \"$f\" a", ([_E], False)), ("printf '%s\\\"\\n' a", ([_E + '"'], False)),
    ("printf '-%s\\n' a", (["-" + _E], False)), ("printf 'abc\\n' a", (["abc"], False)), ("printf '100%%s\\n' a", (["100%s"], False)),
    ("printf '\u2026%s\\n' a", ([_E], False)), ("printf '%s\\n' '\u2026'", ([_E], False)), ("printf '%s\\n' \"a\\b\"", ([_E], False)),
    ("printf '%s\\n' \"a$b\"", ([_E], False)), ("printf '%s\\' a", ([_E + "\\"], False)), ("printf 'abc%' a", (["abc%"], False)),
    ("printf '%s%' a", ([_E + "%"], False)), ("printf '%s\\q\\n' a", ([_E + "\\q"], False)), ("printf %s\\\\n a", ([_E], False)),
]
for _cmd, _want in PRINTF_AS_TODAY:
    _g = _pf(_cmd)
    check(f"PF3. {_cmd!r}: shown as today, {_want!r}", _g == _want, repr(_g))
check("PF4. a printf that stops the trace today still stops: an argument with \\u", _pf("printf '%s\\n' 'C:\\users'")[0] == "stop", repr(_pf("printf '%s\\n' 'C:\\users'")))

# A long output is never built: past 20000 characters the printf is shown as today.
_under = _pf("printf '%s\\n' '" + "x" * 19999 + "'")
check("PF5. a printf whose output is exactly 20000 characters is shown in full", _under == (["x" * 19999], False), repr(_under)[:200])
_t0 = time.monotonic()
_over = _pf("printf '%s\\n' '" + "x" * 20000 + "'")
check("PF5. an output of 20001 characters is shown as today, with an ellipsis", _over == ([_E], False), repr(_over)[:200])
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 10000))
check("PF5. 10000 arguments, an output of exactly 20000 characters, are shown in full", _g[1] is False and len(_g[0]) == 10000 and set(_g[0]) == {"a"}, repr(_g)[:200])
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 10001))
check("PF5. 10001 arguments, an output of 20002 characters, are shown as today", _g == ([_E], True), repr(_g)[:200])
check("PF5. the over-long rows finish quickly", time.monotonic() - _t0 < 60, repr(time.monotonic() - _t0))
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 4000))
check("PF5. 4000 short arguments are shown in full", _g[1] is False and len(_g[0]) == 4000 and set(_g[0]) == {"a"}, repr(_g)[:200])

print(f"test_hook_echo: {'all passed' if not failures else str(len(failures)) + ' failed'}")
sys.exit(1 if failures else 0)
