#!/usr/bin/env python3
"""The "State it may leave" card shows the colour of the summary's Leaves state row (state-row-card-agree): one function in
tools/part1 colours both, the other cards keep their read markers, and a card not read in full says so in its gist."""
import contextlib, importlib.machinery, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
G, Y, O = "\U0001F7E9", "\U0001F7E8", "\U0001F7E7"                  # the summary rows' squares
READ, PARTLY, UNREAD = "\U0001F7E2", "\U0001F7E1", "\U0001F534"     # the other cards' read markers
STATE = "State it may leave"
CLAUSE = "the State card shows its summary row's colour"
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


spec = importlib.util.spec_from_loader("summary", importlib.machinery.SourceFileLoader("summary", os.path.join(HERE, "summary")))
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)
part1 = summary.part1   # tools/summary's own load of tools/part1, so a patch here reaches both renderers


def dossier(files=0, state="read", edit=None):
    d = json.load(open(os.path.join(HERE, "fixtures", "part1", "plugin-found.dossier.json")))
    t = d["target"]
    t["persistence_candidates"] = [f"scripts/s{i}.sh" for i in range(files)]
    t["read_status"]["persistence_candidates"] = {"state": state, "notes": [] if state == "read" else ["x: y"]}
    if edit:
        edit(t)
    return d


def cards(d):
    """{card name: (marker, gist)} from part1."""
    out = part1.render(d, None)
    return {m.group(2): (m.group(1), m.group(3) or "")
            for m in re.finditer(r"^<details><summary>(\S+) <b>(.*?)</b>(?: · (.*))?</summary>$", out, re.M)}


def row(d):
    """(colour, line) of the Leaves state row from summary."""
    m = re.search(r"^\| (\S+) \| Leaves state \| (.*) \|$", summary.render(d), re.M)
    return m.group(1), m.group(2)


def both(d):
    return cards(d)[STATE][0], row(d)[0]


d = dossier(files=3)
chk("3 files read in full: the card and the row are orange", both(d) == (O, O), both(d))
chk("3 files read in full: the gist adds no read words", cards(d)[STATE][1] == "3 files that may write state", cards(d)[STATE])

d = dossier(state="partial")
chk("nothing found, scan partial: the card and the row are yellow", both(d) == (Y, Y), both(d))
line = next(l for l in part1.render(d, None).split("\n") if "<b>" + STATE + "</b>" in l)
chk("nothing found, scan partial: the card's line ends ' (partly read)'", line.endswith(" (partly read)</summary>"), line)

d = dossier(files=3, state="partial")
chk("3 files, scan partial: orange on both, and the gist says partly read",
    both(d) == (O, O) and cards(d)[STATE][1] == "3 files that may write state (partly read)", (both(d), cards(d)[STATE]))

d = dossier(state="failed")
chk("nothing found, scan failed: yellow on both, and the gist ends ' (something unread)'",
    both(d) == (Y, Y) and cards(d)[STATE][1].endswith(" (something unread)"), (both(d), cards(d)[STATE]))

d = dossier()
chk("nothing found, read in full: the card and the row are green", both(d) == (G, G), both(d))
chk("nothing found, read in full: the gist adds no read words", "(" not in cards(d)[STATE][1], cards(d)[STATE])
chk("the row's own line is unchanged", row(d)[1] == "nothing found" and row(dossier(state="partial"))[1] == "nothing found (not read in full)"
    and row(dossier(files=3, state="partial"))[1] == "3 files that may write state", (row(d), row(dossier(state="partial"))))

d = dossier(edit=lambda t: t.update(persistence_candidates={"a": 1}))
chk("persistence_candidates of the wrong type: yellow on both, and the gist says something unread",
    both(d) == (Y, Y) and cards(d)[STATE][1].endswith("(something unread)"), (both(d), cards(d)[STATE]))


# every other card keeps its read marker
def other_states(t):
    for name, state in (("agents", "partial"), ("mcp_servers", "failed")):
        t["read_status"][name] = {"state": state, "notes": ["x: y"]}


got = {n: m for n, (m, _) in cards(dossier(files=3, edit=other_states)).items() if n != STATE}
chk("every other card's marker is its read marker",
    got == {"Injects": READ, "Hooks": READ, "Subagents and commands": PARTLY, "Reaches outside the session": UNREAD, "Source": READ}, got)

d = dossier(files=2, state="failed")
chk("2 files, scan failed: orange on both, and the gist says something unread",
    both(d) == (O, O) and cards(d)[STATE][1].endswith(" (something unread)"), (both(d), cards(d)[STATE]))

# older shapes: the row still prints for these, so the card still agrees with it
d = dossier(edit=lambda t: t.pop("persistence_candidates"))
chk("no persistence_candidates, its section read: green on both", both(d) == (G, G), both(d))
d = dossier(files=1, edit=lambda t: t["read_status"].pop("persistence_candidates"))
chk("a list with no read_status for it: orange on both, something unread",
    both(d) == (O, O) and cards(d)[STATE][1].endswith(" (something unread)"), (both(d), cards(d)[STATE]))
d = dossier(edit=lambda t: (t.pop("persistence_candidates"), t["read_status"].pop("persistence_candidates")))
chk("neither the list nor its read_status: yellow on both", both(d) == (Y, Y), (both(d), cards(d)[STATE]))

# an empty read_status, which summary refuses, has no row: the card keeps its read marker
d = dossier(edit=lambda t: t.update(read_status={}))
chk("an empty read_status, which summary refuses: the card keeps its read marker", cards(d)[STATE][0] == UNREAD, cards(d)[STATE])

legend = [l for l in part1.render(dossier(), None).split("\n") if l.startswith(READ + " read in full")]
chk("the legend line says the State card shows its summary row's colour", len(legend) == 1 and legend[0].endswith(" · " + CLAUSE), legend)


@contextlib.contextmanager
def patched(name, value):
    old = getattr(part1, name)
    setattr(part1, name, value)
    try:
        yield
    finally:
        setattr(part1, name, old)


if hasattr(part1, "leaves_state"):
    with patched("leaves_state", lambda t, sec: ("\U0001F7EA", "read in full")):
        got = both(dossier(files=3))
else:
    got = "tools/part1 has no leaves_state"
chk("one function colours the card and the row: patching it changes both", got == ("\U0001F7EA", "\U0001F7EA"), got)

print(f"{checks - fail}/{checks} passed")
sys.exit(1 if fail else 0)
