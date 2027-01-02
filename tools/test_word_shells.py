#!/usr/bin/env python3
"""command_words() in tools/summary reads a command a second time, as a shell does (quoted text over lines, a backslash at a line's end,
heredocs, $'...', $( ), backticks, ${ }), and adds what that finds to the words the first reading gives. This file holds the cases in
the item's table, the harmless text blocks that must not turn a row red, the same shapes run in the shells on this host with stand-ins for ssh and
curl, and a seeded random comparison with the first reading (copied below as today()). A shell the host lacks is skipped, and says so.

    python3 tools/test_word_shells.py
"""
import importlib.machinery, importlib.util, os, random, shlex, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("summary_mod", os.path.join(HERE, "summary"))
spec = importlib.util.spec_from_loader("summary_mod", loader)
tool = importlib.util.module_from_spec(spec)
loader.exec_module(tool)
part1 = tool.part1
fail = checks = 0


def chk(name, ok, detail=""):
    global fail, checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        fail += 1


def today(command):
    """command_words() before the second reading was added: a copy, so the new one is compared with a fixed thing."""
    out = []
    for line in part1.uncommented(command).split("\n") if isinstance(command, str) else []:
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=True)
            lex.whitespace_split, lex.commenters = True, ""
            toks, groups = list(lex), [[]]
            for t in toks:
                if not (t and set(t) <= set("();<>|&")):
                    groups[-1].append(t)
                    continue
                for op in tool.PUNCTUATION.findall(t):
                    if op in tool.SPLIT_AT:
                        groups.append([])
                    else:
                        groups[-1].append(op)
            pieces = [shlex.join(g) for g in groups if g]
        except ValueError:
            pieces = tool.SEPARATORS.split(line)
        for piece in pieces:
            w = part1.words(piece)
            if w:
                out.append(os.path.basename(w[0]))
    return out


Q3 = "echo 'a\nb'; ssh h; echo 'c\nd'"
# the item's table: (number, command, words that must be found, in addition to today's)
FOUND = [("1", Q3, ["ssh"]), ("2", "curl \\\n -s x", ["curl"]), ("3", "cat <<E\nx\nE\n" + Q3, ["ssh"]), ("4", "cat <<A <<B\nit's\nA\nb\nB\n" + Q3, ["ssh"]),
         ("5", "echo $'a\\'b'; ssh h; echo x\\'", ["ssh"]), ("6", "echo $((1<<2)); " + Q3, ["ssh"])]
HELD = [("7", "cat <<E; ssh h\nit's\nE", ["cat", "ssh", "E"]), ("8", "cat <<-E\n\tit's\n\tE\nssh h", ["cat", "E", "ssh"]),
        ("9", "cat <<E 'a\nb'\nit's\nE\nssh h", ["E", "ssh", "cat"]), ("10", "sh <<E\nssh h\nE", ["sh", "ssh", "E"]),
        ("11", "cat <<'E'\ndon't push\necho 'ok; ssh is off'\nit's\nE", ["cat", "echo", "E"]), ("12", "echo $'don\\'t; ssh h'", ["echo"]),
        ("13", "echo $'don\\'t; ssh h' 'x'", ["echo"]), ("14", "echo a # see <<E\necho b", ["echo", "echo"])]
