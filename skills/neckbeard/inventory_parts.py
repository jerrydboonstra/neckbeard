#!/usr/bin/env python3
"""The parts of neckbeard's inventory that read a plugin's own files: marketplace and MCP manifests, skills, commands
and agents, and the CLAUDE.md files a target ships with the files they import. Moved out of inventory.py with no
change in behaviour, one step toward every shipped file being under neckbeard's own read cap. inventory.py imports
each name from here, so `inventory.<name>` still resolves. Stdlib only.
"""
import glob
import os
import re

from inventory_core import (
    _note, _walk_error, _walk_gaps, _within, find_files, measure, note_frontmatter, read_json, read_text,
    model_invocable, rule_item, split_frontmatter,
)


def marketplace_listing(path, notes=None):
    """The plugins a marketplace manifest at the target's root lists, and where each
    one's files are. A repo whose root is a marketplace and whose one plugin lives
    in plugins/<name>/ looked, read from the root, like a pack with no hooks and no
    agents. See CHANGELOG.md 1.12.6."""
    mp = os.path.join(path, ".claude-plugin", "marketplace.json")
    mp_rel = ".claude-plugin/marketplace.json"
    if not os.path.isfile(mp):
        if os.path.lexists(mp):
            _note(notes, f"{mp_rel}: not a readable file (a dangling symlink, or a folder)", "failed", cause="target-fault")
        return None
    if not _within(mp, path):
        _note(notes, f"{mp_rel}: resolves outside the target tree; not read", "failed", cause="tool-limit")
        return {"refused": "marketplace.json resolves outside the target tree; not read",
                "plugins": []}
    data = read_json(mp)
    entries = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        why = "is not valid JSON" if data is None else "has no list of plugins"
        _note(notes, f"{mp_rel}: {why}; read it by hand", "failed", cause="target-fault")
        return {"parse_error": f"marketplace.json {why}; read it by hand", "plugins": []}
    plugins = []
    for e in entries:
        if not isinstance(e, dict):
            _note(notes, f"{mp_rel}: entry {str(e)[:60]!r} is not an object; skipped", cause="target-fault")
            continue
        src = e.get("source")
        entry = {"name": e.get("name"), "source": src}
        if isinstance(src, str) and not re.match(r"^[a-z+]+://", src):
            d = os.path.normpath(os.path.join(path, src))
            if not _within(d, path):
                entry["status"] = "refused: resolves outside the target tree"
            elif os.path.realpath(d) == os.path.realpath(path):
                entry["status"] = "the root itself"
            elif os.path.isdir(d):
                entry["status"], entry["dir"] = "local", d
            else:
                entry["status"] = "missing from this repository"
        else:
            entry["status"] = "external: fetched from elsewhere, not in this repository"
        if not isinstance(src, str):
            _note(notes, f"{mp_rel}: plugin {e.get('name')!r} has no source string, so it was not looked for", cause="target-fault")
        if entry["status"].startswith(("refused", "missing")):
            _note(notes, f"{mp_rel}: plugin {e.get('name')!r} ({src}): {entry['status']}", cause="tool-limit" if entry["status"].startswith("refused") else "target-fault")
        plugins.append(entry)
    return {"name": data.get("name"), "plugins": plugins}


_AMBIGUITY = ("servers found at the top level of .mcp.json, not under "
              "an 'mcpServers' key. First-party examples use this shape "
              "and the docs describe the wrapped one; treat the list as "
              "best-effort and open the file")


def _names_dot_file(ref, root):
    """True when a manifest path is just another spelling of the .mcp.json that is there."""
    dot = os.path.join(root, ".mcp.json")
    try:
        return os.path.lexists(dot) and os.path.realpath(
            os.path.join(root, ref.replace("${CLAUDE_PLUGIN_ROOT}", root))) == os.path.realpath(dot)
    except ValueError:
        return False


