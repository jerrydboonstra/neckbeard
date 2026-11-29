#!/usr/bin/env python3
"""persist-where: where each write goes (persistence_detail's writes_to and names) and how the summary row and the Part 1 card
say it. The dossier cases read a small tree in this process; the report cases run tools/summary and tools/part1 on that dossier."""
import atexit, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(NB, "skills", "neckbeard"))
import inventory  # noqa: E402

S, C, H, T, W, A, D, U = ("settings", "state or cache dir", "home folder", "temp", "working folder", "other absolute path",
                          "device", "unknown")
UNKNOWN_WORDS = "unknown: a write whose target this scan can't work out from the code's text"
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def tree(files):
    d = tempfile.mkdtemp(prefix="persist-where-")
    atexit.register(shutil.rmtree, d, True)
    for rel, text in files.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if text is None:
            os.symlink("nowhere", p)   # a dangling link: the persistence scan reads partly
        else:
            with open(p, "w") as f:
                f.write(text)
    return d


def entries(files):
    t = inventory.inventory_target(tree(files))
    return {e["path"]: e for e in t.get("persistence_detail") or []}


def where(text, name="a.sh", others=None, key="writes_to"):
    return entries({name: text + "\n", **(others or {})}).get(name, {}).get(key)


ROWS = []   # every table row's whole files, for the write-line check at the end


def table(label, rows, name="a.sh", others=None):
    ROWS.extend((name, text, others) for text in rows)
    got = {text: where(text, name, others) for text in rows}
    wrong = {k: (rows[k], got[k]) for k in rows if got[k] != rows[k]}
    chk(label, not wrong, f"(want, got) {wrong}")


# ------------------------------------------------------------ where a write goes
table("1. mkdir -p under ~/.local/state", {'mkdir -p "$HOME/.local/state/x"': [C]})
table("2. shell redirects", {"echo 1 > ~/.claude/settings.json": [S], "echo 1 > ~/.foorc": [H], "echo 1 > /tmp/x": [T],
                             "echo 1 >> $HOME/.cache/x": [C], "echo 1 > ~/.claude.json": [S], "echo 1 > /home/u/x": [H],
                             "echo 1 > /etc/x": [A]})
table("2. python open", {'open("out.txt", "w")': [W], 'open("/srv/x", "w")': [A], "open(p, 'w')": [U],
                         'os.makedirs(os.path.expanduser("~/.foorc"))': [H], '(Path.home() / ".config" / "x").write_text(s)': [C],
                         'open(f"/tmp/{n}", "w")': [U], 'open("/tmp/" + n, "w")': [U]}, name="a.py")
got = entries({"a.sh": "STATE=$HOME/.local/state/x\n", "b.sh": 'cat > "$STATE/f"\n'})
chk("3. no variable is traced: a write through another file's variable is unknown",
    got.get("b.sh", {}).get("writes_to") == [U] and got.get("a.sh", {}).get("writes_to") == [], got)
e = entries({"a.sh": "#!/tmp/env/bash\n# see /tmp/y\necho 1 > ~/.foorc\ncat ~/.config/y\n"}).get("a.sh", {})
chk("4. writes_to holds the write, names the other path the file names, and the #! line and comments add nothing",
    (e.get("writes_to"), e.get("names")) == ([H], [C]), e)
chk("4. mktemp and $TMPDIR are names, not writes",
    where('echo 1 > ~/.foorc\nt=$(mktemp)\nu="$TMPDIR/y"', key="names") == [T], where('echo 1 > ~/.foorc\nt=$(mktemp)', key="names"))
table("5. one traced and one untraced write", {'os.makedirs(os.path.expanduser("~/.foorc"))\nopen(t, "w")': [H, U]}, name="a.py")
table("5. a shell write and a heredoc's untraced open", {"echo 1 > ~/.foorc\npython3 - <<EOF\nopen(t, 'w')\nEOF": [H, U]})
table("5d. open of a device", {'open("/dev/null", "w")': [D]}, name="a.py")
table("5c. one call is one write, read by the most specific rule", {
    'import os\nos.mkdir("/srv/x")': [A], 'import os\nos.rename("/a", "/srv/b")': [A],
    'from pathlib import Path\ns.replace("a", "b")': [U], 'import os\nos.replace(a, "/tmp/b")': [T],
    'import os\nos.makedirs(folder)': [U], 'import os\nos.remove("x.txt")': [W], "import shutil\nshutil.copy(a, '/tmp/x')": [T],
    "import shutil\nshutil.rmtree('/srv/d')": [A]}, name="a.py")
table("5c. Path methods read their receiver, one-argument rename its literal", {
    'Path("/tmp/a").unlink()': [T], '(Path.home() / ".foorc").write_text(x)': [H], "p.write_text(x)": [U],
    'p.rename("/srv/n")': [A], "p.rename(q)": [U], 'from pathlib import Path\np.replace(Path("/tmp/z"))': [T]}, name="a.py")
table("5c. JS calls", {
    'writeFileSync("/tmp/x", s)': [T], 'fs.appendFileSync(path.join(os.homedir(), ".claude", "settings.json"), s)': [S],
    'copyFileSync(a, "/srv/x")': [A], 'fs.renameSync(a, "out")': [W], "fs.mkdirSync(dir)": [U],
    "createWriteStream('~/.foorc')": [U]}, name="a.js")