# text a shell runs nothing from (each is quoted text, a heredoc body, or inside $( ), backticks or ${ }): no word may be added to today's
HARMLESS = [
    ("must 1a", "echo \"$(cat <<'EOF'\n{\"msg\": \"first; curl later\"}\nEOF\n)\""),
    ("must 1b", "X=\"$(\n  echo '{\"a\": \"x; curl y\"}'\n)\""),
    ("must 1c", "git commit -m \"$(cat <<'EOF'\nsay \"stop; ssh is off\" once\nEOF\n)\""),
    ("backtick in quotes", "echo \"`cat <<'E'\nsay \"stop; ssh is off\" once\nE\n`\""),
    ("backtick", "X=`cat <<'E'\nsay \"a; ssh b\" it's 'c; ssh d'\nE\n`"),
    ("${ } in quotes", "echo \"${X:-\"a\n; ssh b\"}\""),
    ("${ } with a newline", "echo ${X:-'a\nssh b'}"),
    ("heredoc of JSON with apostrophes", "cat > f <<'EOF'\n{\"it's\": \"don't\", \"n\": 1}\nEOF\necho done"),
    ("heredoc of Markdown", "cat > f.md <<'EOF'\n# Title\n\nDon't `run` this; it's text.\n- a | b && c\nEOF\necho done"),
    ("heredoc with an unclosed quote", "cat <<'EOF'\nit's open\nEOF\necho ok"),
    ("python with quotes and semicolons", "python3 - <<'PY'\nprint(\"a; b\"); x = 'it\\'s'\nPY\necho ok"),
    ("<< in the text", "cat <<'EOF'\nx << y and <<E in the text\nEOF\necho ok"),
    ("comment", "echo a # see <<E\necho b"),
    ("ansi", "echo $'don\\'t; ssh h'"),
    ("a case inside $( )", "X=\"$(case x in\nx) echo \"a; ssh b\";;\nesac)\""),
    ("a case behind then, inside $( )", "X=\"$(if true; then case x in\nx) echo \"a; ssh h\";;\nesac; fi)\""),
    ("a case behind do, inside $( )", "X=\"$(for i in 1; do case x in\nx) echo \"a; ssh h\";;\nesac; done)\""),
    ("a case behind !, inside $( )", "X=\"$(! case x in\nx) echo \"a; ssh h\";;\nesac)\""),
    ("a case behind {, inside $( )", "X=\"$({ case x in\nx) echo \"a; ssh h\";;\nesac; })\""),
    ("a case pattern on its own line", "case $x in\nssh) echo hi\n;;\nesac"),
    ("a case pattern after a |", "case $x in a|ssh) echo hi;; esac"),
    ("a case pattern in brackets", "case $x in\n  (ssh) echo hi;;\nesac"),
]
# the row each harmless block gives today (tools/summary, Live surface), as the report prints it: written out, not computed
ROW = "\U0001F7E8 1 hook command, local scripts only"
ROWS = {name: ROW for name, command in HARMLESS}
for red in ("${ } in quotes", "a case pattern on its own line", "a case pattern after a |"):   # red today and after: today's reading finds the ssh, and this change leaves that alone
    ROWS[red] = "\U0001F7E5 runs ssh (a remote shell)"
# what a shell runs: the second reading must find it
REAL = [
    ("must 2", "curl \\\n -s x", "curl"),
    ("must 3", "cat <<E 'a\nb'\nit's\nE\n" + Q3, "ssh"),
    ("must 4, a quote in a comment", "echo a # don't\n" + Q3, "ssh"),
    ("must 4, a backslash at a comment's end", "echo a # x \\\n" + Q3, "ssh"),
    ("must 4, a comment after a heredoc", "cat <<E\nx\nE\necho a # don't\n" + Q3, "ssh"),
    ("must 5, an unquoted word joins the lines", "cat <<E\nx \\\nE\nE\n" + Q3, "ssh"),
    ("must 5, a quoted word does not", "cat <<'E'\nx \\\nE\n" + Q3, "ssh"),
    ("must 6", "(( x = 1<<2 )); " + Q3, "ssh"),
    ("after a substitution", "X=\"$(cat <<'E'\nit's\nE\n)\"\n" + Q3, "ssh"),
    ("<<- strips leading tabs from its end line", "cat <<-E\n\tit's\n\tE\n" + Q3, "ssh"),
    ("after backticks with a heredoc", "X=`cat <<'E'\nit's\nE\n`\n" + Q3, "ssh"),
    ("after a ${ }", "echo \"${X:-a}\"\n" + Q3, "ssh"),
    ("after a <<<", "echo <<< 'it'\n" + Q3, "ssh"),
    ("after a << in quotes", "echo 'a <<E'\n" + Q3, "ssh"),
    ("an argument holding $( ) with an odd quote", "echo 'a\nb'; ssh h \"$(echo \"it's\")\"; echo c", "ssh"),
    ("an argument holding backticks with an odd quote", "echo 'a\nb'; ssh h `echo \"it's\"`; echo c", "ssh"),
    ("an argument holding a heredoc in $( )", "echo 'a\nb'; ssh h \"$(cat <<'E'\nit's\nE\n)\"; echo c", "ssh"),
    ("a value holding $( ) before the command", "echo 'a\nb'; X=$(echo \"it's\") ssh h", "ssh"),
    ("a path that starts with ${ }", "echo 'a\nb'; ${SB}/ssh h; echo 'c\nd'", "ssh"),
    ("a path that starts with $( )", "echo 'a\nb'; $(echo $SB)/ssh h; echo 'c\nd'", "ssh"),
    ("an escaped > before &", "echo 'a\nb' \\>& ssh h; echo 'c\nd'", "ssh"),
    ("an escaped > before |", "echo 'a\nb' \\>| ssh h; echo 'c\nd'", "ssh"),
    ("after a case block", "case x in\na) echo 'q\nr';;\nb) echo b;;\nesac\n" + Q3, "ssh"),
    ("after a case inside $( )", "X=\"$(case x in\nx) echo a;;\nesac)\"\n" + Q3, "ssh"),
    ("a NAME=value over lines", "A='x\ny' ssh h", "ssh"),
    ("env with a value over lines", "env A='x\ny' ssh h", "ssh"),
    ("an ANSI quote as the command", "$'ssh' h", "ssh"),
]

