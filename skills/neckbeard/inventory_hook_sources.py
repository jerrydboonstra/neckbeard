#!/usr/bin/env python3
"""Where a plugin's hooks come from, for the hooks reader in inventory_hooks.py. Claude Code loads hooks/hooks.json and then
adds what plugin.json's "hooks" says, so both are read, each source on its own: one that cannot be read never hides another.
Stdlib only."""
import os

from inventory_core import _note, _within, read_json
from inventory_mods import events_of, read_mods

INLINE = "plugin.json (inline hooks)"
BY_HAND = "; read it by hand"


def _identity(path):
    """The same file under another spelling (a link, "..", another case on a case-blind disk) gives the same answer."""
    st = os.stat(path)
    return st.st_dev, st.st_ino


def _refs(ref):
    return ref if isinstance(ref, list) else [ref] if ref else []


def read_sources(plugin_root, ref, notes):
    """(read, errors, mods) for hooks/hooks.json and each value of plugin.json's "hooks" (REF), in that order.
    read: [(name, events)], each file once. errors: [{"file", "key", "reason", "cause"}], one per source that could not
    be read; "key" is the dossier key the reason goes under when nothing at all was read. mods: every mod the sources list,
    each path once, or None when none has "modules". A mod's path starts from the folder of the hooks file AS NAMED, so
    the mods are read for every spelling of a file, even one whose hooks are already counted."""
    read, errors, mods, seen, seen_mods = [], [], None, set(), set()

    def bad(name, reason, key="parse_error", cause="target-fault"):
        errors.append({"file": name, "key": key, "reason": reason, "cause": cause})

    default = os.path.join(plugin_root, "hooks", "hooks.json")
    entries = [(default, True)] if os.path.isfile(default) or (ref and os.path.lexists(default)) else []
    entries += [(r, False) for r in _refs(ref)]
    listed = isinstance(ref, list)
    for value, is_default in entries:
        again = False
        in_list = listed and not is_default
        if isinstance(value, dict):
            name, data, base = INLINE, value, plugin_root
        elif isinstance(value, str):
            path = os.path.normpath(value if is_default else os.path.join(plugin_root, value))
            name, base = os.path.relpath(path, plugin_root), os.path.dirname(path)
            # Every spelling is checked for leaving the plugin before any file is compared or opened.
            if not _within(path, plugin_root):
                bad(name, "hooks file resolves outside the target tree; not read", "refused", "tool-limit")
                continue
            if not os.path.isfile(path):
                if in_list:
                    bad(name, "hooks file is missing or not valid JSON" + BY_HAND)
                elif is_default:
                    bad(name, "hooks file is not a readable file" + BY_HAND)
                else:
                    bad(name, f"hooks path {value} in plugin.json not found" + BY_HAND)
                continue
            again = _identity(path) in seen
            seen.add(_identity(path))
            data = read_json(path)
            if data is None:
                if not again:
                    bad(name, ("hooks file is missing or not valid JSON" if in_list else
                               "hooks file exists but is not valid JSON") + BY_HAND)
                continue
        else:
            what = "an entry of plugin.json's \"hooks\"" if listed else "plugin.json's \"hooks\""
            bad("plugin.json", f"{what} is a {type(value).__name__}, neither a path nor an object of events" + BY_HAND)
            continue
        events = events_of(data)
        if not isinstance(events, dict):
            # Name the value that is actually wrong. Reporting the file's own type produced "parsed as dict, not an
            # object of events" for {"hooks": []}, which contradicts itself. See CASE-STUDIES.md, round 8.
            inner = data.get("hooks") if isinstance(data, dict) else data
            if not again:
                bad(name, ("hooks entry is not an object of event names" if in_list else
                           f"events container is {type(inner).__name__}, expected an object of event names") + BY_HAND)
            continue
        found, noted = [], set(notes or ())
        got = read_mods(data, base, plugin_root, name, found)
        if got is not None:
            mods = mods or []
            mods.extend(m for m in got if m["path"] not in seen_mods)
        if notes is not None and not (again and not got):
            notes.extend(n for n in found if n not in noted)   # a mod another source already listed has its note
        seen_mods.update(m["path"] for m in got or [])
        if not again:
            read.append((name, events))
    return read, errors, mods
