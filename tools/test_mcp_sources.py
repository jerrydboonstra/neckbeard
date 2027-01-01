#!/usr/bin/env python3
"""A plugin's MCP servers come from .mcp.json and from plugin.json together; the manifest's wins for one name.

Runs inventory.py as a command on plugins built in temporary folders, with HOME, CLAUDE_CONFIG_DIR and --project-dir on one
empty folder. The live cases start tools/fixtures/mcp-live/server.py, which logs what it is asked."""
import atexit, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "skills" / "neckbeard" / "inventory.py"
PART1 = ROOT / "tools" / "part1"
SERVER = ROOT / "tools" / "fixtures" / "mcp-live" / "server.py"
TEMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in TEMPS])
failures = []


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  got {str(got)[:600]}"))
    if not ok:
        failures.append(name)


def tmpdir():
    d = tempfile.mkdtemp(prefix="mcp-sources-")
    TEMPS.append(d)
    return Path(d)


EMPTY = str(tmpdir())


def srv(mode="normal"):
    return {"command": sys.executable, "args": ["server.py"], "env": {"MODE": mode}}


def plugin(manifest=None, dot=None):
    """MANIFEST: the value of mcpServers (None: no key), or a str starting 'raw:' for the whole file. DOT: .mcp.json's
    object, or a str for its text."""
    d = tmpdir()
    shutil.copy(SERVER, d / "server.py")
    (d / ".claude-plugin").mkdir()
    if isinstance(manifest, str) and manifest.startswith("raw:"):
        text = manifest[4:]
    else:
        text = json.dumps({"name": "p", **({} if manifest is None else {"mcpServers": manifest})})
    (d / ".claude-plugin" / "plugin.json").write_text(text)
    if dot is not None:
        (d / ".mcp.json").write_text(dot if isinstance(dot, str) else json.dumps(dot))
    return d