def mcp_declarations(plugin_json, plugin_root=None):
    """The one list of a plugin's MCP servers, which the report and --live-mcp both use. Claude Code loads
    .mcp.json, then the manifest's servers, and a later one replaces an earlier one of the same name.

    Returns {"servers": {name: (whole entry, env included; the file it came from)}, "problems": [(file, text, cause)],
    "sources": the files that declared at least one server, "refused": bool, "ambiguity": text or None,
    "unsure": True when .mcp.json has the top-level shape, which the read notes}."""
    problems, sources, ambiguity, refused, unsure = [], [], None, False, False
    own = plugin_json.get("mcpServers")
    if own is None or own == {}:
        own = plugin_json.get("mcp_servers")
    own = {} if own is None else own   # 0, false and [] are not objects either, so they are said
    if not isinstance(own, dict):
        if isinstance(own, str):
            if not (plugin_root and _names_dot_file(own, plugin_root)):
                problems.append(("plugin.json", f"mcpServers given as a path ({own}), not followed", "tool-limit"))
        elif isinstance(own, list):
            problems.append(("plugin.json", "mcpServers is a list, not followed", "tool-limit"))
        else:
            problems.append(("plugin.json", f"mcpServers is a {type(own).__name__}, expected an object", "target-fault"))
        own = {}

    servers = {}
    # Reading only the manifest key misses this file entirely -- including Anthropic's own example-plugin, which
    # ships exactly this shape. See CASE-STUDIES.md, round 9.
    if plugin_root:
        dot = os.path.join(plugin_root, ".mcp.json")
        raw, found = None, {}
        if os.path.lexists(dot) and not _within(dot, plugin_root):
            refused = True
            problems.append((".mcp.json", "resolves outside the target tree; not read", "tool-limit"))
        elif os.path.lexists(dot):
            raw = read_json(dot)
            if raw is None:
                problems.append((".mcp.json", "not valid JSON; read it by hand", "target-fault"))
            elif not isinstance(raw, dict):
                problems.append((".mcp.json", f"is a {type(raw).__name__}, expected an object", "target-fault"))
            elif "mcpServers" in raw and not isinstance(raw["mcpServers"], dict):
                problems.append((".mcp.json", f"mcpServers is a {type(raw['mcpServers']).__name__}, expected an object",
                                 "target-fault"))
        if isinstance(raw, dict) and raw:
            if isinstance(raw.get("mcpServers"), dict):
                found = raw["mcpServers"]
            # Anthropic's own example-plugin puts servers at the top level while the docs describe the wrapped form.
            # First-party code and documentation disagree, so report both readings rather than silently picking one.
            elif "mcpServers" not in raw:
                found, ambiguity, unsure = raw, _AMBIGUITY, True
            # a wrong-typed mcpServers is noted above: alone, its keys are still listed; beside the manifest's, not
            elif not own:
                found, ambiguity = raw, _AMBIGUITY
        if found:
            sources.append(".mcp.json")
            servers = {name: (cfg, ".mcp.json") for name, cfg in found.items()}
    if own:
        sources.append("plugin.json")
        servers.update((name, (cfg, "plugin.json")) for name, cfg in own.items())
    return {"servers": servers, "problems": problems, "sources": sources, "refused": refused, "ambiguity": ambiguity,
            "unsure": unsure}