table("5c. two calls on one line are two writes", {'import os\nos.mkdir("/srv/x"); os.mkdir("/tmp/y")': [T, A]}, name="a.py")
table("5c. a JS target literal only at its start is unknown", {
    'fs.writeFileSync(path.join(os.homedir(), ".claude.json") + "." + process.pid, data);': [U],
    'writeFileSync(path.join("/tmp", "a") + f(n), s)': [U], 'writeFileSync(("/tmp/a") + g(n), s)': [U]}, name="a.js")
table("5c. a python target literal only at its start is unknown", {
    'open(os.path.join("/tmp", "a") + n, "w")': [U], 'os.makedirs(os.path.join("/srv", "a") + str(n))': [U],
    'os.makedirs(Path("/srv/a") / Path(n))': [U], 'os.makedirs(os.path.expanduser("~/a") + suffix(n))': [U]}, name="a.py")
STATE = {"s.sh": "STATE=$HOME/.local/state/x\n"}
# round 4: only the listed whole shapes are traced; every other detected write is unknown
table("12. a command outside the listed shapes is unknown", {
    'mkdir -p "$HOME"/my\\ dir': [U], 'cp -t ~/.cache/x /tmp/src': [U], 'cp ~/.foo 0<&3 /tmp/b': [U], 'cat <<- EOF > ~/.foo': [U],
    'install -m 644 a "$HOME/.local/bin/x"': [U], 'cp ~/.foo': [U]})
table("13. the listed shapes are traced", {
    'mkdir -p "$HOME/2024"': [H], 'tee -a ~/.foo': [H], 'cp a "$STATE/f"': [U], 'echo x 2>> /tmp/log': [T],
    'mkdir -p "$HOME/.cache/tool" 2026': [C, W]}, others=STATE)
table("13. python: a later part starting / is unknown", {
    '(Path.home() / "/tmp/x").write_text(s)': [U], '(Path.home() / "/tmp/x").mkdir()': [U],
    'os.makedirs(os.path.join(os.path.expanduser("~"), "/srv/x"))': [U]}, name="a.py")
table("13. python: the listed argument shapes", {
    'os.makedirs(os.path.join(os.path.expanduser("~"), ".cache", "x"))': [C], 'os.makedirs(os.path.expanduser("~/x"))': [H],
    '(Path.home() / ".claude" / "settings.json").write_text(s)': [S], 'Path("/tmp/x").touch()': [T]}, name="a.py")
table("13. node's join keeps an absolute later part under home", {'writeFileSync(path.join(os.homedir(), "/srv/x"), s)': [H]}, name="a.js")
table("14. the round-three misreads", {
    'cp "$HOME/template" /tmp/saved\\ copy': [U], 'cp template "$HOME/.claude.json" 0<& 3': [U], 'tee "$HOME/.foorc" <<- EOF': [U]})
table("14. wrappers, keywords, brackets and glued words are unknown", {
    '( cp a "$HOME/x" )': [U], 'x=$(cp a "$HOME/x")': [U], 'sh -c "cp a $HOME/x"': [U], 'cp a "$HOME/x" `date`': [U],
    'if true; then mkdir -p "$HOME/.cache/x"; fi': [U], 'sudo rm -rf "$HOME/.cache/x"': [U], 'mv a "$HOME/.claude.json"2>/dev/null': [U],
    'tee ~/.foorc<in': [U], 'cp a "$HOME/x|y/.claude.json"': [U], 'rm -rf "$HOME"/*': [U], 'cp -x a "$HOME/y"': [U],
    'sh -c "echo 1 > $HOME/z" 2>> /tmp/log': [T, U], 'echo "$(date)" > "$HOME/y"': [U]})
table("14. a descriptor digit counts only as a whole token, and 2>&1 makes the command unknown", {
    'cp a b2>/tmp/x': [T, W], 'cp t "$HOME/x"> /dev/null': [H], 'cp a "$HOME/.claude.json" >/dev/null 2>&1': [U]})
table("14. a quoted tilde is not the home folder", {'cp a "~/x"\ncp b "$HOME/z"': [H, U], "echo x > '~/.foo'": [U]})
table("15. a quoted tilde is not expanded in Python", {'open("~/x", "w")': [U], 'Path("~/x").write_text(s)': [U],
    'os.rename(a, "~/x")': [U], 'p.rename("~/x")': [U], 'os.makedirs(os.path.expanduser("~/x"))': [H]}, name="a.py")
table("15. nor in JS", {'writeFileSync("~/x", s)': [U], 'writeFileSync(path.join("~", "x"), s)': [U],
    'writeFileSync(path.join(os.homedir(), "x"), s)': [H]}, name="a.js")
table("16. a name also given a value that is not a home path is unknown", {
    'D=$HOME/a\nD=/tmp/b\necho 1 > "$D/f"': [U], 'D=$HOME/.cache/x\nlocal D=/tmp/q\nmkdir -p "$D"': [U],
    'D=$HOME/.cache/x\nread D\nmkdir -p "$D"': [U], 'D=$HOME/.cache/x\nread -r a D <f\nmkdir -p "$D"': [U],
    'D=$HOME/.cache/x\nfor D in /tmp/a; do :; done\nmkdir -p "$D"': [U], 'D=$HOME/x\nexport D=\nmkdir -p "$D"': [U],
    'D=$HOME/x\nD+=y\nmkdir -p "$D"': [U], 'HOME=/tmp/fake\necho 1 > "$HOME/x"': [U],
    'D=$HOME/x\nprintf -v D %s y\nmkdir -p "$D"': [U]})
table("16. the other assignment may be in another file", {'mkdir -p "$D"': [U]},
      others={"s.sh": "D=$HOME/.cache/x\n", "t.sh": "D=/tmp/q\n"})
