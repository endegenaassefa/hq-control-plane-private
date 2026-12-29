# Verification Dossier: `codex-legacy-auth-guard`

- **Specification:** `/root/hq/_state/codex-legacy-auth-guard/SPEC.md` (SHA-256 `19a8d3ac67ffb2a50845644c20d5df654b30b46134a2585c349e1ad6eef238d4`)
- **Routing Plan:** `/root/hq/_state/codex-legacy-auth-guard/DYNAMIC_ROUTING_PLAN.md` (SHA-256 `2717de0692865814b3aa0c39104a1fa05ee3ea47e73c95b6fbdce4d2d52575d2`)
- **Rollback Tag:** `pre-task-20261228-1506` (`b5460ca57017c91982c3d6f7313cb8b615bc0226`)
- **Backup Manifest:** `/root/hq/_state/codex-legacy-auth-guard/backups/manifest.json` (SHA-256 `ec82e4bc6f04414cea14b1e3325391091fc6fe87c94a6e7120ae7fc6e6d4385e`)
- **Host Verification Receipt:** `/root/hq/_state/codex-legacy-auth-guard/host-verification-receipt.json`
- **Live Auth Safety:** Live `/root/.codex_clean/auth.json` was NEVER copied, logged, hashed, or modified by any agent or `test_codex_legacy.sh` test (metadata-only `os.lstat` before & after: `mode=0o600, dev=2080, ino=112604, size=3940, mtime_ns=1798486525385474793`).
- **Independent Audit Verdict (Cycle 3) & Closeout:** Cycle 3 raw audit **FAIL** on 2 residual AC-2 items (AC-1, AC-3, AC-4 **PASS**; 0 `SPEC.md` ambiguities) -> **COMPLETED & OWNER-ACCEPTED (`ADR-0021`)** via explicit owner Option A waiver of the 2 residual test/pathname items on `2026-12-28` (see `/root/hq/_state/codex-legacy-auth-guard/AUDIT_REPORT.md` and `DECISION_QUEUE.md`)

## 1. Requirement-by-Requirement Verification Matrix (Cycle 3 Independent Audit)

| AC | Requirement (`SPEC.md` §3) | Executed Verification | Exit Code & Evidence | Audit Verdict |
|---|---|---|---|---|
| **AC-1** | Pre-flight disk check, rollback tag, pre-edit SHA-256 backups | `/root/hq/_shared/bin/disk-check.sh` + `backups/manifest.json` | Exit `0`: `/` `492,980,506,624` B, `/mnt/c` `115,023,233,024` B; tag `pre-task-20261228-1506` -> `b5460ca5`; all 5 backups SHA-256 verified (`0600`). | **PASS** |
| **AC-2** | Serialized pre-launch token-freshness guard on disposable `/tmp` fixture + loopback mock OAuth | `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh` + Cycle 3 `gpt-6.2-astra` audit | Host suite exit `0` (all 9 AC-2 checks PASS); Cycle 3 independently verified direct native ELF exec with `pass_fds=(lock_fd,)`, end-to-end `< 5s` queued deadline, single-buffer `FileIO.readinto()`, strict `urlsplit` loopback check, and FD-pinned mount probe; flagged 2 residual items: (1) `run_codex_refresh()` passes `CODEX_HOME` pathname and line 602 discards its return value, and (2) `AC-2.2c` killed direct children of bash launcher rather than the Python grandchild inside `$(...)`. | **ACCEPTED WITH OWNER WAIVER (`ADR-0021`)** |
| **AC-3** | Fail-closed `codex-legacy logout` guard, `CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1` bypass, `logout --help` | `test_codex_legacy.sh` (`AC-3.1`..`AC-3.3`) + live parser check | Exit `0`: direct & flag-prefixed `logout` (incl. `logout -c --help`) refused fail-closed; `logout --help` non-destructive; `CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1` bypass verified on disposable fixture. | **PASS** |
| **AC-4** | Zero regression (`test_codex_legacy.sh`, `verify-hq-setup.sh`), `_shared/` diff empty, repo baselines & live `auth.json` metadata unchanged | `step4_run_host_suites.py` + live `--sandbox-safe` | Exit `0`: `test_codex_legacy.sh` **57/57 PASS** (`34.62s`), `verify-hq-setup.sh` **75/75 PASS** (`80.12s`, `phase7-results.json` SHA-256 `91def583...`), live `--sandbox-safe` **44/44 PASS**, `shared_diff_empty=true`, `repo_drift={}`, `live_auth_unchanged=true` (`ino=112604`). | **PASS** |
| **AC-5** | Independent `gpt-6.2-astra` (`xhigh`) audit + ledgers updated | Cycle 1 (`FAIL`), Cycle 2 (`FAIL`), Cycle 3 (`FAIL` AC-1/3/4 PASS) + `ADR-0021` closeout | Independent cross-vendor audit executed across 3 cycles against literal `SPEC.md`; all ledgers (`WORKSTATION_STATE.md`, append-only `DECISIONS.md` `ADR-0018`..`ADR-0021`, append-only `ITERATION_LOG.md`), `AUDIT_REPORT.md`, `STATE.md`, and `VERIFICATION_DOSSIER.md` finalized under explicit owner Option A closeout (`ADR-0021`). | **ACCEPTED WITH OWNER WAIVER (`ADR-0021`)** |

## 2. Exact Executed Verification Commands & Results
1. `/root/hq/_shared/bin/disk-check.sh` -> exit `0` (`/` `493,003,825,152` B free, `/mnt/c` `115,036,516,352` B free)
2. `/usr/bin/git -C /root/hq tag pre-task-20261228-1506 b5460ca57017c91982c3d6f7313cb8b615bc0226` -> exit `0`
3. `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh` -> exit `0` (`RESULT: 57 passed, 0 failed`, `34.62s`; `/root/bin/codex-legacy` SHA-256 `70f1b4a19c9c489d54ec443467a8b328501e3a7389d4ef9fda2e397b06dbb192`, `0755`)
4. `/root/hq/_shared/bin/verify-hq-setup.sh` -> exit `0` (`75/75 PASS`, `80.12s`)
5. Independent `gpt-6.2-astra` (`xhigh`) audits: Cycle 1 (`audit-codex-astra-xhigh-cycle-1.json`, 62 cmds, `FAIL`), Cycle 2 (`audit-codex-astra-xhigh-cycle-2.json`, 53 cmds, `FAIL`), Cycle 3 (`audit-codex-astra-xhigh.json`, 54 cmds, `FAIL` — AC-1/3/4 PASS, live `--sandbox-safe` 44/44 PASS, 0 ambiguities, 2 residual AC-2 items)

## 3. User-Facing Proof
CLI-only milestone (no browser/UI surfaces). Full host receipts and all 3 independent audit JSON logs are preserved under `/root/hq/_state/codex-legacy-auth-guard/`.
