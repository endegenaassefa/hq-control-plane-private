# Dynamic Routing & Multi-Model Orchestration Plan: Workstation Access Model

- **Exact spec path:** `/root/hq/_state/workstation-access-model/SPEC.md`
- **Planning status:** `CONVERGED` via 5-round adversarial debate between `Gemini 4 Neon (XHigh)` and `Gemini 4 Carbon (High)` (`debate_round1`–`debate_round5`)

## 1. Capability Ledger & Live Quota Check
- **Ledger timestamp:** Refreshed `2026-12-09T18:41:00Z` (within 96h ceiling).
- **Live versions verified:** `agy 1.5.27` (pre-edit baseline verified on `1.5.25`) and `codex-cli 0.174.0`.
- **Live Antigravity catalog verified (`agy models`):** `gemini-4-neon-xhigh`, `gemini-4-carbon-high`, `gemini-4-hydrogen-low`, `claude-sonnet-5-5-high`, `claude-opus-5-5-high` all present and empirically callable (`rc=0`).
- **Live Codex catalog verified (`models_cache.json`):** `gpt-6.2-astra` supports `xhigh`.
- **Live Antigravity headroom verified (`agy usage --json`, `2026-12-09T18:41:00Z`):**
  - Gemini Models: **98% weekly remaining** (resets `2026-12-15T20:49:25Z`), **99% 5-hour remaining** (resets `2026-12-09T23:39:29Z`).
  - Claude & GPT Models: **100% weekly remaining**, **100% 5-hour remaining**.
- **OpenAI Work pool balance:** Unverified locally (no overages enabled; no silent fallback).

## 2. Owner-Requested Custom Multi-Model Orchestration (`ADR-0006` / `ADR-0009`)

| Stage | Vendor & Model | Effort | Mode & Isolation | Role |
|---|---|---|---|---|
| **Planning (COMPLETE)** | Google `gemini-4-neon` <-> `gemini-4-carbon` | `xhigh` <-> `high` | 5-round iterative adversarial debate + 8 live empirical probes | Eliminate every kernel/VFS/hook/CLI defect before owner sign-off |
| **Owner Gate (APPROVED)** | Executive Owner | — | Approved `SPEC.md` + routing plan (`ADR-0006` / `ADR-0009`) | Approve execution & keep `claude` CLI untouched |
| **Stage 1: Build (Autonomous)** | Google `gemini-4-neon` | `xhigh` | Host `--admin-hq` with rollback tag, backups, `.hq-settings.lock`, scoped `/run/hq-admin-build/lease.json` | Implement all spec components, refresh ledger, seed workstation memory |
| **Stage 2: Host Probes (Automated)** | Host Supervisor (`hq_tasks.py --admin-hq`) | — | Real host `CAP_SYS_ADMIN`, `flock`-serialized, SHA-256 manifest pinned after `settings.json` restore (default probe model `gemini-4-hydrogen`) | Run `verify-hq-setup.sh`, `verify_lanes.py`, `verify_admin_seat.py`, `test_codex_legacy.sh`, lane supervisor smokes, and `program-a` regression gate |
| **Stage 3: Independent Parallel Audits** | `gpt:gpt-6.2-astra:xhigh,gemini:gemini-4-carbon:high` <br> **Auditor A:** OpenAI `gpt-6.2-astra` <br> **Auditor B:** Google `gemini-4-carbon` | `xhigh` <br> `high` | Both run in parallel from `cwd=/tmp/hq-audit-<id>` (opposite-vendor secret masks, strict `audit.schema.json`, exact `SPEC.md` path); matches `DEFAULT_ADMIN_STAGE3` in `hq_tasks.py` and `ADR-0009` verbatim | Independently verify SHA-256 manifest (`manifest_sha256`, `file_modes`, `receipt_sha256`), full diffs, configs, host probe logs, and run `verify_hq.py --sandbox-safe` |
| **Repair Loop (Automated)** | Google `gemini-4-neon` | `xhigh` | Up to **2 automatic repair cycles** if EITHER Astra or Carbon returns `FAIL`; re-runs Stage 2 + Stage 3 after fixes | Fix every finding without weakening assertions; 3rd fail or any `SPEC.md` ambiguity -> STOP & write `DECISION_QUEUE.md` |
| **Stage 4: Final Full Executive Audit** | `claude:claude-opus-5-5:high` <br> Anthropic `claude-opus-5-5` | `high` | Fresh read-only pass from `cwd=/tmp/hq-audit-<id>` with exact `SPEC.md` path & `audit.schema.json` (runs ONLY after BOTH Astra XHigh and Carbon High return `PASS`; matches `DEFAULT_ADMIN_STAGE4` in `hq_tasks.py` and `ADR-0009` verbatim) | Mandatory final full end-to-end audit and sign-off covering every requirement, security invariant, host probe receipt, and `VERIFICATION_DOSSIER.md` |