table("16. beside a home write through another name", {'D=$HOME/a\nD=/tmp/b\necho 1 > "$D/f"\necho 1 > "$STATE/f"': [U]}, others=STATE)
table("16. a name given only home values is still not traced", {
    '# D=/tmp/q\nlocal D\nD=$HOME/.cache/x\nD="${D:-$HOME/.cache/y}"\nread x < "$D"\nmkdir -p "$D"': [U]})
table("17. a device is the whole literal, not a prefix of one", {'open("/dev/null backup", "w")': [A], 'open("/dev/null;x", "w")': [A],
    'open("/dev/null", "w")': [D]}, name="a.py")
table("17. and in shell the whole word", {'cp "$HOME/a" "/dev/null b"': [U], 'cp "$HOME/a" /dev/null': [D]})
table("18. a write no traced call accounts for stays unknown beside a traced one", {
    'import os\nwriter = os.makedirs\nwriter(destination)': [U],
    'import os\nwriter = os.makedirs\nwriter(destination)\nopen("/dev/null", "w")': [D, U],
    'import os\nw = os.makedirs\nopen("/tmp/x", "w")': [T, U], 'import os\nos.makedirs("/tmp/x")\nfrom x import writeFileSync': [T, U]},
    name="a.py")
table("19. a literal holding a backslash escape is unknown", {'open("\\x2ftmp/out", "w")': [U], 'Path("\\x2ftmp/o").touch()': [U],
    'os.makedirs(os.path.expanduser("~/a\\tb"))': [U]}, name="a.py")
table("19. in JS too", {'writeFileSync("\\x2ftmp/out", s)': [U]}, name="a.js")
table("20. a default form of a variable other than HOME is not traced", {
    'D=$HOME/.cache/x\ncp "$HOME/source" "${D:-/tmp/f}"': [U], 'D=$HOME/.cache/x\ncp "$HOME/source" "${D:-out}/f"': [U]})
table("22. a destination on the next line the tier counts is not lost beside a traced write", {'echo 1 > /tmp/x\ncp a b\n  ~/dest': [T, U]})
table("21. after -- a word starting - is a target", {'mkdir -p -- "$HOME/.cache/x" -backup': [C, W]})
table("14. a write no single command shows is unknown", {'mkdir a; echo "$HOME"': [U]})
table("23. a write the file-level test finds and no command accounts for stays unknown beside a placed one", {
    'python3 -c \'open("/dev/null", "w")\'\nmkdir a; echo "$HOME"': [D, U], 'echo 1 > /tmp/x\nmkdir a; echo "$HOME"': [T, U],
    'sudo cp a b >/tmp/x; echo "$HOME"': [T, U], 'echo 1 > /tmp/x\necho 2 >\n"/srv/y"': [T, U],
    'mkdir -p /tmp/a; echo "$HOME"\necho 1 > ~/.foorc': [H, U]})
table("23. a home word a traced command covers adds nothing", {'cp a "$HOME/x"; echo "$HOME"': [H],
    'echo 1 > /tmp/x\nmkdir -p "$HOME/y" && echo "$HOME"': [H, T]})
table("24. a value whose home literal is not at its start is unknown", {
    'D=/tmp/home/u/x\nmkdir -p "$D"': [U], 'D=/opt/x$HOME/y\nmkdir -p "$D"': [U], 'D=foo/$HOME/y\nmkdir -p "$D"': [U],
    'D=${PREFIX}$HOME/y\nmkdir -p "$D"': [U], 'D=/srv/Users/bob/x\nmkdir -p "$D"': [U]})
table("14. past the command cap a write is unknown", {"echo 1 > /tmp/a\n" * 2000 + 'mkdir -p "$HOME/x"': [T, U]})
table("14. plain commands and redirects keep their places", {
    'FOO=1 cp a "$HOME/.claude.json" 2> /dev/null': [S], 'cp template "$HOME/.claude.json"> /dev/null': [S],
    'cp template "$HOME/.claude.json"> /tmp/log': [S, T], 'echo 1 > ~/.foorc&&true': [H], 'echo 1 >~/.claude.json|cat': [S],
    'printf "%s" "$json" > "$HOME/.claude.json";chmod 600 "$HOME/.claude.json"': [S], 'mv -f a "$HOME/.foorc"': [H],
    'rm -rf -- "$HOME/.cache/x" "$HOME/y"': [C, H]})
table("5b. a shell target through any variable but HOME is unknown", {'echo 1 > "$STATE/x"': [U], 'echo 1 > "$STATE/x.$$"': [U],
                                                                     'cp "$HOME/a" "$n/$STATE"': [U]}, others=STATE)
table("5b. a python or JS target is literal all through, or unknown", {'open(f"~/.config/{n}", "w")': [U],
                                                                      'open("~/.config/" + n, "w")': [U]}, name="a.py")
table("5b. an unmapped redirect adds nothing", {'echo > "$pend"\necho 1 > /tmp/x': [T]})
table("5c. shell command targets", {
    'cp "$HOME/a" /tmp/b': [T], 'mkdir -p "$HOME/a" /tmp/b': [H, T], 'rm -f "$HOME/.cache/x" 2>/dev/null': [C],
    'cp a "$HOME/.claude/settings.json"  # keep': [S], 'tee ~/.foorc >/dev/null': [H], 'cp a \\\n  "$HOME/.config/x"': [C, U],
    'install a "$HOME/.foorc"': [H]})
e = entries({"a.sh": 'cat "$HOME/.config/x"\n'}).get("a.sh", {})
chk("5. writes_to and names are empty for a mention", (e.get("tier"), e.get("writes_to"), e.get("names")) == ("mentions", [], []), e)
chk("5. a writes file never has an empty writes_to", where("from fs import writeFileSync", name="a.js") == [U],
    where("from fs import writeFileSync", name="a.js"))

