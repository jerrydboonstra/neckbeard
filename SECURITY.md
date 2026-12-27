# Security

## The threat model

Neckbeard exists to be pointed at code you have not decided to trust yet. That is the whole point, and it shapes everything below.

**By default, neckbeard's own code never executes the target.** It reads files and parses manifests. It does not run hooks, import the plugin's code, invoke its build, or start an MCP server, and `tools/vet` looks for uncommitted changes through a throwaway git folder without the target's git config, so no program that config or `.gitattributes` names is run. `--live-mcp`, below, is the one exception. A plugin that is malicious is still only ever text to the default inventory.

**`--live-mcp NAME` crosses that boundary deliberately.** It starts one explicitly named local stdio server from the target's checked-in declaration. Only a target-owned executable, or a short allowlist of interpreters pointed at a target-owned file, is accepted; remote transports, shell snippets, package runners and outside-tree entrypoints are refused. The child gets a temporary home and a minimal environment plus the declaration's own environment. Neckbeard initializes it and sends list requests only. It never invokes a tool, reads a resource, gets a prompt or performs an authentication flow. Time, bytes, pages, item counts and metadata depth are bounded. Declared environment values are always represented as `<redacted>` and scrubbed again from server metadata and stderr before the dossier is written (a value of four characters or more wherever it appears, a shorter one only where a whole string equals it). This is still execution of untrusted target code under your user account; use it only after the static report makes that acceptable.

**In your session, that is an instruction, not a guard.** The skill tells Claude to judge a plugin by reading it, and never to run its code, not even a copy in a scratch folder. neckbeard cannot stop a session that does it anyway; your permission settings can. For a plugin you have real doubts about, use a permission mode that asks before each command, or `tools/vet --facts`, which starts no model.

**The judges `tools/vet` starts read text the target wrote, so they get only what they need.** Each judge call (and the login check) runs `claude -p` in a fresh empty folder of its own, with copies of the files it needs, and with the file tools limited to that folder. A call has the Read and Write tools only (the call that confirms a conflict has no tool), approves nothing that would ask, and loads no settings file or MCP server of yours or the target's, so no allow rule, default mode, extra folder or hook of those files applies. Your organization's managed settings still apply. `tools/vet` copies a judge's output beside the report only when it is a plain file, never a link. A Claude Code too old for these limits stops the fit report with one line. A login set in your settings file may not work under `--judge own`; the same variables set in your shell still do. `--facts` reports run no judge.

**The script itself writes in two places and nowhere else**: the path given to `--out`, and temporary directories for a git clone or the isolated home used by live MCP inventory. The target process started by `--live-mcp` is untrusted code and can write anywhere your user can; Neckbeard cannot sandbox it. The skill writes the evaluation, and checks first that git ignores its path. In the skill's path A, when Step 1 finds the tools folder, it also writes working files beside the evaluation, among them `<stem>.dossier.json`, `<stem>.units.json`, `<stem>.answers.json` and `<stem>.prose.json`. It does not edit your rules files, your settings, or the plugin it is reading, and it never uninstalls anything.

**It reads your rules in order to compare against them.** That is how it tells duplicate from conflict. Those rules are private, and they end up in the evaluation it writes.

## Handle the output as private

An evaluation contains your own rules, quoted. On this project that was a real defect rather than a hypothetical: an evaluation could carry tens of kilobytes of private configuration into a repo whose ignore rules did not cover it. The fix has two layers, and both are still here. The shipped `.gitignore` denies JSON by default and allows only the two manifests, and every write prints a warning to stderr saying what the file contains.

**If you run this in a repo you publish, check that your ignore rules cover wherever you send `--out`, and the `evaluations/` directory the skill writes into.** Neckbeard's own `.gitignore` protects neckbeard's repo and nothing else. You will usually run it from inside some other project, and that project's ignore rules are the ones that count. The tool cannot know where you point it.

## Known boundary

Every file the tool reads from a target is resolved, symlinks included, and checked for containment first: skills, commands, agents, the hooks file, hook scripts and what they inject, `plugin.json`, `.mcp.json`, a root `CLAUDE.md` and every file it imports with `@path`, and the README. A file that resolves outside the target is refused and the dossier says so. So is a path the target names for itself, such as `"hooks": "../../elsewhere.json"` in `plugin.json`.

This paragraph used to make the same claim when only three read paths checked. An adversarial review on 2026-09-24 found five more open, and all eight now go through one guard. Commands, agents, a root `CLAUDE.md` and its imports were added to the tool later, behind the same guard. `selfcheck.py` now plants a marker outside the target for each path and fails if it reaches the dossier, and each check has been seen to fail with its guard removed.

A shell hook that prints text it builds at run time (`echo "imagegen doctor: $failed missing"`) is read from the script's own text, not run. The report shows each printed line with "…" where the text is known only at run time, and each statement that writes a file. Two more shapes are read. One is `command -v NAME >/dev/null`, alone or with `2>/dev/null` or `2>&1`, outside an `elif`, `while` or `until` condition. The other is a `case` on a variable (`$x`, `"$x"` or `${x}`) outside any `if`, loop or group. Its patterns are single words, each branch ends in `;;`, and no branch holds an `if`, loop, group or other `case`. For a `case`, the report lists the printed lines of every branch. It does not follow what the script runs: code inside `$(...)` and backticks, and programs the script calls (`doctor.sh`, `mkdir` with a computed argument), can write to the hook's output by other routes, or write files. A script that does anything the trace does not recognise stays "partly read", and the note names the first line that stopped it.

## Reporting

Open an issue at https://github.com/jerrydboonstra/neckbeard/issues. For anything you would rather not post publicly, use GitHub's private vulnerability reporting on the same repository.

Only the latest release is supported. There is no support commitment here. This is a small tool maintained by one person, and a report may sit for a while. It will not be ignored.
