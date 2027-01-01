# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What a skill or command file says it runs as it loads, and the tools its allowed-tools lets run unasked (skill-run-commands).

load_commands(text)   [(line, form, command)] for each load-time command in a Markdown file's text: an inline !`cmd` whose ! starts a line
                      or follows whitespace, and a ```! block (one command, however many lines; one that never closes runs to the end).
                      One inside an ordinary code fence counts too. KEY=!`cmd` does not. Lines are numbered from the file's first line,
                      counting "\\n" only, and a "\\r" before it is dropped.
allowed_tools(text)   ("none", []) | ("ok", [tool patterns]) | ("unreadable", why): the docs' shapes: a space- or comma-separated string
                      (parentheses group), an inline YAML list, or a list with one item per line. Any other shape is "unreadable", never "none".
frontmatter_gap(text) why the frontmatter cannot be followed, or None. A key this reader does not see is only "none" when every line
                      of the frontmatter is a form it follows.
scan(dossier)         the dossier's "skill_run" value, or None when there is nothing to say; adds a read_status section of its own
                      ("skill_run", notes only) for a file whose frontmatter never closes or whose allowed-tools or hooks could not be read.

Read from the text the dossier holds for each SKILL.md and each commands/*.md file, their frontmatter's hooks too
(inventory_skillhooks.py). Companion files, .toml commands and agents are not. Every scan here is one pass over the text.
"""
import bisect
import os
import re

import inventory_skillhooks
from hidden_text import file_key
from inventory_core import READ_LIMIT, _Note, frontmatter_unclosed, open_regular

BOM = "\ufeff"
# What JavaScript's \s counts, for where Claude Code's own pattern is followed. In YAML, and so in the frontmatter reader, white space
# is a space or a tab only: Python's bare strip() and \s count more, and are not used there.
JS_SPACE = "\t\n\v\f\r \u00a0\u1680\u2028\u2029\u202f\u205f\u3000\ufeff" + "".join(map(chr, range(0x2000, 0x200b)))
ITEM = re.compile(r"[ \t]*-(?:[ \t]+(.*))?$")   # a list item: "- x", "-<tab>x", or "-" alone
KEY = re.compile(r"^[\"']?allowed-tools[\"']?[ \t]*:(.*)$")
INDENTED_KEY = re.compile(r"^[ \t]+[\"']?allowed-tools[\"']?[ \t]*:")
LIST_LINE = re.compile(r"^-([ \t].*)?$")   # a list item at the start of its line
PLAIN_KEY = re.compile(r"^\w[\w. -]*:([ \t].*)?$")
QUOTED_KEY = re.compile(r"""^(?!["']<<["'])("[^"\\]*"|'(?:[^'\\]|'')*')[ \t]*:([ \t].*)?$""")
BREAKS = re.compile("[\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")   # line breaks to YAML or to Python that this reader does not split on
BLOCK_HEADER = re.compile(r"^[|>][0-9+\-]*$")
ALIAS_ANCHOR_TAG = re.compile(r"^(?:[&!]|\*[^ \t,\[\]{}])")   # a bare * is a tool pattern; *name is a YAML alias
RESERVED_START = re.compile(r"^(?:[|>@`%,\]}]|[-?:](?:[ \t]|$)|\*[ \t])")   # YAML white space is a space or a tab
PLAIN_SCALAR = re.compile(r"^(?:[-+]?\d[\d_.]*|true|false|null|~|yes|no|on|off)$", re.I)


def _lines(text):
    if "\n" not in text:   # a file with CR-only line ends: frontmatter_unclosed splits it, so this does too
        text = text.replace("\r", "\n")
    return [ln[:-1] if ln.endswith("\r") else ln for ln in text.split("\n")]


def _body_start(lines, text):
    """Index of the first line after the frontmatter; 0 when there is none or it never closes."""
    if frontmatter_unclosed(text) or not lines or lines[0].strip(JS_SPACE) != "---":
        return 0
    # closed by either one's white space, so that no line after a closing --- is skipped
    return next((i + 1 for i in range(1, len(lines)) if lines[i].strip(JS_SPACE + "\x1c\x1d\x1e\x1f\x85") == "---"), 0)


