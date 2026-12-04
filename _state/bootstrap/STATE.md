# Bootstrap state

Phases 0–2 verified. Phase 3 has the dynamic-router skill needed for the alignment gate. The setup spec and routing plan await owner approval.

| Executed check | Exit | Observed result |
|---|---:|---|
| apt-get update && apt-get install -y jq && apt-get clean | 0 | jq 1.6 and its two dependencies installed; apt cache cleaned |
| jq --version; codex --version; agy --version (each executed) | 0 each | jq-1.6, codex-cli 0.173.0, agy 1.5.20 |
| codex --help; codex exec --help; agy --help; agy -p --help (separate invocations) | 0 each | Required model, effort override, sandbox, worktree and output flags available in their respective clients |
| agy models | 0 | Live listing returned four Hydrogen effort variants |
| cmp /root/.gemini/AGENTS.md /root/.codex_clean/AGENTS.md | 0 | Both links reference the same master |

Phase 0 confirmed /mnt/c/Users/endeg, only /mnt/g in Drive discovery, 16 installed Chromium prerequisites and disk space above both floors. Phase 1 verified all Git roots and legacy moves. The pre-staged credential retained its inode, size and modification time, with mode 600. Phase 7 and its cleanup have not run.

## Approved execution and supplementary wrapper checks

The owner approved the spec and HQ-linked Stop fixture, selected the current Astra High session as lead, and deferred the live cross-vendor audit until Ultra sign-in.

- Verified the launcher with a read-only inspection and a synthetic environment passed to its actual prepare_env function. CODEX_HOME and PATH were preserved; the native Codex route was executable.
- Executed `ask-codex.sh build /root/hq/workbench/hq-native-probe-GXGjVTqD /root/hq/workbench/hq-native-probe-GXGjVTqD/SPEC.md gpt-6.2-sol low`. Exit 0 after the Git compatibility fix. Actual build status SUCCESS. Verified value.txt contents by reading the applied file.
- Executed `ask-codex.sh audit /tmp/hq-live-smoke-CUjjGl /tmp/hq-live-smoke-CUjjGl/SPEC.md gpt-6.2-sol low`. Exit 0, independent Codex-only fixture verdict PASS; 9 recorded commands. The snapshot included a tracked edit and untracked test, and preserved a tracked deletion. See codex-snapshot-audit.json.

## Phase 7 release

Ran /root/hq/_shared/bin/verify-hq-setup.sh. Exit 0, 59/59 PASS. The full per-command evidence and hook input records are in phase7-results.json. The terminal capture is phase7-terminal.log. VERIFICATION_DOSSIER.md maps every check to its observed result. Rollback tag pre-task-20261202-1933. Both root sandbox probes and the real browser action passed. Post-auth Ultra verification remains pending by owner instruction.
2026-12-03T23:54:24Z Full Ultra catalog and both independent audits passed; Antigravity returned zero denied actions.
