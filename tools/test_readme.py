#!/usr/bin/env python3
"""The README stays easy to read: a short opening, no dense prose paragraph, links that resolve, detail moved into docs/. Each rule is seen to fail on a bad sample, not only to pass on the README."""
import re, sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_PARAGRAPH = 500
MAX_OPENING = 300
MAX_ALT = 200
failures = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)


LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]*)[^)]*\)")


def is_links_only(text):
    """A badge row or a list of links: nothing but short links, separators and a short label. A link holding long text is prose."""
    rest = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", text)
    if re.fullmatch(r"!\[[^\]]{0,%d}\]\([^)]*\)" % MAX_ALT, rest.strip()):  # one image alone: its alt text is not prose
        return True
    if any(len(m.group(0)) - len(m.group(1)) > 90 for m in LINK.finditer(rest)):
        return False
    rest = LINK.sub("", rest)
    rest = re.sub(r"[\s·|,]+", " ", rest).strip()
    return len(rest) <= 20


def prose_paragraphs(text):
    """The prose paragraphs, in order. A prose paragraph is not a heading, a badge row, a line of links, HTML, a blockquote, a table or a code block. A list item counts as one paragraph."""
    out, block, fenced = [], [], False

    def flush():
        if block:
            para = " ".join(s.strip() for s in block)
            if not is_links_only(para):
                out.append(para)
            block.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            flush()
            fenced = not fenced
            continue
        if fenced:
            continue
        s = line.strip()
        if not s:
            flush()
        elif s.startswith(("#", ">", "|", "<")):
            flush()
        elif re.match(r"([-*]|\d+\.)\s", s):
            flush()
            block.append(re.sub(r"^([-*]|\d+\.)\s+", "", s))
        else:
            block.append(s)
    flush()
    return out


def wholly_bold(para):
    return len(para) > 4 and para.startswith("**") and para.endswith("**") and "**" not in para[2:-2]


def dense(text):
    paras = prose_paragraphs(text)
    long_ = [p for p in paras if len(p) > MAX_PARAGRAPH]
    opening = next((p for p in paras if not wholly_bold(p)), "")
    return long_, (opening if len(opening) > MAX_OPENING else None)


def outside_fences(text):
    """The lines of a Markdown file that are not inside a fenced code block."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            out.append(line)
    return out


def slugs(path):
    """The anchors GitHub makes for a file's headings: lowercase, punctuation dropped except - and _, spaces to -, a -1, -2 suffix for repeats."""
    seen, out = {}, set()
    for line in outside_fences(path.read_text()):
        m = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        title = LINK.sub(lambda k: re.match(r"!?\[(.*)\]", k.group(0)).group(1), m.group(1))
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        out.add(slug if n == 0 else "%s-%d" % (slug, n))
    return out


def broken_links(path):
    """The relative links in a file (outside code blocks) whose file is missing or whose #fragment matches no heading in it."""
    bad = []
    for target in LINK.findall("\n".join(outside_fences(path.read_text()))):
        if re.match(r"[a-z][a-z0-9+.-]*:", target) or not target:
            continue
        name, _, frag = target.partition("#")
        dest = path if not name else path.parent / name
        if not dest.exists() or (frag and (dest.suffix != ".md" or frag not in slugs(dest))):
            bad.append(target)
    return bad


# The checks seen to fail on bad samples
good = "# t\n\n[![CI](a)](b)\n\n> quote\n\nShort opening.\n\nSecond.\n"
check("a short opening and short paragraphs pass", dense(good) == ([], None))
check("a paragraph over 500 characters fails", len(dense(good + "\n" + "word " * 101)[0]) == 1)
check("an opening over 300 characters fails", dense("# t\n\n" + "word " * 61 + "\n")[1] is not None)
tagline = "**A short tagline above the opening paragraph.**\n\n"
long_opening = "word " * 60 + "end"
check("a bold tagline does not hide a long opening", dense(tagline + long_opening) == ([], long_opening))
check("a short opening after a bold tagline passes", dense(tagline + "A short opening paragraph.") == ([], None))
bold_lead = "**First words** " + long_opening
check("an opening that starts with bold words still counts", dense(bold_lead) == ([], bold_lead))
two_spans = "**First words** " + long_opening + " **last words**"
check("two bold spans do not make a wholly bold opening", dense(two_spans) == ([], two_spans))
long_tagline = "**" + "word " * 100 + "end**"
check("all-bold paragraphs have no opening but still count toward the paragraph limit",
      dense(tagline + long_tagline) == ([long_tagline], None))