# the table's forms behind a shell keyword: (name, command with CMD where the program stands, run by a shell here). Each runs CMD once.
KEYWORD_FORMS = [
    ("if", "if CMD h; then true; fi"), ("then", "if true; then CMD h; fi"), ("elif", "if false; then true; elif CMD h; then true; fi"),
    ("else", "if false; then true; else CMD h; fi"), ("while", "while CMD h; do break; done"), ("until", "until CMD h; do break; done"),
    ("do", "for i in 1; do CMD h; done"), ("!", "! CMD h"), ("{", "{ CMD h; }"), ("function header", "f() { CMD h; }; f"),
    ("time", "time CMD h"), ("time -p", "time -p CMD h"), ("time --", "time -- CMD h"),
    ("two keywords, if !", "if ! CMD h; then true; fi"), ("two keywords, then {", "if true; then { CMD h; }; fi"),
    ("two keywords, { time -p", "{ time -p CMD h; }"), ("a keyword and NAME=value", "for i in 1; do FOO=1 CMD h; done"),
    ("two keywords and NAME=value", "if true; then ! FOO=1 CMD h; fi"),
]
# a word with an odd quote later in the piece, behind one keyword and behind two
ODD = ['ssh h "echo \\" \'x"', 'X="a \'b" ssh h', 'X=" \'" ssh h', 'ssh h -o"a \'b" c']
ODD_FORMS = [("if", "if CMD; then true; fi"), ("do", "for i in 1; do CMD; done"), ("!", "! CMD"), ("{", "{ CMD; }"), ("time -p", "time -p CMD"),
             ("then !", "if true; then ! CMD; fi"), ("if !", "if ! CMD; then true; fi"), ("{ time -p", "{ time -p CMD; }")]
ODD_ROWS = [(f"odd quote {i}, behind {name}", form.replace("CMD", cmd), "ssh") for i, cmd in enumerate(ODD) for name, form in ODD_FORMS]
KEYWORD_ROWS = [(f"{name}, {prog}", command.replace("CMD", prog), prog) for name, command in KEYWORD_FORMS for prog in ("ssh", "curl")]
# a keyword word as an argument, or in quotes, changes nothing; a wrapper is still a wrapper
KEYWORD_QUIET = [("then as an argument", "echo then ssh h"), ("do as an argument", "echo do curl x"), ("! as an argument", "echo ! ssh h"),
                 ("then in quotes", "echo \"then ssh h\""), ("do in single quotes", "echo 'do curl x'"), ("{ in quotes", "echo '{ ssh h; }'")]
NOT_FOUND = [("a wrapper", "sudo ssh h", "ssh"), ("coproc", "coproc ssh h", "ssh"), ("function NAME {", "function f { ssh h; }; f", "ssh"),
             ("time with another option", "time -v ssh h", "ssh")]

# 1. the table
for number, command, want in FOUND:
    words = tool.command_words(command)
    chk(f"row {number}: {want} is found", all(w in words for w in want), words)
    chk(f"row {number}: today's words come first, in order", words[:len(today(command))] == today(command), (words, today(command)))
for number, command, want in HELD:
    chk(f"row {number}: the words are those of the After column", tool.command_words(command) == want, tool.command_words(command))
