# Dynamic routing plan — control-plane hardening and auto-mode redesign

## Ledger freshness check
- **Ledger**: `/root/hq/_state/CAPABILITY_LEDGER.md`
- **last_verified_utc**: `2026-12-04T00:32:08Z`
- **Checked UTC**: `2026-12-04T03:03:18Z` (~2.5 hours old; within 96-hour ceiling)
- **Local CLI baseline**: `agy 1.5.23`, `codex-cli 0.173.0`

## Task profile
- **Domain**: Two-tier security hook redesign (interactive `auto` daily-driver vs `HQ_STRICT_SANDBOX=1` unattended lock-down), cross-vendor supervisor hardening, anti-cheat scanner fix, host verifier expansion, and MCP version pinning.
- **Ambiguity**: Resolved via empirical Criterion 1 probe on `agy 1.5.23` before finalizing hook decisions; all 7 acceptance criteria are concrete and machine-checkable.
- **Size & context**: Small (~700 lines across 6 files; well below Astra's 272K input cliff and Neon's 1M window).
- **Visual/browser evidence**: Headless MCP handshake + live `list_pages` via `verify_mcp.py`.
- **Consequences of failure**: High (defines the boundary between full-capability interactive `auto` mode and strictly locked headless subagents).

## Selected routing
- **Lead vendor & model**: OpenAI Codex, `gpt-6.2-astra`, effort `high`, mode `workspace-write` (fresh interactive session launched in `/root/hq` with owner approval for the listed control-plane files and `mcp_config.json` backup+edit).
  - **Reason**: High security-invariant stakes match Astra High's routing rule, and this one-time host Codex session can modify the currently locked `_shared` files, probe `agy 1.5.23` outside the sandbox, run `verify-hq-setup.sh`, and run both live `run-verified-task.sh` smoke tests. Once complete, interactive Antigravity will no longer be blocked by its own hook for future host/maintenance tasks.
  - **Account headroom**: Unknown / Unverified from sandbox (OpenAI Work pool baseline).
- **Independent verifier**: Google Antigravity, `gemini-4-neon`, effort `high`, mode `auto`.
  - **Reason**: Opposite vendor to Codex lead; Neon High is the default security auditor on the verified Ultra 5x catalog. Audits the exact `/root/hq/_state/control-plane-hardening/SPEC.md`, full Git diff against the rollback tag, probe log, verifier results, and smoke logs—and once the new hook is live, can verify interactive `auto` mode directly.
  - **Account headroom**: Unknown / Unverified from sandbox (Ultra 5x catalog confirmed live at `2026-12-03T23:54:24Z`).

## Execution contract & fix budget
- **Exact spec path**: `/root/hq/_state/control-plane-hardening/SPEC.md`
- **Executable acceptance checks**: `disk-check.sh` (>= 20 GB floor; 35 GB C: cleanup follows immediately once Antigravity is unblocked), empirical `agy 1.5.23` auto-mode probe, `verify-hq-setup.sh` (all existing + new two-tier tests), and both live `run-verified-task.sh` smoke runs.
- **Repair budget**: Up to 2 automatic repair cycles if the independent Neon audit returns `FAIL`. Halt on a 3rd failure or any `SPEC.md` ambiguity and write one clear decision to `DECISION_QUEUE.md`.

## Owner approval status
- Owner explicitly requested and approved the two-tier interactive `auto` redesign, control-plane bug fixes, and exhaustive testing on `2026-12-03` (22:39 ET).