def mcp_servers(plugin_json, plugin_root=None, notes=None, unread=None):
    """MCP servers a plugin bundles. Reported because an MCP server is a live
    tool surface with network reach and real side effects, which makes it the
    single highest-consequence thing a plugin can ship.

    This tool inspects the declaration only. What the server actually exposes
    is knowable only by speaking MCP to it, which is out of scope here.

    `unread` is (why, cause) for a plugin.json that is there but was not read."""
    found = mcp_declarations(plugin_json, plugin_root)
    servers, ambiguity = found["servers"], found["ambiguity"]
    for place, text, cause in found["problems"]:
        # partly read when another place still gave servers; failed when this was all there was
        _note(notes, f"{place}: {text}", "partial" if any(f != place for _, f in servers.values()) else "failed",
              cause="tool-limit" if cause == "tool-limit" else "target-fault")
    # its servers are unknown, so a list from .mcp.json alone is not the whole of it
    if unread and ".mcp.json" in found["sources"]:
        _note(notes, f"plugin.json: {unread[0]}, so its servers were not read", "partial",
              cause="tool-limit" if unread[1] == "tool-limit" else "target-fault")
    if found["unsure"]:
        _note(notes, f".mcp.json: {ambiguity}", cause="tool-limit")
    if not servers:
        if found["refused"]:
            return {"source": ".mcp.json", "servers": None,
                    "refused": ".mcp.json resolves outside the target tree; not read"}
        return None
    out = []
    for name, (cfg, source) in servers.items():
        if not isinstance(cfg, dict):
            _note(notes, f"{source}: server {name!r} is not an object, so its command and url were not read", cause="target-fault")
        cfg = cfg if isinstance(cfg, dict) else {}
        out.append({
            "name": name,
            "command": cfg.get("command"),
            "args": cfg.get("args"),
            "url": cfg.get("url"),
            "transport": "remote" if cfg.get("url") else "local-process",
            "file": source,
        })
    block = {
        "count": len(out),
        "source": ", ".join(found["sources"]),
        "servers": out,
        "note": ("this reports the declaration, not the tool surface. A local-process "
                 "server runs on your machine; what it exposes needs a live MCP call."),
    }
    if ambiguity:
        block["ambiguity"] = ambiguity
    return block


def contained_skill(sm, root, notes=None, skip_dirs=(), root_only=False, skip_files=()):
    """One SKILL.md from the target, or a refusal if it resolves outside it.

    Both skill paths (a plugin's and a plain pack's) go through here, so
    containment is checked the same way for each. See CASE-STUDIES.md,
    round 14."""
    if not _within(sm, root):
        return {"source": os.path.relpath(sm, root), "path": sm,
                "name": os.path.basename(os.path.dirname(sm)),
                "description": None, "bytes": None, "text": None,
                "refused": "resolves outside the target tree; not read"}
    item = rule_item(os.path.relpath(sm, root), sm)
    if item is None:
        n = _note(notes, f"{os.path.relpath(sm, root)}: could not be read", "entry",
                  cause="target-fault" if not os.path.isfile(sm) else "tool-limit")   # a dangling link is the plugin's, a file that will not open is ours
        if n is not None:
            n.gap, n.where = "unreadable", os.path.relpath(sm, root)
    if item:
        fm, _ = split_frontmatter(item["text"])
        # Claude Code treats a skill as user-invocable unless its frontmatter says false.
        item["user_invocable"] = str((fm or {}).get("user-invocable", "true")).strip().lower() != "false"
        # Claude Code leaves the description of a skill that sets disable-model-invocation: true out of every session.
        item["model_invocable"] = model_invocable(fm)
        item["companion_files"] = skill_companions(sm, root, notes, skip_dirs, root_only, skip_files)
        item = note_frontmatter(item)
    return item


COMPANION_LIMIT = 40


# A skill at the plugin's root sits beside the plugin's own docs: these are not its companions.
ROOT_DOC_FILES = ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "LICENSE.md",
                  "CLAUDE.md", "AGENTS.md")


