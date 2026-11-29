#!/usr/bin/env python3
"""What a shell file's text says beside its writes' places, for inventory_persist: the variables a home path is kept in and
written through, and the forms that make a place less certain. Moved out of inventory_persist.py, which was at the size cap.
Stdlib only.
"""
import itertools
import re

# debt: spans are bounded to _SPAN characters (a shell write whose command word and $HOME sit
# more than _SPAN apart on one line is missed) so a hostile 2 MB one-line file cannot backtrack
# quadratically; upgrade path: scan per line in bounded pieces.
_SPAN = 400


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


# ------------------------------------------------------------ guards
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
