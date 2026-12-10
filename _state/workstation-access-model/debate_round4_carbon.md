Neon XHigh's Round 4 proposal in [debate_round4_neon.md](file:///root/hq/_state/workstation-access-model/debate_round4_neon.md) closes the UX and policy gaps from [debate_round3_carbon.md](file:///root/hq/_state/workstation-access-model/debate_round3_carbon.md), including system-path `force_ask` compatibility and nested `codex exec`, but leaves three guaranteed `--admin-hq` crashes (`SystemExit(2)` / client auth failure) and one VFS mount-ordering bug. Verdict is `NOT_CONVERGED`.

### 1. Accepted Round 4 Resolutions

- **Defect #1 (`brain/`+`scratch/` allowlist, full `CONTROL`, `antigravity-oauth-token`, `settings.json` schema lock)**: Accepted (subject to Blocker #1's hook fix below).
- **Defect #2 (Pre-created `ro` dotfiles, sanitized Admin `PATH`, safe cross-repo `git` flags, kernel-`rw` `/etc`+`/usr`+`~/.nvm` with `force_ask` + lane cron `deny`)**: Accepted. Because dropped `CAP_SYS_ADMIN` prevents mid-session `remount,rw`, kernel-`ro` `/etc` and `/usr` would break owner-approved `apt-get` / `npm -g` with `EROFS` (pre-create `/root/.config/git` as `0700` dir and rc files as `0600` files).
- **Nested `codex exec` (`unshare --user --map-root-user --mount`) & supervisor-run host probes**: Accepted (with Blocker #3's manifest hash).

---

### 2. Exact Remaining Blockers

1. **Blocker #1 — [pre_tool_guard.py](file:///root/hq/_shared/hooks/pre_tool_guard.py#L163-L204) `write = bool(cmds)` Denies Reading/Executing `CONTROL` Paths**:
   - **Bug**: Line [163](file:///root/hq/_shared/hooks/pre_tool_guard.py#L163) sets `write = True` on *every* `run_command`, and lines [179-203](file:///root/hq/_shared/hooks/pre_tool_guard.py#L179-L203) check `within(p, CONTROL)`. With `CONTROL` returning `deny` in lanes and `HQ_STRICT_SANDBOX=1`, sandboxed calls like `python3 /root/hq/_shared/bin/verify_hq.py --sandbox-safe`, `git -C /root/hq diff`, or `/root/hq/_shared/bin/disk-check.sh` are misclassified as `CONTROL` writes—crashing `Sonnet 5.5`/`Opus 5.5` (`SystemExit(2)` in [hq_tasks.py](file:///root/hq/_shared/bin/hq_tasks.py#L98-L100)) and blocking HQ scripts in lanes.
   - **Fix**: Enforce `CONTROL` `deny`/`force_ask` only on mutating file/MCP tools, `BypassSandbox: true` commands (outside valid HQ wrapper invocations), or commands with write/mutating verbs/redirections targeting `CONTROL`. Allow `BypassSandbox: false` read/exec references to `CONTROL` (already kernel-`ro`).

2. **Blocker #2 — Auditor Auth Crash & Headless `--admin-hq` Builder `denied_actions` Crash**:
   - **Bug**: (a) Masking `auth.json`, `sessions`, `antigravity-oauth-token`, `brain/`, and `conversations/` ([debate_round4_neon.md](file:///root/hq/_state/workstation-access-model/debate_round4_neon.md#L33)) breaks `GPT-6.2 Astra` (`codex` needs `auth.json`/`sessions`) and `Sonnet`/`Opus` (`agy` needs `antigravity-oauth-token`/`brain/`/`conversations/`). Running auditors with `cwd=/root/hq` also mounts `/root/hq` `rw` and activates `/root/hq/.agents/hooks.json` (`force_ask` -> `denied_actions`). (b) Global `settings.json` ([debate_context_packet.md](file:///root/hq/_state/workstation-access-model/debate_context_packet.md#L69-L75)) keeps `/root/{.gemini,.codex_clean,.hq_env}` in `deny` (overriding `--settings` `allow`) and `/root/hq/_shared` in `ask`, while `pre_tool_guard.py` and `admin_*_guard.py` return `deny`/`force_ask`—aborting headless `agy -p` (`stdin=DEVNULL`) when Neon edits touchpoints or runs `ln -sfn`/`chmod`.
   - **Fix**: (a) Run all `--admin-hq` auditors with `cwd=/tmp/hq-audit-<id>` (`/root/hq` stays `ro`, Admin hooks inactive). In `Astra`'s outer namespace, mask *Antigravity* secrets + `.secrets`/`HARD` while keeping `/root/.codex_clean/{auth.json,sessions}` live (and `settings.json` readable); for `Sonnet`/`Opus`, keep `agy` client state live and deny `antigravity-oauth-token`/`auth.json` to tools via `--settings` `deny` + `HARD`. (b) During each `--admin-hq` builder window (`try...finally` under `.hq-settings.lock`), temporarily swap `settings.json` to allow `SPEC.md` touchpoints (retaining `HARD` denies) and write a root-only lease `/run/hq-admin-build/lease.json` (masked in all lanes) honored by `pre_tool_guard.py` and `admin_*_guard.py` without `force_ask`.

3. **Blocker #3 — `tmpfs` Self-Bind Order & Uncommitted File Pinning**:
   - **Bug**: Mounting `tmpfs` over `/root/hq/_state/lanes` or `/root/.secrets` *before* binding `<own>` ([debate_round4_neon.md](file:///root/hq/_state/workstation-access-model/debate_round4_neon.md#L24)) shadows the host directory, binding empty `tmpfs` onto itself. Pinning `host-verification-cycle-<N>.log` only to `HEAD` ([debate_round4_neon.md](file:///root/hq/_state/workstation-access-model/debate_round4_neon.md#L32)) misses uncommitted worktree and external-touchpoint edits.
   - **Fix**: Stage host `<own>` dirs onto `/run/hq-lane/stage/...` *before* mounting `tmpfs`, `mkdir <own>`, then `mount --move` into place before `remount,ro`. Pin supervisor-written read-only `host-verification-cycle-<N>.json` to a SHA-256 manifest of all `/root/hq` tracked/untracked files plus external touchpoints.

### 3. Verdict
`NOT_CONVERGED`
