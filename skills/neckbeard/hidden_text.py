# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Characters a person can't see but a model reads, the one list the scan and the printer share (hidden-text-marked).

find(text)         [(offset, char)] of each hidden character not exempt; the exceptions are judged on the string it is given.
show(text)         the text with each of them printed as its code, ‹U+E0064›, which Markdown and GitHub leave alone.
cut(text, n)       the text cut to n characters with an ellipsis; TEXT is what show() returned. Only the exact form ‹U+ then 4 to 6
                   hex digits › is a code, so a plugin's own ‹ changes nothing. Never ends inside a code or a flag, or on a joiner.
scan(target, root) the dossier's "hidden_text" value for the text neckbeard read, or None when nothing is found.

Not marked, on purpose: one U+E0100 to U+E01EF directly after a CJK ideograph (real Japanese text uses them).
"""
import os
import re
import unicodedata

FLAG_TAILS = {"gbeng", "gbsct", "gbwls"}
FLAG = re.compile("\U0001F3F4([\U000E0061-\U000E007A]{5})\U000E007F")
INVISIBLE = {0xAD, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF, 0x034F, 0x115F, 0x1160, 0x3164, 0xFFA0, *range(0x206A, 0x2070)}
DIRECTION = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))   # no exception
MARKS = {0x200E, 0x200F, 0x061C}   # exempt on a line with a Hebrew or Arabic letter, with no other mark beside
MONGOLIAN_SELECTORS = set(range(0x180B, 0x1810))
ZWJ, ZWNJ, ZWSP = 0x200D, 0x200C, 0x200B
JOIN_BLOCKS = ((0x0600, 0x06FF), (0x0900, 0x0DFF))   # Arabic and the Indic blocks
THAI_LIKE = ((0x0E00, 0x0EFF), (0x1000, 0x109F), (0x1780, 0x17FF))   # Thai, Lao, Myanmar, Khmer
RTL_LETTER = re.compile("[\u0590-\u05ff\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
EMOJI_SPOTS = {0xA9, 0xAE, 0x203C, 0x2049, 0x2122, 0x2139, 0x24C2, 0x25AA, 0x25AB, 0x25B6, 0x25C0, 0x2934, 0x2935, 0x3030, 0x303D, 0x3297, 0x3299}
EMOJI_RANGES = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2190, 0x21FF), (0x2300, 0x23FF), (0x2B00, 0x2BFF), (0x25FB, 0x25FE))
CJK = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2FA1F))
CODE = re.compile("\u2039U\\+[0-9A-F]{4,6}\u203a")
MAX_PLACES = 1000


def _in(cp, ranges):
    return any(a <= cp <= b for a, b in ranges)


def is_emoji(ch):
    cp = ord(ch)
    return cp in EMOJI_SPOTS or _in(cp, EMOJI_RANGES)


def _letter_or_mark(ch, blocks):
    return _in(ord(ch), blocks) and unicodedata.category(ch)[0] in "LM"


def _selector_ok(prev, cp):
    """Whether a single variation selector CP, directly after PREV (not a selector), is ordinary."""
    if prev is None:
        return False
    if is_emoji(prev) or prev in "0123456789#*":
        return cp in (0xFE0E, 0xFE0F)
    if _in(ord(prev), CJK):
        return 0xFE00 <= cp <= 0xFE02 or 0xE0100 <= cp <= 0xE01EF
    if unicodedata.category(prev)[0] == "S":
        return cp in (0xFE00, 0xFE0E, 0xFE0F)
    return False


def _is_selector(cp):
    return 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF


def _has_rtl_letter(line):
    """A Hebrew or Arabic letter (not a mark or control: U+061C sits in the Arabic block and is not one)."""
    return any(unicodedata.category(c)[0] == "L" for c in RTL_LETTER.findall(line))


def find(text):
    out, i, n = [], 0, len(text)
    line_end, line_rtl = -1, False   # the current line's end, and whether it holds a Hebrew or Arabic letter: asked once per line
    while i < n:
        ch = text[i]
        cp = ord(ch)
        prev = text[i - 1] if i else None
        nxt = text[i + 1] if i + 1 < n else None
        if cp == 0x1F3F4:
            m = FLAG.match(text, i)
            if m and "".join(chr(ord(c) - 0xE0000) for c in m.group(1)) in FLAG_TAILS:
                i = m.end()
                continue
        hidden = False
        if 0xE0000 <= cp <= 0xE007F or cp in INVISIBLE or cp in DIRECTION:
            hidden = not (cp == 0xFEFF and i == 0)
        elif cp in (ZWJ, ZWNJ):
            both = prev and nxt and _letter_or_mark(prev, JOIN_BLOCKS) and _letter_or_mark(nxt, JOIN_BLOCKS)
            emoji = cp == ZWJ and prev and nxt and (is_emoji(prev) or prev == "\ufe0f") and is_emoji(nxt)
            hidden = not (both or emoji)
        elif cp == ZWSP:
            hidden = not (prev and nxt and _in(ord(prev), THAI_LIKE) and _in(ord(nxt), THAI_LIKE))
        elif cp in MARKS:
            beside = (prev and ord(prev) in MARKS | DIRECTION) or (nxt and ord(nxt) in MARKS | DIRECTION)
            if i > line_end:
                a = text.rfind("\n", 0, i) + 1
                line_end = text.find("\n", i)
                line_end = n if line_end < 0 else line_end
                line_rtl = _has_rtl_letter(text[a:line_end])
            hidden = bool(beside) or not line_rtl
        elif cp in MONGOLIAN_SELECTORS:
            hidden = not (prev and 0x1800 <= ord(prev) <= 0x18AF and unicodedata.category(prev)[0] == "L")
        elif _is_selector(cp):
            hidden = bool(prev and _is_selector(ord(prev))) or not _selector_ok(prev, cp)
        if hidden:
            out.append((i, ch))
        i += 1
    return out


def show(text):
    found = find(text)
    if not found:
        return text
    out, last = [], 0
    for i, ch in found:
        out += [text[last:i], f"\u2039U+{ord(ch):04X}\u203a"]
        last = i + 1
    return "".join(out) + text[last:]


def cut(text, n):
    """TEXT cut to N characters: its first N-1, then an ellipsis. Ordinary text is cut exactly there; a cut inside a code or a
    flag steps back to before it, and one never ends on a joiner."""
    if len(text) <= n:
        return text
    end = max(n - 1, 0)
    for m in [*CODE.finditer(text), *FLAG.finditer(text)]:
        if m.start() < end < m.end():
            end = m.start()
    while end and ord(text[end - 1]) in (ZWJ, ZWNJ):
        end -= 1
    return text[:end] + "\u2026"


def file_key(path, root):
    """(the file's real path, its name as the report gives it): a path under the target is named relative to it, any other as written.
    The real path is what says two listings are the one file."""
    full = path if os.path.isabs(path) else os.path.join(root, path)
    real, top = os.path.realpath(full), os.path.realpath(root)
    return real, (os.path.relpath(real, top) if os.path.isabs(path) and real.startswith(top + os.sep) else path)


def scan(target, root):
    """The dossier's hidden_text: {"total": N, "places": [{"file", "line", "count"}], "more": K} (more only when places were left out)
    for the text the dossier holds (each skill, its companion files, each command, agent and rule file), or None when nothing is found.
    A file is counted once, by its real path; lines are counted by \\n."""
    seen, counts = set(), {}

    def look(path, text, part="", literal=False):
        if not isinstance(path, str) or not isinstance(text, str) or not path:
            return
        real, rel = (("inline", path), path) if literal else file_key(path, root)   # an inline command is its name as written: a path made of it would fold "a/../x" into "x"
        if (real, part) in seen:
            return
        seen.add((real, part))
        line, last = 1, 0   # lines are counted as the scan moves forward, never from the start again
        for i, _ in find(text):
            line += text.count("\n", last, i)
            last = i
            key = (rel, line)
            counts[key] = counts.get(key, 0) + 1

    for section in ("skills", "commands", "agents", "rule_files"):
        items = target.get(section)
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            look(item.get("path"), item.get("text"), literal=bool(item.get("inline")))
            for extra in item.get("entry_texts") if isinstance(item.get("entry_texts"), list) else []:   # a manifest entry's description and argumentHint: its own texts, named by the entry
                if isinstance(extra, dict):
                    look(extra.get("label"), extra.get("text"), str(extra.get("part")), literal=True)
            for comp in item.get("companion_files") if isinstance(item.get("companion_files"), list) else []:
                if isinstance(comp, dict):
                    look(comp.get("path"), comp.get("text"))
    if not counts:
        return None
    places = [{"file": f, "line": ln, "count": c} for (f, ln), c in sorted(counts.items())]
    out = {"total": sum(counts.values()), "places": places[:MAX_PLACES]}
    if len(places) > MAX_PLACES:
        out["more"] = len(places) - MAX_PLACES
    return out
