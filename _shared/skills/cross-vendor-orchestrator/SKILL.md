---
name: cross-vendor-orchestrator
description: Run approved builds and independent real-test verification across vendors.
---

Read the approved SPEC.md and dynamic routing plan. Invoke /root/hq/_shared/bin/run-verified-task.sh with --project, --spec (the exact absolute SPEC.md path), --lead, --lead-model, --lead-effort, --auditor, --auditor-model and --auditor-effort. For background execution save stdout/stderr to a project log and monitor the process to completion. The two vendors must differ. Use ask-agy.sh or ask-codex.sh audit for independent reruns. Require actual commands, exit codes and results. Stop at ambiguity or after two repairs and a third failed audit. Leave a decision queue entry and preserve failure evidence.