WS = "\\t\\n\\v\\f\\r \\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff"   # JavaScript's \\s, which Python's is not (U+FEFF is white space there)
BLOCK = re.compile(rf"```![{WS}]*\n?([\s\S]*?)\n?```")   # the two patterns Claude Code applies to a file's text (read from its 2.1.358 binary)
INLINE = re.compile(rf"(?:(?<=[{WS}])|\A)!`([^`]+)`")


def _plain(text):
    text = text.lstrip(BOM).replace("\r\n", "\n")
    return text if "\n" in text else text.replace("\r", "\n")


def load_commands(text):
    """Each load-time command, in file order, found the way Claude Code finds it: a ```! block anywhere in the text (its opening fence need not start
    a line; the command is what follows it, up to the next ``` wherever that stands), and an inline !`cmd` after whitespace or at the start of the
    body, whose command may run over lines. A block never closed runs to the end. An inline form inside a block is part of that block. Blank commands are
    dropped. The frontmatter is not searched. Lines are numbered from the file's first line, counting "\n" only. One pass, so it stays linear."""
    text = _plain(text or "")
    lines = _lines(text)
    start = _body_start(lines, text)
    offset = sum(len(ln) + 1 for ln in lines[:start])
    body = text[offset:]
    found, closed, pos = [], [], 0
    while True:
        i = body.find("```!", pos)
        if i < 0:
            break
        if body.find("```", i + 4) < 0:   # never closed: it runs to the end (the pattern is not tried: on a long run of white space it is quadratic)
            found.append((offset + i, "block", body[i + 4:].strip()))
            break
        m = BLOCK.match(body, i)
        found.append((offset + i, "block", m.group(1)))
        closed.append((i, m.end()))
        pos = m.end()
    spans = iter(closed)
    span = next(spans, None)
    for m in INLINE.finditer(body):   # an inline form that starts inside a closed block is part of it; one inside an unclosed block is listed too
        while span and span[1] <= m.start():
            span = next(spans, None)
        if not (span and span[0] <= m.start() < span[1]):
            found.append((offset + m.start(), "inline", m.group(1)))
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]
    return [(bisect.bisect_left(newlines, at) + 1, form, cmd) for at, form, cmd in sorted(found) if cmd.strip()]


def frontmatter_gap(text):
    """Why the frontmatter cannot be followed, or None. Followed: every line is blank, a comment, "key:" with a plain key or a quoted key
    with no backslash, or a list item or indented line under a key; no "---" and no unusual line break stands inside it."""
    text = (text or "").lstrip(BOM)
    if not text.startswith("---"):
        return None
    lines = _lines(text)
    if lines[0].strip(" \t") != "---":
        return "more than --- on the opening line"
    if "\n" not in text and "\r" in text:
        return "a file with only CR line ends"
    if frontmatter_unclosed(text):
        return None   # a gap of its own, "frontmatter-never-closes"; with no closing line the body would be checked as frontmatter
    end = next((i for i in range(1, len(lines)) if lines[i].strip(" \t") == "---"), len(lines))
    if end < len(lines) and not lines[end].startswith("---"):
        return "an indented closing ---"
    under_key = False
    for ln in lines[1:end]:
        if BREAKS.search(ln):
            return "an unusual line break"
        if "---" in ln:
            return "a --- inside the frontmatter"
        if not ln.strip(" \t") or ln.lstrip(" \t").startswith("#"):
            continue
        if ln[0] in " \t" or LIST_LINE.match(ln):
            if not under_key:
                return "a line this cannot follow"
        elif PLAIN_KEY.match(ln) or QUOTED_KEY.match(ln):
            under_key = True
        else:
            return "a line this cannot follow"
    return None


def _split(value, quotes=True):
    """Split a string at spaces and commas outside ( ); None when a bracket or quote does not close. With quotes=False a quote is an
    ordinary character, as it is once a value's YAML quotes are off."""
    out, cur, depth, quote = [], [], 0, None
    for ch in value:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif quotes and ch in "\"'" and depth == 0 and not cur:
            quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return None
            cur.append(ch)
        elif ch in " \t," and depth == 0:
            if cur:
                out.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if depth or quote:
        return None
    if cur:
        out.append("".join(cur))
    return out