# ------------------------------------------------------------ state-where-v2: no variable tracing, and the doubtful forms
NESTED = 'import shutil\nmode = "w"\nopen(shutil.move("a", "/dev/null") if archive else destination, mode)'
got = {"var": where('cp a "$STATE/f"', others=STATE),
       "computed": where('D="$HOME/$(basename /tmp/.claude/settings.json)"\nmkdir -p "$D"'),
       "flag": where('cp "-t" "$HOME/x" /tmp/a'), "nested": where(NESTED, name="a.py")}
chk("v2-2. a variable, a computed value, a quoted -t and an open around another call are unknown",
    got == {"var": [U], "computed": [U], "flag": [U], "nested": [D, U]}, got)
table("v2-3. a quoted flag is the flag, not a folder", {'mkdir "-p" "$HOME/x"': [H]})
table("v2. the flag check stops at --", {'cp -- "-x" "$HOME/y"': [H]})
table("v2. ${HOME:-x} reads as home", {'mkdir -p "${HOME:-/srv}/y"\necho "$HOME"; cp a "$HOME/z"': [H]})
table("v2. every other HOME operator is unknown", {
    'cp "$HOME/a" "${HOME:+/srv}/y"': [U], 'cp "$HOME/a" "${HOME%/*}/x"': [U], 'cp "$HOME/a" "${HOME#/}"': [U],
    'cp "$HOME/a" "${HOME:0:3}"': [U]})
table("v2. only ~ and ~/ are home", {"echo 1 > ~root/x": [U], "echo 1 > ~+/x": [U], "echo 1 > ~-/x": [U],
                                     "echo 1 > ~root/.claude/settings.json": [U], "echo 1 > ~/x": [H]})
table("v2. nor in Python", {'os.makedirs(os.path.expanduser("~root/x"))': [U]}, name="a.py")
table("v2. a file that reassigns HOME makes its home forms unknown", {
    'HOME=/tmp/h\necho 1 > ~/f': [U], 'export HOME=/tmp/h\necho 1 > "$HOME/f"': [U], 'HOME=/tmp/h cp a "$HOME/y"': [U],
    'local HOME\necho 1 > ~/f': [U], 'declare -x HOME\necho 1 > ~/f': [U], 'read -r HOME <f\necho 1 > ~/f': [U],
    'for HOME in /tmp/a; do :; done\necho 1 > ~/f': [U], 'unset HOME\necho 1 > ~/f': [U], 'HOME=/tmp/h\necho 1 > /tmp/x': [T]})
table("v2. another name ending HOME is not a reassignment", {'XDG_CACHE_HOME=/tmp/h\necho 1 > ~/f': [H]})
table("guard 3b. HOME as a word in a comment makes the home forms unknown", {'# HOME=/tmp/h\necho 1 > ~/f': [U]})
table("v2. the reassignment counts per file, not for the tree", {"echo 1 > ~/f": [H]}, others={"s.sh": "HOME=/tmp/h\n"})
table("v2. an undetected spaced call adds nothing", {'open("/dev/null", "w")\np.rename ("/tmp/x")': [D]}, name="a.py")
table("v2. a spaced call the tier does count keeps its place", {'os.makedirs ("/tmp/x")': [T]}, name="a.py")

table("v2. every other way to give HOME a value", {
    'HOME+=/x\necho 1 > ~/f': [U], 'echo "${HOME:=/tmp/h}"\necho 1 > ~/f': [U], 'echo "${HOME=/tmp/h}"\necho 1 > ~/f': [U],
    'typeset HOME\necho 1 > ~/f': [U], 'printf -v HOME %s /x\necho 1 > ~/f': [U], 'mapfile HOME <f\necho 1 > ~/f': [U],
    'readarray HOME <f\necho 1 > ~/f': [U], 'getopts a HOME\necho 1 > ~/f': [U], 'unset -v HOME\necho 1 > ~/f': [U],
    '//; HOME=/tmp/h\necho 1 > ~/f': [U], 'export HOME=/tmp/h\ncp "$HOME/a" "${HOME}/x"': [U]})
table("v2. Python gives HOME a value", {
    'os.environ["HOME"] = "/tmp/h"\nos.makedirs(os.path.expanduser("~"))': [U],
    "os.putenv('HOME', d)\nos.makedirs(os.path.expanduser('~/x'))": [U],
    'if os.environ["HOME"] == d: pass\nos.makedirs(os.path.expanduser("~/x"))': [H]}, name="a.py")
table("v2. and so does node", {'process.env.HOME = d\nwriteFileSync(path.join(os.homedir(), "x"), s)': [U]}, name="a.js")
table("v2. a `$` in a Python literal is not expanded", {
    'open("$HOME/x", "w")': [U], 'open("$TMPDIR/x", "w")': [U], 'Path("${HOME}/x").touch()': [U], 'p.rename("$HOME/x")': [U],
    'os.makedirs(os.path.expanduser("$HOME/x"))': [U]}, name="a.py")
table("v2. nor in JS", {'writeFileSync("${HOME}/x", s)': [U], 'writeFileSync("$HOME/x", s)': [U]}, name="a.js")
table("v2. a value computed in the word is unknown", {'mkdir -p "$HOME/$(date)"': [U], 'mkdir -p "$HOME/`date`"': [U]})
table("v2. a HOME substitution operator is unknown", {'cp "$HOME/a" "${HOME/a/b}"': [U]})
table("v2. other spaced calls the tier counts keep their places", {'shutil.copy ("/a", "/tmp/x")': [T]}, name="a.py")
table("v2. and in JS", {'writeFileSync ("/tmp/x", s)': [T], 'createWriteStream ("/srv/x")': [A]}, name="a.js")

