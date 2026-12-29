#!/usr/bin/env python3
"""The text a hook's printf prints when all of it is fixed, for the shell tracer in hook_shell.py, so the report shows it instead of an
ellipsis. A printf is fixed when its format and every argument are fixed words and its only conversions are plain %s and %%. Anything
else is left to hook_shell, which shows an ellipsis for what it cannot know. Stdlib only."""
import re

BLANK = "…"  # shown for text that is not known; hook_shell imports it from here
LIMIT = 20000  # the longest output built; a longer one stays an ellipsis
# One fixed piece of a word: single-quoted text, double-quoted text with no $ or backtick,
# one plain character, or an = that is not the first character of the word.
FIXED_PART = re.compile(r"""'[^']*'|"(?:[^"\\$`]|\\[^$`])*"|[,.:/_+%@A-Za-z0-9-]|(?<=.)=""", re.A)
# One piece of a format once its quotes are gone: %s, %%, a backslash pair the shell's printf reads, or one other character.
FORMAT_PIECE = re.compile(r"%[s%]|\\[nt\\]|[^%\\]")
ESCAPES = {"%%": "%", "\\n": "\n", "\\t": "\t", "\\\\": "\\"}


def fixed_text(word, is_format):
    """The text a word stands for after quote removal, or None when any part of it is not fixed.

    Only a format may hold a backslash inside double quotes: it is read by printf as well as by the shell.
    """
    parts, pos = [], 0
    while pos < len(word):
        piece = FIXED_PART.match(word, pos)
        if piece is None:
            return None
        text = piece[0]
        if text[0] == '"':
            if "\\" in text and not is_format:
                return None
            text = re.sub(r'\\(["\\])', r"\1", text[1:-1])  # the shell keeps \" and \\ as one character
        elif text[0] == "'":
            text = text[1:-1]
        parts.append(text)
        pos = piece.end()
    return "".join(parts)


def fixed_printf(args):
    """The text printf prints for these words (format first), or None when it is not all fixed or is too long."""
    fmt = fixed_text(args[0], True)
    values = [fixed_text(word, False) for word in args[1:]]
    if not fmt or fmt[0] == "-" or None in values or BLANK in fmt + "".join(values):
        return None
    pieces = FORMAT_PIECE.findall(fmt)
    slots = pieces.count("%s")
    if "".join(pieces) != fmt or not slots:  # a stray % or backslash, or no %s at all
        return None
    rounds = max(1, -(-len(values) // slots))  # the format repeats while arguments are left
    if rounds * (len(pieces) - slots) + sum(map(len, values)) > LIMIT:  # the exact length, known before any text is built
        return None
    unused = iter(values)
    out = []
    for _ in range(rounds):
        for piece in pieces:
            out.append(next(unused, "") if piece == "%s" else ESCAPES.get(piece, piece))
    return "".join(out)