def skill_companions(sm, root, notes=None, skip_dirs=(), root_only=False, skip_files=()):
    """The other Markdown files in a skill's folder (roles/, sections/, references). A
    SKILL.md often only points at them, so a judge that sees SKILL.md alone has to open
    them by hand, and two runs then read different text. Contained and capped; a file
    past the cap is listed by name with no text, so the dossier says what it left out."""
    base = os.path.dirname(sm)
    paths = []
    if root_only:
        # The skill's folder is the whole plugin: only the Markdown directly beside it, never a walk of the plugin.
        _note(notes, "SKILL.md at the plugin's root: its companion files are only the Markdown files beside it; the plugin's "
                     "other folders were not searched for companion files", cause="tool-limit")
        for fn in sorted(os.listdir(base)):
            p = os.path.join(base, fn)
            if fn.endswith(".md") and fn not in ROOT_DOC_FILES and os.path.abspath(p) != os.path.abspath(sm) and not os.path.isdir(p):
                paths.append(p)
    skip = {os.path.realpath(d) for d in skip_dirs}
    # os.walk does not follow directory symlinks, so a skill folder that links to itself
    # cannot loop (a recursive glob does follow them, and ran until killed). It prunes the
    # same directories find_files does, so vendored READMEs do not crowd out the real files.
    for dirpath, dirnames, filenames in ([] if root_only else os.walk(base, onerror=_walk_error(notes, root))):
        dirnames[:] = [d for d in dirnames if os.path.realpath(os.path.join(dirpath, d)) not in skip]
        if dirpath[len(base):].count(os.sep) >= 6:
            if dirnames:
                _note(notes, f"{os.path.relpath(dirpath, root)}: companion files below this folder not read, "
                             "deeper than 6 folders", cause="tool-limit")
            dirnames[:] = []
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "node_modules", "__pycache__", "vendor"))
        _walk_gaps(notes, dirpath, dirnames, root)
        paths += [os.path.join(dirpath, fn) for fn in sorted(filenames)
                  if fn.endswith(".md") and os.path.abspath(os.path.join(dirpath, fn)) != os.path.abspath(sm)]
    # a SKILL.md that is listed on its own, by its real path, is never also a companion, however it was reached
    paths = [p for p in paths if os.path.realpath(p) not in skip_files]
    out = []
    for i, p in enumerate(paths):
        rel = os.path.relpath(p, root)
        if not _within(p, root):
            out.append({"path": rel, "text": None, "refused": "resolves outside the target tree; not read"})
        elif i >= COMPANION_LIMIT:
            out.append({"path": rel, "text": None, "skipped": f"more than {COMPANION_LIMIT} companion files"})
        else:
            text = read_text(p)
            if text is None:
                _note(notes, f"{rel}: companion file could not be read",
                      cause="target-fault" if not os.path.isfile(p) else "tool-limit")
            out.append({"path": rel, "text": text, **(measure(p, text) if text is not None else {})})
    return out


def inventory_skills(root, notes=None):
    """Broad, recursive search — for a generic pack with no canonical layout."""
    return [it for it in (contained_skill(sm, root, notes)
                          for sm in find_files(root, {"SKILL.md"}, notes=notes)) if it]


def plugin_skill_files(root, manifest, notes=None):
    """The SKILL.md files Claude Code loads from a plugin with a plugin.json, as (loaded, refused). `loaded` is a list of
    paths: every skills/<name>/SKILL.md; for each folder the manifest's `skills` names (one path or a list), its own SKILL.md
    and each <name>/SKILL.md directly under it; and the SKILL.md at the plugin's root, when the manifest has no `skills` key
    and there is no skills/ folder ("." names the root). `refused` is a list of SKILL.md paths that link out of the plugin.
    A path that can't be used gets a read note and is skipped; the others are still read. Each file is listed once, by its
    real path, under the first of its paths in path order (that path's folder gives its companions); the list runs in the
    order its files first turn up: the skills/ folder's in path order, then each manifest path in the order given."""
    manifest = manifest if isinstance(manifest, dict) else {}
    order, best = [], {}

    def keep(sm):
        key = os.path.realpath(sm)
        if key not in best:
            order.append(key)
            best[key] = sm
        elif os.path.relpath(sm, root) < os.path.relpath(best[key], root):
            best[key] = sm

    for sm in sorted(glob.glob(os.path.join(glob.escape(root), "skills", "*", "SKILL.md"))):
        keep(sm)
    if "skills" in manifest:
        named = manifest["skills"]
        for v in (named if isinstance(named, list) else [named]):
            if not isinstance(v, str):
                _note(notes, f"plugin.json skills: {v!r} is a {type(v).__name__}, not a path; not read", cause="target-fault")
                continue
            if not v.strip():
                _note(notes, f"plugin.json skills: {v!r} is an empty path; not read", cause="target-fault")
                continue
            folder = os.path.normpath(os.path.join(root, v))
            if not _within(folder, root):
                n = _note(notes, f"plugin.json skills: {v} leaves the plugin's folder; not read", cause="tool-limit")
                if n is not None:   # a whole skill folder this path names is not read: a skill in it could hide from the report
                    n.hides_files, n.where = True, v
                continue
            if not os.path.isdir(folder):
                _note(notes, f"plugin.json skills: {v} is not a folder in the plugin; not read", cause="target-fault")
                continue
            found = [os.path.join(folder, "SKILL.md")] if os.path.lexists(os.path.join(folder, "SKILL.md")) else []
            try:
                subs = sorted(os.listdir(folder))
            except OSError:
                subs = []
            found += [os.path.join(folder, d, "SKILL.md") for d in subs
                      if os.path.isdir(os.path.join(folder, d)) and os.path.lexists(os.path.join(folder, d, "SKILL.md"))]
            if not found:
                _note(notes, f"plugin.json skills: {v} holds no SKILL.md; not read", cause="target-fault")
            for sm in found:
                keep(sm)
    elif not os.path.isdir(os.path.join(root, "skills")) and os.path.lexists(os.path.join(root, "SKILL.md")):
        keep(os.path.join(root, "SKILL.md"))
    loaded, refused = [], []
    for key in order:
        (loaded if _within(best[key], root) else refused).append(best[key])
    return loaded, refused


