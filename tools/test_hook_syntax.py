#!/usr/bin/env python3
"""hook-syntax-error-passes: a shell hook script the shell would refuse is stopped by the trace, not reported as read in full.
Each row is parsed by bash -n and dash -n (parse only, nothing is run): a row the trace stops must be refused by both, and a row it
still traces must be accepted by both. Stop reasons hold no ';' and run to at most 160 characters."""
import os, shutil, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "neckbeard"))
import hook_shell  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def sh(body, end="exit 0\n"):
    return "#!/bin/sh\n" + body + "\n" + end


# (row, the lines the stop may name). Each row is parsed by bash -n and dash -n, never run: both must refuse it.
REFUSED = [
    ("true && ; echo hi", (2,)), ("true || ; echo hi", (2,)), ("true || && echo hi", (2,)), ("true ; ; echo hi", (2,)), ("true ;&& echo hi", (2,)),
    ("|| true", (2,)), ("&& true", (2,)), ("; true", (2,)), ("(true ||)", (2,)), ("if true; then echo hi; fi ; ; true", (2,)),
    ("true &&\n; echo hi", (2, 3)), ("then ; echo hi", (2,)), ("{ ; echo hi; }", (2,)), ("{ true && }", (2,)), ("if true && then echo hi; fi", (2,)),
    ("then echo hi", (2,)), ("do echo hi", (2,)), ("else echo hi", (2,)), ("fi", (2,)), ("if then echo hi; fi", (2,)),
    ("if ; then echo hi; fi", (2,)), ("while ; do echo hi; done", (2,)), ("until ; do echo hi; done", (2,)), ("if true; then echo a\nelif ; then echo b; fi", (3,)),
    ("if true; then\nfi", (2,)), ("while false; do\ndone", (2,)), ("if true; then echo a\nelse\nfi", (3,)), ("{\n}", (2,)), ("(\n)", (2,)),
    ("{ }", (2,)), ("( )", (2,)), ("if true; then # c\nfi", (2,)), ("{\n# c\n}", (2,)), ("(\n# c\n)", (2,)),
    ("case $x in\na) true && ; echo hi ;;\nesac", (3,)),
    ("if true; then fi", (2,)), ("true\nelse fi", (3,)), ("if true; then echo a\nelse fi", (3,)), ("( ) >&2", (2,)),
    ("if\nthen echo hi; fi", (2, 3)), ("if true; then\nelif true; then echo a; fi", (2,)), ("if true; then else echo a; fi", (2,)),
    ("if true; then echo a\nelif true; then\nfi", (3,)), ("{ then echo hi; }", (2,)), ("(then echo hi)", (2,)), ("{ else echo hi; }", (2,)),
    ("{ do echo hi; }", (2,)), ("elif true; then echo hi", (2,)), ("case $x in\na) echo hi; ; ;;\nesac", (3,)), ("case $x in\na) echo hi ;;\nesac ; ; echo b", (4,)),
    ("if [[ -f x ]]; then\nfi", (2,)), ("while [[ a ]]; do\ndone", (2,)), ("[[ -f x ]] && ; echo hi", (2,)), ("[[ -f x ]] ; ; echo hi", (2,)), ("[[ -f x ]] ||\nfi", (2, 3)),
    ("echo a &&\n\n\nfi", (2,)), ("if true; then\n\n# c\n\nfi", (2,)),
]
# scripts that end on the shape itself: the helper's own `exit 0` would hide it
ENDS = [("exit 0 &&", 2), ("exit 0 ||", 2), ("exit 0 && # c", 2), ("exit 0 ; ;", 2), ("exit 0 &&\n\n# c", 2),
        ("exit 0\n&&", 3), ("exit 0\n;", 3), ("exit 0\n\n|| # c", 4), ("echo hi\nexit 0\n; ;", 4)]   # the operator on a later line of its own