def _unquote(value):
    """value without its quotes when it is one quoted scalar; else value as it is."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        inner = value[1:-1]
        if value[0] == "'" and "'" not in inner.replace("''", ""):
            return inner.replace("''", "'")
        if value[0] == '"' and '"' not in inner:
            return inner
    return value


def _unfollowed(value):
    """Why a value or a list item cannot be read as written, or None."""
    if ALIAS_ANCHOR_TAG.match(value):
        return "a YAML alias, anchor or tag"
    if value.startswith('"') and "\\" in value:
        return "an escape in a quoted value"
    if RESERVED_START.match(value):
        return "a value that starts with a character YAML reserves"
    return None


def _frontmatter(text):
    """(why it cannot be followed, None), or (None, the lines between its --- fences), or (None, None) when there is none or it never closes."""
    text = (text or "").lstrip(BOM)
    why = frontmatter_gap(text)
    if why:
        return why, None
    lines = _lines(text)
    if frontmatter_unclosed(text) or not lines or lines[0].strip(" \t") != "---":
        return None, None
    end = next((i for i in range(1, len(lines)) if lines[i].strip(" \t") == "---"), len(lines))
    return None, lines[1:end]


def allowed_tools(text):
    why, lines = _frontmatter(text)
    if why:
        return "unreadable", why
    if lines is None:
        return "none", []
    keys = [i for i, ln in enumerate(lines) if KEY.match(ln)]
    if len(keys) > 1 or any(INDENTED_KEY.match(ln) for ln in lines):   # a key in a form this does not read is never "none"
        return "unreadable", "the key is given twice or indented"
    if not keys:
        return "none", []
    rest = re.sub(r"(?:^|[ \t])#.*$", "", KEY.match(lines[keys[0]]).group(1)).strip(" \t")   # a YAML comment after the value
    block = bool(BLOCK_HEADER.match(rest))
    follow, ended = [], False
    for ln in lines[keys[0] + 1:]:
        comment = ln.lstrip(" \t").startswith("#")
        if not ln.strip(" \t") or (comment and not block):   # in a block value an indented # line is text
            continue
        if ln[0] not in " \t":
            if block and comment:
                ended = True   # a comment at column 0 ends a block value
                continue
            if block and ITEM.match(ln):
                return "unreadable", "a list item under a block value"
            if not ITEM.match(ln):
                break
        if not ended:
            follow.append(ln)
        elif not comment:
            return "unreadable", "a line after the end of a block value"
    if block:
        tokens = _split(" ".join(ln.strip(" \t") for ln in follow), quotes=False)
    elif rest:
        if follow:
            return "unreadable", "a value with lines under it"
        why = _unfollowed(rest)
        if why:
            return "unreadable", why
        if rest[0] == "[":
            if rest[-1] != "]" or "[" in rest[1:-1]:
                return "unreadable", "a list that is nested or does not close"
            items = _split(rest[1:-1])
            if items is None:
                return "unreadable", "a value with an unclosed bracket or quote"
            return _items(items)
        if rest[0] == "{" or (PLAIN_SCALAR.match(rest) and rest[0] not in "\"'"):
            return "unreadable", "a value that is not a string or a list"
        tokens = None if _split(rest) is None else _split(_unquote(rest), quotes=False)
    else:
        items = []
        for ln in follow:
            im = ITEM.match(re.sub(r"(?:^|[ \t])#.*$", "", ln).strip(" \t"))
            if not im:
                return "unreadable", "a mapping, not a list"
            items.append((im.group(1) or "").strip(" \t"))
        return _items(items)
    return _tools(tokens)


def _items(items):
    """The tools of a list's items, each of which can hold several: "Read, Bash(*)"."""
    tokens = []
    for item in items:
        why = _unfollowed(item) or ("a list or a map inside a list" if item[:1] in ("[", "{") else None)
        if why:
            return "unreadable", why
        one = None if _split(item) is None else _split(_unquote(item), quotes=False)
        if one is None:
            return "unreadable", "a list item with an unclosed bracket or quote"
        tokens += one
    return _tools(tokens)


def map_tools(values):
    """The tools of the strings in a manifest's allowedTools, split as a list in a file is: "Read, Bash(*)" is two."""
    tokens = []
    for v in values:
        one = _split(v, quotes=False)
        if one is None:
            return "unreadable", "a value with an unclosed bracket or quote"
        tokens += one
    return _tools(tokens)


def _tools(tokens):
    if tokens is None:
        return "unreadable", "a value with an unclosed bracket or quote"
    vals = [v for v in (_unquote(t) for t in tokens) if v.strip(" \t")]   # an empty string ("") names nothing
    return ("ok", vals) if vals else ("none", [])


