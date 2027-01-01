#!/usr/bin/env python3
"""The hooks part of neckbeard's inventory: which hooks a plugin registers, the scripts they run and what those scripts
read in, the files outside the manifest that hold hook configuration, the settings writers, and the scan for code that
persists something. Moved out of inventory.py with no change in behaviour, one step toward every shipped file being
under neckbeard's own read cap. inventory.py imports each name from here, so `inventory.<name>` still resolves. Stdlib only.
"""
import json
import os
import re
import shlex
from urllib.parse import urlsplit

from hook_shell import trace_shell_hook
from inventory_hook_sources import read_sources
from inventory_persist import (  # noqa: F401  (each name stays reachable as inventory_hooks.<name>)
    DEVICE_PATTERN, PERSIST_PATTERNS, PERSIST_READ_CEILING, SCRIPT_EXTS, _HOME_ARG, _HOME_NEXT_LINE, _SHELL_REDIRECT,
    _SHELL_WORD, _SPAN, _persistence_walk, _shell_home_write, inventory_persistence, inventory_persistence_detail,
    persistence_keys,
)
from inventory_core import (
    READ_LIMIT, _mark_scan, _note, _prune_skipped, _walk_error, _walk_gaps, _within, measure, read_json, read_text,
)


# Events whose hooks fire on the subagent lifecycle itself.
SUBAGENT_EVENTS = {"SubagentStart", "SubagentStop"}

# Claude Code's hooks documentation states that plugin hooks "also run inside
# subagents", and names PreToolUse and PostToolUse explicitly: when a subagent
# calls a tool, those fire exactly as in the main conversation. So a plugin
# hooking them reaches every subagent, even with no Subagent* event registered.
# Reported separately from the certain set below, because the general sentence
# implies others (Stop, PermissionRequest) without documenting them one by one,
# and guessing a confident list is the failure this tool exists to prevent.
SUBAGENT_TOOL_EVENTS = {"PreToolUse", "PostToolUse"}
SUBAGENT_TOOL_EVENTS_LIKELY = {"PostToolUseFailure", "Stop", "PermissionRequest"}
JS_REQUIRE_RE = re.compile(r"""require\(\s*['"](\.[^'"]+)['"]\s*\)""")
PATH_JOIN_RE = re.compile(r"""path\.join\(\s*([^)]+?)\s*\)""")


def _literal_path_candidates(src):
    """Ordered most-trustworthy first: a path.join(...) reconstruction is
    evidence the file is actually being built as a path, while a bare quoted
    string is not, and treating a bare literal as equally confident risks
    naming an unrelated file quoted nearby over the real payload, with no note
    telling the reader to doubt it. Handles single-literal paths
    ('../skills/x/SKILL.md') and path.join(...) calls whose arguments are all
    string literals or __dirname/__filename (ponytail's actual pattern:
    path.join(__dirname, '..', 'skills', 'ponytail', 'SKILL.md')),
    reconstructed as a plain relative path. Returns (candidate, confident)
    pairs."""
    joined, bare = [], list(re.findall(r"""['"]([\w./-]+\.(?:md|txt))['"]""", src))
    out = []
    for args_raw in PATH_JOIN_RE.findall(src):
        parts, ok = [], True
        for arg in [a.strip() for a in args_raw.split(",")]:
            if arg in ("__dirname", "__filename"):
                continue  # treated as "start here", handled by the caller's base dirs
            m = re.match(r"""^['"]([^'"]*)['"]$""", arg)
            if m:
                parts.append(m.group(1))
            else:
                ok = False
                break
        if ok and parts:
            joined.append("/".join(parts))
    # confident: reconstructed from a real path expression.
    out = [(c, True) for c in joined]
    # not confident: a bare quoted filename, which may be anything.
    out += [(c, False) for c in bare if c not in joined]
    return out


