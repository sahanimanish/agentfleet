---
name: agent_creator
description: Designs and registers new specialist Markdown agent templates under agents/<name>.md at runtime.
enabled: true
---

# Agent Creator Skill

Use this skill when the user asks to create or register a new reusable specialist agent.

## Steps
1. Choose a short lowercase slug name (e.g., `sanctions_reviewer`, `sql_analyst`).
2. Write `agents/<name>.md` with YAML frontmatter containing:
   - `name`: agent slug
   - `description`: when the coordinator should delegate to this agent
   - `model`: optional model override or `""` to inherit worker/coordinator model
   - `enabled`: `true`
   - `tools`: list of allowed tool names (`read_file`, `write_file`, `list_files`, `search_files`, `execute_python`, `render_inline_html`)
3. Follow the frontmatter with clear role instructions, constraints, and output format.
