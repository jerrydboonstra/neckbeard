# Point neckbeard at a plugin

Ask Claude to "vet this plugin" or "should I install X". The skill runs the inventory, which writes a **dossier** (a JSON record of everything it read), then judges the fit. From a clone, you can also run the inventory directly. `tools/vet` writes the finished report; `tools/neckbeard` prints the raw dossier that report is built from ([what it runs, fetches and sends](what-it-reads-and-runs.md#what-it-runs-fetches-and-sends)):

```bash
tools/neckbeard <target> [--project-dir DIR] [--extra-rules PATH] [--out FILE]
tools/neckbeard <target> --live-mcp NAME [--out FILE]
```

`<target>` is one of:

- an **installed plugin**, `name@marketplace` (e.g. `ponytail@ponytail`). It reads `installed_plugins.json` first, falling back to the marketplace manifest when that record has no working `installPath` (true for most directory-source installs, but not all: see [CASE-STUDIES, round 2](../CASE-STUDIES.md#2-neckbeard-itself-before-publishing))
- a **local directory**: an already-cloned repo, a skill pack, a plugin source tree
- a **marketplace** repo (local or a git URL): its plugin is inventoried, not the repo root. When it lists several, `--plugin NAME` picks one; without it, hooks are reported as unknown rather than absent
- a **git URL**, cloned read-only, depth 1, into a temp directory that is gone when the command exits ([what it runs, fetches and sends](what-it-reads-and-runs.md#what-it-runs-fetches-and-sends))

`--project-dir` (default: cwd) is where rule discovery starts. `--extra-rules` adds a file or directory the discovery would otherwise miss.

`--live-mcp NAME` is a separate, explicit trust decision. It starts one local stdio MCP server (a program a plugin can start to give Claude extra tools) that the target declares, lists what the server advertises, and records metadata and schemas only. It never calls a tool. [docs/live-mcp.md](live-mcp.md) has the full limits and the redaction rules. See [What it runs, fetches and sends](what-it-reads-and-runs.md#what-it-runs-fetches-and-sends).

It prints the dossier to stdout, or writes it to `--out FILE` and warns you what it contains. The static default writes nothing else. Live inventory executes target code under your user account; the temporary home reduces accidental access but is not a sandbox, so read the static report first.

**A dossier contains your rules, verbatim.** The comparison needs the text, so the dossier embeds every rule file it discovered: your global `CLAUDE.md`, your project rules, your personal skills, the skills of every plugin you have enabled. A run inside this repo produced 90,533 bytes of exactly that.

It warns you on write and names the files. Do not commit one, and check your `.gitignore` first. This repo's `.gitignore` ignores JSON files by default, so a dossier does not get committed by accident.