def resolve_injected_text(hook_file_path, plugin_root, depth=1, notes=None):
    """Best-effort: a hook script that reads a fixed SKILL.md-shaped file and
    injects it wholesale (ponytail's pattern: SessionStart hook requires a
    sibling module, which builds the path via path.join(__dirname, ..., 'SKILL.md'))
    names that file's path in its own source or one local require() away. Follows
    one hop of local requires, reconstructs literal + path.join(...) candidates,
    and resolves each against the hook's own directory and the plugin root.
    Anything genuinely dynamic (computed from runtime state) is reported as such."""
    src = read_text(hook_file_path, limit=20_000) or ""
    if len(src) >= 20_000 and _within(hook_file_path, plugin_root) and os.path.getsize(hook_file_path) > 20_000:
        _note(notes, f"{os.path.relpath(hook_file_path, plugin_root)}: read capped at 20000 bytes", cause="tool-limit")
    candidates = _literal_path_candidates(src)
    fallback = None
    for c, confident in candidates:
        for base in (os.path.dirname(hook_file_path), plugin_root):
            p = os.path.normpath(os.path.join(base, c))
            if os.path.isfile(p) and _within(p, plugin_root):
                text = read_text(p)
                if not text:
                    continue
                hit = {"resolved_file": os.path.relpath(p, plugin_root)}
                hit.update(measure(p, text))
                if confident:
                    return hit
                # A bare literal is a guess. Hold it, keep looking for a
                # reconstructed path, and label it if nothing better turns up.
                if fallback is None:
                    hit["confidence"] = "low"
                    hit["why"] = ("matched a bare quoted filename in the hook source, not a "
                                  "reconstructed path expression; verify by reading the hook")
                    fallback = hit
    if depth > 0:
        for rel in JS_REQUIRE_RE.findall(src):
            for cand in (rel, rel + ".js", rel + ".mjs", rel + ".cjs"):
                required = os.path.normpath(os.path.join(os.path.dirname(hook_file_path), cand))
                if os.path.isfile(required):
                    found = resolve_injected_text(required, plugin_root, depth=depth - 1, notes=notes)
                    if found:
                        return found
                    break
    return fallback


def _expand_plugin_root(s, plugin_root):
    """Replace every reference to CLAUDE_PLUGIN_ROOT in a hook command with the
    plugin root: $CLAUDE_PLUGIN_ROOT, ${CLAUDE_PLUGIN_ROOT}, and the shell's
    default forms ${CLAUDE_PLUGIN_ROOT:-word}, ${...-word}, ${...:=word},
    ${...=word}, ${...:?word} and ${...?word}, whose word may itself hold ${...}. Claude Code always sets the
    variable, so each of those forms is its value and the word never runs.
    Cat Herder writes "${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/bin/meow" so one
    hook file serves several hosts; matching only the plain forms reported all
    three of its hooks as unidentifiable. ${...:+word} (word when set) is left
    alone: its value is the word, not the root. So is $CLAUDE_PLUGIN_ROOTX, a
    different variable (1.14.0 and earlier expanded it, by a substring replace). The scan
    does not read quotes, so a quoted } inside the word ends it early and the
    hook reads as unidentifiable: an unknown, never a false all-clear."""
    head = "${CLAUDE_PLUGIN_ROOT"
    out, i = [], 0
    while True:
        j = s.find(head, i)
        if j < 0:
            break
        k = j + len(head)
        rest = s[k:]
        op = next((o for o in (":-", ":=", ":?", "-", "=", "?") if rest.startswith(o)), None)
        if not rest.startswith("}") and op is None:
            out.append(s[i:k])
            i = k
            continue
        # Find the closing brace of this ${...}, counting nested ${ ... }.
        depth, m = 1, k
        while m < len(s) and depth:
            if s.startswith("${", m):
                depth, m = depth + 1, m + 2
                continue
            if s[m] == "}":
                depth -= 1
            m += 1
        if depth:
            break
        out.append(s[i:j] + plugin_root)
        i = m
    s = "".join(out) + s[i:]
    return re.sub(r"\$CLAUDE_PLUGIN_ROOT(?![A-Za-z0-9_])", lambda _: plugin_root, s)


INLINE_REQUIRE_RE = re.compile(
    r"""^require\(require\((['"])path\1\)\.(?:join|resolve)\(process\.env\.CLAUDE_PLUGIN_ROOT"""
    r"""(?:\.split\(String\.fromCharCode\(92\)\)\.join\((['"])/\2\))?,(['"])([^'"]*)\3\)\)\Z""")
INLINE_REQUIRE_WORD = re.compile(r"^[\w.@+-]+(?:/[\w.@+-]+)*\Z")


