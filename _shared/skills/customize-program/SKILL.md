---
name: customize-program
description: Interview the owner and create program-specific rules, skills and approved host paths.
---

Ask which of program-a or program-b is in scope, who uses it, what evidence demonstrates completion, and which exact external directories the owner approves. Summarize and obtain approval. Write domain rules with snake_case frontmatter under the selected program's .agents/rules and skills in .agents/skills/<name>/SKILL.md. Save approved canonical host directories as {"paths":["<absolute directory>"]} in .agents/allowed_host_paths.json. Never include hard-denied paths. Commit the owner-approved manifest before using it for automatic approval. Leave other programs, workbench and _shared alone.

## Unattended writes to a host directory

Use a dedicated data directory outside HQ for each project's exports. From the exact project directory, put its existing canonical absolute directories in `.agents/allowed_host_paths.json`, for example `{"paths":["/mnt/c/Users/endeg/Documents/Program A exports"]}`. The owner should review the directory names and the intended writes. Keep the manifest in the project; never add these directories to global Antigravity settings.

1. From the owner's trusted WSL terminal, set `project=/root/hq/programs/program-a` (or the exact subproject or workbench path), review `"$project/.agents/allowed_host_paths.json"`, then run `hq-agy "$project" --approve-paths`. This records the exact project, folders and directory identities in protected host configuration. A Git commit alone cannot authorize the mount.
2. Start work with `hq-agy "$project"`. For unattended work use `hq-agy "$project" --print-timeout 300s -p 'your task'`. This launcher starts a fresh sandboxed Antigravity session. It adds literal session-only write grants and keeps external folders out of project instruction discovery. Scripts and children use the same sandbox. Direct edits strictly inside approved folders can be auto-approved. A plain `agy` session does not receive the additional writable mounts.
3. Reapprove after changing the manifest or replacing a directory. To revoke, end sessions using the grant, remove the folder from the manifest, run the same approval command, and start a new session. An empty paths array grants nothing. Grants belong to the exact launch root; a subproject or another program needs its own approval.

Use only literal dedicated folders. Protected paths, their ancestors, redirected directories and permission-rule patterns are rejected. The legacy `allow_unsandboxed_commands` key grants no capability. Only the two existing HQ wrappers qualify for an unsandboxed invocation.