KEYWORD_ROWS += ODD_ROWS
for name, command, prog in KEYWORD_ROWS:
    words = tool.command_words(command)
    chk(f"keyword forms, {name}: {prog} is found, after today's words", prog in words and words[:len(today(command))] == today(command) and words.count(prog) == 1, (words, today(command)))
for name, command in KEYWORD_QUIET:
    chk(f"keyword forms, {name}: the words are today's", tool.command_words(command) == today(command) == ["echo"], (tool.command_words(command), today(command)))
for name, command, prog in NOT_FOUND:
    chk(f"keyword forms, {name}: {prog} is not found", prog not in tool.command_words(command), tool.command_words(command))
chk("keyword forms: the first word is today's", all(tool.command_words(c)[:1] == today(c)[:1] for n, c, p in KEYWORD_ROWS), "")
chk("keyword forms: one keyword in a row of pieces adds the word once", tool.command_words("if ssh h; then ssh h; fi").count("ssh") == 1, tool.command_words("if ssh h; then ssh h; fi"))
# words a shell does not read as keywords, and keyword words in text: the words stay today's
KEYWORD_PLAIN = [("then in quotes, first", "\"then\" ssh h"), ("time escaped", "\\time ssh h"), ("{ in quotes", "'{' ssh h"),
                 ("then behind NAME=value", "A=1 then ssh h"), ("if behind env", "env if ssh h"),
                 ("quoted then, command unreadable", "\"then\" ssh h\necho $("), ("escaped time, command unreadable", "\\time ssh h\necho $("),
                 ("heredoc prose, command unreadable", "cat <<E\nif ssh is off, stop\nE\necho $("), ("a keyword in a command that cannot be read", "if ssh h; then true; fi; echo $("), ("if in a heredoc", "cat <<E\nif ssh is off, stop\nE"), ("time in quoted lines", "echo 'a\ntime curl takes\nb'"),
                 ("do in a heredoc", "cat <<E\ndo curl x\nE"), ("then in a quoted line", "echo 'a\nthen ssh h\nb'"),
                 ("time -p twice", "time -p -p ssh h"), ("time -- then -p", "time -- -p ssh h"), ("time --, then --", "time -- -- ssh h"), ("time -p after --", "time -- -p -p ssh h")]
# a time program, where one is installed, runs these: a wrapper, not searched, so only their words are checked
KEYWORD_WRAPPED = [("time escaped", "\\time ssh h"), ("time behind NAME=value", "A=1 time ssh h"), ("time behind env", "env time ssh h")]
for name, command in KEYWORD_WRAPPED:
    chk(f"keyword forms, {name}: the words are today's", tool.command_words(command) == today(command), (tool.command_words(command), today(command)))
LITERAL = {"time in quoted lines": ["time", "echo"], "then in a quoted line": ["then", "echo"]}   # the second reading adds echo, as it does on the base; no ssh or curl
for name, command in KEYWORD_PLAIN:
    want = LITERAL.get(name, today(command))
    chk(f"keyword forms, {name}: the words are today's", tool.command_words(command) == want, (tool.command_words(command), want))
# 2. harmless blocks add nothing
for name, command in HARMLESS:
    added = tool.command_words(command)[len(today(command)):]
    chk(f"harmless, {name}: no word is added but a plain first word", set(added) <= {"echo", "git", "cat", "python3", "esac"}, added)
for name, command, word in REAL:
    chk(f"{name}: {word} is found", word in tool.command_words(command), tool.command_words(command))
# 3. text the second reading cannot follow adds nothing
for name, command in (("an unclosed quote", "echo 'a\nb; ssh h"), ("an unclosed heredoc", "cat <<E\nx\nssh h"), ("an unclosed $(", "echo $(ssh h"),
                      ("a ' in a quoted ${ }", "echo \"${X:-it's}\n; ssh h\"")):
    chk(f"unreadable, {name}: no word is added", tool.command_words(command) == today(command), tool.command_words(command))
# 4. the MCP first word is the first word of the whole list: today's, or the second reading's where today finds none
chk("the first word, where today's reading finds none", tool.command_words("X='a\nb' ssh h")[:1] == ["ssh"] and today("X='a\nb' ssh h") == [], (tool.command_words("X='a\nb' ssh h"), today("X='a\nb' ssh h")))
# order and superset, for every command above: today's list first, item for item; the rest has no repeat and nothing already there
for name, command in [(n, c) for n, c, *_ in FOUND + HELD + REAL] + HARMLESS:
    words, before = tool.command_words(command), today(command)
    rest = words[len(before):]
    chk(f"order, {name}: today's words first, then new ones once each", words[:len(before)] == before and len(set(rest)) == len(rest) and not set(rest) & set(before), (words, before))