def inline_require_script(command):
    """The plugin-relative script of the one allowed inline form, else None. The form is `node -e <body>` where the body, with
    whitespace outside its string literals removed, is `require(require('path').join(process.env.CLAUDE_PLUGIN_ROOT<N>,'<rel>'))`:
    path.join or path.resolve, either quote, <N> empty or the backslash fix `.split(String.fromCharCode(92)).join('/')`. <rel> is
    a relative plain path with no . or .. segment. Any other command, or a body that does more, is None. The same function, with the
    same body, is in tools/part1 and skills/neckbeard/inventory_hooks.py; tools/test_hook_inline_require.py keeps the two equal."""
    if not isinstance(command, str) or len(command) > 4000:   # the length guard script_of has
        return None
    try:
        toks = shlex.split(command)
    except ValueError:
        return None
    if len(toks) != 3 or toks[0] != "node" or toks[1] != "-e":
        return None
    body = re.sub(r"""('[^']*'|"[^"]*")|\s+""", lambda m: m.group(1) or "", toks[2])
    m = INLINE_REQUIRE_RE.match(body)
    rel = m.group(4) if m else None
    if rel is None or not INLINE_REQUIRE_WORD.match(rel) or {".", ".."} & set(rel.split("/")):
        return None
    return rel


def _identify_hook_script(cmd, plugin_root):
    """The file a hook command actually runs, or None if it cannot be worked out.

    Deliberately not gated on an extension list or on quoting. Expands the
    plugin-root variable (with its default forms), takes every
    whitespace-separated token, strips the quotes at its ends (and, if that
    names nothing, every quote), and returns the first that exists as a file
    inside the tree. Anything else is unidentifiable, which is a reportable
    state, not silence."""
    rel = inline_require_script(cmd)
    if rel:   # node -e require(<plugin root>/<rel>): the script is <rel>, read as any hook script is
        c = os.path.normpath(os.path.join(plugin_root, rel))
        if os.path.isfile(c) and _within(c, plugin_root):
            return c
    # Expand to a token with no whitespace first, so a default word with spaces
    # still splits as the shell would, and a plugin root with spaces in its path
    # is never split; the real root goes in per token.
    mark = "\0PLUGIN_ROOT\0"
    for tok in _expand_plugin_root(cmd, mark).split():
        # A word quoted only in part ("$ROOT"/x.sh) keeps an inner quote after
        # the ends are stripped, so it gets a second try with none. Quotes go
        # before the real root goes in: its path may hold an apostrophe.
        for word in (tok.strip("\"'"), tok.replace('"', "").replace("'", "")):
            t = word.replace(mark, plugin_root)
            if not t or t.startswith("-"):
                continue
            cands = [t] if os.path.isabs(t) else [
                os.path.join(plugin_root, t),
                os.path.join(plugin_root, "hooks", os.path.basename(t)),
            ]
            for c in cands:
                c = os.path.normpath(c)
                if os.path.isfile(c) and _within(c, plugin_root):
                    return c
    return None


SHELL_SHEBANG_RE = re.compile(r"#!\s*(/bin/(ba)?sh|/usr/bin/env\s+(ba)?sh)\s*$")


def _command_is_script_alone(cmd, plugin_root):
    """True when the hook command is the script alone, optionally after bash or sh: nothing else runs, so the script's
    own text is all there is to read."""
    mark = "\0PLUGIN_ROOT\0"
    try:
        toks = shlex.split(_expand_plugin_root(cmd, mark))
    except ValueError:
        return False
    if toks and toks[0] in ("bash", "sh", "/bin/bash", "/bin/sh"):
        toks = toks[1:]
    return len(toks) == 1 and not re.search(r"[;&|<>`$()]", toks[0].replace(mark, ""))


_LANG_BY_NAME = (("python", "a Python script"), ("node", "a Node script"), ("ruby", "a Ruby script"), ("perl", "a Perl script"))
_LANG_BY_EXT = {".py": "a Python script", ".js": "a Node script", ".mjs": "a Node script", ".cjs": "a Node script",
                ".rb": "a Ruby script", ".pl": "a Perl script"}
_SHELL_NAMES = {"sh", "bash", "dash", "zsh", "ksh", "ash"}


