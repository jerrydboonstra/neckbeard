#!/usr/bin/env python3
"""The persistence scan of neckbeard's inventory: which files under a target may write something that persists. Every rule
about what counts as a write, and what a file merely names, lives here. Each file it lists has a tier: "writes" when a write
is found in its text (evidence, not proof that it runs), "mentions" when it only names a home path. For a "writes" file it also
says where each write goes (writes_to) and what other destinations the file names (names), as buckets. Moved out of
inventory_hooks.py, which was at the size cap; inventory_hooks imports each name back, so `inventory.<name>` still resolves. Stdlib only.
"""
import bisect
import itertools
import os
import re

from inventory_core import _mark_scan, _note, _walk_error, _walk_gaps, _within, read_text, special_kind


# Deliberately broad. Matches constructed writes as well as direct calls --
# shell append redirection, a copy into a home-directory cache, pathlib
# write_text, appendFileSync, createWriteStream -- because a persistence scan
# that only catches the obvious calls gives false confidence. Treat any match
# as a candidate to verify by hand, not a verdict. See CASE-STUDIES.md, round 9.
# A script is read in full up to this many characters; the patterns have unbounded
# spans, so reading in windows could split a match.
PERSIST_READ_CEILING = 2_000_000

# debt: spans are bounded to _SPAN characters (a shell write whose command word and $HOME sit
# more than _SPAN apart on one line is missed) so a hostile 2 MB one-line file cannot backtrack
# quadratically; upgrade path: scan per line in bounded pieces.
_SPAN = 400
_SHELL_WORD = re.compile(r"\b(cp|mv|rm|mkdir|touch|tee|install)\b")
_HOME_NEXT_LINE = re.compile(r"\s+[\"']?(\$HOME|~)/")
_HOME_ARG = re.compile(r"\s[\"']?(\$HOME|~)/")


def _shell_home_write(text, covered=()):
    """Whether _shell_home_words finds any."""
    return next(_shell_home_words(text, covered), None) is not None


def _shell_home_words(text, covered=()):
    """Where the first such command word on each line starts: cp/mv/rm/mkdir/touch/tee/install with $HOME after it on the line (up to a pipe), or
    cp/mv/tee followed by an argument starting $HOME/ or ~/. Linear: each word looks at _SPAN characters. A word inside
    one of COVERED, sorted (start, end) spans, is passed over."""
    if "$HOME" not in text and "~/" not in text:
        return
    starts, pos = [s for s, _ in covered], 0
    while m := _SHELL_WORD.search(text, pos):
        pos = m.end()
        i = bisect.bisect_right(starts, m.start()) - 1
        if i >= 0 and m.start() < covered[i][1]:
            pos = max(pos, covered[i][1])
            continue
        full = text[m.end():m.end() + _SPAN]
        win, _, rest = full.partition("\n")
        # the second test is a backslash continuation: the argument starts the next line
        if "$HOME" in win.split("|", 1)[0] or m.group(1) in ("cp", "mv", "tee") and (
                _HOME_ARG.search(win) or (rest and _HOME_NEXT_LINE.match("\n" + rest))):
            yield m.start()
            pos = text.find("\n", m.end())
            if pos < 0:
                return


# The devices a redirect can name without leaving anything behind, each whole: `/dev/nullx`, `/dev/null/x`,
# `/dev/null,log` and `/dev/../x` are other files. The name ends where a shell word ends. A quote, a backtick or a
# backslash-newline does not end a word, so each counts only when such an end follows it: `"/dev/null"` is the device,
# `/dev/null"x"` is not.
# debt: matching text cannot tell a closing quote from an opening one, so `/dev/null" x"` and `"/dev/null x"` are taken
# for the device; and a device inside a quoted string that a comma or bracket follows (`run('x >/dev/null', 1)`) is
# still counted, which over-states. Upgrade path: tokenise shell lines instead of matching text.
DEVICE_PATTERN = r"/dev/(?:null|stdout|stderr|tty|fd/[0-9]+)(?=(?:[\"'`]|\\\r?\n)*(?:$|[\s;&|()<>]))"

# A shell redirect to a file that persists: $HOME, ~, or an absolute path that is not a device. The second branch
# takes a `/` straight after the `>`, except where that `>` ends `<word>` (letters, digits, `_`, `-`): the
# `<name>/` placeholder in usage text.
# debt: the pattern cannot tell that placeholder from a real redirect written with no spaces, so `cmd <in>/tmp/x`
# (read `in`, write /tmp/x) is not counted; upgrade path: tokenise shell lines instead of matching text.
_SHELL_REDIRECT = re.compile(
    r">>?(?!/)\s*[\"']?(?:\$HOME|~|(?!%(device)s)/)"
    r"|(?:(?<![\w<-])[\w-]*|(?<=<))>>?(?!%(device)s)/" % {"device": DEVICE_PATTERN})


# The two patterns that only name a home location: alone, off a comment line, they make a file a "mention".
_HOME_PATTERNS = [
    re.compile(r"os\.homedir\(\)|homedir\(\)|expanduser\(|Path\.home\(\)|process\.env\.HOME"),
    re.compile(r"[\"'/]\.(config|cache|local|claude)[\"'/]"),
]
_COMMENT_LINE = re.compile(r"(?m)^[ \t]*(?:#(?!!)|//).*$")
# `.replace(` is a write only in a file that uses pathlib; elsewhere it is nearly always a string's replace.
_PATHLIB = re.compile(r"Path\(|pathlib")

