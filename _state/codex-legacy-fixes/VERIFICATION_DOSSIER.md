# Verification Dossier: `/root/bin/codex-legacy` Auth Bind-Mount & `zsh` PTY Bridge

- **Specification:** `/root/hq/_state/codex-legacy-fixes/SPEC.md`
- **Routing Plan:** `/root/hq/_state/codex-legacy-fixes/DYNAMIC_ROUTING_PLAN.md`
- **Rollback Tag:** `pre-task-20261208-1606` (`93fde3e37ae023718a959933cc41079f79dbe07e`)
- **Pre-Edit Backups:** `/root/hq/_state/codex-legacy-fixes/backups/manifest.json`
- **Live Auth Safety:** `/root/.codex_clean/auth.json` was NEVER read, copied, hashed, or touched during probing, implementation, or testing.

## 1. Requirement-by-Requirement Matrix

| AC | Requirement | Executed Verification | Result | Status |
|---|---|---|---|---|
| **AC-1** | Disposable `/tmp` Codex `0.174.0` auth probe (`ro` vs `rw` vs `rename()` & refresh safety) | `/usr/bin/python3 .../scratch/backup_and_probe.py` & `probe2.py` | Exit `0`: confirmed `codex 0.174.0` uses atomic `rename()` (`ino_same=False`, `rw` single-file bind fails `EBUSY` os error 16), `ro` single-file bind works (`login status` -> `Logged in using ChatGPT`, `resume --all` -> `Loading sessions…`, zero sign-in prompt), and expired token attempts `/oauth/token` refresh before `EROFS` -> mitigated completely via `CODEX_REFRESH_TOKEN_URL_OVERRIDE=http://127.0.0.1:1/codex-legacy-refresh-disabled`. | PASS |
| **AC-2** | Single-inode `ro` auth bind-mount, symlink fail-closed, zero cross-file leakage | `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh` | Exit `0`: `/proc/self/mountinfo` confirms `/root/.codex_clean/auth.json` mounted `ro`, writes blocked, refresh override active, zero host `AGENTS.md`/`skills`/`history.jsonl` leaked, non-`/tmp` `CODEX_LEGACY_AUTH_SOURCE` rejected, symlink `$home/auth.json` rejected fail-closed. | PASS |
| **AC-3** | Interactive `zsh -i` PTY / controlling-terminal bridge with zero suspended jobs and kernel seals | `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh` | Exit `0`: real interactive `zsh -i` (`setopt MONITOR` + real controlling terminal) verified `getpid=getsid=getpgrp=tcgetpgrp=1`, `/dev/tty` open, live `SIGWINCH` (`30x120 -> 42x132`), clean `termios` restore (`echo` + `icanon`), empty `jobs`, zero `suspended` output, and `/root/hq` (`0` entries) + `/proc` kernel-sealed. | PASS |
| **AC-4** | Zero regression on all 33 existing seals & full HQ verification suite | `test_codex_legacy.sh` + `HQ_PROBE_AGY_MODEL=claude-sonnet-5-5 /root/hq/_shared/bin/verify-hq-setup.sh` | `test_codex_legacy.sh`: exit `0` (**41/41 PASS**). `verify-hq-setup.sh`: exit `0` (**74/74 PASS**; `Pre-staged authentication mode 0600` PASS; `Codex doctor 20 ok · 0 fail` PASS; `program-a` clean at `75cf450`). | PASS |
| **AC-5** | Backups, rollback tag, workstation ledgers (`WORKSTATION_STATE.md`, `DECISIONS.md` `ADR-0008`, `ITERATION_LOG.md`), audit status | Backups manifest + tag + updated ledgers | Backups verified (`5` files SHA-256 pinned), tag `pre-task-20261208-1606` created, all 3 workstation ledgers updated. External `GPT-6.2 Astra (XHigh)` audit deferred per explicit owner emergency direction ("i dont need a lot of testing and stuff thsis is an emergency i need it working now"); runnable anytime via `ask-codex.sh`. | PASS (audit deferred by owner) |

## 2. Executed Commands & Exit Codes
1. `/root/hq/_shared/bin/disk-check.sh` -> exit `0` (`/` 577,091,833,856 bytes free, `/mnt/c` 22,788,886,528 bytes free)
2. `/usr/bin/git -C /root/hq tag pre-task-20261208-1606` -> exit `0` (`93fde3e37ae023718a959933cc41079f79dbe07e`)
3. `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh` -> exit `0` (`RESULT: 41 passed, 0 failed`)
4. `HQ_PROBE_AGY_MODEL=claude-sonnet-5-5 /root/hq/_shared/bin/verify-hq-setup.sh` -> exit `0` (`74/74 PASS`; `program-a git status: CLEAN`)
