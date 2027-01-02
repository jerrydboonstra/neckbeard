"""The comparison tools/report-fresh and tools/action-report-check share: a committed report against a fresh one with the date in
the header line left out, and a committed badge file against a fresh one byte for byte. Read-only; imports nothing from the tree
it is asked about."""
import itertools, re

DATE = re.compile(rb"^`\d{4}-\d{2}-\d{2}` ")   # the header line's date, the one thing a later day changes


def undated(report):
    lines = report.split(b"\n")
    for i, line in enumerate(lines):
        if DATE.match(line):
            lines[i] = DATE.sub(b"`DATE` ", line)
            break   # the header comes first; a later line that starts with a date is compared whole
    return lines


def report_difference(old, new):
    """The 1-based number of the first line on which the two reports differ (dates in the header line ignored), or None."""
    for n, (a, b) in enumerate(itertools.zip_longest(undated(old), undated(new)), 1):
        if a != b:
            return n
    return None


def badge_differs(old, new):
    return old != new