def _as_written(path, text):
    """The file's text with its line ends as they are on disk, for the frontmatter check: the inventory's read turns a carriage return
    into a newline. text, the inventory's own, when the file cannot be read again."""
    try:
        with open_regular(path, errors="replace") as f:
            f.reconfigure(newline="")
            return f.read(READ_LIMIT)
    except (OSError, ValueError):
        return text


def scan(dossier):
    """Build dossier["skill_run"] and the notes of the "skill_run" section (in dossier["_read_notes"], before add_read_status folds them)."""
    root = dossier.get("path") or ""
    root = root if os.path.isdir(root) else os.path.dirname(root)
    private = dossier.get("_read_notes") if isinstance(dossier.get("_read_notes"), dict) else {}
    commands, tools, hooks, gaps, notes, seen, have = [], [], [], [], [], set(), set()

    def gap(file, why):
        if (file, why) not in have:
            have.add((file, why))
            gaps.append({"file": file, "why": why})

    for section in ("skills", "commands"):
        for item in dossier.get(section) or []:
            if not isinstance(item, dict) or not isinstance(item.get("path") or item.get("source"), str):
                continue
            path = item.get("path") or item.get("source")
            if section == "commands" and not (path.lower().endswith(".md") or item.get("inline")):
                continue
            real, rel = (("inline", path), path) if item.get("inline") else file_key(path, root)   # an inline command is its name as written, never a path that "a/../x" would fold into "x"
            if section == "commands" and item.get("map_allowed"):   # what plugin.json's allowedTools adds is judged even for a file read already, a listed SKILL.md too
                state, vals = map_tools(item["map_allowed"])
                if state == "ok":
                    tools.append({"file": rel, "values": vals})
                elif state == "unreadable":
                    gap(rel, "allowed-tools-unreadable")
                    notes.append((rel, f"allowedTools could not be read ({vals})"))
            if real in seen:
                continue
            seen.add(real)
            if item.get("refused"):   # a file that resolves outside the target: named as the plugin lists it, never by its real path
                gap(item["source"] if section == "skills" and isinstance(item.get("source"), str) and not os.path.isabs(item["source"]) else rel, "refused")
            text = item.get("text")
            if not isinstance(text, str):
                continue
            if item.get("truncated"):
                gap(rel, "cut")
            for line, form, command in load_commands(text):
                commands.append({"file": rel, "line": line, "form": form, "command": command})
            if frontmatter_unclosed(text.lstrip(BOM)):
                gap(rel, "frontmatter-never-closes")
                notes.append((rel, "the frontmatter's opening --- has no closing ---; its allowed-tools was not read"))
            written = text if item.get("inline") else _as_written(real, text)   # an inline command is its own text, never a file that happens to be named like its label
            state, vals = allowed_tools(written)
            if state == "ok":
                tools.append({"file": rel, "values": vals})
            elif state == "unreadable":
                gap(rel, "allowed-tools-unreadable")
                notes.append((rel, f"allowed-tools could not be read ({vals})"))
            fm = _frontmatter(written)[1]   # one that cannot be followed is the gap above
            state, value = inventory_skillhooks.read(fm) if fm is not None else ("none", None)
            entries, whys = inventory_skillhooks.handlers(value) if state == "ok" else ([], [value] if state == "unreadable" else [])
            hooks += [{"file": rel, "source": section[:-1], **e} for e in entries]
            if whys:
                gap(rel, "hooks-unreadable")
                notes.append((rel, f"hooks could not be read ({'; '.join(whys)})"))
    for n in private.get("skills") or []:
        if getattr(n, "hides_files", False):
            gap(n.where or ".", "search-gap")
    for section in ("skills", "commands"):
        for n in private.get(section) or []:
            if getattr(n, "gap", None):
                gap(n.where or ".", n.gap)
    if notes:
        section_notes = []
        for rel, why in notes:
            n = _Note(f"{rel}: {why}")
            n.level, n.cause = "partial", "target-fault"
            section_notes.append(n)
        dossier.setdefault("_read_notes", {})["skill_run"] = section_notes
    if not (commands or tools or hooks or gaps):
        return None
    out = {}
    if commands:
        out["commands"] = commands
    if tools:
        out["allowed_tools"] = tools
    if hooks:
        out["hooks"] = hooks
    if gaps:
        out["gaps"] = sorted(gaps, key=lambda g: (g["file"], g["why"]))
    return out
