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
