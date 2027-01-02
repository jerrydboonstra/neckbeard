#!/usr/bin/env python3
"""The parts a folder target ships, or a marketplace entry in view declares for it, that neckbeard does not read. It names each one and
where it is, and says which summary rows it keeps off green; it reads inside none. The list of parts is Claude Code's
(https://code.claude.com/docs/en/plugins/manifest-reference, "Fields" and "Standard layout", read 2027-01-01). Stdlib only.

scan(dossier) sets dossier["plugin_parts"] = {"listed": whether a listing in view leads to the folder, "parts": [part]}, a part being
{"label", "where", "kind", "rows", "loaded"} (a dependency also has "marketplace"), and adds the read_status section plugin_parts for
the parts that are loaded."""
import os

from inventory_core import _note, _within, read_json
from inventory_parts import mcp_declarations

ALL = ["cost", "reach", "leaves", "live"]   # the summary rows a part keeps off green; Read completeness follows from the note
THEMES = []
BIN = ["leaves", "live"]
# label, plugin.json's keys, default place, whether the place is a folder, whether the key replaces it, rows
PARTS = (
    ("LSP servers", ("lspServers",), ".lsp.json", False, False, ALL),
    ("monitors", ("experimental.monitors", "monitors"), "monitors/monitors.json", False, True, ALL),
    ("output styles", ("outputStyles",), "output-styles", True, True, ALL),
    ("workflows", ("workflows",), "workflows", True, True, ALL),
    ("themes", ("experimental.themes", "themes"), "themes", True, True, THEMES),
    ("channels", ("channels",), None, False, False, ALL),
    ("programs in bin/", (), "bin", True, False, BIN),
)
# what a marketplace entry can declare beside the parts above
ENTRY_ONLY = (("commands", "commands"), ("agents", "agents"), ("skills", "skills"), ("hooks", "hooks"), ("mcpServers", "MCP servers"))


def _empty(v):
    return v is None or v == [] or v == {} or v == ""


def _value(data, key):
    """The value of a key, "experimental.x" looked for inside an experimental object."""
    if "." in key:
        outer, inner = key.split(".", 1)
        box = data.get(outer)
        return box.get(inner) if isinstance(box, dict) else None
    return data.get(key)


def _part(kind, label, where, rows=ALL, loaded=True, **more):
    return {"kind": kind, "label": label, "where": where, "rows": list(rows), "loaded": loaded, **more}


def _broken_parent(root, rel):
    """True when a folder on the way to `rel` is a link or is not a folder: what is under it is not looked at."""
    head = root
    for name in rel.split("/")[:-1]:
        head = os.path.join(head, name)
        if not os.path.lexists(head):
            return False
        if os.path.islink(head) or not os.path.isdir(head):
            return True
    return False


def _there(root, rel, folder):
    """Whether a default place counts as there. A link is never followed, and counts as there."""
    if _broken_parent(root, rel):
        return True
    p = os.path.join(root, rel)
    if not os.path.lexists(p):
        return False
    if not folder or os.path.islink(p) or not os.path.isdir(p):
        return True
    try:
        return bool(os.listdir(p))
    except OSError:
        return True


def _names_place(root, value, rel):
    """Whether a key's own string, or one in its list, resolves to the default place, inside it or above it."""
    place = os.path.realpath(os.path.join(root, rel))
    for v in value if isinstance(value, list) else [value]:
        if not isinstance(v, str) or "\x00" in v:
            continue
        try:
            got = os.path.realpath(os.path.join(root, v))
        except ValueError:   # a value that can't be a path names no place
            continue
        if got == place or got.startswith(place + os.sep) or place.startswith(got + os.sep):
            return True
    return False


def _manifest(root):
    """(plugin.json's object, or {}; the relative path of one that is there and can't be read, or None)."""
    folder = os.path.join(root, ".claude-plugin")
    unreadable = None
    if os.path.lexists(folder) and (not os.path.isdir(folder) or not _within(folder, root)):
        unreadable = ".claude-plugin/plugin.json"
    data = None
    for rel in (".claude-plugin/plugin.json", "plugin.json"):
        p = os.path.join(root, rel)
        if not os.path.lexists(p):
            continue
        got = read_json(p) if os.path.isfile(p) and _within(p, root) else None
        if isinstance(got, dict):
            data = got
            break
        # the root plugin.json stands in only when there is no .claude-plugin one
        if rel != "plugin.json" or not os.path.lexists(os.path.join(root, ".claude-plugin", "plugin.json")):
            unreadable = unreadable or rel
    return data or {}, unreadable


def _entries(listing_root, root):
    """(the entries of listing_root's marketplace.json whose source leads to `root`, the relative path of the file when it is there and
    can't be read or None)."""
    rel = ".claude-plugin/marketplace.json"
    p = os.path.join(listing_root, rel)
    if not os.path.lexists(p):
        return [], None
    data = read_json(p) if os.path.isfile(p) and _within(p, listing_root) else None
    entries = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return [], rel
    meta = data.get("metadata")
    base = meta.get("pluginRoot") if isinstance(meta, dict) else None
    out = []
    for e in entries:
        src = e.get("source") if isinstance(e, dict) else None
        if not isinstance(src, str) or "://" in src or "\x00" in src:
            continue
        tries = [src]
        if isinstance(base, str) and "/" not in src and "\x00" not in base:   # pluginRoot goes in front of a bare name only
            tries.append(os.path.join(base, src))
        for s in tries:
            d = os.path.normpath(os.path.join(listing_root, s))
            if _within(d, listing_root) and os.path.realpath(d) == os.path.realpath(root):
                out.append(e)
                break
    return out, None


