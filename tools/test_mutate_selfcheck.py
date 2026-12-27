#!/usr/bin/env python3
"""tools/mutate-selfcheck credits a crash to the case that was running.

    python3 tools/test_mutate_selfcheck.py
"""
import importlib.machinery, importlib.util, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("mutate_selfcheck", os.path.join(HERE, "mutate-selfcheck"))
spec = importlib.util.spec_from_loader("mutate_selfcheck", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

fails = 0
def chk(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"  {'ok' if ok else 'FAIL'}  {name}" + ("" if ok else f": got {got!r}, want {want!r}"))

base = subprocess.run([sys.executable, os.path.join(m.SKILL, "selfcheck.py")], capture_output=True, text=True)
order = m.OK_RE.findall(base.stdout)
m.ORDER[:] = order

# pure helper: the case after the last one printed; none printed means the first
chk("crash after two cases", m.crashed_case("  ok   a: x\n  FAIL b: y\n", ["a", "b", "c"]), "c")
chk("crash before any case", m.crashed_case("-- header --\n", ["a", "b"]), "a")
chk("crash in the last case", m.crashed_case("  ok   a: x\n  ok   b: y\n", ["a", "b"]), None)

# end to end: classifiable_items raising crashes the loop-driven first section; the credit goes to
# its first case, not to a later literal chk(...) call
src = open(os.path.join(m.SKILL, "inventory.py")).read()
boom = src + "\n\ndef _boom(*a, **k):\n    raise RuntimeError('mutant')\n\n\nclassifiable_items = _boom\n"
_, code, failed, crash = m.run_one(("crash in a loop case", boom))
chk("a crash inside a loop case is credited to that case", (crash, failed), (True, [order[0]]))

# several modules: a snippet is found in whichever inventory*.py holds it (exactly once across them), the mutant is written
# to that file, and the generic mutants cover every inventory*.py. A scratch skill folder with a stub selfcheck keeps it fast.
import shutil, tempfile
scratch = tempfile.mkdtemp(prefix="msc-")
try:
    def write(name, text):
        with open(os.path.join(scratch, name), "w") as f:
            f.write(text)
    write("inventory.py", "from inventory_core import keep\nTOP = 1\n")
    write("inventory_core.py", "def keep(x):\n    if x:\n        return 'MUTANT-ME'\n    return None\n")
    write("selfcheck.py", "import os, sys\nhere = os.path.dirname(os.path.abspath(__file__))\n"
          "core = open(os.path.join(here, 'inventory_core.py')).read()\n"
          "top = open(os.path.join(here, 'inventory.py')).read()\n"
          "bad = ('BROKEN' in core) or ('GONE' in top)\n"
          "print('  ' + ('FAIL' if 'BROKEN' in core else 'ok  ') + ' guarded case: x')\n"
          "print('  ' + ('FAIL' if 'GONE' in top else 'ok  ') + ' top case: y')\nsys.exit(1 if bad else 0)\n")
    real_skill, m.SKILL = m.SKILL, scratch
    try:
        files = m.apply_snippets(scratch, [("'MUTANT-ME'", "'BROKEN'")])
        chk("a snippet that lives in inventory_core.py is found there and only that file is rewritten", sorted(files), ["inventory_core.py"])
        _, code, failed, crash = m.run_one(("core snippet", files))
        chk("run_one writes the mutant to the file that holds the snippet, so the case fails", (failed, crash), (["guarded case"], False))
        def exits(subs):
            try:
                m.apply_snippets(scratch, subs)
            except SystemExit as e:
                return str(e.code)
            return ""
        chk("a snippet that occurs in no module stops the run, naming it", "NOPE" in exits([("NOPE", "x")]), True)
        write("inventory.py", "from inventory_core import keep\nTOP = 1\nSECOND = 'ALSO-ME'\n")
        two = m.apply_snippets(scratch, [("'MUTANT-ME'", "'BROKEN'"), ("'ALSO-ME'", "'GONE'")])
        chk("two snippets, one in each module (as the NO .claude/ case has): both files come back, each with its own edit",
            (sorted(two), "'BROKEN'" in two.get("inventory_core.py", ""), "'GONE'" in two.get("inventory.py", ""), "'MUTANT-ME'" in two.get("inventory.py", "")), (["inventory.py", "inventory_core.py"], True, True, False))
        _, code2, failed2, crash2 = m.run_one(("two files", two))
        chk("run_one writes both files of a two-module case: the case that reads each file fails", (sorted(failed2), crash2), (["guarded case", "top case"], False))
        write("inventory.py", "from inventory_core import keep\nTOP = 'MUTANT-ME'\n")
        chk("a snippet that occurs once in each of two modules stops the run: it must occur once across them", "2 times" in exits([("'MUTANT-ME'", "'BROKEN'")]), True)
        write("inventory.py", "from inventory_core import keep\nTOP = 1\n")
        descs = [d for d, _ in m.all_mutants(scratch)]
        chk("generic mutants are made for inventory_core.py too, named by file", any(d.startswith("inventory_core.py ") for d in descs), True)
    finally:
        m.SKILL = real_skill
finally:
    shutil.rmtree(scratch, ignore_errors=True)
# temp folders: selfcheck.py removes every folder it makes, and a mutant's child makes its own inside the mutant's folder
real_env = os.environ.get("TMPDIR")
try:
    empty = tempfile.mkdtemp(prefix="msc-empty-")
    r = subprocess.run([sys.executable, os.path.join(m.SKILL, "selfcheck.py")], capture_output=True, text=True,
                       env=dict(os.environ, TMPDIR=empty))
    chk("selfcheck.py leaves nothing in its TMPDIR when it ends", (r.returncode, sorted(os.listdir(empty))), (0, []))
    shutil.rmtree(empty, ignore_errors=True)
    leaky = tempfile.mkdtemp(prefix="msc-leaky-")
    stub = tempfile.mkdtemp(prefix="msc-stub-")
    with open(os.path.join(stub, "inventory.py"), "w") as f:
        f.write("X = 1\n")
    with open(os.path.join(stub, "selfcheck.py"), "w") as f:
        f.write("import tempfile\ntempfile.mkdtemp()\nprint('  ok   leaves a folder: x')\n")
    real_skill, m.SKILL = m.SKILL, stub
    os.environ["TMPDIR"] = leaky
    tempfile.tempdir = None
    try:
        m.run_one(("leaky child", "X = 2\n"))
    finally:
        m.SKILL = real_skill
    chk("a mutant's child makes its temp folders inside the mutant's own folder, which run_one deletes", sorted(os.listdir(leaky)), [])
    shutil.rmtree(leaky, ignore_errors=True)
    shutil.rmtree(stub, ignore_errors=True)
finally:
    if real_env is None:
        os.environ.pop("TMPDIR", None)
    else:
        os.environ["TMPDIR"] = real_env
    tempfile.tempdir = None
# ended early: a run stopped by SIGTERM, a failing run and a normal run leave nothing in TMPDIR, and the tool keeps all its
# folders in one of its own while it runs. A stub skill folder keeps it fast; its selfcheck sleeps when the inventory is mutated.
import signal, time
def stub_skill(selfcheck_body):
    d = tempfile.mkdtemp(prefix="msc-stub-")
    with open(os.path.join(d, "inventory.py"), "w") as f:
        f.write("if X:\n    pass\n")
    with open(os.path.join(d, "selfcheck.py"), "w") as f:
        f.write(selfcheck_body)
    return d
STUB = ("import sys, os, tempfile, signal, time\ntempfile.mkdtemp()\n"
        "print('  ok   a case: x')\n"
        "src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'inventory.py')).read()\n"
        "if '(False)' in src or '(True)' in src:\n    time.sleep(60)\n")
HARNESS = ("import importlib.machinery, importlib.util, sys\n"
           "l = importlib.machinery.SourceFileLoader('m', sys.argv[1]); s = importlib.util.spec_from_loader('m', l)\n"
           "m = importlib.util.module_from_spec(s); l.exec_module(m); m.SKILL = sys.argv[2]; sys.argv[1:] = sys.argv[3:]; m.main()\n")
def start(skill, tmp, *args):
    return subprocess.Popen([sys.executable, "-c", HARNESS, os.path.join(HERE, "mutate-selfcheck"), skill, *args],
                            env=dict(os.environ, TMPDIR=tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
def wait_for(pred, secs=30):
    end = time.time() + secs
    while time.time() < end and not pred():
        time.sleep(0.1)
    return pred()
for name, body, args in (("a normal run", STUB.replace("time.sleep(60)", "pass"), ["--jobs", "1"]),
                         ("a run whose unmutated selfcheck fails", STUB + "sys.exit(1)\n", ["--jobs", "1"])):
    stub, tmp = stub_skill(body), tempfile.mkdtemp(prefix="msc-tmp-")
    p = start(stub, tmp, *args)
    p.communicate(timeout=60)
    chk(f"{name} leaves nothing in TMPDIR", sorted(os.listdir(tmp)), [])
    shutil.rmtree(stub, ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
stub, tmp = stub_skill(STUB), tempfile.mkdtemp(prefix="msc-tmp-")
p = start(stub, tmp, "--jobs", "1")
seen = wait_for(lambda: any(os.path.isdir(os.path.join(tmp, e, d)) for e in os.listdir(tmp) for d in os.listdir(os.path.join(tmp, e)) if d.startswith("mut-")) if os.listdir(tmp) else False)
chk("while it runs, everything it makes sits in one folder of its own in TMPDIR", (seen, [e.startswith("msc-run-") for e in os.listdir(tmp)]), (True, [True]))
p.send_signal(signal.SIGTERM)   # one mutant is running, one is queued
try:
    p.communicate(timeout=20)
    ended = True
except subprocess.TimeoutExpired:
    p.kill()
    p.communicate()
    ended = False
chk("a run stopped by SIGTERM ends within 20 seconds and leaves nothing in TMPDIR", (ended, sorted(os.listdir(tmp))), (True, []))
shutil.rmtree(stub, ignore_errors=True)
shutil.rmtree(tmp, ignore_errors=True)
# selfcheck.py itself, stopped by SIGTERM, removes the folders it made
empty = tempfile.mkdtemp(prefix="msc-empty-")
p = subprocess.Popen([sys.executable, os.path.join(m.SKILL, "selfcheck.py")], env=dict(os.environ, TMPDIR=empty),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_for(lambda: os.listdir(empty), 60)
p.send_signal(signal.SIGTERM)
try:
    p.wait(timeout=30)
except subprocess.TimeoutExpired:
    p.kill()
    p.wait()
chk("selfcheck.py stopped by SIGTERM leaves nothing in its TMPDIR", sorted(os.listdir(empty)), [])
shutil.rmtree(empty, ignore_errors=True)
# the same stop while a child scan holds its temp folder: subprocess.run kills the child with SIGKILL, so it cannot remove the
# folder itself. The scratch sitecustomize.py, loaded by every child, makes the child sit in its folder until it is killed.
hold, empty = tempfile.mkdtemp(prefix="msc-hold-"), tempfile.mkdtemp(prefix="msc-empty-")
with open(os.path.join(hold, "sitecustomize.py"), "w") as f:
    f.write("import tempfile, time\n_init = tempfile.TemporaryDirectory.__init__\n"
            "def _held(self, *a, **k):\n    _init(self, *a, **k)\n    time.sleep(120)\n"
            "tempfile.TemporaryDirectory.__init__ = _held\n")
path = os.pathsep.join(x for x in (hold, os.environ.get("PYTHONPATH")) if x)
p = subprocess.Popen([sys.executable, os.path.join(m.SKILL, "selfcheck.py")], env=dict(os.environ, TMPDIR=empty, PYTHONPATH=path),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
held = wait_for(lambda: any(d.startswith("neckbeard-") for _, dirs, _ in os.walk(empty) for d in dirs), 90)
p.send_signal(signal.SIGTERM)
try:
    p.wait(timeout=30)
except subprocess.TimeoutExpired:
    p.kill()
    p.wait()
chk("selfcheck.py stopped while a child scan holds its temp folder leaves nothing in its TMPDIR", (held, sorted(os.listdir(empty))), (True, []))
shutil.rmtree(hold, ignore_errors=True)
shutil.rmtree(empty, ignore_errors=True)

# targeted() reads TARGETED: every row must still apply to the real skill folder, and the table must not be empty.
bad_rows = []
for case, subs in getattr(m, "TARGETED", []):
    try:
        m.apply_snippets(m.SKILL, subs, case)
    except BaseException as e:
        bad_rows.append((case, str(e)[:80]))
chk("TARGETED is not empty", len(getattr(m, "TARGETED", [])) > 0, True)
names = [case for case, _ in getattr(m, "TARGETED", [])]
chk("TARGETED has a row for the no-frontmatter case and one for the copied-folder case",
    [c for c in ("a file with no frontmatter has no errors",
                 "a copied skill folder finds none, though unrelated tools sit two folders above it") if c not in names], [])
chk("every TARGETED row applies to the skill folder", bad_rows, [])

sys.exit(1 if fails else 0)