def plugin_skills(root, notes=None, manifest=None):
    """A Claude Code plugin's skills: the files plugin_skill_files says Claude Code loads. A non-recursive read,
    rather than inventory_skills' repo-wide walk, deliberately excludes bundled mirrors for other agent ecosystems a
    multi-platform plugin may ship (.openclaw/skills/, .opencode/command/, .cursor/rules/, etc.): those are invisible
    to Claude Code and would otherwise double-count and inflate the target's apparent size."""
    loaded, refused = plugin_skill_files(root, manifest, notes)
    every = loaded + refused
    out = []
    for sm in loaded + refused:
        folder = os.path.dirname(sm)
        # the other listed skills inside this one's folder are not its companions: each is listed on its own
        skip = [os.path.dirname(o) for o in every if o != sm and os.path.dirname(o) != folder
                and os.path.realpath(os.path.dirname(o)).startswith(os.path.realpath(folder) + os.sep)]
        others = {os.path.realpath(o) for o in every}   # its own real path too: a link to another file in its folder is not its companion
        it = contained_skill(sm, root, notes, skip, root_only=os.path.realpath(folder) == os.path.realpath(root), skip_files=others)
        if it:
            out.append(it)
    return out


def inventory_commands_agents(root, notes=None):
    """Slash commands and agent definitions, read in full like skills.

    Both are instructions to a model, so the classification step needs their
    text, not just their names -- a git-URL target's temp clone is gone by the
    time anyone reads the dossier. See CASE-STUDIES.md, round 14."""
    # `notes` here is a dict of section -> list (the target's _read_notes), since the two sections
    # are read by one call: notes["commands"] and notes["agents"].
    def read(paths, source):
        out = []
        section = notes[source + "s"] if notes is not None else None
        for p in sorted(paths):
            if not os.path.isfile(p):
                n = _note(section, f"{os.path.relpath(p, root)}: not a readable file (a dangling symlink, or a folder)", "entry", cause="target-fault")
                if n is not None and source == "command" and p.endswith(".md"):   # a command file that is gone from the dossier: skill_run.scan names it
                    n.gap, n.where = "unreadable", os.path.relpath(p, root)
                continue
            if not _within(p, root):
                out.append({"source": source, "path": os.path.relpath(p, root),
                            "name": os.path.basename(p), "text": None,
                            "refused": "resolves outside the target tree; not read"})
                continue
            it = rule_item(source, p)
            if it:
                note_frontmatter(it)
                it["path"] = os.path.relpath(p, root)
                out.append(it)
            else:
                n = _note(section, f"{os.path.relpath(p, root)}: not a readable file (a dangling symlink, or a folder)", "entry", cause="target-fault")
                if n is not None and source == "command" and p.endswith(".md"):
                    n.gap, n.where = "unreadable", os.path.relpath(p, root)
        return out
    commands = read([p for pat in ("*.md", "*.toml")
                     for p in glob.glob(os.path.join(glob.escape(root), "commands", pat))], "command")
    agents = read(glob.glob(os.path.join(glob.escape(root), "agents", "*.md")), "agent")
    return commands, agents