check("a badge row, a line of links, a blockquote, a table and a code block are exempt",
      dense(good + "\nRounds: " + " · ".join("[r%d](x.md#%d)" % (i, i) for i in range(60)) + "\n\n> " + "word " * 120 + "\n\n| a | b |\n|---|---|\n| " + "w " * 300 + " | x |\n\n```\n" + "w " * 300 + "\n```\n") == ([], None))
check("a paragraph that hides its prose inside link text fails", len(dense(good + "\n[" + "word " * 120 + "](x.md)\n")[0]) == 1)
check("a long list item fails", len(dense(good + "\n- " + "word " * 101)[0]) == 1)
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    (t / "here.md").write_text("x")
    (t / "a.md").write_text("[ok](here.md) [web](https://x.org/y) [gone](nowhere.md)")
    check("a relative link that does not resolve is reported", broken_links(t / "a.md") == ["nowhere.md"])
    (t / "h.md").write_text("# Top\n\n## Try it: three lines, then the `report`\n\n## Again\n\n## Again\n\n```\n# not a heading\n```\n\n[self](#again-1) [bad](#nope) [other](a.md#x)\n")
    (t / "b.md").write_text("[ok](h.md#try-it-three-lines-then-the-report) [rep](h.md#again-1) [gone](h.md#renamed) [nofile](zz.md#top) [code](h.md#not-a-heading)\n```\n[skip](nowhere.md)\n```\n")
    check("a fragment that matches no heading in an existing file is reported (and slugs, repeats and code fences are read as GitHub does)",
          broken_links(t / "b.md") == ["h.md#renamed", "zz.md#top", "h.md#not-a-heading"])
    check("a bare #fragment is checked against the file's own headings", broken_links(t / "h.md") == ["#nope", "a.md#x"])

# The README itself
readme = ROOT / "README.md"
long_, opening = dense(readme.read_text())
check("no README prose paragraph is over %d characters (%s)" % (MAX_PARAGRAPH, ", ".join(p[:30] for p in long_)), not long_)
check("the README opening is at most %d characters" % MAX_OPENING, opening is None)
check("every relative link in the README resolves (%s)" % ", ".join(broken_links(readme)), not broken_links(readme))
for md in sorted((ROOT / "docs").glob("*.md")):
    check("every relative link in docs/%s resolves" % md.name, not broken_links(md))

# The plugin directory asks for Markdown image syntax for a bundled image, and for one place that says what the plugin runs, fetches and sends.
class ImageTags(HTMLParser):
    """The img and source tags of an HTML text, read as a browser reads them: each one's src and srcset addresses (an address in a srcset is the first word of each comma-and-space separated candidate)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []

    def handle_starttag(self, tag, attrs):
        if tag in ("img", "source"):
            attrs = dict(attrs)
            found = []
            if attrs.get("src") is not None:
                found.append(attrs["src"].strip())
            if attrs.get("srcset") is not None:
                found += [c.split()[0] if c.split() else "" for c in re.split(r",\s", attrs["srcset"].strip())]
            self.tags.append((self.get_starttag_text(), found))


def bad_image_tags(text):
    """The HTML <img> and <source> tags (outside code fences) with no src or srcset, or with an address that does not start with https://. A bundled image is shown by Markdown image syntax, so a tag may only point at a hosted address."""
    reader = ImageTags()
    reader.feed("\n".join(outside_fences(text)))
    return [tag for tag, found in reader.tags if not found or not all(a.startswith("https://") for a in found)]


def section(text, heading):
    """The text under a `## heading`, up to the next `## `, or "" when there is no such heading."""
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), "\n".join(outside_fences(text)) + "\n", re.M | re.S)
    return m.group(1) if m else ""