PERSIST_PATTERNS = [
    # node/js
    re.compile(r"\b(writeFileSync|appendFileSync|createWriteStream|copyFileSync|mkdirSync|rmSync)\b"),
    re.compile(r"fs\.(write|append|copy|rename|unlink|rm|mkdir)\w*\("),
    # python
    re.compile(r"\bopen\([^)]{0,%d}['\"][wax]" % _SPAN),
    re.compile(r"\.(write_text|write_bytes|mkdir|touch|unlink|rename)\("),
    re.compile(r"\b(shutil\.(copy|move|rmtree)|os\.(remove|rename|makedirs|mkdir))\b"),
    # shell
    _SHELL_REDIRECT,
    # anywhere: names a home-ish destination
    *_HOME_PATTERNS,
    # python, whatever else the file imports
    re.compile(r"\bos\.replace\("),
]
_WRITE_PATTERNS = [p for p in PERSIST_PATTERNS if p not in _HOME_PATTERNS]

# Extensions alone missed superpowers' own hook, which is the extension-less
# file `hooks/session-start`. Scan anything small and text-shaped instead.
SCRIPT_EXTS = (".js", ".py", ".sh", ".mjs", ".cjs", ".ts", ".bash", ".zsh", ".rb", ".pl")


# ------------------------------------------------------------ writes through a shell variable
# A script sets a variable to a path under a home folder, and the same script or one that sources it writes through it.
# A name assigned in any shell file counts in every one: a collision can over-state, never hide. Comment lines are read too.
_HOME_LITERAL = re.compile(r"\$HOME/|\$\{HOME\}/|\$\{HOME:[-+][^}\n]*\}/|~/|\$\{?XDG_[A-Za-z0-9_]*_HOME|/(?:home|Users)/[^/\s<>\"'$:}]+/")
_HOME_HINT = re.compile(r"HOME|~/|/home|/Users")   # no literal without one of these, quotes in or out
_ASSIGN = re.compile(r"(?<![^\s;&|({`])([A-Za-z_][A-Za-z0-9_]*)=")
_VALUE = re.compile(r"""(?:"[^"]*"?|'[^']*'?|\$\{[^}]*\}?|\$\([^)]*\)?|[^\s;&|()<>"'$]+|\$)*""")
# The quotes before the `$` may be a wrapper's (`sh -c "cp t '$X/f'"`, `"... \"$X\""`), which the outer shell expands.
# `$(dirname "$X")` is a write through X too: its target is under X's folder.
_QUOTES = r"""(?:\\?["']){0,4}"""
_DIRNAME = r"(?:\$\(dirname[ \t]+(?:--[ \t]+)?(?=" + _QUOTES + r"\$\{?[A-Za-z_]\w*\}?" + _QUOTES + r"\))" + _QUOTES + ")?"
_VAR = _QUOTES + _DIRNAME + r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))"
_VAR_ARG = re.compile(_VAR)
_VAR_REDIRECT = re.compile(r">[>|&]?[ \t]*" + _VAR)
# Where one command ends. Text is cut twice, once at every one of these and once only at those outside quotes, and the
# targets of both are kept. Cutting inside quotes hides the target after `cp "a;b"`; trusting quotes hides the commands
# between two apostrophes in prose. Together they over-state rather than hide.
_CUT = r"\n|;|\|\||&&|(?<![<>])&(?!>)|(?<!>)\|"
_PIECE = re.compile(_CUT)
_QUOTED_OR_CUT = re.compile(r"""("[^"\n]*"|'[^'\n]*')|""" + _CUT)
_TARGET_CMD = re.compile(r"\b(mkdir|touch|tee|rm|cp|mv)\b")
_ARG = re.compile(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+|["']""")
_CLOSERS = "'\")`}\\"   # a word of only these closes a wrapper (`sh -c '...'`, `$( ... )`, `\;`): no argument
_REDIR_WORD = re.compile(r"[0-9]*(?:&?>>?[|&]?|<<?<?)")
_SHELL_SHEBANG = re.compile(r"#!.*\b(?:ba|z)?sh\b")


def _is_shell(name, text):
    return name.endswith((".sh", ".bash", ".zsh")) or ("." not in name and bool(_SHELL_SHEBANG.match(text)))


def _home_variables(text):
    """The names this shell text assigns a value holding a home path literal (not one inside a :// URL)."""
    names = set()
    if not _HOME_HINT.search(text):
        return names
    for m in _ASSIGN.finditer(text):
        if m.group(1) in names:
            continue
        # debt: a value is read for _SPAN characters on its line; a literal further in is missed.
        value = _VALUE.match(text[m.end():m.end() + _SPAN].partition("\n")[0]).group()
        value = value.replace('"', "").replace("'", "")   # `"$HOME"/x` is the path `$HOME/x`
        for lit in _HOME_LITERAL.finditer(value):
            if "://" not in value[:lit.start()].rpartition(" ")[2]:
                names.add(m.group(1))
                break
    return names


def _pieces_outside_quotes(text):
    start = 0
    for m in _QUOTED_OR_CUT.finditer(text):
        if m.group(1) is None:
            yield text[start:m.start()]
            start = m.end()
    yield text[start:]


def _variables_written_through(text):
    """The names of the variables this shell text writes through: a redirect's target, every argument of mkdir,
    touch, tee and rm, and the last argument of cp and mv, where it begins $NAME or ${NAME}. Linear in the text."""
    if "$" not in text:
        return set()
    joined = text.replace("\\\n", " ")
    names = {m.group(1) or m.group(2) for t in (text, joined) for m in _VAR_REDIRECT.finditer(t)}
    for piece in itertools.chain(_PIECE.split(joined), _pieces_outside_quotes(joined)):
        cmd = "$" in piece and _TARGET_CMD.search(piece)
        if not cmd:
            continue
        args, closed, skip = [], [], False   # closed: arguments a wrapper may end at, each a possible last one
        for token in _ARG.finditer(piece, cmd.end()):
            word = token.group()
            if word.startswith("#"):
                break
            redirect = _REDIR_WORD.match(word)
            if redirect:
                skip = redirect.end() == len(word)   # `2> file`: the next word is the redirect's, not the command's
            elif skip:
                skip = False
            elif not word.strip(_CLOSERS):
                closed += args[-1:]
            elif not word.startswith("-"):
                args.append(word)
                if word.endswith((")", "`")):
                    closed.append(word)
        for word in closed + args[-1:] if cmd.group(1) in ("cp", "mv") else args:
            m = _VAR_ARG.match(word)
            if m:
                names.add(m.group(1) or m.group(2))
    return names


# ------------------------------------------------------------ where each write goes
BUCKETS = ("settings", "state or cache dir", "home folder", "temp", "working folder", "other absolute path", "device", "unknown")
_UNKNOWN = "unknown"
# debt: at most this many writes are traced in one file, and this many shell commands and words parsed, so a hostile file
# cannot make the reader quadratic or slow; past a cap writes_to says "unknown". Upgrade path: a real shell tokeniser that
# streams. A call's arguments and a receiver are each read for _SPAN characters.
TRACED_PER_FILE, COMMANDS_PARSED, WORDS_PARSED = 2000, 2000, 20_000
# One shell line, token by token. Only these whole shapes are traced; a bracket, a backtick, `$(`, a lone `&` or an
# unclosed quote is doubt, and the rest of the line is one command whose writes go to "unknown".
_TOKEN = re.compile(
    r"""(?P<space>[ \t\r]+)|(?P<comment>#.*)|(?P<sep>&&|\|\||;|\|(?!&))|(?P<redirect>(?:&|[0-9]+)?(?:>>?[|&]?|<<?<?[-&>]?))"""
    r"""|(?P<word>(?:"(?:[^"\\`$]|\\.|\$(?!\())*"|'[^']*'|\\.|[^\s"'\\`;|&<>()$]+|\$(?![('\"]))+)|(?P<doubt>.)""")
_PLAIN_REDIRECTS = (">", ">>", "1>", "2>", "1>>", "2>>")
# The commands traced, with the flags each may have; any other flag makes the command's targets unknown.
_SHAPES = {"mkdir": {"-p", "-v"}, "touch": set(), "rm": {"-f", "-r", "-R", "-rf", "-fr"},
           "cp": {"-r", "-R", "-p", "-f", "-a"}, "mv": {"-f"}, "install": set(), "tee": {"-a"}}
# A simple word: a literal path, or `$NAME`, `${NAME}` or `${NAME:-<literal>}` then maybe `/<literal>`, unquoted or
# wholly inside one pair of quotes (single quotes: a literal only).
_LIT = r"[A-Za-z0-9._/~+@,=-]"
_BODY = r"(?:\$(?:\{(?P<%s>[A-Za-z_]\w*)(?::-(?P<%s>" + _LIT + r"*))?\}|(?P<%s>[A-Za-z_]\w*))(?P<%s>(?:/" + _LIT + r"*)?)|(?P<%s>" + _LIT + r"+))"
_SIMPLE = re.compile(r'(?:"%s"|%s|\'(?P<single>%s+)\')' % (_BODY % ("qb", "qd", "qn", "qrest", "qlit"), _BODY % ("b", "d", "n", "rest", "lit"), _LIT))
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=(.*)", re.S)
_STATE_DIRS = ("/.local/state", "/.local/share", "/.cache", "/.config")
_XDG = re.compile(r"\$\{?XDG_[A-Za-z0-9_]*_HOME")
_HOME_START = re.compile(r"(?:\$HOME(?![A-Za-z0-9_])|\$\{HOME\}|~(?=/|$)|/(?:home|Users)/[^/]+(?=/|$))")
_TEMP_START = re.compile(r"/tmp(?=/|$)|\$\{?TMPDIR(?![A-Za-z0-9_])|\$\(\s*mktemp\b|`\s*mktemp\b")
_DEVICE = re.compile(DEVICE_PATTERN)
_NAMED = re.compile(
    r"(?:\$HOME/|\$\{HOME\}/|~/|\$\{?XDG_[A-Za-z0-9_]*_HOME|/(?:home|Users)/[^/\s<>\"'$:}]+/"
    r"|(?<![\w/.-])/tmp(?![\w.-])|\$\{?TMPDIR(?![A-Za-z0-9_])|(?<![\w.-])mktemp(?![\w.-]))[^\s\"'`;|&()<>,]{0,200}")
_CALL = re.compile(
    r"(?P<shutil>\bshutil\.(?:copy|move|rmtree))\s*\(|(?P<os>\bos\.(?:remove|unlink|rename|replace|makedirs|mkdir))\s*\("
    r"|(?P<fs>\bfs\.(?:write|append|copy|rename|unlink|rm|mkdir)\w*)\s*\("
    r"|(?P<js>\b(?:writeFileSync|appendFileSync|createWriteStream|copyFileSync|mkdirSync|rmSync))\s*\("
    r"|(?P<open>\bopen)\s*\(|(?P<method>\.(?:write_text|write_bytes|mkdir|touch|unlink|rename|replace))\s*\(")
_OPEN_WRITE = re.compile(r"\bopen\([^)]{0,%d}['\"][wax]" % _SPAN)
_MODE = re.compile(r"""(?:mode\s*=\s*)?[rbu]?["'][rbt]*[wax][rwaxbt+]*["']""")
_STRING = re.compile(r"""[rbu]{0,2}(?:"([^"\\\n]*(?:\\.[^"\\\n]*)*)"|'([^'\\\n]*(?:\\.[^'\\\n]*)*)'|`([^`$]*)`)""")
_HOME_CALLS = ("os.homedir()", "homedir()", "process.env.HOME", "Path.home()", "os.path.expanduser('~')",
               'os.path.expanduser("~")')


def _bucket(path):
    """The first bucket a literal target fits. Of the `~` forms only `~` and `~/` are home: `~name`, `~+` and `~-` are unknown.
    So is a path with a `..` segment, a `.` after the first or a doubled slash: its start does not say where it lands."""
    parts = path.split("/")
    if ".." in parts or "." in parts[1:] or "" in parts[1:-1] or path.startswith("~") and path != "~" and not path.startswith("~/"):
        return _UNKNOWN
    if ".claude/settings" in path or path.endswith(".claude.json"):
        return "settings"
    if any(d in path for d in _STATE_DIRS) or _XDG.match(path):
        return "state or cache dir"
    if _HOME_START.match(path):
        return "home folder"
    if _TEMP_START.match(path):
        return "temp"
    if _DEVICE.fullmatch(path):
        return "device"
    if path.startswith("/"):
        return "other absolute path"
    return _UNKNOWN if not path or path.startswith(("$", "`")) else "working folder"


# A file that gives HOME a value (`HOME=`, `HOME+=`, `${HOME:=x}`, export, local, declare and a command's prefix among them;
# `for`, `read` and its kin, `printf -v`, `unset`; os.environ, os.putenv and process.env): where its home forms then point is
# not in the text. Counted per file, off lines starting `#`. Over-states: the same words in a string count.
_HOME_REASSIGNED = re.compile(
    r"(?<![\w${.-])HOME\+?=|\$\{HOME:?=|\b(?:for|unset(?:[ \t]+-v)?|printf[ \t]+-v|(?:local|declare|typeset)(?:[ \t]+-\w+)*)[ \t]+HOME\b"
    r"|\b(?:read|mapfile|readarray|getopts)\b[^\n;|&<>]{0,200}?(?<![\w${-])HOME\b"
    r"""|(?:environ\[\s*['"]HOME['"]\s*\]|process\.env(?:\.HOME|\[\s*['"]HOME['"]\s*\]))\s*=(?!=)|\bputenv\(\s*['"]HOME['"]""")
_HASH_LINE = re.compile(r"(?m)^[ \t]*#.*$")


def _reassigns_home(text):
    return "HOME" in text and bool(_HOME_REASSIGNED.search(_HASH_LINE.sub("", text)))


def _home_path(path, moved):
    """The bucket of a literal target: unknown for a home form in a file that reassigns HOME (MOVED)."""
    return _UNKNOWN if moved and (path == "~" or path.startswith(("~/", "$HOME", "${HOME}"))) else _bucket(path)


def _word_buckets(word, variables, moved):
    """The buckets a shell word names, or None when it is not simple or its variable is not in the map. No variable is
    traced: a word holding any name but HOME is "unknown". `${HOME:-x}` reads as home; no other HOME operator is simple."""
    m = _SIMPLE.fullmatch(word)
    if not m or word.startswith(('"~', "'~")):   # a quoted `~` is not expanded: not the home folder
        return None
    g = m.groupdict()
    name = g["qb"] or g["qn"] or g["b"] or g["n"]
    if not name:
        return {_home_path(g["qlit"] or g["lit"] or g["single"], moved)}
    if name == "HOME":
        return {_home_path("$HOME" + (g["qrest"] if g["qrest"] is not None else g["rest"]), moved)}
    return {_UNKNOWN} if name in variables else None


def _call_args(text, start):
    """(the argument sources, the closer's position) of the call whose `(` is at START, or (None, None) when it does not
    close within _SPAN characters."""
    args, depth, quote, last, i = [], 0, "", start + 1, start
    for i in range(start, min(len(text), start + _SPAN)):
        c = text[i]
        if quote:
            if c == quote and text[i - 1] != "\\":
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if not depth:
                args.append(text[last:i].strip())
                return [a for a in args if a], i
        elif c == "," and depth == 1:
            args.append(text[last:i].strip())
            last = i + 1
    return None, None


def _whole_call(expr, start):
    """The arguments of the call opened at START when its `)` ends the expression, else None: `f("a") + n` is not f("a")."""
    args, end = _call_args(expr, start)
    return args if end == len(expr) - 1 else None


def _receiver(text, dot):
    """The expression a method at DOT is called on, read backwards over names, dots, strings and bracketed groups."""
    i, low = dot, max(0, dot - _SPAN)
    while i > low:
        c = text[i - 1]
        if c in ")]":
            depth = 0
            while i > low:
                i -= 1
                depth += {")": 1, "]": 1, "(": -1, "[": -1}.get(text[i], 0)
                if not depth:
                    break
        elif c in "\"'":
            i = max(low, text.rfind(c, low, i - 1))
        elif c.isalnum() or c in "_.":
            i -= 1
        else:
            break
    return text[i:dot]


def _string(expr):
    """The text of a string literal with no backslash in it (an escape is not decoded), else None."""
    m = _STRING.fullmatch(expr) if "\\" not in expr else None
    return next((g for g in m.groups() if g is not None), None) if m else None


def _plain_string(expr):
    """A string literal that names a path as written, else None: `~` is expanded only by expanduser or a shell, and a
    leading `$` only by a shell."""
    value = _string(expr)
    return None if value is None or value.startswith(("~", "$")) else value


def _expanded_string(expr):
    """os.path.expanduser's literal, else None: it expands `~`, never a `$`."""
    value = _string(expr)
    return None if value is None or value.startswith("$") else value


def _literal(expr, depth=0):
    """The path a JS expression names when it is literal all through (a string, the home folder, or path.join of such with
    no empty part), else None."""
    expr = expr.strip()
    if depth > 3:
        return None
    if expr.startswith("(") and _whole_call(expr, 0) is not None:
        return _literal(expr[1:-1], depth + 1)
    if _string(expr) is not None:
        return _plain_string(expr)
    if expr in ("os.homedir()", "homedir()", "process.env.HOME"):
        return "~"
    if expr.startswith("path.join("):
        args = _whole_call(expr, len("path.join(") - 1)
        parts = [_literal(a, depth + 1) for a in args or []]
        if not parts or None in parts or "" in parts:   # an empty part is dropped by join: it is not a root
            return None
        return "/".join([parts[0].rstrip("/"), *(p.strip("/") for p in parts[1:])])   # a later `/x` stays under
    return None


def _under_home(parts):
    """`~` and the relative, non-empty literals PARTS, or None: Python starts again at a part beginning `/`."""
    names = [_string(p.strip()) for p in parts]
    return None if any(not n or n.startswith("/") for n in names) else "/".join(["~", *names])


def _py_literal(expr):
    """The path a Python argument names when it is exactly a string, Path(lit), os.path.expanduser(lit), Path.home() with
    relative literals, or os.path.join(os.path.expanduser("~"), relative literals); else None."""
    expr = expr.strip()
    if _string(expr) is not None:
        return _plain_string(expr)
    for prefix, read in (("Path(", _plain_string), ("os.path.expanduser(", _expanded_string)):
        if expr.startswith(prefix):
            return None if _whole_call(expr, len(prefix) - 1) is None else read(expr[len(prefix):-1].strip())
    if expr.startswith("Path.home()"):
        rest = expr[len("Path.home()"):].strip()
        if not rest:
            return "~"
        return _under_home(re.split(r"(?<=[\"'])\s*/\s*(?=[\"'])", rest[1:])) if rest.startswith("/") else None
    if expr.startswith("os.path.join("):
        args = _whole_call(expr, len("os.path.join(") - 1)
        if args and args[0] in ('os.path.expanduser("~")', "os.path.expanduser('~')"):
            return _under_home(args[1:])
    return None


def _receiver_literal(expr):
    """_py_literal of a method's receiver, which may sit in one pair of brackets."""
    return _py_literal(expr[1:-1] if expr.startswith("(") and _whole_call(expr, 0) is not None else expr)


# What an argument may hold for the positions after it to be settled, token by token: a plain string on one line with no
# backslash and no quote touching it (an r, b or u prefix only), a template with no `$`, a word no quote follows, and any
# other character but a quote, a backslash or `#`. Triple quotes, f-strings, escapes and comments are not followed.
_ARG_STRING = r"""(?:[rRbBuU]{0,2}(?:"[^"\\\n]*"|'[^'\\\n]*')(?!["'])|`[^`$\\\n]*`(?!`))"""
_ARG_TOKENS = re.compile(r"(?:%s|\w+(?![\w\"'`])|[^\w\"'`\\#])*" % _ARG_STRING)
_STRINGS = re.compile(_ARG_STRING)


def _unsettled(args, at, js):
    """Whether the position of argument AT is not established: an unpacked argument anywhere, or, up to AT, anything the
    token list does not cover, a `lambda`, or in JS a `/` (comment or regex) or `<` (type arguments) outside a string."""
    if any(a.startswith(("*", "...")) for a in args):
        return True
    marks = r"[/<]" if js else r"//|/\*|\blambda\b"
    return any(not _ARG_TOKENS.fullmatch(a) or re.search(marks, _STRINGS.sub("", a)) for a in args[:at + 1])


def _code_target(text, m, pathlib):
    """(counted, target or None) for one call _CALL found."""
    kind, paren = m.lastgroup, m.end() - 1
    name = m.group(kind).rpartition(".")[2]
    if kind == "open" and not _OPEN_WRITE.match(text, m.start()):
        return False, None
    if name == "replace" and kind == "method" and not pathlib:
        return False, None
    args = _call_args(text, paren)[0]
    if args is None:
        return True, None
    if kind == "open":
        before = text[max(0, m.start() - _SPAN):m.start()]
        if before.endswith(".") and args and _MODE.fullmatch(args[0]) and not before.endswith(("io.", "codecs.")):
            return True, _receiver_literal(_receiver(text, m.start() - 1))   # Path.open("w")
        if not any(_MODE.fullmatch(a) for a in args[1:]):
            return False, None
        return True, None if _unsettled(args, 0, False) else _py_literal(args[0])
    if kind == "method":
        if name in ("rename", "replace"):
            x = args[0] if len(args) == 1 else ""
            return True, _plain_string(x) if _string(x) is not None else _py_literal(x) if x.startswith("Path(") else None
        return True, _receiver_literal(_receiver(text, m.start()))
    second = name.startswith(("copy", "move", "rename", "replace"))
    at = 1 if second else 0
    read = _literal if kind in ("fs", "js") else _py_literal
    return True, read(args[at]) if len(args) > at and not _unsettled(args, at, kind in ("fs", "js")) else None


def _shell_commands(line):
    """(start, end, words, redirects, doubt) for each command on one logical line: REDIRECTS are (operator, its position,
    the word after it or None), and DOUBT says the line could not be parsed past this command."""
    start, words, redirects, pending = 0, [], [], None
    for m in _TOKEN.finditer(line):
        kind = m.lastgroup
        if kind == "space":
            continue
        if kind == "comment":
            break
        if kind == "doubt":
            yield start, len(line), words, redirects + ([pending + (None,)] if pending else []), True
            return
        if kind == "word":
            if pending:
                redirects.append(pending + (m.group(),))
                pending = None
            else:
                words.append(m.group())
            if len(words) + len(redirects) > WORDS_PARSED:
                yield start, len(line), words, redirects, True
                return
            continue
        if pending:
            redirects.append(pending + (None,))
            pending = None
        if kind == "redirect":
            pending = (m.group(), m.start())
        else:   # a separator
            yield start, m.start(), words, redirects, False
            start, words, redirects = m.end(), [], []
    yield start, len(line), words, redirects + ([pending + (None,)] if pending else []), False


def _shape_targets(words):
    """For a command of _SHAPES: (the words that must be simple, the targets among them), or None when it is not the whole
    shape (an unlisted flag, a missing word)."""
    flags, args, ended = _SHAPES[words[0]], words[1:], False
    bare = lambda w: w.replace('"', "").replace("'", "")   # `"-p"` is the flag -p
    while args and bare(args[0]).startswith("-"):
        flag = bare(args.pop(0))
        if flag == "--":
            ended = True
            break
        if flag not in flags:
            return None
    two = words[0] in ("cp", "mv", "install")
    if len(args) < (2 if two else 1) or not ended and any(bare(a).startswith("-") for a in args):
        return None
    return args, args[-1:] if two else args


def _command_write(line, command, shell):
    """What one command's writes add, as (entry, redirects, covers): ENTRY is ("shell", words that must be simple, target
    words, gate), or None when no write is detected in it. The three tests of the tier run on the command's own text. GATE
    is None for a write counted from this text alone, else the variables one of which must be in the map for the command to
    count. REDIRECTS are the positions in LINE of the redirects detected, and COVERS says the entry accounts for a write
    word in this command."""
    start, end, words, redirects, doubt = command
    text = line[start:end]
    detected = {start + text.index(">", m.start()) for m in _SHELL_REDIRECT.finditer(text)}
    home = _shell_home_write(text)
    through = _variables_written_through(text) if shell else set()
    if not (detected or home or through):
        return None, detected, False
    gate = None if detected or home else frozenset(through)
    unknown = ("shell", (), (None,), gate), detected, gate is None
    while words:   # leading NAME=value words, each value simple or empty
        m = _ASSIGNMENT.fullmatch(words[0])
        if not m or (m.group(1) and not _SIMPLE.fullmatch(m.group(1))):
            break
        words = words[1:]
    if doubt or any(op not in _PLAIN_REDIRECTS or w is None or not _SIMPLE.fullmatch(w) and not _DEVICE.fullmatch(w.strip("\"'"))
                    for op, _, w in redirects):
        return unknown
    check, targets, placed = [], [], set()
    for op, at, word in redirects:
        check.append(word)
        position = at + op.index(">")
        var = _VAR_ARG.match(word)
        if position in detected or (var and (var.group(1) or var.group(2)) in through):
            placed.add(position)
            if not _DEVICE.fullmatch(word.strip("\"'")):
                targets.append(word)
    shape = words and words[0] in _SHAPES
    # nested text another program may run is not read: a quoted `>`, or a write through a variable among the words
    nested = any(">" in w and ("'" in w or '"' in w) for w in words) or (
        shell and not shape and bool(_variables_written_through(" ".join(words))))
    if shape:
        found = _shape_targets(words)
        if found is None:
            return unknown
        check += found[0]
        targets += found[1]
    elif home:
        targets.append(None)   # a write word that is not this command's: a wrapper's, a keyword's, a string's
    if detected - placed or nested:
        targets.append(None)   # beside the places this command's own words name, never instead of them
    entry = ("shell", tuple(w for w in check if not _DEVICE.fullmatch(w.strip("\"'"))), tuple(dict.fromkeys(targets)) or (None,), gate)
    return entry, detected, gate is None and bool(home or shape)


_CODE_WRITES = [p for p in _WRITE_PATTERNS if p is not _SHELL_REDIRECT]
_REPLACE = re.compile(r"\.replace\(")
# The calls the tier counts by name, with or without a space before the `(`; every other write pattern needs them joined.
_SPACED_WRITE = re.compile(r"(?:shutil\.(?:copy|move|rmtree)|os\.(?:remove|rename|makedirs|mkdir)|writeFileSync|appendFileSync"
                           r"|createWriteStream|copyFileSync|mkdirSync|rmSync)\b")


def _untraced_write(text, traced, pathlib):
    """Whether the tier counts a write that no traced call covers (a write function passed around, imported, named in a
    comment)."""
    starts = [s for s, _ in traced]
    for pattern in _CODE_WRITES + ([_REPLACE] if pathlib else []):
        if "(" not in text and "\\(" in pattern.pattern[-4:]:
            continue   # a pattern that ends in a call cannot match a text with no `(`
        for m in pattern.finditer(text):
            i = bisect.bisect_left(starts, m.end()) - 1
            if i < 0 or traced[i][1] <= m.start():
                return True
            if text.startswith("open(", m.start()):   # only the open itself covers it, never a call in its arguments
                j = bisect.bisect_left(starts, m.start())
                if j == len(starts) or starts[j] != m.start():
                    return True
    return False


def _line_starts(text):
    """Where each line of TEXT starts."""
    return [0, *(m.end() for m in re.finditer("\n", text))]


def _write_lines(text):
    """The numbers, from 0, of the lines on which text starts that makes the tier say "writes", comments included."""
    starts, lines = _line_starts(text), set()
    line_of = lambda at: bisect.bisect_right(starts, at) - 1
    for pattern in _WRITE_PATTERNS:
        pos = 0
        while m := pattern.search(text, pos):   # one match a line is enough: go on from the next line
            n = line_of(m.start())
            lines.add(n)
            if n + 1 == len(starts):
                break
            pos = starts[n + 1]
    lines.update(map(line_of, _shell_home_words(text)))
    if ".replace(" in text and _PATHLIB.search(text):
        lines.update(line_of(m.start()) for m in _REPLACE.finditer(text))
    return lines


def _write_targets(text, shell):
    """The writes found in one file, not yet resolved: {entry: the numbers of the lines its call or command covers}. An entry
    is ("path", literal or None) for a Python or JS call and ("shell", check, targets, gate) for a shell command
    (_command_write)."""
    found = {}
    unknown = ("path", None)

    def record(entry, lines=()):
        found.setdefault(entry if len(found) < TRACED_PER_FILE else unknown, set()).update(lines)

    starts = _line_starts(text)
    # the same starts in the text with each backslash-newline made one space, where the shell commands are read
    joined_starts, at_joined = [], 0
    for raw in text.split("\n"):
        joined_starts.append(at_joined)
        at_joined += len(raw) + (0 if raw.endswith("\\") else 1)

    def covered_lines(table, first, last):
        return range(bisect.bisect_right(table, first) - 1, bisect.bisect_right(table, max(first, last)))

    pathlib = bool(_PATHLIB.search(text))
    traced = []   # the spans of the calls read below, in order
    for count, m in enumerate(_CALL.finditer(text) if "(" in text else ()):
        if count == TRACED_PER_FILE:
            record(unknown)
            break
        if text[m.end() - 2].isspace() and not _SPACED_WRITE.match(text, m.start()):
            continue   # `p.rename ("/x")`: the tier's patterns do not count it, so it gets no place
        counted, target = _code_target(text, m, pathlib)
        if counted:
            if shell and target is not None:   # the shell expands a code string before the program reads it
                held = target + "".join(_call_args(text, m.end() - 1)[0] or ())
                target = None if "$" in held or "`" in held else target
            closer = _call_args(text, m.end() - 1)[1]
            record(("path", target), covered_lines(starts, m.start(), m.start() if closer is None else closer))
            traced.append((m.start(), m.end()))
    if unknown not in found and _untraced_write(text, traced, pathlib):
        record(unknown)
    parsed, offset = 0, 0
    joined = text.replace("\\\n", " ")
    redirects, covered = set(), []   # positions in joined the commands account for
    for line in joined.split("\n"):
        at, offset = offset, offset + len(line) + 1
        if not (">" in line or _SHELL_WORD.search(line) or (shell and "$" in line)):
            continue
        for command in _shell_commands(line):
            parsed += 1
            if parsed > COMMANDS_PARSED or len(command[2]) > WORDS_PARSED:
                record(unknown)
                return found
            entry, detected, covers = _command_write(line, command, shell)
            if entry:
                piece = line[command[0]:command[1]]
                first = at + command[0] + len(piece) - len(piece.lstrip())
                record(entry, covered_lines(joined_starts, first, at + command[0] + len(piece.rstrip()) - 1))
                redirects.update(at + p for p in detected)
                if covers:
                    covered.append((at + command[0], at + command[1]))
    # A write the tier's tests find in the whole text that no command accounts for is unknown, beside whatever else was found.
    if not any(e == unknown or (e[0] == "shell" and e[3] is None and None in e[2]) for e in found) and (
            _shell_home_write(joined, covered)
            or any(joined.index(">", m.start()) not in redirects for m in _SHELL_REDIRECT.finditer(joined))):
        record(unknown)
    return found


# Guards over the reader: each only makes a place less certain. The tests match text, comments included, and lean to
# "unknown": the same words in a string count.
# A word is at a command position at a line's start, after a separator, bracket or `!`, after a keyword that takes a command,
# and after NAME=value words that follow any of these.
_COMMAND_AT = (r"(?:^|[;&|(){}!]|(?<![^\s;&|(){}!])(?:then|do|else|elif|if|while|until|time|builtin|command)(?![\w=]))[ \t]*"
               r"(?:[A-Za-z_]\w*=[^\s;&|(){}!]*[ \t]+)*")
_SOURCES = re.compile(r"(?m)" + _COMMAND_AT + r"(?:source|\.)[ \t]+\S")
_CHANGES_DIR = re.compile(r"(?m)" + _COMMAND_AT + r"(?:cd|pushd|popd)(?=[ \t;&|)}]|$)")
_CHANGES_DIR_CODE = re.compile(r"\b(?:os|process)\.chdir\(")
_DOUBT = re.compile(
    r"(?m)\\\r?$|<<|\beval\b|(?<![\w-])(?:ba|z)?sh[ \t]+-[a-z]*c\b|\$['\"]|`|\$\("
    r"|\b(?:declare|local|typeset)(?:[ \t]+-[A-Za-z]+)*?[ \t]+-[A-Za-z]*n")
_HOME_READ = re.compile(r"\$HOME(?!\w)|\$\{HOME\}|\$\{HOME:-[^{}\n]{0,%d}\}" % _SPAN)


def _unquoted(text):
    """TEXT with every quote and backslash gone, so `\\source`, `"." ` and `HOM''E` read as the words they are."""
    return re.sub(r"[\"'\\]", "", text)


# an escaped blank, or a quoted run on one line
_QUOTED_RUN = re.compile(r"""\\[ \t]|"[^"\n]*"|'[^'\n]*'""")


def _as_words(text):
    """TEXT read two ways, for a test of command words: unquoted, and with each quoted run or escaped blank closed up first,
    so `A="x y" . f` keeps its value one word."""
    closed = _QUOTED_RUN.sub(lambda m: re.sub(r"[ \t]", "", m.group()), text)
    return _unquoted(text), _unquoted(closed)


def _sources(text):
    return any(map(_SOURCES.search, _as_words(text)))


def _doubt(text):
    """Whether a shell file holds a form whose writes the reader may have misread."""
    return bool(_DOUBT.search(text)) or _sources(text)


def _home_may_move(text):
    """Whether a shell file sources another, or names HOME other than to read it."""
    return _sources(text) or bool(re.search(r"\bHOME\b", _HOME_READ.sub("", _unquoted(text))))


def _changes_dir(text, shell):
    return bool(_CHANGES_DIR_CODE.search(text) or shell and any(map(_CHANGES_DIR.search, _as_words(text))))


def _gated_out(entry, variables):
    """Whether ENTRY is a command that counts only through a variable, and none of its variables is in the map."""
    return entry[0] == "shell" and entry[3] is not None and not entry[3] & variables


def _resolve(found, variables, moved=False, changed_dir=False, doubt=False):
    """The writes_to buckets of a file's writes, in bucket order; never empty. MOVED: its HOME may not be the owner's.
    CHANGED_DIR: it changes directory, so a relative target's place is not known. DOUBT: add "unknown" beside the places."""
    seen = set()
    for entry in found:
        if entry[0] == "path":
            seen.add(_UNKNOWN if entry[1] is None else _home_path(entry[1], moved))
            continue
        _, check, targets, _ = entry
        if _gated_out(entry, variables):
            continue   # an unmapped `> "$pend"` is not a write the scan counts
        if any(_word_buckets(w, variables, moved) is None for w in check):
            seen.add(_UNKNOWN)
            continue
        for word in targets:
            seen |= {_UNKNOWN} if word is None else _word_buckets(word, variables, moved) or {_UNKNOWN}
    if changed_dir and "working folder" in seen:
        seen = seen - {"working folder"} | {_UNKNOWN}
    if doubt:
        seen.add(_UNKNOWN)
    return [b for b in BUCKETS if b in (seen or {_UNKNOWN})]


def _named(text):
    """The buckets of the destination literals a file names off its comment lines."""
    if text.startswith("#!"):
        text = text.partition("\n")[2]
    code = _COMMENT_LINE.sub("", text)
    if "://" in code:
        literals = {m.group() for m in _NAMED.finditer(code) if "://" not in code[max(0, m.start() - 100):m.start()].rpartition(" ")[2]}
    else:
        literals = set(_NAMED.findall(code))
    buckets = {"temp" if s == "mktemp" else _bucket(s) for s in literals if s == "mktemp" or not s.startswith("mktemp")}
    return buckets - {_UNKNOWN}


# ------------------------------------------------------------ the walk
def _tier(text):
    """"writes", "mentions" or None, from this file's text alone."""
    if (any(p.search(text) for p in _WRITE_PATTERNS) or _shell_home_write(text)
            or (".replace(" in text and _PATHLIB.search(text))):
        return "writes"
    if any(p.search(text) for p in _HOME_PATTERNS):
        code = _COMMENT_LINE.sub("", text)
        if any(p.search(code) for p in _HOME_PATTERNS):
            return "mentions"
    return None


def persistence_keys(plugin_root, notes=None):
    """The dossier's two keys from one walk: every listed path, and the same paths with their tiers."""
    detail = inventory_persistence_detail(plugin_root, notes)
    return {"persistence_candidates": [e["path"] for e in detail], "persistence_detail": detail}


def inventory_persistence(plugin_root, notes=None):
    return [e["path"] for e in inventory_persistence_detail(plugin_root, notes)]


def inventory_persistence_detail(plugin_root, notes=None):
    first_note = len(notes) if notes is not None else 0
    try:
        return _persistence_walk(plugin_root, notes)
    finally:
        _mark_scan(notes, first_note)


def _persistence_walk(plugin_root, notes):
    tiers, assigned, through, found, named, moved = {}, set(), {}, {}, {}, set()
    written, changed, doubted = {}, set(), set()   # each file's write lines; those that change directory; those in doubt
    for dirpath, dirnames, filenames in os.walk(plugin_root, onerror=_walk_error(notes, plugin_root)):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__", "vendor", "benchmarks", "tests", "test")]
        _walk_gaps(notes, dirpath, dirnames, plugin_root)
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            rel_fp = os.path.relpath(fp, plugin_root)
            if not _within(fp, plugin_root):
                _note(notes, f"{rel_fp}: resolves outside the target tree; not scanned", cause="tool-limit")
                continue
            if not fn.endswith(SCRIPT_EXTS):
                # Keep extension-less files (hooks/session-start and friends),
                # skip obvious non-scripts and anything large.
                if "." in fn or fn.startswith("."):
                    continue
                try:
                    if os.path.getsize(fp) > 200_000:
                        _note(notes, f"{rel_fp}: over 200000 bytes; not scanned", cause="tool-limit")
                        continue
                except OSError:
                    _note(notes, f"{rel_fp}: could not be read; not scanned", cause="tool-limit")
                    continue
            text = read_text(fp, limit=PERSIST_READ_CEILING)
            if text is None:
                kind = special_kind(fp)
                _note(notes, f"{rel_fp}: {kind}, not read" if kind else f"{rel_fp}: could not be read; not scanned", cause="tool-limit")
                text = ""
            elif len(text) >= PERSIST_READ_CEILING and os.path.getsize(fp) > PERSIST_READ_CEILING:
                _note(notes, f"{rel_fp}: read capped at {PERSIST_READ_CEILING} characters", cause="tool-limit")
            tier = _tier(text)
            if tier:
                tiers[rel_fp] = tier
            shell = _is_shell(fn, text)
            if shell:
                assigned |= _home_variables(text)
                if tier != "writes":
                    through[rel_fp] = _variables_written_through(text)
            if tier == "writes" or through.get(rel_fp):
                found[rel_fp], named[rel_fp] = _write_targets(text, shell), _named(text)
                written[rel_fp] = _write_lines(text) if tier == "writes" else None   # None: "writes" only through the map
                if _reassigns_home(text) or shell and _home_may_move(text):
                    moved.add(rel_fp)
                if _changes_dir(text, shell):
                    changed.add(rel_fp)
                if shell and _doubt(text):
                    doubted.add(rel_fp)
    for rel, names in through.items():
        if names & assigned:
            tiers[rel] = "writes"
    out = []
    for p in sorted(tiers):
        to = []
        if tiers[p] == "writes":
            placed = set().union(*(lines for e, lines in found[p].items() if not _gated_out(e, assigned)))
            # a write line the reader placed nothing for, or a file that writes only through the variable map, is a miss
            missed = written[p] is None or bool(written[p] - placed)
            to = _resolve(found[p], assigned, p in moved, p in changed, p in doubted or missed)
        names = [b for b in BUCKETS if to and b in named[p] and b not in to]
        out.append({"path": p, "tier": tiers[p], "writes_to": to, "names": names})
    return out
