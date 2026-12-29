## What it adds

🟢 read in full · 🟡 partly read · 🔴 something unread · the State card shows its summary row's colour

<details><summary>🟡 <b>Injects</b> · 0 skills · ~0 tokens on demand · ~0 chars of skill descriptions every session · hook text partly read</summary>

- Skills: none
  - Skill folders named only in a marketplace's listing were not checked.
- Rule files: none
- Hook-injected text: partly read
  - not read: hooks/hooks.json: 1 hook(s) have unknown behaviour, which is not the same as none: 1 whose script was found but whose payload could not be traced. Read them by hand.; hooks/hooks.json: unresolved hooks: SessionStart: hooks/run.sh (line 2: runs `cat`, whose output may reach Claude)

</details>

<details><summary>🟡 <b>Hooks</b> · 1 hook · stay in the main session · partly read</summary>

- Hooks: partly read
  - SessionStart: hooks/run.sh
  - reaches subagents: false (no event known to fire in a subagent)
  - not read: hooks/hooks.json: 1 hook(s) have unknown behaviour, which is not the same as none: 1 whose script was found but whose payload could not be traced. Read them by hand.; hooks/hooks.json: unresolved hooks: SessionStart: hooks/run.sh (line 2: runs `cat`, whose output may reach Claude)

</details>

<details><summary>🟢 <b>Subagents and commands</b> · no agents · 0 commands</summary>

- Agents: none
- Commands: none

</details>

<details><summary>🟩 <b>State it may leave</b> · nothing found</summary>

- Persistence scan: none

</details>

<details><summary>🟢 <b>Reaches outside the session</b> · no MCP servers</summary>

- MCP servers: none

</details>

<details><summary>🟢 <b>Source</b> · plugin · <ROOT> 1.0.0 from plugin.json · no marketplace</summary>

- Kind: plugin
- Name: <ROOT> (from plugin.json)
- Version: 1.0.0 (from plugin.json)
- plugin.json:
  - name and version, shown above
- Marketplace: not applicable
- Commit: commit not given

</details>

Load timing is how Claude Code loads skills, not measured here. Tokens are estimated as bytes / 4; where the inventory fell back to a character count, "bytes" counts characters.
