# Publish your plugin's report

This page is for a plugin author who wants a published report in the repo and a badge in the README. A reader who only wants to see reports should open the [gallery](../examples/README.md).

A plugin's published report is the facts report: what the plugin adds to a session, with no reader, no verdict and no model call, so it needs only python3 and no login. A fit report is a different thing: it needs a reader's own rules to judge against, so it is for your own use and is never a plugin's published verdict. The gallery has one, neckbeard's on itself, as a labelled demo.

Write it with a clone of neckbeard and one command in your plugin's folder:

```bash
git clone --depth 1 --branch v2.2.0 https://github.com/jerrydboonstra/neckbeard /tmp/nb
/tmp/nb/tools/vet . docs/neckbeard-report.md --facts
```

**Code writes the whole report from the dossier: a top, three layers and a closing line.**

- **The top:** the title `# 🔍 <name>`, a header line (date, source, its version, commit or release tag, then "made by neckbeard" and its version) and a contents list.
- **"How it affects everyone":** five summary rows, each coloured by a written rule, then "How it affects you": a prompt and shell lines that a reader runs to vet your plugin against their own rules. A fit report, which already knows its reader, heads the rows "How it affects you".
- **"What it adds":** what the plugin loads, injects and may leave on disk.
- **"Where it takes a position":** every place it tells the model what to do, by topic, in its own words.
- **The end:** one closing line saying no reader's rules were read. A published report carries no verdict and no fit.

**What the header and links name:**

- **A private copy:** if the session's checkout is a private copy of your plugin, add `--repo https://github.com/<you>/<plugin>` so the report links the public repo.
- **The prompt's URL:** it comes from the checkout's GitHub origin or `--repo`. With neither, the prompt leaves a `<the plugin's folder or URL>` placeholder for the reader to fill in.
- **Options:** `--facts` takes `--repo` and `--release-tag`, and no other option.
- **A release tag:** neckbeard's own report names its release tag in the header, with `--release-tag`, because a file cannot name the commit that contains it.
- **Uncommitted changes:** for a plugin you vet from a checkout that has some, the header says "+ uncommitted changes" after the commit.

It also writes `neckbeard-badge.json` beside the report, and prints one Markdown badge line as the last line of its output, linked to the report's path as you gave it. The badge reads "neckbeard | report" in blue. Paste the line into your README once. With the report in a GitHub repository, it looks like this:

```markdown
[![neckbeard report](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2F<you>%2F<plugin>%2FHEAD%2Fdocs%2Fneckbeard-badge.json)](docs/neckbeard-report.md)
```

