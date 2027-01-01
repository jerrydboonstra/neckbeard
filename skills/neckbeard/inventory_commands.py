#!/usr/bin/env python3
"""The slash commands and agent definitions Claude Code loads from a plugin, read in full like skills (command-agent-paths).

Claude Code loads every .md file under the default commands/ and agents/ folders at any depth, and plugin.json's `commands` (a path, a list,
or a map of inline and file commands) and `agents` (a path or a list of files) replace those default folders. Each one is read here by one
walk, with no folder left out by its name; what cannot be reached is a read note, and a command's also a skill_run gap, so the rows it could
have changed stay off green. Stdlib only. See CASE-STUDIES.md, round 14, for why the text is kept.
"""
import os

from inventory_core import READ_LIMIT, _note, _within, note_frontmatter, rule_item, split_frontmatter

MAX_DEPTH = 6   # folders below the plugin's root, as find_files counts them
INLINE = "plugin.json (command {})"   # an inline command's label: what every list and report names it by
MAP_TEXTS = ("description", "argumentHint")


def inline_label(name):
    return INLINE.format(name)


def _is_md(path):
    return path.lower().endswith(".md")


def _gap(section, note, where):
    """A command left unread is also a skill_run gap (Live surface reads it); an agent's is a note on its section alone."""
    if note is not None and section == "commands":
        note.gap, note.where = "unreadable", where