# ------------------------------------------------------------ forward round: doubtful forms the first accept let through
table("fwd-1. an empty part of a join is not a root", {
    'fs.writeFileSync(path.join("", "dev", "null"), "state")': [U], 'writeFileSync(path.join("", "tmp", "x"), s)': [U],
    'writeFileSync(path.join("/tmp", ""), s)': [U]}, name="a.js")
table("fwd-1. nor in Python", {'os.makedirs(os.path.join(os.path.expanduser("~"), "", "x"))': [U],
                               '(Path.home() / "" / "x").write_text(s)': [U]}, name="a.py")
table("fwd-2. unpacked or commented arguments leave no position settled", {
    'import shutil; shutil.copy(*[], "/dev/null", "/tmp/destination")': [U], 'shutil.copy(*a, "/tmp/destination")': [U],
    'shutil.copy("/a", "/tmp/x", **kw)': [U], 'os.rename(  # a, "/dev/null"\n    src, "/tmp/x")': [U],
    'open(# c\n"/dev/null", "w")': [U]}, name="a.py")
table("fwd-2. and in JS", {'fs.copyFileSync(...a, "/tmp/x")': [U], 'fs.copyFileSync(a /* , "/dev/null" */, b)': [U],
                           'fs.copyFileSync(s.replace(/,"x"/, ""), "/tmp/y")': [U]},
      name="a.js")
table("fwd-3. a shell file's code call holding $ is read by the shell first", {
    'D=../srv/state\npython3 -c "open(\'/tmp/$D\', \'w\')"': [U], 'python3 -c "shutil.copy($A, \'/dev/null\')"': [U],
    'python3 -c "os.makedirs(\'/tmp/`id`\')"': [U], 'python3 -c "Path(\'/tmp/$D\').unlink()"': [U],
    'python3 -c "open(\'/tmp/x\', \'w\')"': [T]})
table("fwd-4. a `..`, a later `.` or a doubled slash", {
    'echo 1 > ~/../../etc/x': [U], 'echo 1 > /dev/../tmp/x': [U], 'echo 1 > /tmp/./x': [U], 'echo 1 > //tmp/x': [U],
    'echo 1 > "$HOME/.."': [U], 'echo 1 > /tmp/..x': [T]})
table("fwd-4. a relative path too", {'os.makedirs("../x")': [U], 'os.makedirs("./x")': [W]}, name="a.py")
table("fwd-4. in JS", {'writeFileSync(path.join("/tmp", "..", "etc", "x"), s)': [U], 'writeFileSync("/tmp/../etc/x", s)': [U]},
      name="a.js")
got = entries({"w.sh": 'cat "/tmp/../etc/x"\necho 1 > ~/.foorc\n'}).get("w.sh", {})
chk("fwd-4. a doubtful literal the file only names adds no `unknown` to also-names", got.get("names") == [], got)

# ------------------------------------------------------------ forward round 2: quoting and nesting the reader does not follow
TQ, SQ = '"' * 3, "'" * 3
table("fwd2-1. quoting in an argument up to the one read leaves no position settled", {
    f'shutil.copy({TQ}a", "/dev/null", "b{TQ}, "/tmp/dest")': [U], f"shutil.copy({SQ}a', '/dev/null', 'b{SQ}, '/tmp/dest')": [U],
    f'shutil.copy({TQ}a", "/dev/null"){TQ}, "/tmp/dest")': [U], 'shutil.copy(f"{x["a, "/dev/null", b"]}", "/tmp/dest")': [U],
    'shutil.copy("a\\\\", "/dev/null")': [U], 'shutil.copy(lambda a, b="/dev/null": a, "/tmp/d")': [U],
    'open("/dev/null"  # c\n, "w")': [U]}, name="a.py")
table("fwd2-1. what the reader does follow keeps its place", {
    'shutil.copy(r"a", "/tmp/dest")': [T], 'shutil.copy(x.get("a,b", ""), "/tmp/dest")': [T],
    'open("/tmp/x", "w", newline="\\n")': [T], f'shutil.copy("/a", "/tmp/dest", note={TQ}n{TQ})': [T]}, name="a.py")
table("fwd2-1. and in JS", {'fs.copyFileSync(`a${b}`, "/tmp/x")': [U], 'fs.copyFileSync(a as M<b, "c">, "/tmp/x")': [U]},
      name="a.js")
D_ = 'D=$HOME/.local/state/x\nexport D\n'
table("fwd2-2. an outer redirect never hides an inner write", {
    D_ + """sh -c 'echo saved > "$D"' > /tmp/log""": [T, U], D_ + """sh -c 'echo saved > "$D"' > "$D" """: [U],
    D_ + """bash -c 'tee "$D"' > /tmp/log""": [T, U], D_ + 'sudo tee "$D" > /tmp/log': [T, U],
    """sh -c 'echo saved > out' > /tmp/log""": [T, U], """echo 'a -> b' > /tmp/log""": [T, U]})
table("fwd2-2. $'...' quoting is not followed", {"""echo $'a\\' > /dev/null #' > /tmp/real""": [U]})
got = entries({"a.sh": 'echo "saved" > /tmp/log\n'}).get("a.sh", {})
chk("fwd2-2. a plain quoted word beside a redirect keeps its place", got.get("writes_to") == [T], got)
table("fwd2-3. a name that starts mktemp is a relative file", {'open("mktemp.log", "w")': [W], 'open("mktemp/x", "w")': [W],
                                                              'open("mktemp", "w")': [W]}, name="a.py")
