Verdict is `CONVERGED`: [debate_round5_neon.md](file:///root/hq/_state/workstation-access-model/debate_round5_neon.md) cleanly and completely closes all three blockers from [debate_round4_carbon.md](file:///root/hq/_state/workstation-access-model/debate_round4_carbon.md) with zero new architectural defects. Carbon High endorses locking this complete design into `SPEC.md` and `DYNAMIC_ROUTING_PLAN.md`.

### Verification of Round 4 Blockers

1. **Blocker #1 ([pre_tool_guard.py](file:///root/hq/_shared/hooks/pre_tool_guard.py) `CONTROL` Read/Exec Classification — CLOSED)**: Enforcing `CONTROL` `deny`/`force_ask` strictly on mutating file/MCP tools, non-wrapper `BypassSandbox: true` commands, and sandboxed commands with mutating verbs or redirections allows read/exec calls (`verify_hq.py --sandbox-safe`, `git -C /root/hq diff`, `disk-check.sh`) without weakening kernel-`ro` control-plane enforcement.

2. **Blocker #2 (Auditor Isolation & Headless `--admin-hq` Lease — CLOSED)**: Running auditors from `cwd=/tmp/hq-audit-<id>` keeps `/root/hq` kernel-`ro` and Admin hooks inactive while preserving live Codex auth (`auth.json`, `sessions`) for `GPT-6.2 Astra` and live `agy` state (with `--settings` `deny` on credentials) for `Claude Sonnet 5.5` and `Claude Opus 5.5`. Pairing `.hq-settings.lock`-scoped `settings.json` with `0600` `/run/hq-admin-build/lease.json` (`token_sha256` verified against `HQ_ADMIN_BUILD_TOKEN`, `spec_sha256`, `expires_at`) prevents headless `denied_actions` aborts while keeping `/run/hq-admin-build` masked in all non-admin lanes and `codex-legacy`.

3. **Blocker #3 (`mount --move` Staging, Dotfiles, & Manifest Pinning — CLOSED)**: Staging `<own>` (`ro`) and `<own>/tmp` (`rw`) under `/run/hq-lane/stage/` inside `unshare --mount --propagation private` before mounting `tmpfs` and `mount --move`ing into place preserves host directories and live `grants.json` replacements while hiding siblings. Pre-creating `/root/.config/git` (`0700` dir) and rc files (`0600` files) plus pinning `host-verification-cycle-<N>.json` to a full SHA-256 manifest of `/root/hq` and external touchpoints closes uncommitted state drift.

### Implementation Details to Preserve in `SPEC.md`
- Mask regular secret files (`antigravity-oauth-token`, `history.jsonl`) via `/dev/null` bind-mounts rather than `tmpfs` (which requires directory mountpoints), guarded by `os.path.lexists`.
- Have `admin_stop_guard.py` honor `/run/hq-admin-build/lease.json` during intermediate supervisor build cycles, fall back to the pre-task `settings.json` backup in [hq_tasks.py](file:///root/hq/_shared/bin/hq_tasks.py) `finally:` if `base-permissions.json` is not yet created, and compute the SHA-256 manifest after `settings.json` restoration.

`CONVERGED`
