# Milestone State: `codex-legacy-auth-guard`

- **Last updated (UTC):** `2026-12-28T23:43:00Z`
- **Status:** `COMPLETED & OWNER-ACCEPTED (ADR-0021)` (AC-1/AC-3/AC-4 independent **PASS**, 57/57 `test_codex_legacy.sh` PASS, 75/75 `verify-hq-setup.sh` PASS, 44/44 live `--sandbox-safe` PASS, 0 `SPEC.md` ambiguities; owner approved **Option A** waiving the 2 residual Cycle 3 AC-2 items)
- **Specification:** `/root/hq/_state/codex-legacy-auth-guard/SPEC.md` (SHA-256 `19a8d3ac67ffb2a50845644c20d5df654b30b46134a2585c349e1ad6eef238d4`)
- **Routing Plan:** `/root/hq/_state/codex-legacy-auth-guard/DYNAMIC_ROUTING_PLAN.md` (SHA-256 `2717de0692865814b3aa0c39104a1fa05ee3ea47e73c95b6fbdce4d2d52575d2`)
- **Rollback Tag:** `pre-task-20261228-1506` (`b5460ca57017c91982c3d6f7313cb8b615bc0226`)
- **Backup Manifest:** `/root/hq/_state/codex-legacy-auth-guard/backups/manifest.json` (`5` pre-edit file backups SHA-256 pinned, `repos_before`, metadata-only `live_auth_stat_before`)
- **Host Verification Receipt:** `/root/hq/_state/codex-legacy-auth-guard/host-verification-receipt.json` (`test_codex_legacy.sh` 57/57 PASS, `verify-hq-setup.sh` 75/75 PASS, `disk-check.sh` exit `0`, `shared_diff_empty=true`, `repo_drift={}`, `live_auth_unchanged=true`)
- **Audit Trail:**
  - Cycle 1: `audit-codex-astra-xhigh-cycle-1.json` (`FAIL`: AC-1/3 PASS, 5 findings + 1 SPEC ambiguity -> resolved via owner Option A & Repair Cycle 1 `ADR-0019`)
  - Cycle 2: `audit-codex-astra-xhigh-cycle-2.json` (`FAIL`: AC-1/3/4 PASS, 44/44 live `--sandbox-safe`, 0 ambiguities, 4 findings -> Repair Cycle 2 `ADR-0020`)
  - Cycle 3: `audit-codex-astra-xhigh.json` & `AUDIT_REPORT.md` (`FAIL`: AC-1/3/4 PASS, 44/44 live `--sandbox-safe`, 0 ambiguities, 2 residual AC-2 items -> owner approved **Option A** closeout waiver via `ADR-0021`)

## Closeout Summary
- Complete. Zero open blockers. Rollback tag `pre-task-20261228-1506` and all 5 pre-edit backups remain preserved under `/root/hq/_state/codex-legacy-auth-guard/backups/`.
- Note: `/root/hq/_state/CAPABILITY_LEDGER.md` crossed its 96-hour freshness ceiling at `2026-12-28T22:00:22Z` during execution (routing was locked at `19:59:47Z` at `94.0h`) and is ready for a standalone `refresh-capability-ledger` run before the next multi-file milestone.