class _Reader:
    def __init__(self, root, notes, manifest):
        self.root, self.manifest = root, manifest if isinstance(manifest, dict) else None
        self.notes = notes if notes is not None else {"commands": [], "agents": []}
        self.seen, self.items, self.info = {}, {"commands": [], "agents": []}, []

    def note(self, section, text, where, level="partial", cause="target-fault"):
        n = _note(self.notes[section], text, level, cause="tool-limit" if cause == "tool-limit" else "target-fault")
        _gap(section, n, where)
        return n

    def rel(self, path):
        return os.path.relpath(path, self.root)

    # -- one file: the item, read once by its real path
    def add_file(self, section, path, refuse=False):
        key = (section, os.path.realpath(path))
        if key in self.seen:
            return self.seen[key]
        rel, source = self.rel(path), section[:-1]
        if not os.path.isfile(path):
            self.note(section, f"{rel}: not a readable file (a dangling symlink, or a folder)", rel, "entry")
            return None
        if not _within(path, self.root):
            if not refuse:
                self.note(section, f"{rel}: resolves outside the plugin; not read", rel, cause="tool-limit")
                return None
            it = {"source": source, "path": rel, "name": os.path.basename(path), "text": None,
                  "refused": "resolves outside the target tree; not read"}
        else:
            it = rule_item(source, path)
            if not it:
                self.note(section, f"{rel}: not a readable file (a dangling symlink, or a folder)", rel, "entry")
                return None
            note_frontmatter(it)
            it["path"] = rel
        self.seen[key] = it
        self.items[section].append(it)
        return it

    # -- a folder, walked at any depth; .toml files only at the top of the real commands/ folder
    def walk(self, section, folder):
        rel_folder = self.rel(folder)
        if not os.path.isdir(folder):
            self.note(section, f"{rel_folder}: not a folder in the plugin", rel_folder)
            return
        if not _within(folder, self.root):
            self.note(section, f"{rel_folder}: a folder that leads outside the plugin; not read", rel_folder, cause="tool-limit")
            return
        top = os.path.realpath(os.path.join(self.root, section))
        base_depth = self.root.rstrip("/").count(os.sep)

        def onerror(error):
            where = self.rel(error.filename) if error.filename else rel_folder
            self.note(section, f"{where}: folder could not be listed", where, cause="tool-limit")

        for dirpath, dirnames, filenames in os.walk(folder, onerror=onerror):
            if dirpath.rstrip("/").count(os.sep) - base_depth > MAX_DEPTH:
                if dirnames or filenames:
                    self.note(section, f"{self.rel(dirpath)}: not searched, deeper than {MAX_DEPTH} folders", self.rel(dirpath), cause="tool-limit")
                dirnames[:] = []
                continue
            dirnames.sort()
            for d in list(dirnames):
                if os.path.islink(os.path.join(dirpath, d)):
                    where = self.rel(os.path.join(dirpath, d))
                    self.note(section, f"{where}: a symlinked folder, not followed", where, cause="tool-limit")
                    dirnames.remove(d)
            at_top = section == "commands" and os.path.realpath(dirpath) == top
            for fn in sorted(filenames):
                if _is_md(fn) or (at_top and fn.endswith(".toml")):
                    self.add_file(section, os.path.join(dirpath, fn), refuse=True)
                elif os.path.islink(os.path.join(dirpath, fn)) and not os.path.exists(os.path.join(dirpath, fn)):   # could have been a folder
                    where = self.rel(os.path.join(dirpath, fn))
                    self.note(section, f"{where}: a symlink that leads nowhere, not followed", where, cause="tool-limit")
            # a folder named x.md keeps today's note: it is not a readable file, and what is inside it is read
            for d in dirnames:
                if _is_md(d):
                    where = self.rel(os.path.join(dirpath, d))
                    self.note(section, f"{where}: not a readable file (a dangling symlink, or a folder)", where, "entry")

    # -- the manifest's entries
    def entry_path(self, section, value, key):
        """The path an entry names, as an absolute path, or None (a note says why)."""
        where = f"plugin.json {key}"
        if not isinstance(value, str):
            self.note(section, f"{where}: {value!r} is a {type(value).__name__}, not a path; not read", where)
        elif not value.strip():
            self.note(section, f"{where}: {value!r} is an empty path; not read", where)
        elif "\x00" in value:
            self.note(section, f"{where}: {value!r} is not a usable path; not read", where)
        elif not value.startswith("./"):
            self.note(section, f"{where}: {value} does not start with ./; not read", where)
        else:
            path = os.path.normpath(os.path.join(self.root, value))
            if not _within(path, self.root):
                self.note(section, f"{where}: {value} leaves the plugin's folder; not read", where, cause="tool-limit")
            elif not os.path.lexists(path):
                self.note(section, f"{where}: {value} is not in the plugin; not read", where)
            else:
                return path
        return None

    def named_file(self, section, value, key):
        path = self.entry_path(section, value, key)
        if path is None:
            return None, None
        where = f"plugin.json {key}"
        if os.path.isdir(path):
            if section == "agents":
                self.note(section, f"{where}: {value} is a folder; the agents key takes files; not read", where)
                return None, None
            return path, "folder"
        if not _is_md(path):
            self.note(section, f"{where}: {value} is not a .md file; not read", where)
            return None, None
        return path, "file"

    def command_entry(self, name, spec, named):
        where = f"plugin.json commands {name}"
        if not isinstance(spec, dict):
            self.note("commands", f"{where}: an entry is a {type(spec).__name__}, not a map; not read", where)
            return
        src, content = spec.get("source"), spec.get("content")
        if (src is None) == (content is None):
            self.note("commands", f"{where}: needs exactly one of source and content; not read", where)
            return
        tools = spec.get("allowedTools")
        tool_values = None
        if tools is not None:
            if isinstance(tools, list) and all(isinstance(t, str) for t in tools):
                tool_values = tools
            else:
                self.note("commands", f"{where}: allowedTools is not a list of strings; it was not judged", where)
        extra = [{"label": inline_label(name), "part": k, "text": spec[k]} for k in MAP_TEXTS if isinstance(spec.get(k), str)]
        if src is not None:
            path, kind = self.named_file("commands", src, f"commands {name}")
            if path is None:
                return
            if kind == "folder":
                self.note("commands", f"{where}: source {src} is a folder; not read", where)
                return
            named.append(path)
            it = self.add_file("commands", path)
            if it is None:
                return
        else:
            if not isinstance(content, str):
                self.note("commands", f"{where}: content is a {type(content).__name__}, not text; not read", where)
                return
            label = inline_label(name)
            if ("commands", label) in self.seen:
                return
            text = content[:READ_LIMIT]
            it = {"source": "command", "path": label, "name": name, "description": None, "text": text, "inline": True,
                  "bytes": len(content.encode("utf-8", "replace")), "chars": len(text)}
            if len(content) > READ_LIMIT:
                it["truncated"] = True
            fm, _ = split_frontmatter(text)
            it["description"] = (fm or {}).get("description")
            note_frontmatter(it)
            self.seen[("commands", label)] = it
            self.items["commands"].append(it)
        if tool_values is not None:
            it.setdefault("map_allowed", []).extend(tool_values)
        it.setdefault("entry_texts", []).extend(extra)

    # -- one section
    def section(self, section):
        default = os.path.join(self.root, section)
        key = self.manifest.get(section) if self.manifest is not None and section in self.manifest else None
        has_key = self.manifest is not None and section in self.manifest
        if has_key and key in ([], {}, "", None):
            self.info.append({"section": section, "text": f"plugin.json's {section} key is empty; the default {section}/ folder was read"})
            has_key = False
        if not has_key:
            if os.path.lexists(default):
                self.walk(section, default)
            return
        named = []
        if isinstance(key, dict) and section == "commands":
            for name, spec in key.items():
                self.command_entry(str(name), spec, named)
        elif isinstance(key, (str, list)):
            for value in [key] if isinstance(key, str) else key:
                path, kind = self.named_file(section, value, section)
                if path is None:
                    continue
                named.append(path)
                if kind == "folder":
                    self.walk(section, path)
                else:
                    self.add_file(section, path)
        else:
            where = f"plugin.json {section}"
            self.note(section, f"{where}: a {type(key).__name__} is not a form the docs give; not read", where)
        if os.path.isdir(default) and _within(default, self.root) and not any(_covers(n, default) for n in named) and _holds_md(default):
            self.info.append({"section": section, "text": f"the default {section}/ folder holds .md files and plugin.json's {section} key names none of them: they are not loaded"})


def _covers(named, default):
    a, b = os.path.realpath(named), os.path.realpath(default)
    return a == b or a.startswith(b + os.sep) or b.startswith(a + os.sep)


def _holds_md(folder):
    for _, _, files in os.walk(folder):
        if any(_is_md(f) for f in files):
            return True
    return False


def inventory_commands_agents(root, notes=None, manifest=None, info=None):
    """(commands, agents) for a plugin folder or a generic pack. `notes` is the dict of section -> list the dossier keeps (one call reads
    both sections); `manifest` is plugin.json's object, None for a folder with none; `info` takes one line per remark that is no gap."""
    r = _Reader(root, notes, manifest)
    for section in ("commands", "agents"):
        r.section(section)
    if info is not None:
        info.extend(r.info)
    return r.items["commands"], r.items["agents"]
