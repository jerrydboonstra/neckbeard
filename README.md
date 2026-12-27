![A bearded developer under a desk lamp, arms crossed, scowling at a terminal full of struck-out lines.](./assets/logo.webp)

# neckbeard

[![release](https://img.shields.io/github/v/release/jerrydboonstra/neckbeard)](https://github.com/jerrydboonstra/neckbeard/releases/latest) [![license: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![CI](https://github.com/jerrydboonstra/neckbeard/actions/workflows/self-check.yml/badge.svg?branch=release/v2.0.7)](https://github.com/jerrydboonstra/neckbeard/actions/workflows/self-check.yml) [![CodeQL](https://github.com/jerrydboonstra/neckbeard/actions/workflows/codeql.yml/badge.svg?branch=release/v2.0.7)](https://github.com/jerrydboonstra/neckbeard/actions/workflows/codeql.yml) [![neckbeard report](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjerrydboonstra%2Fneckbeard%2FHEAD%2Fdocs%2Fneckbeard-badge.json)](docs/neckbeard-report.md)

> **I read the whole thing. You’re welcome.**
>
> Reads the plugin. Writes the verdict. Edits nothing.

Before you install a plugin into Claude Code, neckbeard reads it and lists what it would add to every session. It can also check the plugin's rules against yours. It changes nothing.

- **Facts report:** the hooks a plugin has, the text it injects, the sessions and subagents it reaches, and the files it may write outside your project. It says which parts it could not read, and ends its first section with a prompt you can paste to check the plugin against your own rules.
- **Fit report:** each rule the plugin carries, compared with the rules you already run: which duplicate one of yours, which contradict one, and which are new. It needs your own rules.

What a hook, a subagent and the other report terms mean: [docs/report-terms.md](docs/report-terms.md).

**Tested by trying to break it, fifteen times, and every round is published.** Each [case study](CASE-STUDIES.md) shows what the tool printed and what that round cost it: the bug, the version that fixed it, and the check that guards it now.

## What it adds to your sessions

One skill, no hooks and no agents. A tool that catches plugins for running in the background cannot run in the background. It works when you ask, reports, and stops.

The sizes are the same whichever way you install it, by its [published report](docs/neckbeard-report.md) (tokens estimated as bytes / 4):

- **In every session:** the skill's description, 764 characters, about 190 tokens. That is all Claude Code loads to know the tool is there.
- **Each time you use it:** the skill file, 17,832 bytes, about 4,460 tokens.

## Install

There are two ways, a skill or a plugin. The skill is the simplest to understand; the plugin is the one to pick, since only it can count on having the scripts that build the full report. Install one, not both, or you have the same skill twice.

| | As a skill | As a plugin (recommended) |
|---|---|---|
| **Install** | clone the repo, link one folder | one line in Claude Code |
| **Call it as** | `/neckbeard` | `/neckbeard:neckbeard` |
| **Fit report** | often written by Claude, by hand | colours, counts and verdict set by code |
| **Update** | `git pull` in the clone | `claude plugin update neckbeard@neckbeard` |
| **Remove** | delete the link and the clone | `claude plugin uninstall neckbeard@neckbeard` |

### As a skill

A skill is a folder of instructions that Claude Code reads when you ask for it. Clone the repo and link the folder:

```bash
git clone https://github.com/jerrydboonstra/neckbeard.git ~/src/neckbeard
mkdir -p ~/.claude/skills
ln -s ~/src/neckbeard/skills/neckbeard ~/.claude/skills/neckbeard
```

**What you give up:** the scripts that set the report's colours, counts and verdict are in the clone's `tools/` folder, outside the skill's own. Claude doesn't always find them through the link, and never from a copied folder. Then it writes the report by hand, in plain Markdown, and says the colours and counts are its own.

### As a plugin (recommended)

The same skill, with its scripts beside it, so code sets the report's colours, counts and verdict. There is no clone to keep, and you can turn it off or remove it from `/plugin`.

**Paste into Claude Code** (in the terminal, or in the Code tab of the Claude desktop app):

> Install the plugin neckbeard from the marketplace jerrydboonstra/neckbeard: run `claude plugin marketplace add jerrydboonstra/neckbeard`, then `claude plugin install neckbeard@neckbeard`. Check that `python3 --version` is 3.11 or later, and if it isn't, tell me in plain words how to get it. Then tell me to run /reload-plugins, and that I can say "vet this plugin" with a plugin's name or folder.

**Or type one line in Claude Code** (version 2.1.275 or later):

```text
/plugin install neckbeard --marketplace jerrydboonstra/neckbeard
```

It asks you to confirm the marketplace (press `y`), then where to install: pick "for you", the first option.

**Or run two lines in a shell:**

```bash
claude plugin marketplace add jerrydboonstra/neckbeard
claude plugin install neckbeard@neckbeard
```

Claude Code doesn't update it by itself unless you turn that on: open `/plugin`, go to Marketplaces and pick neckbeard.

### What it needs

Claude Code and Python 3.11 or later (standard library only), plus git to read a plugin from a git URL. It is tested on macOS and, in CI, Linux.

### Then ask it

Say "vet this plugin" to Claude, with a plugin's name, folder or git URL. That gives you the fit report, against your own rules. [Point it at the next plugin](#point-it-at-the-next-plugin-before-you-install-it) has the details.

## See a sample report before you install

These three lines write a facts report to `report.md` and print it. The sample is neckbeard's report on itself, since you will have just cloned it:

```bash
git clone https://github.com/jerrydboonstra/neckbeard && cd neckbeard
tools/vet . report.md --facts
cat report.md
```

To read another plugin, put its folder in place of the `.`. It needs Python 3.11 or later and no login. See [What it runs, fetches and sends](#what-it-runs-fetches-and-sends).

The report opens with a title, a header line (date, the plugin's version and commit or release tag, and the neckbeard version that made it), and a contents list. Three layers follow:

- **How it affects everyone:** five rows (cost, reach, leaves state, live surface, and read completeness). Below them, **How it affects you** gives you a prompt, and the same thing as shell lines, to check the plugin against your own rules. A fit report is already judged against one set of rules, so its five rows sit under "How it affects you".
- **What it adds:** one card each for the text it injects, hooks, subagents and commands, the state it may leave, what it reaches outside the session, and its source. Each card says whether neckbeard read it in full, read it in part, or left something unread. "State it may leave" shows the colour of the leaves state row instead, and says in words when it was not read in full.
- **Where it takes a position:** the topics its instruction files and hook templates take a position on, from a fixed list, with no judgement.

Here is neckbeard's own report, cut down to its summary rows and one line per card ([the full report](docs/neckbeard-report.md) lists every skill and file):

<!-- report:docs/neckbeard-report -->
> # 🔍 neckbeard
>
> `2026-11-29` · [jerrydboonstra/neckbeard](https://github.com/jerrydboonstra/neckbeard) 2.0.7 @ `v2.0.7` · made by neckbeard 2.0.7
>
> | | Row | In short |
> |---|---|---|
> | 🟩 | Cost | adds 764 characters to every session, ~191 tokens (764 characters of skill descriptions, 0 agent descriptions, 0 rule files, 0 hook text) |
> | 🟩 | Reach | on demand only |
> | 🟧 | Leaves state | 56 files write state (to: settings, temp, working folder, other absolute path, device, unknown); 3 more mention a home or config path, no write seen |
> | 🟩 | Live surface | no hook commands, MCP servers or mods found |
> | 🟩 | Read completeness | read in full |
>
> - 🟢 **Injects** · 1 skill · ~4458 tokens on demand · ~764 chars of skill descriptions every session · hook text read in full
> - 🟢 **Hooks** · 0 hooks · read in full
> - 🟢 **Subagents and commands** · no agents · 0 commands
> - 🟧 **State it may leave** · 56 files write state; 3 files mention a home or config path · 13 named
> - 🟢 **Reaches outside the session** · no MCP servers
> - 🟢 **Source** · plugin · neckbeard 2.0.7 from plugin.json · commit v2.0.7 · no marketplace
<!-- /report -->

How to publish your plugin's report and its badge, and how a repo declares test fixtures: [docs/publish-your-report.md](docs/publish-your-report.md#declared-fixtures).

A fit verdict needs the rules you already run, so a facts report gives none. To get one, paste the prompt from the report's "How it affects you" into Claude Code, point neckbeard at your own rules with `--reader DIR` (a folder of rules standing in for yours), or ask Claude to "vet this plugin" once neckbeard is [installed](#install).

[docs/report-terms.md](docs/report-terms.md) defines the words in the report (**Injects**, **Hook-injected text**, **Writes**, **MCP servers**).

The [gallery](examples/README.md) has seven public plugins and skill packs as facts reports, and neckbeard's fit report on itself, as a labelled demo of what a fit report looks like.

Building a plugin of your own? **[PLUGIN-GUIDE.md](PLUGIN-GUIDE.md)** lists what neckbeard looks for under each of the sample reader's rules and on each card, and gives a ledger format for recording, rule by rule, how far your plugin means to comply.

## What it runs, fetches and sends

- **git:** when the target is a git URL, neckbeard runs `git clone --depth 1` of it into a temporary folder. `tools/vet` also runs `git` in the target's folder to name its commit and repo.
- **`--live-mcp NAME`:** only when this option is given, by you or by Claude at your request, neckbeard starts that one local MCP server from the target and asks for its metadata. The server is the target's code, running under your account.
- **`claude -p`:** without `--facts`, `tools/vet` judges in separate Claude sessions and sends the target's text and the reader's rules to Claude on your account.
  - **Reach:** each session runs in an empty folder of its own, with copies of the files it needs. It can use only the Read and Write tools inside that folder, and the session that confirms a conflict has no tools.
  - **Settings:** it loads none of your settings files or MCP servers ([SECURITY.md](SECURITY.md)).
  - **Version:** these sessions need Claude Code 2.1.358 or later, and `tools/vet` says so if yours is older. A `--facts` report needs no Claude Code.
  - **Login:** on Linux it may copy your login file into a throwaway folder for the run.
- **Files:** `tools/vet` writes the report and its JSON files beside it, replacing those from an earlier run. The skill writes the evaluation and its working files.
- **The installed skill:** it runs `inventory.py` with `python3` in your session. From a plugin install, and from a linked skill that finds them, it may also run `tools/rule-units`, and `tools/vet` on answers your session wrote, which calls no model. It registers no hooks, so it runs only when the skill is used.

## Point it at the next plugin before you install it

Ask Claude to "vet this plugin" or "should I install X". The skill runs the inventory, which writes a **dossier** (a JSON record of everything it read), then judges the fit. From a clone, you can also run the inventory directly. `tools/vet` (above) writes the finished report; `tools/neckbeard` prints the raw dossier that report is built from ([what it runs, fetches and sends](#what-it-runs-fetches-and-sends)):

```bash
tools/neckbeard <target> [--project-dir DIR] [--extra-rules PATH] [--out FILE]
tools/neckbeard <target> --live-mcp NAME [--out FILE]
```

`<target>` is one of:

- an **installed plugin**, `name@marketplace` (e.g. `ponytail@ponytail`). It reads `installed_plugins.json` first, falling back to the marketplace manifest when that record has no working `installPath` (true for most directory-source installs, but not all: see [CASE-STUDIES, round 2](CASE-STUDIES.md#2-neckbeard-itself-before-publishing))
- a **local directory**: an already-cloned repo, a skill pack, a plugin source tree
- a **marketplace** repo (local or a git URL): its plugin is inventoried, not the repo root. When it lists several, `--plugin NAME` picks one; without it, hooks are reported as unknown rather than absent
- a **git URL**, cloned read-only, depth 1, into a temp directory that is gone when the command exits ([what it runs, fetches and sends](#what-it-runs-fetches-and-sends))

`--project-dir` (default: cwd) is where rule discovery starts. `--extra-rules` adds a file or directory the discovery would otherwise miss.

`--live-mcp NAME` is a separate, explicit trust decision. It starts one local stdio MCP server (a program a plugin can start to give Claude extra tools) that the target declares, lists what the server advertises, and records metadata and schemas only. It never calls a tool. [docs/live-mcp.md](docs/live-mcp.md) has the full limits and the redaction rules. See [What it runs, fetches and sends](#what-it-runs-fetches-and-sends).

It prints the dossier to stdout, or writes it to `--out FILE` and warns you what it contains. The static default writes nothing else. Live inventory executes target code under your user account; the temporary home reduces accidental access but is not a sandbox, so read the static report first.

**A dossier contains your rules, verbatim.** The comparison needs the text, so the dossier embeds every rule file it discovered: your global `CLAUDE.md`, your project rules, your personal skills, the skills of every plugin you have enabled. A run inside this repo produced 90,533 bytes of exactly that.

It warns you on write and names the files. Do not commit one, and check your `.gitignore` first. This repo's `.gitignore` ignores JSON files by default, so a dossier does not get committed by accident.

## How it was tested

Fifteen rounds, some against real plugins and some against neckbeard itself. **[CASE-STUDIES.md](./CASE-STUDIES.md)** has every round, including the false claims it caught in its own docs.

Rounds: [ponytail](CASE-STUDIES.md#1-ponytail-the-one-that-started-it) · [itself](CASE-STUDIES.md#2-neckbeard-itself-before-publishing) · [superpowers](CASE-STUDIES.md#3-obrasuperpowers-the-large-one) · [a random pick](CASE-STUDIES.md#4-koz-tvviral-launch-pipeline-the-random-one) · [claude-security](CASE-STUDIES.md#5-claude-security-anthropics-own-security-plugin) · [all 39 Anthropic plugins](CASE-STUDIES.md#6-all-39-anthropic-first-party-plugins-the-sweep) · [built to break](CASE-STUDIES.md#7-purpose-built-directories-attacking-the-unexercised-branches) · [a crash and a lie](CASE-STUDIES.md#8-the-last-unexercised-branches-a-crash-and-a-lie) · [independent audit](CASE-STUDIES.md#9-an-independent-audit-the-one-that-found-the-most) · [judgment](CASE-STUDIES.md#10-the-judgment-half-the-first-thing-that-passed) · [judgment, hard case](CASE-STUDIES.md#11-the-judgment-half-again-on-the-hard-case) · [the fix that regressed](CASE-STUDIES.md#12-the-fix-that-was-the-regression) · [sealed fixture](CASE-STUDIES.md#13-the-last-claim-resting-on-the-builders-word) · [before going public](CASE-STUDIES.md#14-before-going-public-the-tests-that-tested-the-wrong-thing) · [four pstack ports](CASE-STUDIES.md#15-four-pstack-ports-hooks-where-the-manifest-did-not-say)

- **Who reviewed it:** AI agents only. Each was a separate Claude session that had not written the code. The only outside user ran an early version and hit bugs that later rounds fixed.
- **Hardest round:** the ninth, the first by a session outside the build. Eleven problems, four published claims proved false, one of them a path that could leak 90,533 bytes of private rules into a public repo.
- **The code:** checked against the filesystem. Every self-check case has been seen to fail with the code it guards broken.
- **The judgment:** graded blind against two sealed fixtures (test sets with known answers, built by separate sessions; the author has never seen the answers). On the 31 items of the second graded with and without neckbeard's instructions, the instructions scored 30 and the same model without them scored 16 ([the scores and data](CASE-STUDIES.md#14-before-going-public-the-tests-that-tested-the-wrong-thing)).

## What it reads, and what it refuses to touch

**The target.** If it carries a plugin manifest, neckbeard reads it as a plugin:

- Every `skills/*/SKILL.md`, at the standard path only. It does not walk the whole repo. A plugin built for several agents also ships copies under `.openclaw/`, `.opencode/` and `.cursor/`, and Claude Code never loads those, so counting them would double the plugin's apparent size.
- Every command and agent definition, in full, since each is an instruction to a model, and a `CLAUDE.md` at its root.
- Every hook event it registers, and whether `SubagentStart` (the event that fires when a subagent starts, so a hook on it reaches every helper session) is one of them.
- What each hook injects, where a static read can work that out. It follows one hop of local `require()` and rebuilds `path.join(__dirname, ...)` literals.
- Anything its scripts write to disk outside your project.
- Any **MCP server** the manifest declares, with its name, command and transport. This remains declaration-only by default. With the explicit `--live-mcp NAME` option, one contained local stdio server can also be initialized and asked only for its advertised metadata. See [What it runs, fetches and sends](#what-it-runs-fetches-and-sends).

No manifest means a plain pack of rules: neckbeard searches wider for skills, and still checks for hooks, because a directory can carry `hooks/hooks.json` with no manifest at all. A single file works too: point it at someone's `CLAUDE.md` and it compares that file's rules against yours.

**Your rules.** It finds these itself: your global `CLAUDE.md`, the nearest project `CLAUDE.md` above you, every file either one imports with `@path`, your project and personal skills, and the skills of every plugin that project already enables, whether enabled for you, for the project, locally or by managed settings.

It then sorts every rule the target carries into one bucket:

| bucket | means |
|---|---|
| **duplicate** | the same as something you already run. Drop it, cite the source. |
| **conflict** | contradicts a rule you have, especially a hard stop, an approval gate, or a safety rule. Drop it, name the rule. |
| **new, standing behavior** | new, and describes how to build in general. Propose it as a rule. |
| **new, on-demand behavior** | new, and describes a one-shot job. Propose it as a skill, never a rule and never a hook. |

You get an evaluation, not a patch. **It never edits a rules file, never touches `settings.json`, and never uninstalls or disables anything.** Acting on it is a separate step, and yours. A tool that judges what other plugins do to your config does not get to change your config unasked.

## What it does not do

It cannot read an **MCP connector**. Its whole pipeline assumes a target you can clone and grep, and a connector is a live service whose code runs on someone else's machine. Nothing local to read, so nothing it can honestly report. That gap is real and named rather than papered over.

It does not see a subagent dispatch **described in a skill's prose**. A plugin can instruct the main session to call the `Agent` tool twenty times and still report `agents: []`, because it declares no agent files. Zero declared agents is not zero agent behavior.

It resolves hook injection **statically, or says it could not**. A hook that builds its path at runtime from state gets flagged for a human to read, not guessed at.

## Why

I nearly installed [ponytail](https://github.com/DietrichGebert/ponytail), the lazy-senior-dev persona plugin, which at the time injected about 1,300 tokens into every session and every subagent, permanently.

I asked an LLM to compare its rules with mine, and the answer was a list of overlaps and clashes with rules I rely on (never act on something risky without my approval). I had no good way to tell whether that answer was right.

So I copied the rules I wanted into my config as plain text, deleted the plugin, and wrote neckbeard to make that comparison something you can check: every call cites the rule on each side.

The method is [Yanhua's](https://x.com/yanhua1010/status/2094612609932910828), who did the same audit by hand, against his own config, and published it. See [ATTRIBUTION.md](./ATTRIBUTION.md).

## The name

The name is the developer who reads all of your hook code first, and wants the smallest set of good rules and nothing else.

## License

MIT. See [LICENSE](./LICENSE) and [ATTRIBUTION.md](./ATTRIBUTION.md).

Version history, and why the number is high for a first release: [CHANGELOG.md](CHANGELOG.md).