def _not_traced_reason(script, first):
    """Why a hook script that is not traced at all was not: its first line (shebang) decides, then its extension. The words
    can hold the target's text, so a ';' (the note's separator) is turned into ',' before it is recorded."""
    if first.startswith("#!"):
        parts = first[2:].split()
        prog = os.path.basename(parts[0]) if parts else ""
        rest = parts[1:]
        if prog == "env":
            while rest and (rest[0].startswith("-") or "=" in rest[0]):   # env's own options and NAME=value words come first; the shell's options come after its name
                rest = rest[1:]
            prog, rest = (os.path.basename(rest[0]), rest[1:]) if rest else ("", [])
        for name, words in _LANG_BY_NAME:
            if re.fullmatch(name + r"(js)?[\d.]*", prog):
                return f"{words}; neckbeard traces only shell hooks"
        if prog in _SHELL_NAMES:
            opts, after_opt = [], False   # options and the one plain word that may follow one (-o pipefail): no target text that could be a link or a table pipe
            for t in rest:
                if re.fullmatch(r"-{1,2}[A-Za-z][\w-]{0,20}", t):
                    opts.append(t)
                    after_opt = True
                elif after_opt and re.fullmatch(r"[A-Za-z]\w{0,20}", t):
                    opts.append(t)
                    after_opt = False
                else:
                    break
            line = "#!" + re.sub(r"[^\w.+-]", "", prog) + "".join(" " + t for t in opts)
            return (f"a shell script whose first line ({line}) the trace does not take "
                    "(it takes sh or bash with no options, by its usual path)")
        return "not a shell script"
    ext = os.path.splitext(script)[1]
    if ext in _LANG_BY_EXT:
        return f"{_LANG_BY_EXT[ext]}; neckbeard traces only shell hooks"
    if ext in (".bash", ".zsh"):
        return f"a shell script (by its {ext} name) the trace does not take (it takes sh or bash with no options, by its usual path)"
    return "its language could not be told"


def _shell_trace(script, cmd, plugin_root):
    """(trace, detail) for a shell hook script resolve_injected_text found no file in. trace is hook_shell's answer when
    every statement passed, else None; detail is what to add to the unresolved note: why the script was not traced, whatever its language."""
    text = read_text(script, limit=20_000) or ""
    if not (script.endswith(".sh") or SHELL_SHEBANG_RE.match(text.split("\n", 1)[0].strip())):
        return None, _not_traced_reason(script, text.split("\n", 1)[0].strip())
    if not _command_is_script_alone(cmd, plugin_root):
        return None, "the hook command runs more than the script"
    if os.path.getsize(script) > 20_000:
        return None, "line 1: longer than the 20000-byte read cap, so not traced"
    r = trace_shell_hook(text)
    if "stop" in r:
        return None, f"line {r['stop'][0]}: {r['stop'][1]}".replace(";", ",")
    return r, None


def inventory_hooks(plugin_root, plugin_json, notes=None):
    ref = plugin_json.get("hooks")
    # The search outside the manifest is for a plugin with no hooks file of either kind. A manifest string that names
    # nothing is searched past too, but never once hooks/hooks.json is there.
    if not os.path.isfile(os.path.join(plugin_root, "hooks", "hooks.json")):
        missing = isinstance(ref, str) and not os.path.isfile(os.path.normpath(os.path.join(plugin_root, ref)))
        if ref and missing:
            _note(notes, f"plugin.json: hooks path {ref} in plugin.json not found", "failed", cause="target-fault")
        if not ref or missing:
            # Not where Claude Code would load them from, which is not the same as nowhere. See hooks_outside_manifest().
            return hooks_outside_manifest(plugin_root, notes=notes)
    # plugin.json names these paths, and plugin.json is untrusted: read_sources refuses one that leaves the tree.
    read, errors, mods = read_sources(plugin_root, ref, notes)
    if read:
        result = _parse_events(read, plugin_root, notes, unread=errors)
    else:
        # A hooks file that cannot be read is NOT "no hooks". See CASE-STUDIES.md, round 8.
        result = {"has_hooks": "unknown", "hooks_file": errors[0]["file"], "events": {},
                  "hook_scripts": None, "hook_registrations": None,
                  "hooks_reach_subagents": None, errors[0]["key"]: errors[0]["reason"]}
        if errors[1:]:
            result["source_errors"] = errors[1:]
    if mods is not None:
        result["mods"] = mods
    return result


