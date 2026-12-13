# Independent Cross-Vendor Audit Report: `codex-cli-upgrade`

- **Verdict:** **PASS** (Cycle 2; 7/7 Acceptance Criteria PASS, 64 independent commands executed, 0 cheating/mocks, 0 critical bugs, 0 spec ambiguities)
- **Auditor:** OpenAI Codex (`codex-cli 0.177.4`, newly upgraded binary), `gpt-6.2-astra`, `xhigh` effort
- **Isolation:** Mount + PID namespace (`CapEff=0`, `CapBnd=0`, `NoNewPrivs=1`); `/root/hq`, `/root/bin`, `/root/.nvm`, `/root/cli-separation`, `/root/research-os`, dotfiles read-only; all vaults and Antigravity secrets kernel-masked
- **Direct Spec Audited:** `/root/hq/_state/codex-cli-upgrade/SPEC.md`
- **Schema Validated:** `/root/hq/_shared/templates/audit.schema.json`
- **Structured JSON Receipts:**
  - Final Cycle 2 (PASS): `/root/hq/_state/codex-cli-upgrade/audit-codex-astra-xhigh.json`
  - Archived Cycle 1 (FAIL -> triggered Repair Cycle 1): `/root/hq/_state/codex-cli-upgrade/audit-codex-astra-xhigh-cycle-1.json`

## Executive Summary
The Codex CLI `0.177.4` upgrade passed all seven acceptance criteria (`AC-1` through `AC-7`). After Cycle 1 passed AC-1/2/3/4/6 and flagged that `/root/hq/_state/CAPABILITY_LEDGER.md` had been written in-place on its pre-upgrade inode (`11181`), Repair Cycle 1 atomically replaced the ledger onto new inode `202141` (`device=2080`, `tempfile` + `fsync` + `os.replace()` + parent-directory `fsync`). Cycle 2 independently verified the rollback archive (`158,010,332` bytes, SHA-256 `2facdba6...`), live NVM `0.177.4` + `0.177.4-linux-x64` packages, live `/root/research-os/.local/codex-native` / `/root/bin/codex` / `hq-lane --codex` versions, all 11 protected file SHA-256 hashes, all 4 symlinks, all 3 untouched repositories (`program-a`, `program-b`, `workbench`), byte-identical append-only `DECISIONS.md` (`ADR-0015`) and `ITERATION_LOG.md`, live `--sandbox-safe` (`44/44 PASS`), and complete parity across all 4 host regression suites (`45/45`, `5/5`, `6/6`, `75/75`).

## Requirement-by-Requirement Audit Table (Cycle 2)

| AC | Requirement | Verdict | Independent Evidence Summary |
|---|---|---|---|
| **AC-1** | Pre-flight, rollback tag & NVM backup | **PASS** | `disk-check.sh` exit `0` (`/` 573.6 GB, `/mnt/c` 56.7 GB); tag `pre-task-20261213-1843` -> `0b8eaba0...`; archive SHA-256 `2facdba6...` verified containing `0.174.0` + `0.174.0-linux-x64`; all 4 ledger backups match tagged Git blobs. |
| **AC-2** | In-place NVM `v24.20.0` upgrade | **PASS** | `@openai/codex` `0.177.4` and nested `@openai/codex-linux-x64` `0.177.4-linux-x64` installed; executable native binary SHA-256 `3a06dba7...` verified; NVM Node `v24.20.0` confirmed; post-upgrade disk check passed. |
| **AC-3** | Binary & symlink resolution | **PASS** | `/root/research-os/.local/codex-native` link text and resolved path unchanged; live native binary, `/root/bin/codex`, and `hq-lane --codex` all returned `codex-cli 0.177.4` (exit `0`); host receipt and 45-check `test_codex_legacy.sh` confirmed `codex-legacy` on `0.177.4`. |
| **AC-4** | Zero model/control/program drift | **PASS** | All 11 governed/protected SHA-256 hashes matched (including `program-a` ops files); all 4 symlinks unchanged; `program-a` (`75a3f21`, 2 rows), `program-b` (`14c9959`, 0 rows), and `workbench` (`189873d`, 827 rows) matched exactly; `config.toml` pinned to `gpt-6.2-sol`/`medium`, `hq_tasks.py` pinned to `gpt-6.2-astra`/`gpt-6.2-sol`. |
| **AC-5** | Atomic capability ledger & workstation ledgers | **PASS** | Live `stat` confirmed `CAPABILITY_LEDGER.md` on new inode `202141` (`device=2080`, replacing pre-upgrade Git index inode `11181`), `0644`, `15,268` B, SHA-256 `e2a11ed4...`; `2026-12-13T18:45:00Z` + `max_age_hours: 96`, `agy 1.5.30`, `codex-cli 0.177.4`, `GPT-6.3 Astra` verified; `DECISIONS.md` (25,897-byte prefix byte-identical + structured `ADR-0015`) and `ITERATION_LOG.md` (15,114-byte prefix byte-identical) verified. |
| **AC-6** | Full host & live sandbox-safe regression suites | **PASS** | Live `verify-hq-setup.sh --sandbox-safe` **44/44 PASS**; all 4 host transcripts corroborated (`test_codex_legacy.sh` 45/45, `verify_admin_seat.py` 5/5, `verify_lanes.py` 6/6 with real nested `codex exec` on `0.177.4`, `verify-hq-setup.sh` 75/75 matching `phase7-results.json` SHA-256 `c459d001...` record-for-record). |
| **AC-7** | Independent audit & dossier accuracy | **PASS** | Approved `SPEC.md`, `DYNAMIC_ROUTING_PLAN.md`, `STATE.md`, and `VERIFICATION_DOSSIER.md` corroborated; Cycle 1 failure, Repair Cycle 1, and rollback metadata recorded accurately; zero cheating, mocks, bugs, or spec ambiguities. |
