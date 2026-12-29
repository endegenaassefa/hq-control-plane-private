# Independent Cross-Vendor Audit Report: `codex-legacy-auth-guard`

- **Latest Verdict (Cycle 3):** **FAIL** (AC-1, AC-3, AC-4 **PASS**; 0 `SPEC.md` ambiguities; 2 residual AC-2 items) — **OWNER-ACCEPTED CLOSEOUT (`ADR-0021`)**: on `2026-12-28`, the owner approved **Option A** waiving the 2 residual test/pathname items and closing out `/root/bin/codex-legacy` as-is (see `/root/hq/_state/codex-legacy-auth-guard/DECISION_QUEUE.md`).
- **Auditor:** OpenAI Codex (`codex-cli 0.177.4`), `gpt-6.2-astra`, `xhigh` effort
- **Isolation:** Mount + PID namespace (`setpriv` capabilities dropped); `/root/hq`, `/root/bin`, `/root/.nvm`, `/root/cli-separation`, `/root/research-os`, dotfiles kernel read-only; all vaults and Antigravity secrets kernel-masked; ephemeral `/tmp/hq-audit-*` `TMPDIR` for live `--sandbox-safe`
- **Direct Spec Audited:** `/root/hq/_state/codex-legacy-auth-guard/SPEC.md` (SHA-256 `19a8d3ac67ffb2a50845644c20d5df654b30b46134a2585c349e1ad6eef238d4`)
- **Schema Validated:** `/root/hq/_shared/templates/audit.schema.json`
- **Structured JSON Receipts:**
  - Cycle 1 (`FAIL`, 62 cmds, 5 findings + 1 SPEC ambiguity): `/root/hq/_state/codex-legacy-auth-guard/audit-codex-astra-xhigh-cycle-1.json`
  - Cycle 2 (`FAIL`, 53 cmds, AC-1/3/4 PASS, 0 ambiguities, 4 findings): `/root/hq/_state/codex-legacy-auth-guard/audit-codex-astra-xhigh-cycle-2.json`
  - Cycle 3 (`FAIL`, 54 cmds, AC-1/3/4 PASS, 0 ambiguities, 2 residual findings): `/root/hq/_state/codex-legacy-auth-guard/audit-codex-astra-xhigh.json`

## Cycle 3 Requirement-by-Requirement Verdict

| AC | Requirement | Verdict | Independent Evidence Summary |
|---|---|---|---|
| **AC-1** | Pre-flight, rollback tag & backups | **PASS** | Live `disk-check.sh` exit `0` (`/` 493.0 GB, `/mnt/c` 115.0 GB); tag `pre-task-20261228-1506` -> `b5460ca5`; all 5 backups SHA-256 verified (`0600`). |
| **AC-2** | Serialized pre-launch token-freshness guard | **FAIL** | Confirmed direct native Rust ELF exec with `pass_fds=(lock_fd,)`, end-to-end `< 5s` queued deadline, single-buffer `FileIO.readinto()`, strict `urlsplit` loopback check, and FD-pinned mount probe. Flagged 2 residual items: (1) `run_codex_refresh()` passes a pathname in `CODEX_HOME` and line 602 discards its boolean return value; (2) `AC-2.2c` killed direct children of bash launcher rather than the Python grandchild inside `$(...)`, so it did not prove Python death before testing `LOCK_EX`. |
| **AC-3** | Fail-closed `codex-legacy logout` guard | **PASS** | Refusal of direct and flag-prefixed `logout` (incl. `logout -c --help`), non-destructive `logout --help`, and `CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1` bypass on disposable fixture verified. |
| **AC-4** | Zero regression & zero drift | **PASS** | Live `verify-hq-setup.sh --sandbox-safe` **44/44 PASS**; hash-matched host receipts **57/57 PASS** (`test_codex_legacy.sh`) and **75/75 PASS** (`verify-hq-setup.sh`); `_shared/` diff/status empty; all 3 repo baselines and live `/root/.codex_clean/auth.json` metadata (`lstat` `ino=112604`) matched exactly. |
| **AC-5** | Independent audit & ledgers | **FAIL** | Ledgers, append-only `DECISIONS.md` (`ADR-0018`..`ADR-0020`), and `ITERATION_LOG.md` verified; verdict FAIL follows the 2 residual AC-2 findings above. |