HOOK_TYPES = ("command", "http", "mcp_tool", "prompt", "agent")   # Claude Code's hook handler types (code.claude.com/docs/en/hooks)


def _web_address_ok(url):
    """Whether an http hook's url is one the report can print: a string with no whitespace or control character, http or https, a
    plain host and a port that parses. The dossier keeps the url as written; the report prints only scheme, host, port and path."""
    if not isinstance(url, str) or not url.strip() or re.search(r"[\x00-\x20\x7f]", url):
        return False
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname, parts.port
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(host) and bool(re.fullmatch(r"[a-z0-9.-]+|[0-9a-f:.]+", host))


def _hook_kind(h):
    """How a hook entry reads: (entry fields, None) for a hook of a type other than command that has what its type needs,
    ("command", None) for a command hook to go on through the command path, or (None, why) when it could not be read. The why
    names no value of the hook: a url, a prompt or a type string never reaches a note."""
    if "type" in h and not isinstance(h["type"], str):
        return None, f"hook type is {type(h['type']).__name__}, expected a string"
    kind = h.get("type", "command")
    if kind not in HOOK_TYPES:
        return None, "hook type is not one of " + ", ".join(HOOK_TYPES)
    if kind == "command":
        cmd = h.get("command")
        if "command" in h and not isinstance(cmd, str):
            return "command", None   # the path below keeps its own note for a command that is not a string
        return ("command", None) if isinstance(cmd, str) and cmd.strip() else (None, "command hook has no command")
    need = {"http": ("url",), "mcp_tool": ("server", "tool"), "prompt": ("prompt",), "agent": ("prompt",)}[kind]
    if not all(isinstance(h.get(k), str) and h[k].strip() for k in need):
        return None, f"{kind} hook has no {' or no '.join(need)}"
    if kind == "http" and not _web_address_ok(h["url"]):
        return None, "http hook url is not an http or https address this tool can read"
    keep = {"http": ("url",), "mcp_tool": ("server", "tool")}.get(kind, ())
    return {"type": kind, **{k: h[k] for k in keep}}, None


