---
name: customize-program
description: Interview the owner and create program-specific rules, skills and approved host paths.
---

Ask which of program-a or program-b is in scope, who uses it, what evidence demonstrates completion, and which exact external directories the owner approves. Summarize and obtain approval. Write domain rules with snake_case frontmatter under the selected program's .agents/rules and skills in .agents/skills/<name>/SKILL.md. Save approved canonical host directories as {"paths":["<absolute directory>"]} in .agents/allowed_host_paths.json. Never include hard-denied paths. Commit the owner-approved manifest before using it for automatic approval. Leave other programs, workbench and _shared alone.