chk("a command that is itself a $( ) gains no word", "ssh" not in tool.command_words("echo 'a\nb'; $(ssh h) x; echo 'c\nd'") and not any(getattr(part1, "FOLLOWED", "\x01") in w for w in tool.command_words("echo 'a\nb'; $(ssh h) x; echo 'c\nd'")), tool.command_words("echo 'a\nb'; $(ssh h) x; echo 'c\nd'"))
# 5. long input stays fast
import time
for unit in ("'", "\"", "$(", "${", "`", "$((", "$'", "\"$(", "<<E\n", "<<E ", "\\\n", "((", ";", "<<E\nE\n"):
    command = unit * (200_000 // len(unit))
    t0 = time.time()
    try:
        part1.shell_pieces(command)
        answered = True
    except Exception as e:   # no RecursionError or other error may reach the report
        answered = repr(e)
    chk(f"200,000 characters of {unit!r}: answered, in under a second", answered is True and time.time() - t0 < 1.0, (answered, time.time() - t0))

# 6. the whole report: the Live surface row of each harmless block is the one written in ROWS
import json, re
SUMMARY = os.path.join(HERE, "summary")
FIXTURE = os.path.join(HERE, "fixtures", "summary", "hook-local.dossier.json")


def live_row(command):
    d = json.load(open(FIXTURE))
    next(iter(d["target"]["hooks"]["events"].values()))[0]["command"] = command
    f = tempfile.NamedTemporaryFile("w", suffix=".dossier.json", delete=False)
    json.dump(d, f)
    f.close()
    try:
        out = subprocess.run([sys.executable, SUMMARY, f.name], capture_output=True, text=True).stdout
    finally:
        os.unlink(f.name)
    m = re.search(r"^\| (\S+) \| Live surface \| (.*) \|$", out, re.M)
    return m and f"{m.group(1)} {m.group(2)}"


for name, command in HARMLESS:
    chk(f"harmless, {name}: the Live surface row is the one it gave before", live_row(command) == ROWS[name], live_row(command))
for name, command, word in REAL:
    if name.startswith(("an argument holding", "a value holding", "an escaped")):
        chk(f"{name}: Live surface is red and names ssh", (live_row(command) or "").startswith("\U0001F7E5") and "ssh" in (live_row(command) or ""), live_row(command))
chk("row 1: Live surface is red and names ssh", (live_row(Q3) or "").startswith("\U0001F7E5") and "ssh" in (live_row(Q3) or ""), live_row(Q3))
chk("row 2: Live surface is orange, for the network", (live_row("curl \\\n -s x") or "").startswith("\U0001F7E7"), live_row("curl \\\n -s x"))
for name, command, prog in KEYWORD_ROWS:
    want = "\U0001F7E5" if prog == "ssh" else "\U0001F7E7"
    chk(f"keyword forms, {name}: Live surface has the colour {prog} has alone", (live_row(command) or "").startswith(want), live_row(command))
for name, command in KEYWORD_PLAIN:
    chk(f"keyword forms, {name}: Live surface is the row it gave before", live_row(command) == ROW, live_row(command))
for name, command in KEYWORD_QUIET:
    chk(f"keyword forms, {name}: Live surface is the row echo has alone", live_row(command) == live_row("echo a"), live_row(command))
footer = subprocess.run([sys.executable, SUMMARY, FIXTURE], capture_output=True, text=True).stdout
found = re.search(r"The scan does not search[^.]*\.", footer)
not_searched = found.group(0) if found else ""
chk("the footer has its list of what is not searched", bool(found), footer[-300:])
chk("the footer names the keywords whose command is judged, and where it is not", all(w in footer for w in ("if, then, elif, else, while, until, do, time", "not judged in it")), "")
chk("the footer's list of what is not searched holds coproc and function bodies", "coproc" in not_searched and "function" in not_searched, not_searched)
chk("the footer's list holds no ( ), { } or ! of its own", not any(w in not_searched for w in ("xargs, ( )", ", { },", ", !,")), not_searched)
chk("the footer names quoted text over lines and heredocs as read, and what is not", all(w in footer for w in ("quoted text over lines", "heredocs", "read line by line")), "")
chk("the docstring names them too", all(w in " ".join((tool.command_words.__doc__ or "").split()) for w in ("quoted text over lines", "heredoc", "line by line")), "")

# 7. the same shapes in the shells on this host, with stand-ins for ssh and curl
SHELLS = {name: shutil.which(name) for name in ("sh", "bash", "dash", "zsh")}
for name, path in SHELLS.items():
    print(f"shell {name}: " + (path if path else "not on this host, skipped"))
chk("a run with no bash and no dash proves nothing", bool(SHELLS["bash"] or SHELLS["dash"]), SHELLS)
BIN = tempfile.mkdtemp()
import atexit
atexit.register(shutil.rmtree, BIN, True)   # also when a step below raises
for program in ("ssh", "curl"):
    open(os.path.join(BIN, program), "w").write('#!/bin/sh\necho RAN-%s >> "$LOG"\n' % program)
    os.chmod(os.path.join(BIN, program), 0o755)
for program in ("git", "python3"):   # do nothing
    open(os.path.join(BIN, program), "w").write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(BIN, program), 0o755)
