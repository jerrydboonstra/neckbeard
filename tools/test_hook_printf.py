#!/usr/bin/env python3
"""hook-printf-fixed-text: a printf whose format and arguments are all fixed text, with plain %s as its only conversion, is traced to
the lines the shell prints (checked against bash and dash), up to 20000 characters. Every other printf is shown as it was before.
Each case runs hook_shell.trace_shell_hook on one script line."""
import os, shutil, subprocess, sys, tempfile, tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "neckbeard"))
import hook_printf   # noqa: E402
import hook_shell   # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def sh(body, end="exit 0\n"):
    return "#!/bin/sh\n" + body + "\n" + end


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
    ("printf '%s\\n' a b", ["a", "b"]),
    ("printf '%s%%\\n' a b", ["a%", "b%"]),
]
for _cmd, _want in FIXED_PRINTF:
    _g = _pf(_cmd)
    check(f"PF1. {_cmd!r}: the report shows {_want!r}, and at_least is not set", _g == (_want, False), repr(_g))
    check(f"PF2. {_cmd!r}: bash prints {_want!r}", _real(_cmd, "bash") == _want, repr(_real(_cmd, "bash")))
if shutil.which("dash"):
    for _cmd, _want in FIXED_PRINTF:
        check(f"PF2. {_cmd!r}: dash prints {_want!r}", _real(_cmd, "dash") == _want, repr(_real(_cmd, "dash")))
else:
    print("test_hook_printf: dash is not installed here, so the dash rows were skipped")

# These stay as they are today (the exact trace the base gave).
_E = "\u2026"
PRINTF_AS_TODAY = [
    ("printf '%s\\n' \"a`b`\"", ([_E], False)), ("printf '%s\\n' a`b`", ([_E], False)), ("printf '%s\\n' \u00e9", ([_E], False)),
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
    ("printf '%s\\n' '\u2026' b", ([_E], True)),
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
_over = _pf("printf '%s\\n' '" + "x" * 20000 + "'")
check("PF5. an output of 20001 characters is shown as today, with an ellipsis", _over == ([_E], False), repr(_over)[:200])
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 10000))
check("PF5. 10000 arguments, an output of exactly 20000 characters, are shown in full", _g[1] is False and len(_g[0]) == 10000 and set(_g[0]) == {"a"}, repr(_g)[:200])
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 10001))
check("PF5. 10001 arguments, an output of 20002 characters, are shown as today", _g == ([_E], True), repr(_g)[:200])
# A format of 10000 characters with 2000 arguments would print about 20 million characters: the length is counted, never built.
_fmt, _vals = "x" * 10000 + "%s", ["a"] * 2000
_g = _pf("printf '" + _fmt + "' " + " ".join(_vals))
check("PF5. a long format with 2000 arguments is shown as today", _g == (["x" * 10000 + _E], True), repr(_g)[:200])
_words = ["'" + _fmt + "'"] + _vals
tracemalloc.start()
_got = hook_printf.fixed_printf(_words)
_peak = tracemalloc.get_traced_memory()[1]
tracemalloc.stop()
check("PF5. its text is not built: fixed_printf gives None and peaks under 5 MB", _got is None and _peak < 5_000_000, f"got {None if _got is None else len(_got)}, peak {_peak} bytes")
print(f"test_hook_printf: peak memory of the long-format row: {_peak} bytes")
_g = _pf("printf '%s\\n' " + " ".join(["a"] * 4000))
check("PF5. 4000 short arguments are shown in full", _g[1] is False and len(_g[0]) == 4000 and set(_g[0]) == {"a"}, repr(_g)[:200])

print(f"test_hook_printf: {'all passed' if not failures else str(len(failures)) + ' failed'}")
sys.exit(1 if failures else 0)