got = entries({"w.sh": 't=$(mktemp)\necho 1 > ~/.foorc\n'}).get("w.sh", {})
chk("fwd2-3. the mktemp command is still named as temp", got.get("names") == [T], got)

# ------------------------------------------------------------ the report
EMPTY = tempfile.mkdtemp(prefix="persist-where-home-")
atexit.register(shutil.rmtree, EMPTY, True)


def dossier(files):
    env = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
    r = subprocess.run([sys.executable, os.path.join(NB, "skills", "neckbeard", "inventory.py"), tree(files), "--project-dir", EMPTY],
                       env=env, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def run(tool, d):
    p = os.path.join(tree({}), "d.json")
    with open(p, "w") as f:
        json.dump(d, f)
    return subprocess.run([sys.executable, os.path.join(HERE, tool), p], capture_output=True, text=True, check=True).stdout


def row(d):
    line = next(l for l in run("summary", d).splitlines() if "| Leaves state |" in l)
    cells = [c.strip() for c in line.strip("|").split("|")]
    return cells[0], cells[2]


def card(d):
    out = run("part1", d)
    body = out.split("State it may leave", 1)[1].split("</details>", 1)[0]
    return body.split("</summary>", 1)[0], [l for l in body.split("</summary>", 1)[1].splitlines() if l.strip()]


G, Y, O = "\U0001F7E9", "\U0001F7E8", "\U0001F7E7"
WRITES = {"w1.sh": "echo 1 > ~/.foorc\n", "w2.py": 'open("/tmp/x", "w")\n'}
MENTIONS = {f"m{i}.sh": 'cat "$HOME/.config/x"\n' for i in (1, 2, 3)}
ONE_M = {"m1.sh": MENTIONS["m1.sh"]}
PARTIAL = {"gone.sh": None}
both = dossier({**WRITES, **MENTIONS})
chk("6. 2 writes and 3 mentions", row(both) == (O, "2 files write state (to: home folder, temp); 3 more mention a home or config path, no write seen"), row(both))
r = row(dossier({"w1.sh": WRITES["w1.sh"], **ONE_M}))
chk("6. 1 and 1", r == (O, "1 file writes state (to: home folder); 1 more mentions a home or config path, no write seen"), r)
r = row(dossier({**WRITES, **PARTIAL}))
chk("6. not read in full stays orange and says so", r == (O, "2 files write state (to: home folder, temp) (not read in full)"), r)
r = row(dossier(MENTIONS))
chk("7. mentions only", r == (Y, "no write seen; 3 files mention a home or config path"), r)
r = row(dossier({**MENTIONS, **PARTIAL}))
chk("7. mentions, not read in full", r == (Y, "no write seen; 3 files mention a home or config path (not read in full)"), r)
r = row(dossier({"w1.sh": WRITES["w1.sh"], "m1.sh": MENTIONS["m1.sh"], "m2.sh": MENTIONS["m2.sh"]}))
chk("6. 1 and 2", r == (O, "1 file writes state (to: home folder); 2 more mention a home or config path, no write seen"), r)
r = row(dossier(ONE_M))
chk("7. one mention", r == (Y, "no write seen; 1 file mentions a home or config path"), r)
r = row(dossier({"a.sh": "true\n"}))
chk("7. nothing, read in full", r == (G, "nothing found"), r)
r = row(dossier(PARTIAL))
chk("7. nothing, not read in full", r == (Y, "nothing found (not read in full)"), r)
out = run("summary", both)
chk("6. the line under the table links to the card", "(#what-it-adds)" in out and "**Leaves state**" in out, out[:600])
chk("7. mentions only also links to the card", "**Leaves state**" in run("summary", dossier(MENTIONS)))

gist, body = card(both)
chk("8. the gist counts both tiers", "2 files write state; 3 files mention a home or config path" in gist, gist)
chk("8. the body lists writes with where they go, then mentions", body[:7] == [
    "- Writes (2):", "  - w1.sh (to: home folder)", "  - w2.py (to: temp)", "- Mentions a home or config path, no write seen (3):",
    "  - m1.sh", "  - m2.sh", "  - m3.sh"], body)
gist, body = card(dossier({"w1.sh": "echo 1 > ~/.foorc\ncat ~/.config/y\n"}))
chk("8. one write, no mention", "1 file writes state" in gist and "mention" not in gist and body == [
    "- Writes (1):", "  - w1.sh (to: home folder); also names: state or cache dir"], (gist, body))
many = {f"d/w{i:02d}.sh": "echo 1 > ~/.foorc\n" for i in range(12)}
gist, body = card(dossier({**many, **ONE_M}))
chk("8. each tier is capped on its own, its tail under it, and the gist says how many are named",
    "12 files write state; 1 file mentions a home or config path · 11 named" in gist
    and body[11:] == ["  - and 2 more, in: d/ 2", "- Mentions a home or config path, no write seen (1):", "  - m1.sh"], (gist, body))
gist, body = card(dossier({**WRITES, **PARTIAL}))
chk("8. a partly read section says so first, then the tiers", body[0] == "- Persistence scan: partly read" and "- Writes (2):" in body
    and body.index("- Writes (2):") > 1, body)
gist, body = card(dossier(ONE_M))
chk("8. mentions only", "1 file mentions a home or config path" in gist and "write" not in gist
    and body == ["- Mentions a home or config path, no write seen (1):", "  - m1.sh"], (gist, body))
chk("7. nothing found has no line under the table", "**Leaves state**" not in run("summary", dossier({"a.sh": "true\n"})))
gist, body = card(dossier({"a.sh": "true\n"}))
chk("8. nothing found", "nothing found" in gist and body == ["- Persistence scan: none"], (gist, body))
gist, body = card(dossier(PARTIAL))
chk("8. nothing found in a partly read scan", gist.endswith("nothing found (partly read)"), gist)
part = dossier({**WRITES, **PARTIAL})
head = next(l for l in run("part1", part).splitlines() if "<b>State it may leave</b>" in l)
chk("v2. writes in a partly read scan: the row stays orange and says not read in full, the card is orange and says partly read",
    row(part) == (O, "2 files write state (to: home folder, temp) (not read in full)") and O in head
    and head.endswith("2 files write state (partly read)</summary>"), (row(part), head))
men = dossier(ONE_M)
mhead = next(l for l in run("part1", men).splitlines() if "<b>State it may leave</b>" in l)
chk("v2. mentions only: the card is yellow like the row", row(men)[0] == Y and Y in mhead, (row(men), mhead))
dev = dossier({"a.py": 'open("/dev/null", "w")\n'})
gist, body = card(dev)
dhead = next(l for l in run("part1", dev).splitlines() if "<b>State it may leave</b>" in l)
out = run("summary", dev)
chk("v3-1. a device-only file is counted: the row is orange, with the link line under the table",
    row(dev) == (O, "1 file writes state (to: device)") and "**Leaves state**" in out, (row(dev), out[:600]))
chk("v3-1. the card is orange and lists the file under Writes (1)", O in dhead and "1 file writes state" in gist
    and body == ["- Writes (1):", "  - a.py (to: device)"], (dhead, gist, body))
r = row(dossier({"a.py": 'open("/dev/null", "w")\nopen("/tmp/x", "w")\n'}))
chk("v3-1. device appears in the row's to: list, in bucket order", r == (O, "1 file writes state (to: temp, device)"), r)
legend = run("summary", dev)
chk("v3-1. the legend says what device means and no longer that a device is not counted",
    "device: " in legend and "is not counted" not in legend, legend[-1500:])

table("v3-2. a quoted ~ or a single-quoted $HOME is not a home form", {
    'echo x > "~/.foorc"\necho x > \'$HOME/.foorc\'\necho x > "$HOME/.foorc"': [H, U]})
rows = [("a.py", 'open("~/.config/x", "w")', {}), ("a.sh", "cp -t ~/.config/x src", {}), ("a.sh", "echo x > ~/../../tmp/x", {}),
        ("a.sh", 'cp a "$STATE/f"', STATE), ("a.py", 'shutil.copy("""a", "/dev/null", "b""", "/tmp/dest")', {})]
got = {text: where(text, name, others) for name, text, others in rows}
chk("v3-3. the rules that stand: each of these stays unknown", all(v == [U] for v in got.values()), got)

unknown = dossier({"a.py": "open(p, 'w')\n"})
chk("9. the legend says what unknown means", row(unknown)[1] == "1 file writes state (to: unknown)" and UNKNOWN_WORDS in run("summary", unknown),
    row(unknown))
legend = next((l for l in run("summary", unknown).splitlines() if UNKNOWN_WORDS in l), "")
chk("9. the unknown legend names no flag", legend and "--" not in legend, legend)

for label, value in (("no persistence_detail", None), ("a non-list one", {"a": 1})):
    old = json.loads(json.dumps(both))
    old["target"].pop("persistence_detail", None)
    if value is not None:
        old["target"]["persistence_detail"] = value
    gist, body = card(old)
    chk(f"10. {label} renders as before", row(old) == (O, "5 files that may write state") and "5 files that may write state" in gist
        and body[0] == "- Persistence candidates:", (row(old), gist, body[:2]))
twin = dossier({"w.sh": "echo 1 > ~/.foorc\n"})
twin["target"]["persistence_detail"] = [{"path": p, "tier": "writes", "writes_to": [b], "names": []}
                                        for p, b in (("/home/u/a/x.json", H), ("/srv/b/x.json", A))]
body = card(twin)[1]
chk("v2. two paths that print alike keep their own words",
    body[:3] == ["- Writes (2):", "  - x.json (to: home folder)", "  - x.json (to: other absolute path)"], body)

# ------------------------------------------------------------ state-where-guard: a miss reads unknown
def has_unknown(text, name="a.sh"):
    got = where(text, name)
    return got is not None and U in got, got


ok, got = has_unknown('D=$HOME/.local/state/x\ncp source /dev/null # comment\\\necho saved > "$D"')
chk("guard-2. a write after a comment that ends in a backslash is not lost", ok, got)
chk("guard-1. a write only a comment holds is unknown beside the placed one",
    where('# cp old ~/.foo\necho 1 > /tmp/x') == [T, U], where('# cp old ~/.foo\necho 1 > /tmp/x'))

after = "\necho saved > ~/x"
table("guard-3. a quoted, split, indexed or sourced HOME is not home", {
    'export "HOME"=/tmp/fake' + after: [U], "HOME[0]=/tmp/fake" + after: [U], "export HOM''E=/tmp/fake" + after: [U],
    ". ./lib.sh" + after: [U]})
table("guard-3. another name holding HOME leaves home as it is", {"XDG_CONFIG_HOME=x" + after: [H], "HOME_DIR=x" + after: [H]})
table("guard-3a. source or . at any command position, quoted or escaped too", {
    form + "\necho 1 > ~/f": [U] for form in (
        "source ./l", "\\source ./l", '"source" ./l', "'.' ./l", "true && . ./l", "true || source ./l", "true; . ./l",
        "if true; then . ./l; fi", "if false; then :; elif . ./l; then :; fi", "until . ./l; do :; done", "{ . ./l; }",
        "! . ./l", "time . ./l", "A=1 B=2 . ./l")})
table("guard-3a. and after a NAME= value that holds a space", {
    form + "\necho 1 > ~/f": [U] for form in ('A="x y" . ./l', "FOO='a b' source ./l", "A=x\\ y . ./l", 'A="x y" B="z" . ./l')})
table("guard-4. a change of directory after such a value too", {'A="x y" cd /srv\nmkdir -p "$HOME/y" out': [H, U]})
table("guard-3a. the word source elsewhere is not a source", {
    "cp source /tmp/y\necho 1 > ~/f": [H], "source_dir=1\necho 1 > ~/f": [H], "find . -name x\necho 1 > ~/f": [H]})

DOUBTS = ("# note \\", "cat <<EOF\nhi\nEOF", 'eval "$x"', "sh -c true", "bash -c true", "zsh -c true", "x=$'a'", 'x=$"a"',
          "x=`id`", "x=$(id)", "source ./lib.sh", ". ./lib.sh", "declare -n r=x", "local -n r=x", "typeset -n r=x")
table("guard-2. each doubtful form adds unknown beside the places read", {"echo 1 > /tmp/x\n" + d: [T, U] for d in DOUBTS})
table("guard-2. the same words in a Python file add nothing", {'open("/tmp/x", "w")  # eval $(x) `y`': [T]}, name="a.py")

rel = 'mkdir -p "$HOME/y" out'   # a bare `> out.txt` is not a write the tier counts, so a relative target sits beside a home one
table("guard-4. after a change of directory a relative target is unknown", {
    "cd /srv\n" + rel: [H, U], "pushd /srv\n" + rel: [H, U], "true && popd\n" + rel: [H, U], "cd /srv\necho 1 > /tmp/x": [T]})
table("guard-4. no change of directory: a relative target is the working folder", {rel: [H, W], "echo cd\n" + rel: [H, W]})
table("guard-4. in Python", {
    'os.chdir(os.path.expanduser("~/.config/app"))\nopen("s.json", "w")': [U]}, name="a.py")
table("guard-4. a cd inside a code string does not count", {'subprocess.run("cd x && y")\nopen("s.json", "w")': [W]}, name="a.py")
table("guard-4. in JS", {'process.chdir(d)\nwriteFileSync("s.json", x)': [U]}, name="a.js")

placed = 'mkdir -p "$HOME/.local/state/x"\necho 1 > /tmp/x'
table("guard-4. two plain writes keep their places", {placed: [C, T]})
table("guard-4. and a here-document adds unknown beside them", {placed + "\ncat <<EOF\nhi\nEOF": [C, T, U],
                                                                 "cat <<EOF\nhi\nEOF\n" + placed: [C, T, U]})

import inventory_persist as ip  # noqa: E402

real_targets, real_doubt = ip._write_targets, getattr(ip, "_doubt", None)


# the write lines themselves, by hand: the check below is only as good as these
for label, text, want in (("a write pattern, on its line, comments too", "x\n# open(p, 'w')\necho 1 > /tmp/x\ny", {1, 2}),
                          ("each home command word's line", "cp a ~/x\nz\nmkdir -p \"$HOME/y\"; touch \"$HOME/z\"", {0, 2}),
                          ("each .replace( in a pathlib file", "import pathlib\na.replace(b)\nc\nd.replace(e)", {1, 3}),
                          ("a continued command, on the line its word sits", "cp a \\\n  ~/x", {0})):
    chk(f"guard-1. write lines: {label}", ip._write_lines(text) == want, (ip._write_lines(text), want))


def first_line_only(text, shell):
    """A reader that places "temp" for a file's first write line and nothing else."""
    lines = ip._write_lines(text)
    return {("path", "/tmp/x"): {min(lines)}} if lines else {}


def unplaced(rows):
    """{file text: writes_to} of the rows that write on more than one line and still read no unknown."""
    wrong, seen = {}, 0
    for name, text, others in rows:
        if len(ip._write_lines(text + "\n")) < 2:
            continue
        got = entries({name: text + "\n", **(others or {})}).get(name, {})
        if got.get("tier") != "writes":
            continue
        seen += 1
        if U not in got["writes_to"]:
            wrong[text] = got["writes_to"]
    return wrong, seen


for label, doubt in (("with the shell doubt rule off", lambda text: False), ("with it on", real_doubt)):
    ip._write_targets, ip._doubt = first_line_only, doubt
    try:
        wrong, seen = unplaced(list(ROWS))
    finally:
        ip._write_targets, ip._doubt = real_targets, real_doubt
    chk(f"guard-1. every write line a reader does not place reads unknown, {label}", not wrong and seen > 12, (seen, wrong))


def gated(text, shell):
    """Line 0 covered only by an entry whose variable is in no map, line 1 placed."""
    return {("shell", (), ("/tmp/x",), frozenset({"NOMAP"})): {0}, ("path", "/tmp/x"): {1}}


ip._write_targets = gated
try:
    got = where("touch /srv/a > /tmp/a\necho 1 > /tmp/x")
finally:
    ip._write_targets = real_targets
chk("guard-1. a write line covered only by an entry the variable map drops is unknown", got == [T, U], got)

print(f"{checks - fail}/{checks} checks pass")
sys.exit(1 if fail else 0)
