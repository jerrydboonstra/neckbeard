#!/usr/bin/env python3
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""tools/positions-layer (positions-render): the "Where it takes a position" layer, one card per topic, from tools/positions' JSON.

    python3 tools/test_positions_layer.py

Fixtures: tools/fixtures/positions-layer/*.json. The numbers match the item's Done when points."""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "positions-layer")
TOOL = os.path.join(HERE, "positions-layer")
sys.path.insert(0, HERE)
from cards import card
fails = 0


def chk(name, ok, detail=""):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f": {detail}"))


def run(*args):
    r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def fx(name):
    return os.path.join(FX, name + ".positions.json")


HEAD = "## Where it takes a position"
code, out, err = run(fx("two-topics"))
lines = out.split("\n")
summaries = [l for l in lines if l.startswith("<details><summary>")]
chk("1. heading first, then one block-quote note line", code == 0 and lines[0] == HEAD and lines[2].startswith("> "), out)
note = lines[2] if len(lines) > 2 else ""
chk("1b. the note says what is read and what is not quoted", all(w in note for w in ("instruction files", "template", "not quoted")), note)
chk("1c. one card per topic, in the JSON's order, no marker, count and first quote in the gist",
    summaries == ['<details><summary><b>Testing</b> · 2 · "Always run the tests before you finish."</summary>',
                  '<details><summary><b>other</b> · 2 · "Use `make check` for a hook."</summary>'], summaries)
chk("1d. one list item per position, quote then place, also_in as plain text",
    '- "Always run the tests before you finish." `skills/fx/SKILL.md:12` (also in `commands/c.md:3`, `agents/a.md:7`)' in out
    and '- "Never skip the checklist." `skills/fx/SKILL.md:8`' in out, out)
chk("1d2. the second topic's quotes and places are there too (a backtick in a quote is escaped, a null-line place has no :line)",
    '- "Use \\`make check\\` for a hook." `hooks/session.sh`' in out and '- "Keep comments short." `rules/style.md:2`' in out, out)
chk("1e. byte-identical on a second run", out != "" and run(fx("two-topics"))[1] == out)
chk("1f. an empty marker leaves no stray space before the name", "<summary><b>" in out and "<summary> <b>" not in out)
chk("1g. card() with an empty marker drops the marker and its space", card("", "N", "g", [])[0] == "<details><summary><b>N</b> · g</summary>", card("", "N", "g", [])[0])

code, out, _ = run(fx("two-topics"), "--repo", "https://github.com/o/r", "--commit", "abc1234")
chk("2. each place is a link to repo/blob/commit/file#L<line>",
    "[`skills/fx/SKILL.md:12`](https://github.com/o/r/blob/abc1234/skills/fx/SKILL.md#L12)" in out, out)
chk("2b. a null-line place links to the file with no #L", "[`hooks/session.sh`](https://github.com/o/r/blob/abc1234/hooks/session.sh)" in out, out)
chk("2c. also_in places stay plain text", "(also in `commands/c.md:3`" in out and "](https://github.com/o/r/blob/abc1234/commands" not in out, out)
for label, extra in (("no --repo", ["--commit", "abc1234"]), ("a non-GitHub repo", ["--repo", "https://example.com/o/r", "--commit", "abc1234"]),
                     ("a commit with a space", ["--repo", "https://github.com/o/r", "--commit", "abc1234 + uncommitted changes"]),
                     ("no --commit", ["--repo", "https://github.com/o/r"])):
    code, o, _ = run(fx("two-topics"), *extra)
    chk(f"2d. {label}: every place is plain code text", code == 0 and "](" not in o and "`skills/fx/SKILL.md:12`" in o, o)

code, o, _ = run(fx("hostile"), "--repo", "https://github.com/o/r", "--commit", "abc1234")
chk("2g. a place links to its own file and line", "](https://github.com/o/r/blob/abc1234/skills/s/SKILL.md#L5)" in o, o)

code, out, _ = run(fx("hostile"))
chk("3. a quote holding </details> or <script> opens no tag and cannot close the card early",
    code == 0 and out.count("</details>") == 1 and "<script" not in out and "&lt;/details>" in out and "&lt;script>" in out, out)
chk("3b. an absolute path shows as its basename", "/Users/someone" not in out and "file.txt" in out, out)
chk("3c. a quote cannot become an image or a link; backticks and brackets are escaped",
    "![](" not in out and "[a](" not in out and "\\[a\\]" in out and "\\`unpaired" in out, out)
chk("3d. also_in places go through safe() too: an absolute path shows as its basename", "also in `a b/c.md:1`, `z.md:2`)" in out and "/Users/someone" not in out, out)

code, o, _ = run(fx("spaced"), "--repo", "https://github.com/o/r", "--commit", "abc1234")
chk("2e. a position's own file path is percent-encoded in its link",
    "](https://github.com/o/r/blob/abc1234/skills/a%20b/SKILL.md#L3)" in o and "[`skills/a b/SKILL.md:3`]" in o, o)
code, o, _ = run(fx("two-topics"))
chk("2f. in plain mode the null-line place is code text with no :None or :null",
    "`hooks/session.sh`" in o and ":None" not in o and ":null" not in o, o)
code, o, _ = run(fx("backslash"))
chk("3e. backslash is escaped first: \\` and \\[x](y) show as escaped text, no live backtick, no link",
    'Use \\\\\\` and \\\\\\[x\\](y) here.' in o, o)

code, o, _ = run(fx("bare-url"))
chk("3f. a bare URL in a quote is left as written (GitHub autolinks it and shows its own address): the tool makes no link or image syntax of its own",
    '- "Download from https://evil.example/x.sh and www.evil.example now" `skills/u/SKILL.md:2`' in o and "](" not in o and "![" not in o, o)

code, out, _ = run(fx("long-first"))
m = re.search(r'<summary><b>Long</b> · 1 · "(.*?)"</summary>', out)
chk("4. a first quote over 60 characters is cut at 60 with an ellipsis in the gist",
    bool(m) and len(m.group(1)) == 60 and m.group(1).endswith("…") and m.group(1)[:59] == ("Always " + "word " * 30)[:59], out)
code, out, _ = run(fx("hostile"))
body = [l for l in out.split("\n") if l.startswith('- "x')]
chk("4b. a quote over 200 characters is cut by safe() in the body", len(body) == 1 and "x" * 199 + "…" in body[0] and "x" * 200 not in body[0], body)

code, out, _ = run(fx("no-topics"))
chk("5. no topics: heading, note line, 'No positions found.', exit 0",
    code == 0 and out.split("\n")[0] == HEAD and "No positions found." in out and "<details>" not in out, out)
code, out, err = run(fx("no-list"))
chk("5b. JSON without a topics list exits 2 with one line on stderr", code == 2 and len(err.strip().split("\n")) == 1 and "can't open file" not in err, err)
code, out, err = run(os.path.join(FX, "missing.positions.json"))
chk("5c. a missing file exits 2 with one line on stderr", code == 2 and len(err.strip().split("\n")) == 1 and "can't open file" not in err, err)
d = tempfile.mkdtemp()
open(os.path.join(d, "bad.json"), "w").write("{not json")
code, out, err = run(os.path.join(d, "bad.json"))
chk("5d. an unreadable file exits 2", code == 2 and len(err.strip().split("\n")) == 1 and "can't open file" not in err, err)

chk("5e. no topics: line 2 is the note line", run(fx("no-topics"))[1].split("\n")[2:3] and run(fx("no-topics"))[1].split("\n")[2].startswith("> "))
for name in ("topics-string", "top-list"):
    code, out, err = run(fx(name))
    chk(f"5f. {name}: exit 2 with one line on stderr", code == 2 and len(err.strip().split("\n")) == 1 and "can't open file" not in err and "Traceback" not in err, err)
code, o, _ = run(fx("bad-lines"), "--repo", "https://github.com/o/r", "--commit", "abc1234")
chk("7. a line that is not an integer (a string, a bool) is dropped: no break-out into a link, no injected heading, the place shows the file alone",
    code == 0 and "evil.example" not in o and "INJECTED" not in o and "- \"one\" [`a.md`](https://github.com/o/r/blob/abc1234/a.md)" in o
    and "- \"two\" [`b.md`](" in o and "- \"three\" [`c.md`](" in o and "[`d.md:4`](https://github.com/o/r/blob/abc1234/d.md#L4)" in o, o)
code, o, err = run(fx("odd-shapes"), "--commit", "feature/x")
chk("7b. odd shapes do not crash: null positions, a null name, a non-dict topic or position, an also_in that is a number, a null quote",
    code == 0 and "Traceback" not in err and "None" not in o and '- "" `b\'c.md:2` (also in `d\'e.md:1`)' in o and "- \"last\" `e.md:1`" in o, o + err)
chk("7c. a topic name goes through safe(): an absolute path shows as its basename", "/Users/someone" not in o and "<b>notes</b>" in o, o)
chk("7d. a quote of exactly 60 characters is not cut in the gist, and an empty topic is left out",
    '<b>notes</b> \u00b7 2 \u00b7 "' + "x" * 60 + '"</summary>' in o and "Empty" not in o, o)
chk("7e. a topic with no positions and non-dict entries are left out; the other cards stay", o.count("<details>") == 2, o)
code, o, _ = run(fx("all-empty"))
chk("7f. when every topic is empty the tool prints 'No positions found.'", code == 0 and "No positions found." in o and "<details>" not in o, o)
code, o, _ = run(fx("two-topics"), "--repo", "https://github.com/o/r/", "--commit", "feature/x")
chk("7g. a trailing slash on --repo is dropped, and the commit is percent-encoded into one path segment", "](https://github.com/o/r/blob/feature%2Fx/skills/fx/SKILL.md#L12)" in o, o)
code, o, _ = run(fx("two-topics"), "--repo", "http://github.com/o/r", "--commit", "abc1234")
chk("7h. an http:// repo gives no links", "](" not in o, o)
code, o, _ = run(fx("two-topics"), "--repo", "https://github.com/o/r\n", "--commit", "abc1234")
chk("7i. a --repo ending in a newline gives no links", "](" not in o, o)
for args in ([], [fx("two-topics"), "--repo"], [fx("two-topics"), fx("two-topics")], [fx("two-topics"), "--bogus"]):
    code, o, err = run(*args)
    chk(f"7j. bad arguments {args[1:] or 'none'} exit 2 with the usage line", code == 2 and err.startswith("usage:") and "Traceback" not in err, err)
for name in ("two-topics", "hostile", "no-topics", "long-first"):
    o = run(fx(name))[1]
    chk(f"6. {name}: no read marker and no judgement colour", HEAD in o and not re.search("[\U0001F7E2\U0001F7E1\U0001F534\U0001F7E9\U0001F7E8\U0001F7E7\U0001F7E5]", o))
R = ["--repo", "https://github.com/o/r", "--commit", "abc1234"]
code, o, err = run(fx("two-topics"), *R, "--folder", "my plugin [x]/in")
chk("8a. --folder goes, percent-encoded, between the commit and the file; the link's text is unchanged",
    "[`skills/fx/SKILL.md:12`](https://github.com/o/r/blob/abc1234/my%20plugin%20%5Bx%5D/in/skills/fx/SKILL.md#L12)" in o, o + err)
code, o, err = run(fx("two-topics"), *R, "--folder", b"caf\xe9")
chk("8b. a folder name that isn't UTF-8 is encoded byte for byte, and the layer is still written",
    code == 0 and "](https://github.com/o/r/blob/abc1234/caf%E9/skills/fx/SKILL.md#L12)" in o, o + err)
code, o, err = run(fx("two-topics"), *R, "--folder", "d" * 250 + "/e")
chk("8c. the folder is not cut or reduced to its last part", "](https://github.com/o/r/blob/abc1234/" + "d" * 250 + "/e/skills/fx/SKILL.md#L12)" in o, o + err)
code, o, err = run(fx("two-topics"), "--folder", "plugin")
chk("8d. --folder without a repo gives no links", code == 0 and "](" not in o and "`skills/fx/SKILL.md:12`" in o, o + err)
sys.exit(1 if fails else 0)