# ------------------------------------------------------------------ CLAUDE.md imports
# Claude Code lets a CLAUDE.md pull in other files with `@path`: relative to the
# importing file, `~` allowed, up to five hops, never inside code. A global
# CLAUDE.md that is only `@~/.claude/roles/me.md` is the documented way to
# split rules, and reading only that one line compares every target against a
# near-empty corpus while reporting success. See CASE-STUDIES.md, round 14.
IMPORT_MAX_HOPS = 5
_CODE_RE = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]*`", re.S)
_IMPORT_RE = re.compile(r"(?:^|(?<=\s))@(\S+)")


def claude_md_imports(path, root=None, _hop=1, _seen=None, notes=None):
    """Files `path` imports, depth first, in the order Claude Code would read
    them. Each is (resolved_path, imported_from, refused). With `root`, an import
    that resolves outside it is refused rather than read: a target's CLAUDE.md
    is untrusted, and `@../../anything` is a read like any other."""
    seen = _seen if _seen is not None else {os.path.realpath(path)}
    text = _CODE_RE.sub(" ", read_text(path) or "")
    out = []
    for m in _IMPORT_RE.finditer(text):
        ref = m.group(1).rstrip(".,;:)]}\"'")
        cand = os.path.expanduser(ref)
        if not os.path.isabs(cand):
            cand = os.path.join(os.path.dirname(path), cand)
        cand = os.path.normpath(cand)
        if not os.path.isfile(cand):
            if os.path.lexists(cand):
                # a dangling symlink is a file that exists and cannot be read, not "@someone" in prose
                _note(notes, f"{os.path.relpath(cand, root or os.path.dirname(path))}: import is not a readable "
                             "file (a dangling symlink, or a folder)", "entry", cause="target-fault")
            continue  # "@someone" in prose, or a dead import: Claude Code skips it too
        real = os.path.realpath(cand)
        if real in seen:
            continue
        seen.add(real)
        if root is not None and not _within(cand, root):
            out.append((cand, path, True))
            continue
        out.append((cand, path, False))
        if _hop < IMPORT_MAX_HOPS:
            out.extend(claude_md_imports(cand, root, _hop + 1, seen, notes))
        elif notes is not None and claude_md_imports(cand, root, _hop + 1, set(seen)):
            _note(notes, f"{os.path.relpath(cand, root or os.path.dirname(path))}: its imports are not "
                         f"followed past {IMPORT_MAX_HOPS} hops", cause="tool-limit")
    return out


def with_imports(source, path, root=None, notes=None):
    """rule_item for a CLAUDE.md plus one item per file it imports."""
    items = []
    it = rule_item(source, path)
    if it:
        items.append(it)
    else:
        _note(notes, f"{os.path.relpath(path, root or os.path.dirname(path))}: could not be read", "entry",
              cause="target-fault" if not os.path.isfile(path) else "tool-limit")
    for p, parent, refused in claude_md_imports(path, root, notes=notes):
        if refused:
            items.append({"source": f"{source} import", "path": p, "imported_from": parent,
                          "text": None, "refused": "import resolves outside the target tree; not read"})
            continue
        imp = rule_item(f"{source} import", p)
        if imp:
            imp["imported_from"] = parent
            items.append(imp)
        else:
            _note(notes, f"{os.path.relpath(p, root or os.path.dirname(path))}: import could not be read", "entry",
                  cause="target-fault" if not os.path.isfile(p) else "tool-limit")
    return items


def target_rule_files(root, notes=None):
    """A CLAUDE.md at the target's root is a rule file the target carries.
    Without this, a CLAUDE.md-only rule pack produces an empty dossier and
    skips the reader's rules as having nothing to compare. See
    CASE-STUDIES.md, round 14."""
    p = os.path.join(root, "CLAUDE.md")
    if not os.path.isfile(p):
        if os.path.lexists(p):
            _note(notes, "CLAUDE.md: not a readable file (a dangling symlink, or a folder)", "entry", cause="target-fault")
        return []
    if not _within(p, root):
        return [{"source": "target-CLAUDE.md", "path": "CLAUDE.md", "text": None,
                 "refused": "resolves outside the target tree; not read"}]
    return with_imports("target-CLAUDE.md", p, root=root, notes=notes)
