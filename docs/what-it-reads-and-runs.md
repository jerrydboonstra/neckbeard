# What neckbeard reads, runs, fetches and sends

The [README](../README.md#what-it-runs-fetches-and-sends) has the short version. How the limits are kept, and where they stop: [SECURITY.md](../SECURITY.md).

## What it reads, and what it refuses to touch

**The target.** If it carries a plugin manifest, neckbeard reads it as a plugin:

- The skills Claude Code loads from a plugin, and only those: every `skills/*/SKILL.md`; each folder the manifest's `skills` names (one path or a list), with its own `SKILL.md` and each `<name>/SKILL.md` directly under it; and a `SKILL.md` at the plugin's root when the manifest has no `skills` key and there is no `skills/` folder. A manifest path that is not a string, is missing, is not a folder, holds no `SKILL.md`, or leaves the plugin's folder by `..` or a link is not read, and the report says so. A root `SKILL.md` has as companions only the Markdown files beside it (not README.md, CHANGELOG.md and the other project files); the plugin's other folders are not searched for them. It does not walk the whole repo. A plugin built for several agents also ships copies under `.openclaw/`, `.opencode/` and `.cursor/`, and Claude Code never loads those, so counting them would double the plugin's apparent size. Skill folders that only a marketplace's listing names are not checked, and every report on a plugin says so.
- Every command and agent definition, in full, since each is an instruction to a model, and a `CLAUDE.md` at its root.
- Every hook event it registers, from `hooks/hooks.json` and the manifest's `hooks`, and whether `SubagentStart` (the event that fires when a subagent starts, so a hook on it reaches every helper session) is one of them.
- What each hook injects, where a static read can work that out. It follows one hop of local `require()` and rebuilds `path.join(__dirname, ...)` literals.
- Characters a person can't see, in the text it read (each skill and its companion files, each command, agent and rule file, a file past the read cap only up to the cap; scripts and hook files are not scanned). One line under the summary table gives the total and names each file with its line numbers and count, at most 10 places, then "and N more" for the places left out; it is a finding, and no row changes colour. The report prints each such character as its code, such as ‹U+E0064›. Ordinary uses are not marked: the three flags, a joiner inside an emoji or between letters of a script that uses it, a right-to-left mark on a Hebrew or Arabic line, a leading byte-order mark, a single emoji selector, a zero-width space between two Thai, Lao, Myanmar or Khmer characters, and a Mongolian selector after a Mongolian letter. One selector from U+E0100 to U+E01EF directly after a CJK ideograph is also not marked, on purpose: real Japanese text uses them.
- The commands a skill or command file runs as it loads, and the tools its `allowed-tools` lets run unasked (the Hooks card lists each with its file; Live surface colours them, and they change no hook count, Reach or Cost). A load-time command is an inline !`...` whose ! starts the text or follows white space, U+FEFF included (its closing backtick may be on a later line), or a fenced block that opens with ```! anywhere in the text (the command may follow the fence on the same line and the block may close on the same line), in a SKILL.md or a command file written in Markdown (one inside an ordinary code fence, or a ```! line shown inside a longer fence, is counted too; `KEY=!`...`` is not, since the docs say it does not run). `allowed-tools` (its key may be quoted) is read as a space- or comma-separated string, quoted or not (a folded or literal block too), an inline list, or a list with one item per line (at any indent, with blank and comment lines between items), and each item is split the same way; a key given twice or indented, or any other shape, is reported as not read, never as none. Not read for this: companion files, `.toml` commands, agents, hooks set in frontmatter. A SKILL.md or command file that was refused, could not be read, was cut at the read limit, has frontmatter that never closes or an `allowed-tools` that cannot be read, or a folder searched for skills that was not searched, keeps Live surface from green.
- The type of each hook. A command hook runs a script on your machine. An `http` hook sends the event to a web address: the report shows the address (scheme, host, port and path, never a password, query or fragment) and says a hook may reach the network. An `mcp_tool`, `prompt` or `agent` hook is shown by its type (`mcp_tool` with its server and tool). What those four add to a session can't be read from a file, so the report says it is not known. A hook it can't read, such as an unknown type or a missing field, is listed as could not be read; an http hook whose address it can't print still counts as one that may reach the network. The JSON dossier (`inventory.py`'s own output) keeps an http hook's url as written; only the report cuts it.
- Anything its scripts write to disk outside your project.
- Any **MCP server** declared in `.mcp.json` or in the manifest's `mcpServers`, with its name, command and transport. For a name in both, the manifest's is listed. A `mcpServers` given as a path or a list is not followed, and the report says so. This remains declaration-only by default. With the explicit `--live-mcp NAME` option, one contained local stdio server can also be initialized and asked only for its advertised metadata. See [What it runs, fetches and sends](#what-it-runs-fetches-and-sends).

No manifest means a plain pack of rules: neckbeard searches wider for skills, and still checks for hooks, because a directory can carry `hooks/hooks.json` with no manifest at all. A single file works too: point it at someone's `CLAUDE.md` and it compares that file's rules against yours.

**Your rules.** It finds these itself: your global `CLAUDE.md`, the nearest project `CLAUDE.md` above you, every file either one imports with `@path`, your project and personal skills, and the skills of each plugin that project already enables (the ones its manifest loads; a plugin with no readable manifest, or whose marketplace entry has its own `skills` list, is searched wider), whether enabled for you, for the project, locally or by managed settings.

It then sorts every rule the target carries into one bucket:

| bucket | means |
|---|---|
| **duplicate** | the same as something you already run. Drop it, cite the source. |
| **conflict** | contradicts a rule you have, especially a hard stop, an approval gate, or a safety rule. Drop it, name the rule. |
| **new, standing behavior** | new, and describes how to build in general. Propose it as a rule. |
| **new, on-demand behavior** | new, and describes a one-shot job. Propose it as a skill, never a rule and never a hook. |

You get an evaluation, not a patch. **It never edits a rules file, never touches `settings.json`, and never uninstalls or disables anything.** Acting on it is a separate step, and yours. A tool that judges what other plugins do to your config does not get to change your config unasked.

## What it runs, fetches and sends

- **git:** when the target is a git URL, neckbeard runs `git clone --depth 1` of it into a temporary folder. `tools/vet` also runs `git` in the target's folder to name its commit and repo.
- **`--live-mcp NAME`:** only when this option is given, by you or by Claude at your request, neckbeard starts that one local MCP server from the target and asks for its metadata. The server is the target's code, running under your account.
- **`claude -p`:** without `--facts`, `tools/vet` judges in separate Claude sessions and sends the target's text and the reader's rules to Claude on your account.
  - **Reach:** each session runs in an empty folder of its own, with copies of the files it needs. It can use only the Read and Write tools inside that folder, and the session that confirms a conflict has no tools.
  - **Settings:** it loads none of your settings files or MCP servers ([SECURITY.md](../SECURITY.md)).
  - **Version:** these sessions need Claude Code 2.1.358 or later, and `tools/vet` says so if yours is older. A `--facts` report needs no Claude Code.
  - **Login:** on Linux it may copy your login file into a throwaway folder for the run.
- **Files:** `tools/vet` writes the report and its JSON files beside it, replacing those from an earlier run. The skill writes the evaluation and its working files.
- **The installed skill:** it runs `inventory.py` with `python3` in your session. From a plugin install or a linked skill, it may also run `tools/rule-units`, and `tools/vet` on answers your session wrote, which calls no model. It registers no hooks, so it runs only when the skill is used.