STILL = [   # the trace is today's: (row, template)
    ("true &&\necho hi", ["hi"]), ("true &&\n\necho hi", ["hi"]), ("true && # c\necho hi", ["hi"]), ("true ||\n# c\necho hi", ["hi"]),
    ("echo hi\n\n# c\n\necho two", ["hi", "two"]), ("true &&\nexit 0", []), ("if\ntrue; then echo hi; fi", ["hi"]), ("while\nfalse; do echo hi; done", ["hi"]),
    ("{\necho hi; }", ["hi"]), ("(\necho hi)", ["hi"]), ("if true; then echo hi; fi;", ["hi"]), ("if true; then echo hi\nelse\n# c\necho two; fi", ["hi", "two"]),
    ("case $x in\na) echo hi; ;;\nesac", ["hi"]), ("case $x in\ndo) echo hi ;;\n*) : ;;\nesac", ["hi"]), ("case $x in\na) echo hi ;;\n*) : ;;\nesac", ["hi"]),
    ("case $x in\nthen) echo hi ;;\n*) : ;;\nesac", ["hi"]), ("case $x in\na) ;;\n*) echo hi ;;\nesac", ["hi"]), ("if true; then echo hi; fi &&\necho two", ["hi", "two"]),
    ("{ echo a; } && {\necho b; }", ["a", "b"]), ("if true; then echo hi; fi && echo b", ["hi", "b"]), ("if ! true; then echo hi; fi", ["hi"]),
    ("if\ntrue\nthen\necho hi\nfi", ["hi"]), ("true &&\n\n# c\n\nexit 0", []),
]
# read as today: the shells accept some, and the rest are out of scope, so the trace is not turned into a stop
LEAVE = ["if ! ; then echo hi; fi", "{ ! ; }", "if true; then then echo hi; fi", "if true; then do echo hi; fi", "while true; do then", "! >&2 }", ">&2 fi"]
# bash -n accepts (( )) and [[ ]] forms that dash -n refuses: the trace may stop on them, but never says the shell refuses them
BASHOK = ["for (( i=0; ; i++ )); do echo hi; done", "for (( ; ; )); do echo hi; done", "(( ))", "if (( )); then echo hi; fi", "[[ a && done ]]", "[[ a || fi ]]"]


def parses(shell, script):
    return subprocess.run([shell, "-n"], input=script, text=True, capture_output=True, timeout=30).returncode == 0


_SHELLS = ["bash"] + (["dash"] if shutil.which("dash") else [])
for _row, _lines in REFUSED:
    _s = sh(_row)
    _st = hook_shell.trace_shell_hook(_s).get("stop")
    check(f"SE1. {_row!r}: the trace stops at line {_lines[0]} and says the shell refuses it",
          bool(_st) and _st[0] in _lines and "the shell refuses" in _st[1] and ";" not in _st[1] and len(_st[1]) <= 160, repr(_st))
    check(f"SE2. {_row!r}: {' and '.join(_SHELLS)} -n refuse it", not any(parses(_sh, _s) for _sh in _SHELLS), repr([(_sh, parses(_sh, _s)) for _sh in _SHELLS]))
for _row, _template in STILL:
    _s = sh(_row)
    _r = hook_shell.trace_shell_hook(_s)
    check(f"SE3. {_row!r}: still traced as before", _r.get("template") == _template, repr(_r))
    check(f"SE4. {_row!r}: {' and '.join(_SHELLS)} -n accept it", all(parses(_sh, _s) for _sh in _SHELLS), repr([(_sh, parses(_sh, _s)) for _sh in _SHELLS]))
for _row, _line in ENDS:
    _s = "#!/bin/sh\n" + _row + "\n"
    _st = hook_shell.trace_shell_hook(_s).get("stop")
    check(f"SE6. {_row!r}: a script that ends on it stops at line {_line}", bool(_st) and _st[0] == _line and "the shell refuses" in _st[1] and ";" not in _st[1], repr(_st))
    check(f"SE7. {_row!r}: {' and '.join(_SHELLS)} -n refuse it", not any(parses(_sh, _s) for _sh in _SHELLS), repr(_s))
for _row in LEAVE:
    _st = hook_shell.trace_shell_hook(sh(_row)).get("stop")
    check(f"SE8. {_row!r}: not stopped for being refused", not (_st and "the shell refuses" in _st[1]), repr(_st))
for _row in BASHOK:
    _s = sh(_row)
    _st = hook_shell.trace_shell_hook(_s).get("stop")
    check(f"SE9. {_row!r}: stopped, and the reason does not say the shell refuses it", bool(_st) and "refuses" not in _st[1] and ";" not in _st[1] and len(_st[1]) <= 160, repr(_st))
    check(f"SE10. {_row!r}: bash -n accepts it", parses("bash", _s), repr(_s))

print(f"test_hook_syntax: {'all passed' if not failures else str(len(failures)) + ' failed'}")
sys.exit(1 if failures else 0)
