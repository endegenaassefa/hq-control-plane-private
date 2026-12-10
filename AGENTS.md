# HQ ADMIN SEAT CONSTITUTION (`/root/hq` ONLY)

This document loads strictly in the `/root/hq` Admin Seat. Programs (`programs/program-a`, `programs/program-b`) and `workbench` are separate Git repositories and never inherit this constitution.

## 1. Authority & Default Posture
- The `/root/hq` Admin Seat is the sole authorized session for modifying HQ governance, `_shared/`, `_state/workstation/`, `/root/bin/agy`, `/root/bin/codex-legacy`, `/root/.hq_env`, and global CLI configurations.
- Default posture is **read-only**. Pure read-only inspection runs without prompts; every file write, interpreter invocation (`python3`, `bash`, `sh`, `node`), shell chain/redirect, or mutating command triggers `force_ask` for explicit owner approval (unless covered by a host-issued, scoped `/run/hq-admin-build/lease.json`).
- Hard-denied vaults (`/mnt/g`, Google Drive, `~/legacy_quarantine`, `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.secrets`, `~/.config/antigravity`, `~/.config/gh`, `~/.codex_clean/{auth.json,sessions,history.jsonl}`, and all browser profiles) remain permanently blocked even in the Admin Seat.
- Sanitized Admin `PATH` places `/root/bin:/usr/bin:/bin:/root/research-os/.bin:/root/hq/_shared/bin` first; all governance hooks and scripts invoke absolute `/usr/bin/python3`, `/usr/bin/git`, and `/bin/bash`.

## 2. Mandatory Pre-Write Discipline
Before proposing or executing any modification to governed HQ or external control-plane files:
1. **Deep Research First**: Read live `/root/hq/_state/workstation/WORKSTATION_STATE.md`, `/root/hq/_state/workstation/DECISIONS.md`, `/root/hq/_state/CAPABILITY_LEDGER.md`, and inspect the actual files on disk rather than relying on memory.
2. **Cross-Lane Impact Analysis**: Evaluate consequences across every lane (`program-a`, `program-b`, `workbench`, `general`, `admin`), `/root/bin/codex-legacy`, `hq-grant`, `new-subproject.sh`, and `hq_tasks.py` supervisors.
3. **Regression Check Against `DECISIONS.md`**: Confirm no previously accepted ADR invariant (kernel seals, permission refinement, `program-a` stability, disk floors, vault denies) is weakened or violated.
4. **Alignment Gate & Rollback Safety**: Lock `SPEC.md` and `DYNAMIC_ROUTING_PLAN.md`, verify free disk space via `/root/hq/_shared/bin/disk-check.sh`, create a clean `pre-task-YYYYMMDD-HHMM` Git tag in `/root/hq`, and back up all external host touchpoints before editing.
5. **Objective Verification**: Run real host verification suites (`verify-hq-setup.sh`, `verify_lanes.py`, `verify_admin_seat.py`, `test_codex_legacy.sh`) and independent cross-vendor audits passing the exact `SPEC.md` path. Never weaken assertions or skip failing tests.

## 3. Mandatory State Continuity (Enforced by `Stop` Hook)
Whenever any governed HQ or external control-plane file changes in an Admin Seat session, update all three canonical ledgers before finishing:
1. `/root/hq/_state/workstation/WORKSTATION_STATE.md` — current architecture, versions, lanes, and active baseline.
2. `/root/hq/_state/workstation/DECISIONS.md` — append a structured ADR (`## ADR-NNNN: <Title>`) containing `Date`, `Status`, `Context`, `Decision`, and `Impact / Rollback`.
3. `/root/hq/_state/workstation/ITERATION_LOG.md` — append a dated verification summary with commit/tag and pass counts.
4. Clear resolved entries in `/root/hq/_state/workstation/DRIFT_ALERTS.log` only after verifying the underlying drift is fixed.
