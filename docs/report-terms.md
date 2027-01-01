# Terms in a neckbeard report

What the words in the [README](../README.md) and in a neckbeard report mean.

- **Hook:** a script Claude Code runs on its own at an event, such as the start of a session.
- **Subagent:** a helper session that Claude starts for one job.
- **Facts report:** neckbeard's list of the hooks a plugin has, the text it injects, the sessions and subagents it reaches, and the files it may write outside your project. It says which parts it could not read. It needs none of your rules.
- **Fit report:** neckbeard's comparison of each rule the plugin carries with the rules you already run. It says which of the plugin's rules duplicate one of yours, which contradict one, and which are new. It needs your own rules.
- **Injects:** the text a plugin adds to the model's context.
- **Hook-injected text:** the text a plugin's hooks add.
- **Writes:** files in which the scan sees a write. It reads the code's text and runs nothing, so a listed file may never write when it runs, and some forms of write are missed. In neckbeard's own report these are the skill's own scripts, which write only the report you name and temporary folders, as [SECURITY.md](../SECURITY.md) says, and the repo's build, deploy, test and measurement tools.
- **to:** where a file's writes go: settings, state or cache dir, home folder, temp, working folder, other absolute path, device, or unknown (a write whose target this scan can't work out from the code's text).
- **also names:** other settings, state, home or temporary paths the same file names, outside its writes.
- **Mentions a home or config path, no write seen:** files that name such a path with no write the scan can see.
- **Card markers:** in "What it adds", a round marker says how much of a card neckbeard read. The square on "State it may leave" takes the colour of the Leaves state row in "How it affects everyone" ("How it affects you" in a fit report), and that card says in words when its list was not read in full.
- **MCP servers:** programs a plugin can start to give Claude extra tools. [live-mcp.md](live-mcp.md) says how neckbeard can start one, and what it records.

## How a report is laid out

A report opens with a title, a header line (date, the plugin's version and commit or release tag, and the neckbeard version that made it) and a contents list. Then come three layers:

- **How it affects everyone:** five rows (cost, reach, leaves state, live surface and read completeness). Under them, **How it affects you** gives you a prompt, and the same thing as shell lines, to check the plugin against your own rules. A fit report is already judged against one set of rules, so its five rows sit under "How it affects you".
- **What it adds:** one card each for the text it injects, hooks, subagents and commands, the state it may leave, what it reaches outside the session, and its source. An Other parts card is added when the plugin has a part neckbeard names and does not read. Each card says whether neckbeard read it in full, read it in part, or left something unread. "State it may leave" shows the colour of the leaves state row instead, and says in words when it was not read in full.
- **Where it takes a position:** the topics its instruction files and hook templates take a position on, from a fixed list, with no judgement.

A fit verdict needs your rules, so a facts report gives none. To get one, paste the prompt from the report's "How it affects you" into Claude Code, ask Claude to "vet this plugin" once neckbeard is [installed](../README.md#install), or run `tools/vet` with `--reader DIR` ([publish-your-report.md](publish-your-report.md) says how DIR is laid out).