## 3. Execution Order Once Owner Approves
1. Refresh `/root/hq/_state/CAPABILITY_LEDGER.md` for live `agy 1.5.27` (pre-edit baseline verified on `1.5.25`) and `codex-cli 0.174.0` and verify `settings.json` / sandbox behavior before host modifications.
2. Tag `pre-task-YYYYMMDD-HHMM` in `/root/hq`, run `_shared/bin/disk-check.sh`, and back up all external host files (`settings.json`, `hooks.json`, `config.toml`, `.hq_env`, `codex-legacy`).
3. Implement cleanly in layered order:
   1. `base-permissions.json` + `hq-grant` + `new-subproject.sh` inheritance modes
   2. `hq-lane` + `/root/bin/agy` + `.hq_env` interactive `codex` wrapper + hardened `codex-legacy`
   3. Hardened `pre_tool_guard.py` + `/root/hq` Admin Seat (`AGENTS.md`, `.agents/hooks.json`, `admin_*_guard.py`, seeded `_state/workstation/`)
   4. Upgraded `hq_tasks.py` (`$HQ_SCRATCH_DIR`, model-family multi-auditor orchestration, `--admin-hq` lease + manifest pinning) + `verify_hq.py` (`--sandbox-safe`), `verify_lanes.py`, `verify_admin_seat.py`
4. Run Stage 2 (full 8-probe host verification + frozen `program-a` commit `75cf450` read-only regression gate inside isolated `program-a` lane + SHA-256 manifest & receipt pin), Stage 3 (autonomous parallel `gpt:gpt-6.2-astra:xhigh,gemini:gemini-4-carbon:high` audits + up to 2 automatic `Gemini 4 Neon (XHigh)` repair cycles), and Stage 4 (mandatory final full end-to-end `claude:claude-opus-5-5:high` audit and sign-off).
5. Record complete evidence in `STATE.md`, `VERIFICATION_DOSSIER.md`, `STAGE4_SIGNOFF.md`, `WORKSTATION_STATE.md`, `DECISIONS.md`, and `ITERATION_LOG.md`, leaving HQ repos clean of milestone artifacts.

## 4. Known Blockers & Assumptions
- All critical runtime mechanics were empirically verified BEFORE planning lock on `agy 1.5.25` and re-verified on live `agy 1.5.27` + `codex-cli 0.174.0`.
- Owner locked `claude` CLI untouched (current Non-Goal default) and approved execution on 2026-12-07.
- Unified Routing Contract (`ADR-0006` + `ADR-0009`, superseding temporary quota addendum `ADR-0007` on 2026-12-09 once Google AI Ultra Gemini quota restored to 98% weekly / 99% 5h): Stage 2 uses default `gemini-4-hydrogen` probes, Stage 3 parallel audits lock verbatim to `DEFAULT_ADMIN_STAGE3 = 'gpt:gpt-6.2-astra:xhigh,gemini:gemini-4-carbon:high'` (up to 2 automatic `Gemini 4 Neon (XHigh)` repair cycles), and Stage 4 mandatory final full end-to-end audit and sign-off locks verbatim to `DEFAULT_ADMIN_STAGE4 = 'claude:claude-opus-5-5:high'`.