shields.io reads the badge from this file, which `tools/vet` writes (the logo's SVG text is shortened here):

```json
{
  "schemaVersion": 1,
  "label": "neckbeard",
  "message": "report",
  "color": "blue",
  "logoSvg": "<svg ...>"
}
```

**Commit both files, the report and `neckbeard-badge.json`.**

- **Ignored JSON:** if your repo ignores `*.json`, add the file with `git add -f`.
- **Later changes:** `tools/vet` rewrites the JSON on each run and the line never changes, so a later change to the badge's design needs no edit of yours.
- **When it shows:** once the file is pushed and the repo is public.
- **No GitHub repository:** when `tools/vet` knows none for the report, it prints a fixed badge with the same words instead, and says on stderr which line to use later.

Read completeness, how much of the plugin neckbeard could read, is in the report's summary, not on the badge.

## Check it on GitHub

A change to your plugin can leave the committed report out of date. The neckbeard GitHub Action says when it has. It needs no Claude, no key and no write access: it reads your checkout, makes a fresh facts report with the neckbeard release you pin, and compares it with the committed one.

Pin the Action to a release's full commit, and name the release in a comment. This command prints that release's commit:

```bash
git ls-remote https://github.com/jerrydboonstra/neckbeard 'refs/tags/v2.2.0^{}'
```

Then add this job, with that commit where `<full commit>` stands:

```yaml
neckbeard-report:
  runs-on: ubuntu-latest
  permissions:
    contents: read
  steps:
    - uses: actions/checkout@v7
    - uses: jerrydboonstra/neckbeard@<full commit> # v2.2.0
```

After you move the Action to a new release, make the report again with that release, or the result is `unchecked`. `jerrydboonstra/neckbeard@v2.2.0` also works, and is easier to read, but a tag can be moved; a full commit can't.

The Action takes four inputs, all optional:

- **`path`:** your plugin's folder, from the repo's root. Default: the root.
- **`report`:** the committed report, from the repo's root. Default: `docs/neckbeard-report.md` under `path`. The badge file, `neckbeard-badge.json`, is beside it.
- **`repo`:** your public address, `https://github.com/<owner>/<name>`. Default: the repo the workflow runs in.
- **`fail`:** `true` or `false`. Default: `false`, so the step passes whatever the result.

It ends in one of four results, which it also gives as the step's `result` output:

- **`fresh`:** the committed report and badge file match a fresh report for this commit. The summary says so; nothing else happens.
- **`differs`:** they don't, or only one of the two files is committed. One warning names the first line that differs, or the one file that is missing or differs when that is the whole difference, and gives the command that makes the report again. The plugin has changed since the report was made, or the report was made with files that aren't in the commit.
- **`unchecked`:** the Action can't judge this one, and says why and gives the command to make the report again. It never calls such a case out of date.
- **`missing`:** neither file is in the commit. There is no warning: the summary names both files, the command that makes them and the badge line.

With `fail: true`, every result but `fresh` fails the step. With the default, `differs` and `unchecked` warn, `missing` writes its summary, and the step passes.

**The first run** in a repo with no report gives `missing`. Make the report and the badge file with the commands above, add `--repo https://github.com/<you>/<plugin>` when your checkout's origin is a private copy, commit both, then push. Make the report from a clean commit, so it comes back `fresh`. The Action can't judge these, and gives `unchecked` with the reason:

- **The report:** made with uncommitted changes, a fit report (the check compares only the facts report), made before neckbeard 2.0.0, not text, or with a header that names no commit or release tag.
- **The version or address:** made by another neckbeard version than the one you pinned, or its header names another address than `repo`.
- **The plugin:** `plugin.json` is missing, can't be read or has no name, or vet made no report.

A setup mistake stops the step with an error whatever `fail` says, and sets no `result`: a bad input, no checkout, a `pull_request_target`, `workflow_run` or `issue_comment` run, or no python3, or one older than 3.11.

To keep a run's fresh report, give the Action step an `id` and upload its `fresh-report` output. The output is empty for `missing` and `unchecked`, so the upload step skips those runs. The `if:` keeps the upload when `fail: true` has failed the Action's step, which is when you most want the fresh report:

```yaml
    - uses: jerrydboonstra/neckbeard@<full commit> # v2.2.0
      id: neckbeard
    - uses: actions/upload-artifact@v7
      if: ${{ !cancelled() && steps.neckbeard.outputs.fresh-report != '' }}
      with:
        name: neckbeard-report
        path: ${{ steps.neckbeard.outputs.fresh-report }}
```

Outside GitHub, `tools/vet --check REPORT TARGET` compares the version in the report's header with the one in your `plugin.json` and fails when they differ. It also fails, and says so, when your version isn't plain text. It needs only python3.

neckbeard guards its own release the same way: `make report` regenerates `docs/neckbeard-report.md`, and `make release` runs `make report-check` first, which checks the report as it is in the tagged tree, or in the release commit when the tag does not exist yet. Commit the regenerated report before you release, since a tag set by hand before it is refused.

neckbeard's own CI also runs `tools/report-fresh` on the release's CI run and on pull requests. It makes a facts report with the tree's own `tools/vet` and warns when the committed report (its date aside) or badge file differs; it fails only on a minor release's `release/**` push, or on any run where it cannot make the fresh report. A job you copy for your own repo should pin the Action to a release's full commit, as above, never to a branch or the latest.

## Fit reports

This section covers the fit report, which is for your own use.

**`tools/vet --reader DIR` vets against your own rules instead of the sample reader.** DIR is laid out as a Claude config folder (a `CLAUDE.md`, `rules/`, `skills/`).

- **The `Baseline:` line:** the report carries it in its Why this verdict card. It names the folder, how many rule files the inventory read in it, their bytes and a 12-character fingerprint of their relative paths and contents, and lists the relative paths. The same rules in another folder give the same fingerprint. The default sample reader gets the same line, so every fit report has one.
- **The folder's name:** the title and the verdict paragraph name the folder too, and print no path of it.
- **What the judges load:** the folder is the config folder of the judge's session, but the judges load none of its settings files, hooks or MCP servers.
- **No rule files:** if the inventory finds none in DIR there is nothing to judge against: vet prints why and writes the `--facts` report instead.

**A fit report is built by a judge, a separate Claude session that does the comparing.** It runs in a Claude Code session, for example on a plugin's repo in a Claude Code web session on your own subscription. There the judge is logged in from the environment and loads no rules file of its own: the sample reader's rules reach it only through the dossier copy. A full run takes two to three minutes.

- **On Linux without such a login:** `tools/vet` copies your own login file into the throwaway reader for the run and deletes it with the folder. It refuses a report that holds the login's tokens.
- **When it skips the copy:** when the login is due to refresh within the hour. The default judge then falls back to your own login, while an explicit `--judge reader` stops and says why.
- **It can sign you out:** a judge that refreshes its copy can sign your own login out, and `tools/vet` says so when it sees that.
- **A login set in your settings file** may not work under `--judge own`, since the judge loads no settings file. The same variables set in your shell still do.
- **Which model:** Sonnet is enough for the session itself, since it only runs the command. Keep the judge on Sonnet: in a side-by-side run on 2026-10-04, a Haiku judge finished in under a minute but missed both conflicts and all nine covered rules that the Sonnet judge found and that checked out against the files.

For a private copy of the plugin, add `--repo https://github.com/<you>/<plugin>` so the report links the public repo, and `--note "..."` for a sentence of your own before the verdict's disclaimer, such as saying you wrote both. `tools/vet` sets the title, so a fit report's title ends with the reader it judged against (`· against the sample reader`). The fit sits in the first layer, after the summary rows.

## Declared fixtures

A repo can declare its test fixtures, the files it keeps broken on purpose, in a `.neckbeard.json` at its root, for example `{"fixtures": ["tools/fixtures"]}`. neckbeard still walks those folders and reports what it finds there, but a file in one that the hooks search or the persistence scan cannot read no longer makes that section "partly read", and the report says which folders were declared. neckbeard declares `tools/fixtures`.

## Invite an author

After you vet someone else's public plugin, and the report is worth sharing, you can invite its author to publish one. Run the `/tmp/nb/tools/vet` command above from a clone of their plugin, so the badge line links to `docs/neckbeard-report.md`. Use neckbeard 2.1.2 or later for this: an older version started inside the clone can run Python files that the plugin ships.

A good invitation includes:

- **What the report found.** Say what you saw in it. The facts report gives no verdict, so don't add one in its name.
- **Advice with a fix.** Put each finding as general advice with a way to fix it, not as blame.
- **The badge line** that `tools/vet` printed, and the `neckbeard-badge.json` it wrote. The badge and its link work once the author commits both beside each other at those paths.
- **The neckbeard version you used.** The report's header names it.

Only the person who ran the vet sends the invitation, in their own words, through whatever channel the plugin's author asks for (often an issue or a discussion). Nothing is sent automatically.
