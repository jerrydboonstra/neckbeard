# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What a skill or command file says it runs as it loads, and the tools its allowed-tools lets run unasked (skill-run-commands).

load_commands(text)   [(line, form, command)] for each load-time command in a Markdown file's text: an inline !`cmd` whose ! starts a line
                      or follows whitespace, and a ```! block (one command, however many lines; one that never closes runs to the end).
                      One inside an ordinary code fence counts too. KEY=!`cmd` does not. Lines are numbered from the file's first line,
                      counting "\\n" only, and a "\\r" before it is dropped.
allowed_tools(text)   ("none", []) | ("ok", [tool patterns]) | ("unreadable", why): the docs' shapes: a space- or comma-separated string
                      (brackets group), an inline YAML list, or a list with one item per line. Any other shape is "unreadable", never "none".
scan(dossier)         the dossier's "skill_run" value, or None when there is nothing to say; adds a read_status section of its own
                      ("skill_run", notes only) for a file whose frontmatter never closes or whose allowed-tools could not be read.

Read from the text the dossier holds for each SKILL.md and each commands/*.md file. Companion files, .toml commands, agents and hooks in
frontmatter are not. Every scan here is one pass over the text.
"""
import os
import re

from hidden_text import file_key
from inventory_core import _Note, frontmatter_unclosed

BOM = "\ufeff"
INLINE = re.compile(r"(?:(?<=\s)|^)!`([^`\n]+)`")
KEY = re.compile(r"^allowed-tools[ \t]*:(.*)$")
PLAIN_SCALAR = re.compile(r"^(?:[-+]?\d[\d_.]*|true|false|null|~|yes|no|on|off)$", re.I)


def _lines(text):
    if "\n" not in text:   # a file with CR-only line ends: frontmatter_unclosed splits it, so this does too
        text = text.replace("\r", "\n")
    return [ln[:-1] if ln.endswith("\r") else ln for ln in text.split("\n")]


def _body_start(lines, text):
    """Index of the first line after the frontmatter; 0 when there is none or it never closes."""
    if frontmatter_unclosed(text) or not lines or lines[0].strip() != "---":
        return 0
    return next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)


def load_commands(text):
    text = (text or "").lstrip(BOM)
    lines = _lines(text)
    out, i = [], _body_start(lines, text)
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```!"):
            j = i + 1
            while j < len(lines) and not (lines[j].strip().startswith("```") and not lines[j].strip().strip("`")):
                j += 1
            body = lines[i + 1:j]
            while j >= len(lines) and body and not body[-1].strip():   # a block that never closes: the text's last blank lines are not part of it
                body.pop()
            out.append((i + 1, "block", "\n".join(body)))
            i = j + 1
            continue
        for m in INLINE.finditer(line):
            out.append((i + 1, "inline", m.group(1)))
        i += 1
    return out


def _split(value):
    """Split a string at spaces and commas outside brackets; None when a bracket or quote does not close."""
    out, cur, depth, quote = [], [], 0, None
    for ch in value:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'" and depth == 0 and not cur:
            quote = ch
            cur.append(ch)
        elif ch in "([":
            depth += 1
            cur.append(ch)
        elif ch in ")]":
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
    return [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t for t in out]


def allowed_tools(text):
    text = (text or "").lstrip(BOM)
    lines = _lines(text)
    if frontmatter_unclosed(text) or not lines or lines[0].strip() != "---":
        return "none", []
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), len(lines))
    for i in range(1, end):
        m = KEY.match(lines[i])
        if not m:
            continue
        rest = re.sub(r"(?:^|\s)#.*$", "", m.group(1)).strip()   # a YAML comment after the value
        follow = []
        for ln in lines[i + 1:end]:
            if ln.strip() and not ln[0].isspace() and not ln.lstrip().startswith("- "):
                break
            follow.append(ln)
        follow = [ln for ln in follow if ln.strip()]
        if rest in (">", ">-", "|", "|-"):
            rest, follow = " ".join(ln.strip() for ln in follow), []
        if rest:
            if follow:
                return "unreadable", "a value with lines under it"
            if rest[0] == "[":
                if rest[-1] != "]" or "[" in rest[1:-1]:
                    return "unreadable", "a list that is nested or does not close"
                vals = _split(rest[1:-1])
            elif rest[0] == "{" or (PLAIN_SCALAR.match(rest) and rest[0] not in "\"'"):
                return "unreadable", "a value that is not a string or a list"
            else:
                vals = _split(rest)
            if vals is None:
                return "unreadable", "a value with an unclosed bracket or quote"
        else:
            items = []
            for ln in follow:
                s = re.sub(r"(?:^|\s)#.*$", "", ln).strip()
                if not s.startswith("- "):
                    return "unreadable", "a mapping, not a list"
                items.append(s[2:].strip())
            vals = []
            for it in items:
                if _split(it) is None:
                    return "unreadable", "a list item with an unclosed bracket or quote"
                vals.append(it[1:-1] if len(it) >= 2 and it[0] == it[-1] and it[0] in "\"'" else it)
        vals = [v for v in vals if v.strip()]   # an empty string ("") names nothing
        return ("ok", vals) if vals else ("none", [])
    return "none", []


def scan(dossier):
    """Build dossier["skill_run"] and the notes of the "skill_run" section (in dossier["_read_notes"], before add_read_status folds them)."""
    root = dossier.get("path") or ""
    root = root if os.path.isdir(root) else os.path.dirname(root)
    private = dossier.get("_read_notes") if isinstance(dossier.get("_read_notes"), dict) else {}
    commands, tools, gaps, notes, seen, have = [], [], [], [], set(), set()

    def gap(file, why):
        if (file, why) not in have:
            have.add((file, why))
            gaps.append({"file": file, "why": why})

    for section in ("skills", "commands"):
        for item in dossier.get(section) or []:
            if not isinstance(item, dict) or not isinstance(item.get("path") or item.get("source"), str):
                continue
            path = item.get("path") or item.get("source")
            if section == "commands" and not path.endswith(".md"):
                continue
            real, rel = file_key(path, root)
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
            state, vals = allowed_tools(text)
            if state == "ok":
                tools.append({"file": rel, "values": vals})
            elif state == "unreadable":
                gap(rel, "allowed-tools-unreadable")
                notes.append((rel, f"allowed-tools could not be read ({vals})"))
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
    if not (commands or tools or gaps):
        return None
    out = {}
    if commands:
        out["commands"] = commands
    if tools:
        out["allowed_tools"] = tools
    if gaps:
        out["gaps"] = sorted(gaps, key=lambda g: (g["file"], g["why"]))
    return out
