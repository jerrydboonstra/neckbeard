# Terms in a neckbeard report

What the words in the [README](../README.md) and in a neckbeard report mean.

- **Hook:** a script Claude Code runs on its own at an event, such as the start of a session.
- **Subagent:** a helper session that Claude starts for one job.
- **Facts report:** neckbeard's list of the hooks a plugin has, the text it injects, the sessions and subagents it reaches, and the files it may write outside your project. It says which parts it could not read. It needs none of your rules.
- **Fit report:** neckbeard's comparison of each rule the plugin carries with the rules you already run. It says which of the plugin's rules duplicate one of yours, which contradict one, and which are new. It needs your own rules.
- **Injects:** the text a plugin adds to the model's context.
- **Hook-injected text:** the text a plugin's hooks add.
- **Writes:** files in which the scan sees a write. It reads the code's text and runs nothing, so a listed file may never write when it runs, and some forms of write are missed. In neckbeard's own report these are the skill's own scripts, which write only the report you name and temporary folders, as [SECURITY.md](../SECURITY.md) says, and the repo's build, deploy, test and measurement tools.
- **to:** where a file's writes go: settings, state or cache dir, home folder, temp, working folder, other absolute path, device, or unknown (a write whose target this scan can't work out from the code's text). A file that writes only to a device, such as `/dev/null`, leaves no state and is not counted.
- **also names:** other settings, state, home or temporary paths the same file names, outside its writes.
- **Mentions a home or config path, no write seen:** files that name such a path with no write the scan can see.
- **Card markers:** in "What it adds", a round marker says how much of a card neckbeard read. The square on "State it may leave" takes the colour of the Leaves state row in "How it affects you", and that card says in words when its list was not read in full.
- **MCP servers:** programs a plugin can start to give Claude extra tools. [live-mcp.md](live-mcp.md) says how neckbeard can start one, and what it records.

A fit verdict needs your rules, so a facts report gives none. The [README](../README.md) says how to get one.
