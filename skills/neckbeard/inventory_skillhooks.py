# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The `hooks` value of a skill's or command file's frontmatter (skill-own-hooks).

read(lines)     lines are the frontmatter's, between its --- fences, in one inventory_skillrun.frontmatter_gap follows.
                ("none", None) when there is no hooks key at the start of a line; ("ok", map) | ("unreadable", why).
handlers(map)   (entries, whys): one entry per handler, judged as the plugin's own hooks are (inventory_hooks._hook_kind), and why
                any part of the map could not be read.

A small subset of YAML is read; any other shape is "unreadable", never "none":
  - one `hooks` key, plain or quoted, whose value is a block map or a one-line { };
  - block maps and "- " lists indented with spaces (a list may stand at its key's indent), "#" comments, no tab;
  - { } and [ ] complete on one line;
  - scalars: plain on one line, single-quoted, double-quoted with no escape but \\" and \\\\, and the block forms | |- |+ > >- >+
    (a folded one only with equal indents and no blank line);
  - no key given twice, no <<, no anchor, alias or tag; 16 levels at most.
A why never quotes the value. Every scan is one pass.
"""
import re

from inventory_hooks import _hook_kind

DEPTH = 16
TOP = re.compile(r"""^(?:hooks|'hooks'|"hooks")[ ]*:(?:[ ]+(.*))?$""")
TOP_LOOSE = re.compile(r"""^["']?hooks["']?[ \t]*:""")
ENTRY = re.compile(r"""^("[^"\\]*"|'(?:[^']|'')*'|[A-Za-z_][\w.-]*)[ ]*:(?:[ ]+(.*))?$""")
SINGLE = re.compile(r"'((?:[^']|'')*)'")
DOUBLE = re.compile(r'"((?:[^"\\]|\\["\\])*)"')
TAIL = re.compile(r"(?:[ ]+#.*|[ ]*)")
BLOCK = re.compile(r"([|>])([+-]?)(?:[ ]+#.*|[ ]*)")
FLOW_END = re.compile(r"[,\[\]{}]|:(?=[ ,\[\]{}]|$)|[ ]#")
NULL = re.compile(r"~|null|Null|NULL")
BOOL = re.compile(r"true|false|yes|no|on|off", re.I)
NUMBER = re.compile(r"[-+]?(?:0x[\da-fA-F_]+|0o[0-7_]+|0b[01_]+|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d+)(?:[eE][-+]?\d+)?|\.(?:inf|Inf|INF)|\d+(?::[0-5]?\d)+(?:\.\d*)?)"
                    r"|\.(?:nan|NaN|NAN)|\d{4}-\d\d?-\d\d?(?:[Tt ].*)?")


class Unread(Exception):
    pass


class Typed(str):
    """A plain scalar YAML reads as a number or a date: not a string, so no hook field takes it."""


def _plain(s):
    """The value of a plain scalar, its comment already off."""
    if not s or s[0] in "*&!|>%@`\"'{}[],#" or (s[0] in "-?:" and (len(s) == 1 or s[1] == " ")):
        raise Unread("a value in a form this does not read")
    if ": " in s or s.endswith(":"):
        raise Unread("a colon in an unquoted value")
    if NULL.fullmatch(s):
        return None
    if BOOL.fullmatch(s):
        return s.lower() in ("true", "yes", "on")
    return Typed(s) if NUMBER.fullmatch(s) else s


def _quoted(s, at):
    """(the string, the index past it) of the quoted scalar that starts at s[at]."""
    m = (SINGLE if s[at] == "'" else DOUBLE).match(s, at)
    if not m:
        raise Unread("a quote that does not close, or an escape this does not read")
    inner = m.group(1)
    return (inner.replace("''", "'") if s[at] == "'" else re.sub(r'\\(["\\])', r"\1", inner)), m.end()


def _key(raw):
    key = _quoted(raw, 0)[0] if raw[0] in "\"'" else raw
    if key == "<<":
        raise Unread("a merge key")
    return key


def _put(out, key, value):
    if key in out:
        raise Unread("a key given twice")
    out[key] = value


def _deep(depth):
    if depth > DEPTH:
        raise Unread("nested too deep")


def _spaces(s, at):
    while at < len(s) and s[at] == " ":
        at += 1
    return at


def _flow(s, at, depth):
    """(the value, the index past it) of the one-line flow node at s[at]."""
    at = _spaces(s, at)
    c = s[at:at + 1]
    if c in ("{", "["):
        _deep(depth)
        close, out = ("}", {}) if c == "{" else ("]", [])
        at = _spaces(s, at + 1)
        while s[at:at + 1] != close:
            if c == "{":
                quoted = s[at:at + 1] in ("'", '"')
                key, at = _flow(s, at, depth + 1)
                if not isinstance(key, str) or key == "<<":
                    raise Unread("a key that is not a string")
                at = _spaces(s, at)
                if s[at:at + 1] != ":" or (not quoted and s[at + 1:at + 2] not in (" ", ",", "}")):
                    raise Unread("a map entry with no value")
                at = _spaces(s, at + 1)
                value = None
                if s[at:at + 1] not in (",", "}"):
                    value, at = _flow(s, at, depth + 1)
                _put(out, key, value)
            else:
                value, at = _flow(s, at, depth + 1)
                out.append(value)
            at = _spaces(s, at)
            if s[at:at + 1] == ",":
                at = _spaces(s, at + 1)
            elif s[at:at + 1] != close:
                raise Unread("a { } or [ ] that does not close on its line")
        return out, at + 1
    if c in ("'", '"'):
        return _quoted(s, at)
    m = FLOW_END.search(s, at)
    end = m.start() if m else len(s)
    return _plain(s[at:end].rstrip(" ")), end


class _Block:
    def __init__(self, lines):
        self.lines, self.i = lines, 0

    def peek(self):
        """(indent, text) of the next line that is not blank or a comment, or None."""
        while self.i < len(self.lines):
            ln = self.lines[self.i]
            text = ln.lstrip(" ")
            if text and not text.startswith("#"):
                return len(ln) - len(text), text
            self.i += 1
        return None

    def node(self, indent, depth):
        return self.seq(indent, depth) if _dash(self.peek()[1]) else self.map(indent, depth)

    def map(self, indent, depth):
        _deep(depth)
        out = {}
        while True:
            p = self.peek()
            if not p or p[0] < indent or _dash(p[1]):
                return out
            m = ENTRY.match(p[1])
            if p[0] > indent or not m:
                raise Unread("a line this does not read")
            self.i += 1
            _put(out, _key(m.group(1)), self.value(m.group(2) or "", indent, depth))

    def seq(self, indent, depth):
        _deep(depth)
        out = []
        while True:
            p = self.peek()
            if not p or p[0] < indent or (p[0] == indent and not _dash(p[1])):
                return out
            if p[0] > indent:
                raise Unread("a line this does not read")
            body = p[1][1:].lstrip(" ")
            if not body or body.startswith("#"):
                self.i += 1
                n = self.peek()
                out.append(self.node(n[0], depth + 1) if n and n[0] > indent else None)
            elif _dash(body):
                raise Unread("a list inside a list")
            elif body[0] not in "{[" and ENTRY.match(body):   # a map that starts on the dash's line
                col = indent + len(p[1]) - len(body)
                self.lines[self.i] = " " * col + body
                out.append(self.map(col, depth + 1))
            else:
                self.i += 1
                out.append(_inline(body, depth))

    def value(self, rest, indent, depth):
        """What follows "key:": on its line, or on the lines under it."""
        if not rest or rest.startswith("#"):
            p = self.peek()
            if p and p[0] > indent:
                return self.node(p[0], depth + 1)
            return self.seq(indent, depth + 1) if p and p[0] == indent and _dash(p[1]) else None
        if rest[0] in "|>":
            return self.scalar(rest, indent)
        return _inline(rest, depth)

    def scalar(self, header, indent):
        m = BLOCK.fullmatch(header)
        if not m:
            raise Unread("a block value header this does not read")
        style, chomp = m.groups()
        out, col, lead = [], None, 0
        while self.i < len(self.lines):
            ln = self.lines[self.i]
            text = ln.lstrip(" ")
            at = len(ln) - len(text)
            if not text:
                if col is None:
                    lead = max(lead, at)
                out.append(ln[col:] if col is not None else "")
            else:
                if col is None:
                    if at <= indent:
                        break
                    if lead > at:
                        raise Unread("a block value that starts with an indented blank line")
                    col = at
                if at < col:
                    break
                out.append(ln[col:])
            self.i += 1
        tail = 0
        while out and not out[-1]:
            out.pop()
            tail += 1
        if style == ">" and any(not ln or ln[0] == " " for ln in out):
            raise Unread("a folded value with a blank or deeper line")
        body = ("\n" if style == "|" else " ").join(out)
        if not out:
            return "\n" * tail if chomp == "+" else ""
        return body + ("" if chomp == "-" else "\n" * (tail + 1) if chomp == "+" else "\n")


def _dash(text):
    return text == "-" or text.startswith("- ")


def _inline(s, depth):
    """A value or list item that stands on one line, with at most a comment after it."""
    if s[0] in "{['\"":
        value, at = _flow(s, 0, depth + 1)
        if not TAIL.fullmatch(s, at):
            raise Unread("text after a value")
        return value
    cut = s.find(" #")
    return _plain((s if cut < 0 else s[:cut]).rstrip(" "))


def read(lines):
    keys = [i for i, ln in enumerate(lines) if TOP_LOOSE.match(ln)]
    if not keys:
        return "none", None
    try:
        if len(keys) > 1:
            raise Unread("the key is given twice")
        first = keys[0]
        end = first + 1
        while end < len(lines) and (not lines[end] or lines[end][0] in " #" or _dash(lines[end])):
            end += 1
        region = lines[first:end]
        if any("\t" in ln for ln in region) or (end < len(lines) and lines[end][0] == "\t"):
            raise Unread("a tab")
        m = TOP.match(region[0])
        if not m:
            raise Unread("a key in a form this does not read")
        block = _Block(region[1:])
        value = block.value(m.group(1) or "", 0, 0)
        if block.peek():
            raise Unread("lines after the value that do not belong to it")
        if not isinstance(value, dict):
            raise Unread("a value that is not a map")
        return "ok", value
    except Unread as e:
        return "unreadable", str(e)


def handlers(events):
    """([entry], [why]): each entry is {"event", "matcher", and "command", or "type" with its address or names, or "unreadable"}."""
    out, whys = [], []
    for event, groups in events.items():
        if not isinstance(groups, list):
            whys.append("an event's value is not a list")
            continue
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                whys.append("a group with no list of hooks")
                continue
            matcher = group.get("matcher")
            if "matcher" in group and type(matcher) is not str:
                whys.append("a matcher that is not a string")
                matcher = None
            for h in group["hooks"]:
                if not isinstance(h, dict):
                    whys.append("a hook that is not a map")
                    continue
                typed = {k for k in ("type", "command", "url", "prompt", "server", "tool") if k in h and type(h[k]) is not str}
                fields, why = _hook_kind({k: v for k, v in h.items() if k not in typed})
                if typed:
                    why = "a hook field that is not a string"
                entry = {"event": event, "matcher": matcher}
                if why:
                    whys.append(why)
                    entry["unreadable"] = True
                    if h.get("type") == "http" and isinstance(h.get("url"), str) and h["url"].strip():
                        entry["type"] = "http"   # it still goes to a web address
                elif fields == "command":
                    entry["command"] = h["command"]
                else:
                    entry.update(fields)
                out.append(entry)
    return out, list(dict.fromkeys(whys))
