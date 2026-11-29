---
name: skill_creator
description: Creates new modular skills as skills/<skill_name>/SKILL.md folders with optional helper scripts.
enabled: true
---

# Skill Creator Skill

Use this skill when the user asks to teach the fleet a new reusable capability or workflow.

## Steps
1. Create a folder under `skills/<skill_name>/`.
2. Write `SKILL.md` with YAML frontmatter (`name`, `description`, `enabled: true`) and clear step-by-step instructions.
3. Optionally add helper Python scripts under `skills/<skill_name>/scripts/` and execute them via `execute_python`.