for program in ("cat", "env"):
    if shutil.which(program):
        os.symlink(shutil.which(program), os.path.join(BIN, program))


def bash_major(path):
    r = subprocess.run([path, "-c", "echo ${BASH_VERSION%%.*}"], capture_output=True, text=True)
    return int(r.stdout.strip() or 99)


# a bash older than 4 (the Mac's /bin/sh) reads a ) in a case inside $( ) as the end of the $( ), and runs what follows: the shape is left out for it
OLD_BASH = {name for name, path in SHELLS.items() if path and bash_major(path) < 4}
for name in sorted(OLD_BASH):
    print(f"shell {name} is a bash older than 4: left out for a case inside $( ), which it runs")
# every harmless row with a case inside $( ): a new row of that shape is added here too
CASE_IN_SUBST = {"a case inside $( )", "a case behind then, inside $( )", "a case behind do, inside $( )", "a case behind !, inside $( )",
                 "a case behind {, inside $( )"}
COUNTER = iter(range(10**9))


def ran(command, leave_out=()):
    """The stand-ins that some shell on this host ran for COMMAND: only the stand-ins on PATH, stdin closed, a folder of its own, the whole process group stopped at 5 seconds."""
    got = set()
    work = os.path.join(BIN, "w%d" % next(COUNTER))
    os.mkdir(work)
    log = os.path.join(work, "log")
    for name, path in SHELLS.items():
        if not path or name in leave_out:
            continue
        open(log, "w").close()
        proc = subprocess.Popen([path] + (["-f"] if name == "zsh" else []) + ["-c", command], cwd=work, env={"PATH": BIN, "LOG": log, "SB": BIN},
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, 9)   # also what a shell left running in the background
        except ProcessLookupError:
            pass
        proc.wait()
        got |= {line.replace("RAN-", "") for line in open(log).read().split()}
    return got