def run(target, *extra):
    env = {"PATH": os.environ["PATH"], "HOME": EMPTY, "CLAUDE_CONFIG_DIR": EMPTY}
    r = subprocess.run([sys.executable, str(INVENTORY), str(target), "--project-dir", EMPTY, *extra],
                       env=env, capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else {"_error": r.stderr[-400:]}


def block(d):
    return (d.get("target") or {}).get("mcp_servers") or {}


def listed(d):
    return sorted((s.get("name"), s.get("file"), (s.get("args") or [None])[0]) for s in block(d).get("servers") or [])


def names(d):
    return sorted(s.get("name") for s in block(d).get("servers") or [])


def state(d):
    return ((d.get("target") or {}).get("read_status") or {}).get("mcp_servers") or {}


def starts(d, prefix):
    return any(n.startswith(prefix) for n in state(d).get("notes") or [])


def live(d, name):
    for s in block(d).get("servers") or []:
        if s.get("name") == name:
            got = s.get("live") or {}
            return got.get("status"), got.get("declaration_source")
    return None


def report(d):
    p = tmpdir() / "d.json"
    p.write_text(json.dumps(d))
    return subprocess.run([sys.executable, str(PART1), str(p)], capture_output=True, text=True).stdout


def cmd(arg):
    return {"command": "node", "args": [arg]}


# ---- 1. both places
t = plugin({"m": cmd("m.js"), "both": cmd("manifest.js")}, {"mcpServers": {"d": cmd("d.js"), "both": cmd("dot.js")}})
d = run(t)
check("1. both places: every server once, each with its file; one name in both is the manifest's", listed(d),
      [("both", "plugin.json", "manifest.js"), ("d", ".mcp.json", "d.js"), ("m", "plugin.json", "m.js")])
check("1. both places: the count, the source and the read state",
      (block(d).get("count"), block(d).get("source"), state(d).get("state")), (3, ".mcp.json, plugin.json", "read"))
check("1. both places: the report names each server's file", "(in .mcp.json)" in report(d))
t = plugin({"m": cmd("m.js")}, {"top": cmd("top.js")})
d = run(t)
check("1. servers at the top of .mcp.json count beside the manifest's, with today's ambiguity note",
      (names(d), bool(block(d).get("ambiguity"))), (["m", "top"], True))

# ---- 2. --live-mcp takes the same list
t = plugin({"both": srv()}, {"mcpServers": {"d": srv(), "both": srv("hanging")}})
check("2. --live-mcp runs a server that is only in .mcp.json", live(run(t, "--live-mcp", "d"), "d"), ("ok", ".mcp.json"))
check("2. --live-mcp runs the manifest's server for a name in both", live(run(t, "--live-mcp", "both"), "both"), ("ok", "plugin.json"))

# ---- 3. one place bad, the other still listed
BAD_DOT = {"not JSON": "{", "an array": "[1]", "mcpServers a list": {"mcpServers": [1]}}
for label, dot in BAD_DOT.items():
    d = run(plugin({"m": cmd("m.js")}, dot))
    check(f"3. .mcp.json {label}: the manifest's servers, partly read, .mcp.json named",
          (names(d), state(d).get("state"), starts(d, ".mcp.json")), (["m"], "partial", True))
t = plugin({"m": cmd("m.js")})
outside = tmpdir() / "o.json"
outside.write_text(json.dumps({"mcpServers": {"out": cmd("o.js")}}))
(t / ".mcp.json").symlink_to(outside)
d = run(t)
check("3. .mcp.json leaves the plugin: the manifest's servers, partly read, not read",
      (names(d), state(d).get("state"), starts(d, ".mcp.json: resolves outside")), (["m"], "partial", True))
for label, manifest in {"a number": 7, "a list": ["./s.json"], "a path": "./s.json"}.items():
    d = run(plugin(manifest, {"mcpServers": {"d": cmd("d.js")}}))
    check(f"3. the manifest's mcpServers is {label}: .mcp.json's servers, partly read, plugin.json named",
          (names(d), state(d).get("state"), starts(d, "plugin.json")), (["d"], "partial", True))
d = run(plugin(["./s.json"], {"mcpServers": {"d": cmd("d.js")}}))
check("4. a list is said to be not followed", any("not followed" in n for n in state(d).get("notes") or []), True)
d = run(plugin({"m": 7}, {"mcpServers": {"d": cmd("d.js")}}))
check("3. a server entry that is not an object is noted under its own file",
      (names(d), starts(d, "plugin.json: server 'm'")), (["d", "m"], True))

# ---- 4. a path or a list is not followed, .mcp.json is read and can run
t = plugin("./servers.json", {"mcpServers": {"d": srv()}})
check("4. --live-mcp runs a .mcp.json server beside a manifest path", live(run(t, "--live-mcp", "d"), "d"), ("ok", ".mcp.json"))
d = run(plugin("./.mcp.json", {"mcpServers": {"d": cmd("d.js")}}))
check("4. a manifest path naming .mcp.json: listed once, read in full", (names(d), state(d).get("state")), (["d"], "read"))
t = plugin("raw:{", {"mcpServers": {"d": srv()}})
d = run(t, "--live-mcp", "d")
check("4. --live-mcp runs nothing when plugin.json cannot be read", (t / "started.log").exists(), False)

for label, manifest, cause in (("a number", 7, "target-fault"), ("zero", 0, "target-fault"), ("false", False, "target-fault"),
                               ("an empty list", [], "tool-limit")):
    d = run(plugin(manifest, {"mcpServers": {"d": cmd("d.js")}}))
    st = (d.get("target") or {}).get("read_status", {}).get("mcp_servers") or {}
    check(f"3. the manifest's mcpServers is {label}: partly read, cause {cause}",
          (st.get("state"), st.get("causes")), ("partial", [cause]))

# ---- 6. the reviewer's cases
def said(d, *parts):
    return any(all(x in n for x in parts) for n in state(d).get("notes") or [])


def ran(t, d, name):
    """(a server process started, the causes of the live notes that name NAME)."""
    st = state(d)
    return (t / "started.log").exists(), [c for n, c in zip(st.get("notes") or [], st.get("causes") or []) if repr(name) in n]


for label in ("a dangling link", "a folder"):
    t = plugin(None, {"mcpServers": {"d": srv()}})
    mf = t / ".claude-plugin" / "plugin.json"
    mf.unlink()
    mf.symlink_to(t / "gone") if label == "a dangling link" else mf.mkdir()
    d = run(t, "--live-mcp", "d")
    check(f"6. --live-mcp runs nothing when plugin.json is {label}", ran(t, d, "d"), (False, ["target-fault"]))
    check(f"6. ... and says it could not read plugin.json ({label})", said(d, "'d'", "plugin.json could not be read"), True)
t = plugin(None, {"mcpServers": {"d": srv()}})
(t / ".claude-plugin" / "plugin.json").unlink()
(t / ".claude-plugin" / "plugin.json").mkdir()
(t / "plugin.json").write_text(json.dumps({"name": "second"}))
check("6. a readable second manifest still counts for --live-mcp", live(run(t, "--live-mcp", "d"), "d"), ("ok", ".mcp.json"))

t = plugin({"both": 7}, {"mcpServers": {"both": srv()}})
d = run(t, "--live-mcp", "both")
check("6. a name in both whose manifest entry is not an object: the manifest's is listed",
      (listed(d), starts(d, "plugin.json: server 'both'")), ([("both", "plugin.json", None)], True))
check("6. ... and --live-mcp refuses it", ran(t, d, "both")[0], False)

t = plugin("./servers.json", {"mcpServers": {"d": srv()}})
d = run(t, "--live-mcp", "x")
check("6. a name not found beside a manifest path: the refusal names the path, tool-limit",
      (said(d, "'x'", "not followed"), ran(t, d, "x")), (True, (False, ["tool-limit"])))
outside = tmpdir() / "o.json"
outside.write_text(json.dumps({"mcpServers": {"out": srv()}}))
t = plugin({"m": srv()})
(t / ".mcp.json").symlink_to(outside)
d = run(t, "--live-mcp", "out")
check("6. a name not found with .mcp.json outside: the refusal names it, tool-limit",
      (said(d, "'out'", ".mcp.json"), ran(t, d, "out")), (True, (False, ["tool-limit"])))
check("6. .mcp.json outside does not block the manifest's server", live(run(t, "--live-mcp", "m"), "m"), ("ok", "plugin.json"))
d = run(t)
check("6. only .mcp.json refused: the block still lists servers, with no refused key",
      (names(d), "refused" in block(d)), (["m"], False))
t = plugin({"m": srv()}, "{")
d = run(t, "--live-mcp", "x")
check("6. a name not found with .mcp.json bad: the refusal names it, target-fault",
      (said(d, "'x'", "not valid JSON"), ran(t, d, "x")), (True, (False, ["target-fault"])))

d = run(plugin("./.mcp.json"))
check("6. a manifest path naming a missing .mcp.json is said to be not followed",
      (state(d).get("state"), said(d, "not followed")), ("failed", True))

d = run(plugin({"m": {"command": "node", "env": {"K": "S3cr3t-manifest"}}}, {"mcpServers": {"d": {"command": "node", "env": {"K": "S3cr3t-dot"}}}}))
check("6. no env value from either place is in the output", (names(d), "S3cr3t" in json.dumps(d)), (["d", "m"], False))

d = run(plugin(7, "{"))
check("6. both places bad: failed, both named",
      (state(d).get("state"), starts(d, "plugin.json"), starts(d, ".mcp.json")), ("failed", True, True))

for label, dot, src in (("replaced whole", {"mcpServers": {"m": cmd("d.js")}}, ".mcp.json, plugin.json"),
                        ("empty", {"mcpServers": {}}, "plugin.json")):
    d = run(plugin({"m": cmd("m.js")}, dot))
    check(f"6. .mcp.json {label}: the source", block(d).get("source"), src)

# ---- 7. plugin.json itself not read: the MCP row cannot say read in full
far = tmpdir() / "far.json"
far.write_text(json.dumps({"name": "far", "mcpServers": {"m": cmd("m.js")}}))


def unread(label, second=False, dot=True):
    t = plugin(None, {"mcpServers": {"d": cmd("d.js")}} if dot else None)
    mf = t / ".claude-plugin" / "plugin.json"
    if label in ("not JSON", "not an object"):
        mf.write_text("{" if label == "not JSON" else "[1]")
    else:
        mf.unlink()
        if label == "a folder":
            mf.mkdir()
        else:
            mf.symlink_to(far if label == "outside the plugin" else t / "gone")
    if second:
        (t / "plugin.json").write_text(json.dumps({"name": "second"}))
    d = run(t)
    st = (d.get("target") or {}).get("read_status", {}).get("mcp_servers") or {}
    return names(d), st.get("state"), st.get("causes"), starts(d, "plugin.json")


for label, cause in (("not JSON", "target-fault"), ("not an object", "target-fault"), ("outside the plugin", "tool-limit"),
                     ("a dangling link", "target-fault"), ("a folder", "target-fault")):
    check(f"7. plugin.json {label}: .mcp.json's servers, partly read, plugin.json named, {cause}",
          unread(label), (["d"], "partial", [cause], True))
check("7. a first manifest outside the plugin beside a readable second one: partly read",
      unread("outside the plugin", second=True), (["d"], "partial", ["tool-limit"], True))
t = plugin(None, {"mcpServers": {"d": cmd("d.js")}})
(t / ".claude-plugin" / "plugin.json").unlink()
(t / ".claude-plugin" / "plugin.json").symlink_to(far)
(t / "plugin.json").write_text(json.dumps({"name": "s", "mcpServers": {"d": cmd("x.js")}}))
d = run(t)
st = (d.get("target") or {}).get("read_status", {}).get("mcp_servers") or {}
check("7. an outside manifest is said even when the second one replaces every .mcp.json server",
      (st.get("state"), st.get("causes"), starts(d, "plugin.json")), ("partial", ["tool-limit"], True))
for label in ("a dangling link", "a folder"):
    check(f"7. {label} before a readable second manifest: read in full, as before",
          unread(label, second=True), (["d"], "read", [], False))
for label in ("not JSON", "outside the plugin"):
    check(f"7. plugin.json {label} and no .mcp.json: the MCP row is as before", unread(label, dot=False), ([], "read", [], False))

# ---- 5. one place, sound: as before
for label, t, src in (("the manifest alone", plugin({"m": cmd("m.js")}), "plugin.json"),
                      (".mcp.json alone", plugin(None, {"mcpServers": {"m": cmd("m.js")}}), ".mcp.json")):
    d = run(t)
    check(f"5. {label}: the same source, read in full, no file in the report",
          (block(d).get("source"), state(d).get("state"), "(in " in report(d)), (src, "read", False))

print(f"FAILED: {len(failures)}" if failures else "all checks passed")
sys.exit(1 if failures else 0)