check("an HTML img tag with a bundled path is found, one inside a code fence is not",
      bad_image_tags('<img src="./assets/x.webp">\n') == ['<img src="./assets/x.webp">'] and not bad_image_tags('```\n<img src="./a">\n```\n'))
check("a source tag with a bundled path is found", len(bad_image_tags('<picture>\n<source srcset="./assets/x.webp">\n</picture>\n')) == 1)
check("a tag with no src, an http address, or a capitalised attribute and bundled path is found",
      len(bad_image_tags('<img alt="x">\n<img src="http://x.org/a.svg">\n<IMG SRC="a.png">\n<img src=\'assets/a.png\'>\n')) == 4)
check("a tag whose srcset is one https address and whose other address is bundled is found", len(bad_image_tags('<source srcset="https://x.org/a.svg" src="./a.svg">\n')) == 1)
check("a bundled address later in a srcset is found", len(bad_image_tags('<source srcset="https://x.org/a.png 1x, ./assets/x.webp 2x">\n')) == 1)
check("a > inside a quoted attribute does not end the tag", len(bad_image_tags('<img src="https://x.org/a.svg" alt="a > b" srcset="./b.webp">\n')) == 1)
check("data-src is not a src", len(bad_image_tags('<img data-src="https://x.org/a.svg" alt="x">\n')) == 1)
check("a > inside a media query does not hide a hosted address", bad_image_tags('<source media="(width > 600px)" srcset="https://x.org/a.svg">\n') == [])
check("a srcset of hosted addresses with descriptors passes", bad_image_tags('<source srcset="https://x.org/a.png 1x, https://x.org/b.png 2x">\n') == [])
check("img and source tags with an https address pass, in single or double quotes",
      bad_image_tags('<picture>\n<source media="(prefers-color-scheme: dark)" srcset="https://x.org/d.svg">\n<img src=\'https://x.org/l.svg\' alt="x">\n</picture>\n') == [])
check("a section ends at the next ## heading", section("## A\n\none\n\n## B\n\ntwo\n", "A").split() == ["one"])
check("an image line with a long alt text is not prose", prose_paragraphs("![" + "word " * 30 + "](a.webp)\n") == [])
check("an image whose alt text is a long paragraph is still prose", len(dense(good + "\n![" + "word " * 101 + "](a.webp)\n")[0]) == 1)
text = readme.read_text()
check("the README shows no bundled image by an HTML tag (each tag's address starts with https://)", not bad_image_tags(text))
MARK = """<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://jerryboonstra.com/readme/pocket/built-with-cat-herder-dark-v1.svg">
  <img src="https://jerryboonstra.com/readme/pocket/built-with-cat-herder-light-v1.svg" alt="Built with Cat Herder" width="148" height="48">
</picture>
"""
check("the Built with Cat Herder mark is the last thing in the README, after the version history line and a blank line",
      text.endswith("\n\n" + MARK) and text[:-len(MARK) - 2].rsplit("\n", 1)[-1].startswith("Version history"))
check("the mark is there once", text.count("built-with-cat-herder") == 2)
check("the README logo is a Markdown image at the hosted address",
      re.match(r"!\[[^\]]+\]\(https://jerryboonstra\.com/readme/neckbeard/logo-v1\.webp\)\n", text) is not None)
disclosure = section(text, "What it runs, fetches and sends")
for fact in ("git clone", "--live-mcp", "claude -p"):
    check("the README section on what it runs, fetches and sends names %s" % fact, fact in disclosure)

# Moved detail is one click from where it was (a real link outside code blocks, not a mention)
real = set(LINK.findall("\n".join(outside_fences(readme.read_text()))))
for page in ("docs/live-mcp.md", "docs/report-terms.md"):
    check("the README links %s and the file exists" % page, page in real and (ROOT / page).is_file())
check("a link inside a code fence does not count as a link", "x.md" not in set(LINK.findall("\n".join(outside_fences("```\n[a](x.md)\n```\n")))))

if failures:
    print("\n%d failed" % len(failures))
    sys.exit(1)
print("\nall passed")