from concurrent.futures import ThreadPoolExecutor
try:
    with ThreadPoolExecutor(4) as pool:
        for (name, command), got in zip(HARMLESS, pool.map(lambda nc: ran(nc[1], OLD_BASH if nc[0] in CASE_IN_SUBST else ()), HARMLESS)):
            chk(f"harmless, {name}: no shell here runs ssh or curl", not got, got)
        for (number, command, want), got in zip(FOUND, pool.map(ran, [c for n, c, w in FOUND])):
            chk(f"row {number}: a shell here runs {want}", all(w in got for w in want), got)
        for (name, command, word), got in zip(REAL, pool.map(ran, [c for n, c, w in REAL])):
            chk(f"{name}: a shell here runs {word}", word in got, got)
        for (name, command), got in zip(KEYWORD_PLAIN, pool.map(ran, [c for n, c in KEYWORD_PLAIN])):
            chk(f"keyword forms, {name}: no shell here runs ssh or curl", not got, got)
        for (name, command, prog), got in zip(KEYWORD_ROWS, pool.map(ran, [c for n, c, p in KEYWORD_ROWS])):
            chk(f"keyword forms, {name}: a shell here runs {prog}", prog in got, got)
        # 8. seeded random commands, built from whole pieces in random order (and some broken ones). None loses or moves a word of today's reading; a new ssh or
        # curl is one some shell here runs; and at least 40 of them are commands a shell runs that today's reading misses and the new one finds
        WHOLE = ["echo 'a\nb'", "echo \"a\nb\"", "cat <<E\nx\nE\n", "cat <<'E'\nit's\nE\n", "cat <<-E\n\tit's\n\tE\n", "echo \"$(echo 'x; y')\"", "X=`echo a`", "X=\"`cat <<'E'\nit's\nE\n`\"",
                 "echo ${X:-a}", "echo ${X:-b}", "echo $((1+2))", "echo $'a\\'b'", "echo a # don't\n", "echo a # x \\\n", "echo 'a <<E'", "echo <<< 'it'",
                 "X=\"$(case x in\nx) echo a;;\nesac)\"", "case x in\nssh) echo hi\n;;\nesac", "X=\"$(if true; then case x in\nx) echo a;;\nesac; fi)\"", "X=\"$(for i in 1; do case x in\nx) echo a;;\nesac; done)\"", "(( 1<<2 ))", "if true; then true; fi", "for i in 1; do true; done", "{ true; }", "time true", "cat <<E\nthen ssh h\nE\n", "cat <<E\nif curl x, stop\nE\n", "echo 'a\ndo ssh b\nc'", "echo 'time curl takes'", "if true; then ssh h; fi", "for i in 1; do curl u; done", "{ ssh h; }", "time curl u",
                 "if ssh h \"echo \\\" 'x\"; then true; fi", "for i in 1; do X=\"a 'b\" curl u; done", "{ ssh h -o\"a 'b\" c; }", "! X=\" '\" ssh h", "time -p curl u \"it's\"", "echo a \\\n b", "echo 'c\nd'", "true"]
        PROSE_KEYWORD = ["cat <<E\nthen ssh h\nE\n", "cat <<E\nif curl x, stop\nE\n", "echo 'a\ndo ssh b\nc'", "echo 'time curl takes'"]
        BROKEN = ["'", "\"", "$(", "<<E\n", "`", "${", "$'"]
        JOIN = ["; ", "\n", " && ", "; ", "\n"]
        commands = []
        for seed in range(400):
            rnd = random.Random(seed)
            pieces = [rnd.choice(WHOLE) for _ in range(rnd.randint(2, 6))]
            broken = rnd.random() < 0.15 and not any(p in pieces for p in PROSE_KEYWORD)   # a stray quote would turn prose that starts with a keyword into code a shell refuses as a syntax error, on the base too
            if broken:
                pieces.insert(rnd.randrange(len(pieces) + 1), rnd.choice(BROKEN))
            pieces.insert(rnd.randrange(1, len(pieces) + 1), rnd.choice(["ssh h", "curl u", "ssh h \"$(echo \"it's\")\"", "ssh h `echo \"it's\"`", "echo 'a\nb'; ssh h; echo 'c\nd'"]))
            command = ""
            for piece in pieces:
                command += piece if command.endswith("\n") or not command else rnd.choice(JOIN) + piece
            commands.append(command)
        lost, false_new, gained, missed = [], [], 0, 0
        for command, got in zip(commands, pool.map(ran, commands)):
            words, before = tool.command_words(command), today(command)
            if words[:len(before)] != before:
                lost.append(command)
                continue
            new = {w for w in words[len(before):] if w in ("ssh", "curl")}
            if new - got:
                false_new.append(command)
            gained += bool(new & got)
            missed += bool(got - set(words))
        for command in false_new:
            print("new word no shell here runs:", repr(command))
        print(f"random: {gained} commands that a shell runs and only the second reading finds; {missed} that a shell runs and neither finds")
        chk(f"random, {len(commands)} commands from seeds 0 to 399: none loses or moves a word of today's reading", not lost, [repr(c) for c in lost[:3]])
        chk(f"random, {len(commands)} commands: no ssh or curl is new that no shell here runs", not false_new, [repr(c) for c in false_new[:3]])
        chk("random: at least 40 commands are run by a shell, missed today and found now", gained >= 40, gained)
finally:
    shutil.rmtree(BIN)

print(f"{checks - fail}/{checks} checks passed")
sys.exit(1 if fail else 0)