def _parse_events(sources, plugin_root, notes=None, unread=()):
    """Everything known about the hooks of SOURCES, [(file, events)]: what each event registers and from which file,
    what it injects where that can be traced, and whether any of it reaches subagents. UNREAD is the errors of the
    sources that could not be read."""
    result = {"has_hooks": True, "hooks_file": ", ".join(name for name, _ in sources), "events": {}}
    several = len(sources) + len(unread) > 1
    reaches_subagents = False
    reaches_subagents_likely = False
    injected_seen = {}
    built_seen = {}   # script path -> {"trace": hook_shell's answer, "events": [...]}
    scripts_seen = set()
    resolved_scripts = set()
    unresolved_scripts = set()
    unidentifiable = set()
    malformed = []
    text_unknown = {}   # hook type -> how many hooks of it were read, none of which can be asked what text it adds
    unknown_reach = False
    not_a_list = False
    by_file = {"unresolved_hooks": {}, "unidentifiable_hooks": {}}   # the same entries, under the file each came from
    for name, event, entries in [(name, e, v) for name, events in sources for e, v in events.items()]:
        cmds = []
        where = f"{name}: " if several else ""
        # An event's value should be a list of groups, each a dict with a
        # "hooks" list of dicts. Every one of those three levels needs checking
        # explicitly; each malformed shape below is reported, not assumed away.
        if not isinstance(entries, list):
            malformed.append(f"{where}{event}: value is {type(entries).__name__}, expected a list")
            result["events"].setdefault(event, [])
            not_a_list = True
            continue
        for group in entries:
            if not isinstance(group, dict):
                malformed.append(f"{where}{event}: group is {type(group).__name__}, expected an object")
                continue
            inner = group.get("hooks", [])
            if not isinstance(inner, list):
                malformed.append(f"{where}{event}: inner hooks is {type(inner).__name__}, expected a list")
                continue
            for h in inner:
                if not isinstance(h, dict):
                    malformed.append(f"{where}{event}: hook entry is {type(h).__name__}, expected an object")
                    continue
                fields, why = _hook_kind(h)
                if why:
                    malformed.append(f"{where}{event}: {why}; this hook could not be read")
                    # an http hook with an address this tool can't print still goes to a web address: keep its type, never its url
                    web = {"type": "http"} if h.get("type") == "http" and isinstance(h.get("url"), str) and h["url"].strip() else {}
                    cmds.append({"matcher": group.get("matcher"), **web, "unreadable": True, "file": name})
                    continue
                if fields != "command":   # a hook of another type: no script to trace, and what it adds is not known
                    cmds.append({"matcher": group.get("matcher"), **fields, "file": name})
                    text_unknown[fields["type"]] = text_unknown.get(fields["type"], 0) + 1
                    continue
                cmd = h.get("command", "")
                if not isinstance(cmd, str):
                    _note(notes, f"{name}: {event}: hook command is {type(cmd).__name__}, expected a string; "
                                 "this hook was not read", "partial" if len(sources) > 1 else "failed", cause="target-fault")
                    continue
                cmds.append({"matcher": group.get("matcher"), "command": cmd, "file": name})
                base = cmd.rstrip('"').split("/")[-1].strip('"')
                if base:
                    scripts_seen.add(base)
                # Three outcomes, not two. A hook whose script cannot even be
                # IDENTIFIED is a larger unknown than one that was identified
                # and whose payload could not be traced, and ranking it below
                # "nothing to inject" by saying nothing turns an unknown into a
                # false all-clear. An extension allowlist is not enough to
                # identify a script: obra/superpowers runs its hook via
                #   "${CLAUDE_PLUGIN_ROOT}/hooks/run-hook.cmd" session-start
                # a wrapper with no recognizable script extension, and would
                # otherwise report silence while injecting content every
                # session. Identify first, resolve second, and never let a
                # failure to identify pass as an all-clear. See
                # CASE-STUDIES.md, round 12.
                script = _identify_hook_script(cmd, plugin_root)
                if script is None:
                    unidentifiable.add(f"{event}: {cmd.strip()[:90]}")
                    by_file["unidentifiable_hooks"].setdefault(name, set()).add(f"{event}: {cmd.strip()[:90]}")
                else:
                    inj = resolve_injected_text(script, plugin_root, notes=notes)
                    if inj:
                        injected_seen[inj["resolved_file"]] = inj.get("bytes") or inj.get("chars") or 0
                        resolved_scripts.add(os.path.basename(script))
                    else:
                        tr, detail = _shell_trace(script, cmd, plugin_root)
                        rel_script = os.path.relpath(script, plugin_root)
                        if tr is not None:
                            built = built_seen.setdefault(rel_script, {"trace": tr, "events": []})
                            if event not in built["events"]:
                                built["events"].append(event)
                            resolved_scripts.add(os.path.basename(script))
                        else:
                            entry = f"{event}: {rel_script}" + (f" ({detail})" if detail else "")
                            unresolved_scripts.add(entry)
                            by_file["unresolved_hooks"].setdefault(name, set()).add(entry)
        if event in SUBAGENT_EVENTS or event in SUBAGENT_TOOL_EVENTS:
            if cmds and all(c.get("unreadable") for c in cmds):
                unknown_reach = True   # only hooks that could not be read: this event may or may not run them in a subagent
            else:
                reaches_subagents = True
        if event in SUBAGENT_TOOL_EVENTS_LIKELY:
            reaches_subagents_likely = True
        result["events"].setdefault(event, []).extend(cmds)
    if several:
        result["hook_files"] = [name for name, _ in sources] + [e["file"] for e in unread]
        result["unread_by_file"] = {key: {f: sorted(v) for f, v in files.items()} for key, files in by_file.items()}
    result["hooks_reach_subagents"] = reaches_subagents
    result["hooks_reach_subagents_basis"] = (
        "documented: a Subagent* event, or PreToolUse/PostToolUse which the docs "
        "say fire inside subagents" if reaches_subagents
        else "likely but not individually documented; read the events list"
        if reaches_subagents_likely else "no event known to fire in a subagent")
    # With hooks unread beside the ones read, only a hook that was read can answer; "no" would be a guess.
    if not reaches_subagents and (unread or several and not_a_list or unknown_reach):
        result["hooks_reach_subagents"] = None
        result["hooks_reach_subagents_basis"] = "some hooks were not read"
    # Report both counts. A plugin's own docs usually count distinct scripts,
    # while the registration count is higher whenever one script is wired to
    # more than one event. Reporting only the latter can read as drift against
    # a correct doc. See CHANGELOG.md 1.1.0.
    result["hook_registrations"] = sum(len(v) for v in result["events"].values())
    if text_unknown:
        result["hooks_text_unknown"] = {k: text_unknown[k] for k in HOOK_TYPES if k in text_unknown}
    result["hook_scripts"] = len(scripts_seen)
    entries = [{"file": f, "bytes": b} for f, b in injected_seen.items()]
    total = sum(injected_seen.values())
    for f, built in built_seen.items():
        tr = built["trace"]
        if tr["template"] or tr["writes"]:
            entries.append({"file": f, "bytes": tr["bytes"], "events": built["events"], "built_at_run_time": True,
                            "template": tr["template"], "writes": tr["writes"], "at_least": tr["at_least"]})
            total += tr["bytes"]
    result["injected_content"] = entries or None
    result["injected_bytes_total_estimate"] = total or None
    if malformed:
        result["malformed_entries"] = malformed
    if unread:
        result["source_errors"] = list(unread)
    if malformed or unread:
        result["has_hooks"] = "partial"
    # Report unresolved hooks per script, not only when the whole set failed:
    # one hook that resolves must not silence the warning for one that does
    # not, or an unresolved PreToolUse gate looks exactly like a hook with
    # nothing to inject. See CASE-STUDIES.md, round 11.
    if unresolved_scripts:
        result["unresolved_hooks"] = sorted(unresolved_scripts)
    if unidentifiable:
        result["unidentifiable_hooks"] = sorted(unidentifiable)
    unknown = len(unresolved_scripts) + len(unidentifiable)
    if unknown:
        parts = []
        if unresolved_scripts:
            parts.append(f"{len(unresolved_scripts)} whose script was found but whose "
                         "payload could not be traced")
        if unidentifiable:
            parts.append(f"{len(unidentifiable)} whose script could not even be identified "
                         "from the command")
        result["injected_content_note"] = (
            f"{unknown} hook(s) have unknown behaviour, which is not the same as none: "
            + "; ".join(parts) + ". Read them by hand.")
    return result


