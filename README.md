![A bearded developer under a desk lamp, arms crossed, scowling at a terminal full of struck-out lines.](https://jerryboonstra.com/readme/neckbeard/logo-v1.webp)

# neckbeard

[![release](https://img.shields.io/github/v/release/jerrydboonstra/neckbeard)](https://github.com/jerrydboonstra/neckbeard/releases/latest) [![license: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![CI](https://github.com/jerrydboonstra/neckbeard/actions/workflows/self-check.yml/badge.svg?branch=release/v2.2.0)](https://github.com/jerrydboonstra/neckbeard/actions/workflows/self-check.yml) [![CodeQL](https://github.com/jerrydboonstra/neckbeard/actions/workflows/codeql.yml/badge.svg?branch=release/v2.2.0)](https://github.com/jerrydboonstra/neckbeard/actions/workflows/codeql.yml) [![neckbeard report](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjerrydboonstra%2Fneckbeard%2FHEAD%2Fdocs%2Fneckbeard-badge.json)](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/neckbeard-report.md)

**Reads the plugin. Writes the verdict. Edits nothing.**

> I read the whole thing. You’re welcome.

A Claude Code plugin can add text to every session, run hooks, and carry rules that clash with yours.

neckbeard reads one before you install it, lists what it adds, and checks its rules against your `CLAUDE.md` and skills. It cites both rules so you can check, and never edits your rules or settings.

- **Facts report:** the hooks a plugin has, the text it injects, the sessions and subagents it reaches, and the files it may write outside your project. It says which parts it could not read. You run it from a clone, with nothing installed.
- **Fit report:** each rule the plugin carries, compared with yours: which duplicate one, which contradict one, and which are new. Install neckbeard and say "vet this plugin".

What a hook, a subagent and the other report terms mean: [docs/report-terms.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/report-terms.md).

## What it adds to your sessions

One skill, no hooks and no agents. A tool that catches plugins for running in the background cannot run in the background. It works when you ask, reports, and stops.

The sizes are the same whichever way you install it, by its [published report](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/neckbeard-report.md) (tokens estimated as bytes / 4):

- **In every session:** the skill's description, 764 characters, about 190 tokens.
- **Each time you use it:** the skill file, 17,896 bytes, about 4,470 tokens.

## See a sample report before you install

This is what neckbeard found when it read itself. It adds about 190 tokens to every session and runs only when you ask. The orange row counts files that write to disk: mostly neckbeard's own tests, then scripts such as the one that writes this report.

<!-- report:docs/neckbeard-report -->
> # 🔍 neckbeard
>
> `2027-01-02` · [jerrydboonstra/neckbeard](https://github.com/jerrydboonstra/neckbeard) 2.2.0 @ `v2.2.0` · made by neckbeard 2.2.0
>
> | | Row | In short |
> |---|---|---|
> | 🟩 | Cost | adds 764 characters to every session, ~191 tokens (764 characters of skill descriptions, 0 agent descriptions, 0 rule files, 0 hook text) |
> | 🟩 | Reach | on demand only |
> | 🟧 | Leaves state | 84 files write state (to: settings, temp, working folder, other absolute path, device, unknown); 3 more mention a home or config path, no write seen |
> | 🟩 | Live surface | no hook commands, MCP servers or mods found |
> | 🟩 | Read completeness | read in full |
>
> - 🟢 **Injects** · 1 skill · ~4474 tokens on demand · ~764 chars of skill descriptions every session · hook text read in full
> - 🟢 **Hooks** · 0 hooks · read in full
> - 🟢 **Subagents and commands** · no agents · 0 commands
> - 🟧 **State it may leave** · 84 files write state; 3 files mention a home or config path · 13 named
> - 🟢 **Reaches outside the session** · no MCP servers
> - 🟢 **Source** · plugin · neckbeard 2.2.0 from plugin.json · commit v2.2.0 · no marketplace
<!-- /report -->

That is the top of a facts report: [the full one](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/neckbeard-report.md). The [gallery](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/examples/README.md) has seven more, and a fit report.

To make one yourself, put any plugin's folder in place of the `.`:

```bash
git clone https://github.com/jerrydboonstra/neckbeard && cd neckbeard
tools/vet . report.md --facts
cat report.md
```

It needs Python 3.11 or later and no login. The report includes a prompt you can paste to check that plugin against your rules.

## Install

Pick the plugin: Claude Code installs, updates and removes it with one command each. Pick the skill only if you'd rather not add a marketplace or a plugin. Both write the same report and add the same amount to your sessions. Install one, not both, or you have the same skill twice.

### As a plugin (recommended)

Type this in Claude Code (version 2.1.275 or later):

```text
/plugin install neckbeard --marketplace jerrydboonstra/neckbeard
```

It asks you to confirm the marketplace (press `y`), then where to install: pick "for you", the first option.

On an older Claude Code, or if you'd rather Claude did it, paste this instead:

```text
Install the plugin neckbeard for me:

1. Run: claude plugin marketplace add jerrydboonstra/neckbeard
2. Run: claude plugin install neckbeard@neckbeard
3. Check that python3 --version is 3.11 or later.
   If it isn't, tell me in plain words how to get it.

Then tell me to run /reload-plugins, and that I can say
"vet this plugin" with a plugin's name or folder.
```

It works in the terminal and in the Code tab of the Claude desktop app.

- **You get:** the skill and the scripts that build its report, so code sets the colours, counts and verdict.
- **Call it:** `/neckbeard:neckbeard`
- **Update:** `claude plugin update neckbeard@neckbeard`. Claude Code won't do it by itself unless you turn that on: open `/plugin`, go to Marketplaces and pick neckbeard.
- **Remove:** `claude plugin uninstall neckbeard@neckbeard`

### As a skill

Pick this when you'd rather not add a marketplace or a plugin, and want a folder you can open and read. Clone the repo and link the skill's folder:

```bash
git clone https://github.com/jerrydboonstra/neckbeard.git ~/src/neckbeard
mkdir -p ~/.claude/skills
ln -s ~/src/neckbeard/skills/neckbeard ~/.claude/skills/neckbeard
```

- **You get:** the same skill and the same report, under a shorter name.
- **You give up:** Claude Code looking after it. The skill needs the clone, so leave the clone where it is. Link the folder, don't copy it: a copy can't reach the scripts that build the report, so Claude writes it by hand.
- **Call it:** `/neckbeard`
- **Update:** `git -C ~/src/neckbeard pull`
- **Remove:** `rm ~/.claude/skills/neckbeard`, then delete the clone.

### What it needs

Claude Code and Python 3.11 or later (standard library only), plus git to read a plugin from a git URL. It is tested on macOS and, in CI, Linux.

A facts report calls no model. A fit report sends the plugin's text, and the rules it is judged against, to Claude on your account: see [What it runs, fetches and sends](#what-it-runs-fetches-and-sends).

## Point it at the next plugin before you install it

Say "vet this plugin" or "should I install X" to Claude, with an installed plugin's name, a folder, a marketplace repo or a git URL. You get the fit report.

From a clone, `tools/vet` writes the finished report and `tools/neckbeard` prints the raw record it is built from, called a dossier. Targets and options: [docs/point-it-at-a-plugin.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/point-it-at-a-plugin.md).

**Every fit report leaves a dossier beside it, and that contains your rules, word for word:** your `CLAUDE.md` files, your personal skills, and the skills of every plugin you have enabled. Do not commit one, and check your `.gitignore` first.

## How it was tested

**By trying to break it, fifteen times.** [CASE-STUDIES.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/CASE-STUDIES.md) has every one: what the tool printed, the bug, the version that fixed it, and the check that guards it now.

- **Who reviewed it:** AI agents only. Each was a separate Claude session that had not written the code. The only outside user ran an early version and hit bugs that later rounds fixed.
- **Hardest round:** the ninth, the first by a session outside the build. Eleven problems, four published claims proved false, one of them a path that could leak 90,533 bytes of private rules into a public repo.
- **The code:** checked against the filesystem. Every self-check case has been seen to fail with the code it guards broken.
- **The judgment:** graded blind against two sealed fixtures (test sets with known answers, built by separate sessions; the author has never seen the answers). On the 31 items of the second graded with and without neckbeard's instructions, the instructions scored 30 and the same model without them scored 16 ([the scores and data](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/CASE-STUDIES.md#14-before-going-public-the-tests-that-tested-the-wrong-thing)).

## What it runs, fetches and sends

- **It reads** the plugin you point it at and the rules you already run. It never edits a rules file, never touches `settings.json`, and never uninstalls or disables anything.
- **It fetches** with `git clone`, only when you give it a git URL.
- **It sends** nothing for a facts report, which calls no model. For a fit report, `tools/vet` runs `claude -p`, and the plugin's text and the rules it is judged against go to Claude on your account. The installed skill does that judging in your own session.
- **The GitHub Action** makes a facts report from a copy of your checkout, on the workflow's runner. It calls no model, and needs no key and no write access.
- **Its own code starts the plugin's** only with `--live-mcp NAME`, which runs one MCP server the plugin declares, under your account ([its limits](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/live-mcp.md)). The skill tells Claude never to run it. That's an instruction; your permission settings are the guard.

More: [docs/what-it-reads-and-runs.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/what-it-reads-and-runs.md).

## What it does not do

It cannot read an **MCP connector**. Its whole pipeline assumes a target you can clone and grep, and a connector is a live service whose code runs on someone else's machine.

It does not see a subagent dispatch **described in a skill's prose**. A plugin can instruct the main session to call the `Agent` tool twenty times and still report `agents: []`, because it declares no agent files.

It resolves hook injection **statically, or says it could not**. A hook that builds its path at runtime from state gets flagged for a human to read, not guessed at.

## If you write plugins

- **[PLUGIN-GUIDE.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/PLUGIN-GUIDE.md):** what neckbeard looks for, and a ledger for recording, rule by rule, how far your plugin means to comply.
- **[docs/publish-your-report.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/publish-your-report.md):** how to publish your plugin's report and its badge, and how a repo declares test fixtures.
- **[The GitHub Action](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/docs/publish-your-report.md#check-it-on-github):** warns you when your published report no longer matches your plugin.

## Why

neckbeard started with [ponytail](https://github.com/DietrichGebert/ponytail), a lazy-senior-dev persona plugin. It was already running in three projects when a closer look showed what it added: at the time, about 1,300 tokens in every session and every subagent.

An LLM asked to compare its rules with the ones already there listed overlaps and clashes, some with rules that mattered, such as never doing something risky without approval. Nothing in the answer showed whether it was right.

So the useful rules were copied out, the plugin was removed, and neckbeard was written to make that comparison one you can check: every call cites the rule on each side.

The method is [Yanhua's](https://x.com/yanhua1010/status/2094612609932910828), who did the same audit by hand, against his own config, and published it. See [ATTRIBUTION.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/ATTRIBUTION.md).

## The name

The name is the developer who reads all of your hook code first, and wants the smallest set of good rules and nothing else.

## License

MIT. See [LICENSE](./LICENSE) and [ATTRIBUTION.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/ATTRIBUTION.md).

Version history, and why the number is high for a first release: [CHANGELOG.md](https://github.com/jerrydboonstra/neckbeard/blob/v2.2.0/CHANGELOG.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://jerryboonstra.com/readme/pocket/built-with-cat-herder-dark-v1.svg">
  <img src="https://jerryboonstra.com/readme/pocket/built-with-cat-herder-light-v1.svg" alt="Built with Cat Herder" width="148" height="48">
</picture>