def _dependencies(value, where):
    """One part for each plugin that is installed along; a value of a wrong shape is named as it stands."""
    if _empty(value):
        return []
    out = []
    for d in value if isinstance(value, list) else [value]:
        name, market = None, None
        if isinstance(value, list) and isinstance(d, str):
            name, _, market = d.rpartition("@") if "@" in d[1:] else (d, "", None)
        elif isinstance(value, list) and isinstance(d, dict) and isinstance(d.get("name"), str):
            name, market = d["name"], d.get("marketplace")
        if not name:
            name, market = f"dependencies given as {str(d)[:60]}", None
        out.append(_part("dependency", name[:80], where, marketplace=str(market)[:80] if market else None))
    return out


def _own_parts(root, manifest):
    """The parts the folder ships: by plugin.json's keys, and by the default places."""
    out = []
    for label, keys, rel, folder, replaces, rows in PARTS:
        set_keys = [(k, _value(manifest, k)) for k in keys]
        set_keys = [(k, v) for k, v in set_keys if not _empty(v)]
        out += [_part("key", label, f"plugin.json's {k}", rows) for k, _ in set_keys]
        if rel and _there(root, rel, folder):
            shown = rel + "/" if folder else rel
            unloaded = replaces and set_keys and not any(_names_place(root, v, rel) for _, v in set_keys)
            if unloaded:
                out.append(_part("unloaded", label, f"{shown} is there and not loaded (plugin.json's {set_keys[0][0]} replaces it)", [], False))
            else:
                out.append(_part("place", label, shown, rows))
    box = manifest.get("experimental")
    if not _empty(box) and not isinstance(box, dict):
        out.append(_part("key", "experimental", "plugin.json's experimental"))
    return out + _dependencies(manifest.get("dependencies"), "plugin.json")


def _entry_parts(entry):
    name = str(entry.get("name") or "(unnamed)")[:80]
    out = []

    def put(label, rows=ALL):
        out.append(_part("entry", label, name, rows))

    for label, keys, _, _, _, rows in PARTS:
        if any(not _empty(_value(entry, k)) for k in keys):
            put(label, rows)
    for key, label in ENTRY_ONLY:
        if not _empty(entry.get(key)):
            put(label)
    box = entry.get("experimental")
    if not _empty(box) and not isinstance(box, dict):
        put("experimental")
    return out + _dependencies(entry.get("dependencies"), f"the listing's entry {name}")


def _unread_declarations(root, manifest, hooks):
    """A hooks or mcpServers declaration that the report says it could not read or follow."""
    out = []
    hooks = hooks if isinstance(hooks, dict) else {}
    ref = manifest.get("hooks")
    missing = [r for r in (ref if isinstance(ref, list) else [ref])
               if isinstance(r, str) and ("\x00" in r or not os.path.isfile(os.path.normpath(os.path.join(root, r))))]
    if missing or hooks.get("parse_error") or hooks.get("refused") or hooks.get("source_errors"):
        out.append(_part("declaration", "hooks declaration", "plugin.json's hooks or a hooks file"))
    places = sorted({place for place, _, _ in mcp_declarations(manifest, root)["problems"]})
    out += [_part("declaration", "MCP server declaration", place) for place in places]
    return out


def scan(dossier):
    """Name the folder target's unread parts. A single rule file has none."""
    listings = dossier.pop("_listing_roots", [])
    notes = dossier.get("_read_notes")
    if dossier.get("kind") == "rule-file" or notes is None:
        return
    root = dossier["path"]
    manifest, bad_manifest = _manifest(root)
    parts = _own_parts(root, manifest)
    listed, bad_listings, seen = False, [], set()
    for listing_root in [root, *listings]:
        if os.path.realpath(listing_root) in seen:
            continue
        seen.add(os.path.realpath(listing_root))
        entries, bad = _entries(listing_root, root)
        listed = listed or bool(entries)
        for e in entries:
            parts += _entry_parts(e)
        if bad:
            bad_listings.append(bad)
    parts += _unread_declarations(root, manifest, dossier.get("hooks"))
    unreadable = [_part("unreadable", "an unreadable plugin.json", bad_manifest)] if bad_manifest else []
    unreadable += [_part("unreadable", "an unreadable marketplace.json", bad) for bad in bad_listings[:1]]
    parts = unreadable + parts
    dossier["plugin_parts"] = {"listed": listed, "parts": parts}
    for p in parts:
        if p["loaded"]:
            notes.setdefault("plugin_parts", [])
            _note(notes["plugin_parts"], f"{p['where']}: {p['label']}, not read",
                  cause="target-fault" if p["kind"] == "unreadable" else "tool-limit")