# Claude Code's hook event names. A JSON object keyed by at least one of these, each
# a list, is hook configuration wherever it sits in the tree.
HOOK_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit",
               "Notification", "Stop", "SubagentStart", "SubagentStop", "SessionStart",
               "SessionEnd", "PreCompact", "PermissionRequest"}
# Manifests and package metadata: read elsewhere or never hook configuration.
NOT_HOOK_CONFIG = {"plugin.json", "marketplace.json", "package.json", "package-lock.json",
                   "tsconfig.json"}


def _hook_events_in(obj):
    if not isinstance(obj, dict):
        return None
    events = obj["hooks"] if isinstance(obj.get("hooks"), dict) else obj
    known = {k: v for k, v in events.items() if k in HOOK_EVENTS}
    if known and all(isinstance(v, list) for v in known.values()):
        return known
    return None


def settings_writers(root):
    """Scripts that write files and name a settings.json: the likely installers."""
    return [rel for rel in [e["path"] for e in inventory_persistence_detail(root) if e["tier"] == "writes"]
            if re.search(r"settings(\.local)?\.json",
                         read_text(os.path.join(root, rel), limit=50_000) or "")]


def hooks_outside_manifest(root, max_reads=20_000, notes=None):
    """Hook configuration that no manifest names, which is not the same as none.

    A plugin can ship with no manifest at all and an installer that merges the
    "hooks" block of its install.json into ~/.claude/settings.json. Checking
    only a manifest and hooks/hooks.json reported ten hook groups, SubagentStart
    among them, as none. So search the tree for JSON shaped like hook
    configuration, and when it turns up, report it as hooks with a note saying
    how they get installed. A false alarm here costs the reader a look at one
    file; a miss costs them every session. See CHANGELOG.md 1.12.6.

    No depth limit: 1.12.6 stopped four levels down and returned a bare false
    for hooks below that (1.12.7). What bounds the walk instead is how many JSON
    files it reads, and running out is said, never silent. The largest of
    128 local trees measured read 5,378 JSON files in about 3 seconds."""
    root = root.rstrip("/")
    found, sources, reads, stopped_at = [], [], 0, None
    first_note = len(notes) if notes is not None else 0
    for dirpath, dirnames, filenames in os.walk(root, onerror=_walk_error(notes, root)):
        if stopped_at:
            break
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "node_modules", "__pycache__", "vendor"))
        _prune_skipped(dirpath, dirnames)
        _walk_gaps(notes, dirpath, dirnames, root)
        for fn in sorted(filenames):
            if not fn.endswith(".json") or fn in NOT_HOOK_CONFIG:
                continue
            fp = os.path.join(dirpath, fn)
            rel_fp = os.path.relpath(fp, root)
            try:
                if not _within(fp, root):
                    _note(notes, f"{rel_fp}: resolves outside the target tree; not searched for hooks", cause="tool-limit")
                    continue
                if os.path.getsize(fp) > READ_LIMIT:
                    _note(notes, f"{rel_fp}: over {READ_LIMIT} bytes; not searched for hooks", cause="tool-limit")
                    continue
            except OSError:
                _note(notes, f"{rel_fp}: could not be read; not searched for hooks", cause="tool-limit")
                continue
            if reads >= max_reads:
                stopped_at = os.path.relpath(dirpath, root)
                break
            reads += 1
            data = read_json(fp)
            if data is None:
                _note(notes, f"{rel_fp}: not valid JSON; not searched for hooks", cause="target-fault")
            got = _hook_events_in(data)
            if got:
                found.append(os.path.relpath(fp, root))
                sources.append((found[-1], got))
    _mark_scan(notes, first_note)   # the walk's own notes only: what _parse_events adds below counts as it always did
    # A search cut short says so whatever it found: before it stopped, nothing
    # means unknown, and something means those hooks and maybe more.
    incomplete = (f"The search for hook-shaped JSON stopped after {max_reads} files, at "
                  f"{stopped_at}/, before reading the whole tree, so hooks past that "
                  "point were not looked for. Look for a hooks block by hand, or "
                  "inventory the plugin's own directory.") if stopped_at else None
    if not found and stopped_at:
        return {"has_hooks": "unknown", "events": {}, "hook_scripts": None,
                "hook_registrations": None, "hooks_reach_subagents": None,
                "search_incomplete": incomplete}
    if not found:
        return {"has_hooks": False}
    # A folder of plugins (no marketplace manifest, each plugin in its own
    # directory) turns up each plugin's own hooks/hooks.json here. Those are not
    # an installer's hooks, and merging several plugins' into one list describes
    # an install that never happens, so say unknown and name the plugins.
    nested = sorted({os.path.relpath(os.path.dirname(os.path.dirname(os.path.join(root, f))), root)
                     for f in found
                     if os.path.basename(os.path.dirname(os.path.join(root, f))) == "hooks"
                     and os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(
                         os.path.join(root, f))), ".claude-plugin", "plugin.json"))})
    if nested and all(any(f.startswith(n + os.sep) for n in nested) for f in found):
        return {"has_hooks": "unknown", "events": {}, "hook_scripts": None,
                "hook_registrations": None, "hooks_reach_subagents": None,
                "nested_plugins": nested,
                "nested_note": (f"Hooks found inside {len(nested)} plugin(s) nested in this "
                                f"directory ({', '.join(nested)}). Inventory each plugin "
                                "directory on its own; this directory is not one plugin."),
                **({"search_incomplete": incomplete} if incomplete else {})}
    result = _parse_events(sources, root, notes)
    result["hooks_source"] = "outside-manifest"
    if incomplete:
        result["search_incomplete"] = incomplete
    writers = settings_writers(root)
    if writers:
        result["settings_writers"] = writers
    result["hooks_note"] = (
        "No manifest names these, so Claude Code does not load them from this directory. "
        "They take effect when an installer script, or the README's instructions, merge "
        "them into a settings.json, and then they run in every session that file covers, "
        "not only this tool's. Check which file the install step uses.")
    return result
