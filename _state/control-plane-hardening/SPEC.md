# Control-plane hardening and daily-driver auto-mode redesign

## Objective
Redesign `pre_tool_guard.py` so Antigravity serves as a full-capability daily driver where interactive `auto` mode runs long tasks and host commands smoothly without dead-end hook denials, while keeping all personal data vaults hard-denied in every mode and keeping unattended headless/project subagents (`HQ_STRICT_SANDBOX=1`) strictly sandboxed. Fix all verified defects in `pre_tool_guard.py`, `hq_tasks.py`, `hq-agy`, `anti_cheat_scan.py`, `verify_hq.py`, and `mcp_config.json`, and run exhaustive live verification on `agy 1.5.23`.

## Non-goals
- Never weaken hard-deny protection on personal vaults (`HARD` list: Google Drive, Windows/Linux Chrome/Edge/Mozilla profiles, SSH/AWS/GPG keys, Codex auth/sessions/history, legacy quarantine).
- Never allow unattended headless subagents (`ask-agy.sh`, `run-verified-task.sh`, `hq-agy`) to escape their sandbox or modify the control plane.
- Never pull Docker images, download model weights, or install global packages silently without owner approval.
- Never leave disposable test fixtures, tags, or temporary patch files behind after verification.

## External host touchpoints
- Control-plane files inside `/root/hq` (explicitly owner-approved):
  - `_shared/hooks/pre_tool_guard.py`
  - `_shared/bin/hq_tasks.py`
  - `_shared/bin/hq-agy`
  - `_shared/hooks/anti_cheat_scan.py`
  - `_shared/bin/verify_hq.py`
- External Antigravity config (backup required before any edit):
  - `mcp_config.json` (back up to `mcp_config.before-hardening.json`)
  - `settings.json` (read-only audit unless empirical `agy 1.5.23` auto-mode probe proves a targeted adjustment is needed; if modified, back up to `settings.before-hardening.json` and document exact diff)
- Mutable runtime state:
  - `/root/hq/_state/control-plane-hardening/` (`SPEC.md`, `DYNAMIC_ROUTING_PLAN.md`, `STATE.md`, `AUDIT_REPORT.md`, `VERIFICATION_DOSSIER.md`, `smoke-results.log`, `agy-auto-probe.log`)
- Disposable fixture:
  - Temporary subproject under `/root/hq/workbench/` created and cleaned up during verification.

## Concrete acceptance criteria
1. **Empirical `agy 1.5.23` hook & `auto`-mode probe (before finalizing hook rules)**:
   - Capture the full unfiltered `PreToolUse` stdin JSON keys emitted by `agy 1.5.23` under `--mode auto` vs default mode (record sanitized keys in `agy-auto-probe.log`).
   - Empirically verify on `agy 1.5.23` how `PreToolUse` `"auto_approve"` vs `"allow"` interacts with `--mode auto`, `BypassSandbox: true`, and `settings.json` `deny` and `ask` arrays so the native interactive CLI evaluates clean host commands in its current permission mode while enforcing the 29 retained `deny` rules and all 14 interactive `ask` rules, including the seven installer rules moved from deny plus the seven original approval rules (`_shared` writes, `sudo`, `apt`, `apt-get`, `cargo install`, `git push`, `rm -rf`).
2. **Two-tier `pre_tool_guard.py` policy (`Interactive Daily-Driver` vs `HQ_STRICT_SANDBOX=1`)**:
   - **Always `deny` in ALL modes**: Any path targeting `HARD` personal vaults (Google Drive, all Windows/Linux Chrome/Edge/Mozilla profiles, SSH/AWS/GPG keys, Codex auth/sessions/history, legacy quarantine).
   - **Prose false-positive fix**: On pure file tools (`read_file`, `view_file`, `write_file`, `write_to_file`, `edit_file`, `list_dir`, `list_directory`) with no shell commands, check `HARD` and `CONTROL` against `PATH_KEYS` targets only—never against body text fields (`Content`, `Target`, `Replacement`). Direct file tool calls targeting any `HARD` path still return `deny`.
   - **Strict mode (`HQ_STRICT_SANDBOX=1`, set by `hq-agy` and headless `hq_tasks.py`)**:
     - `CONTROL` writes/commands return `deny` (except the executable path of `ask-codex.sh` and `run-verified-task.sh`).
     - `BypassSandbox: true` returns `auto_approve` ONLY for clean `ask-codex.sh` and `run-verified-task.sh` invocations; returns `deny` for everything else.
     - `GLOBAL` bloat installers (including `npm -g install`, `npm --global install`, `docker pull/build`, `ollama`, `pipx install`, `huggingface-cli download`, `hf_transfer`) return `deny`.
     - Disk below 20 GB returns `deny` on writes/commands (preceding wrapper approval).
   - **Interactive daily-driver mode (`HQ_STRICT_SANDBOX` unset)**:
     - `CONTROL` writes/commands return `allow` (or `ask` for non-file commands targeting control plane) so `settings.json` `ask` prompts the owner instead of hard-denying dead.
     - `GLOBAL` bloat installers return `ask` (owner can approve on demand; zero silent bloat).
     - After explicit protections have been evaluated, every interactive host-execution request, including either HQ wrapper, returns `allow`. The native CLI decides whether to execute, prompt or deny in its current mode. The hook does not infer the active mode.
     - Low-disk (< 20 GB) in interactive mode blocks `GLOBAL` installers and warns/asks on builds, but does NOT hard-block read-only or disk-cleanup commands so the agent can help free space.
3. **Strict-mode tagging in `hq-agy` and `hq_tasks.py`**:
   - `_shared/bin/hq-agy` sets `HQ_STRICT_SANDBOX=1` in the launched `agy` process environment before `os.execv`.
   - `_shared/bin/hq_tasks.py` sets `HQ_STRICT_SANDBOX=1` when spawning headless `agy` in `agy(...)`, passes `--mode auto`, adds `--lead-timeout` (default `600`, range `1..3600`) and `--auditor-timeout` (default `300`, range `1..3600`) to `run-verified-task`, catches and logs auditor subprocess failures (command, exit code, concise error) to `STATE.md` and `DECISION_QUEUE.md` instead of crashing silently, and deletes temporary `build-*.patch` files in `/root/hq/_state/` after `git apply` succeeds (retaining only on failure).
4. **Anti-cheat scanner unborn-repo fix (`_shared/hooks/anti_cheat_scan.py`)**:
   - Pass `input=b''` (or `stdin=subprocess.DEVNULL`) to `git hash-object -t tree --stdin` on 0-commit repositories so it never hangs waiting on parent stdin.
5. **Exhaustive host verifier coverage (`_shared/bin/verify_hq.py`)**:
   - Tighten `settings_refinement()` to assert exact `ask` set equality (`set(before['ask']) - set(current['ask']) == removed` and `set(current['ask']) == retained | moved_installers`) alongside exact equality to the previous deny array minus the seven moved installer rules, and unchanged allow-array equality.
   - Add automated regression tests for BOTH `HQ_STRICT_SANDBOX=1` and interactive mode:
     - Prose mentions of control-plane paths in workspace `write_file` return `allow`, while targeting control-plane `Path` returns `deny` in strict mode and `allow` (delegated to `settings.json` `ask`) in interactive mode.
     - `HARD` personal vaults return `deny` in BOTH interactive and strict modes.
     - All `GLOBAL` installer patterns (`npm install -g`, `npm -g install`, `docker pull`, `ollama`, `pipx install`, `huggingface-cli download`) return `deny` in strict mode and `ask` in interactive mode.
     - Clean `BypassSandbox: true` returns `deny` in strict mode (except exact two wrappers) and `allow` in interactive mode, delegating to the native CLI; `HARD` path inside `BypassSandbox` returns `deny` in BOTH modes.
     - `anti_cheat_scan.py` on a 0-commit Git repo with a stub exits `1` within 5 seconds without hanging.
     - Existing `verify_project_mounts.py` child-process sandbox isolation (`program-a` `[0, 2, 2]`, `program-b` `[2, 2, 2]`) continues to PASS.
6. **Pinned MCP browser package (`mcp_config.json`)**:
   - Back up `mcp_config.json` to `mcp_config.before-hardening.json` before editing.
   - Pin `chrome-devtools-mcp@1.15.0` in both `chrome-devtools-headless` and `chrome-devtools-win`.
   - Verify `verify_mcp.py` passes with 33+ tools and live `list_pages` output without new downloads.
7. **Live end-to-end verification (both supervisor directions + interactive `auto` test)**:
   - Run `run-verified-task.sh` on a disposable `workbench` subproject in both directions:
     - Direction A: `--lead codex --lead-model gpt-6.2-sol --lead-effort low --auditor agy --auditor-model gemini-4-neon --auditor-effort high`
     - Direction B: `--lead agy --lead-model gemini-4-hydrogen --lead-effort medium --auditor codex --auditor-model gpt-6.2-sol --auditor-effort low`
   - Both MUST exit `0`, produce valid `AUDIT_REPORT.md`, `STATE.md`, and `VERIFICATION_DOSSIER.md` with zero `denied_actions` and zero orphaned `build-*.patch` files in `/root/hq/_state/`.
   - Remove the disposable `workbench` fixture and smoke tags afterward so all four HQ Git repos remain clean.
   - Verify `/mnt/c` free space passes the 20 GB floor during execution (and record exact current bytes; freeing `/mnt/c` above 35 GB follows immediately once Antigravity is unblocked).

## Verification commands
1. Create Git checkpoint tag `pre-task-YYYYMMDD-HHMM` in `/root/hq` prior to edits.
2. Run `_shared/bin/disk-check.sh` (confirm exit 0, `>= 20 GB` free).
3. Run the Criterion 1 `agy 1.5.23` empirical probe and record results in `/root/hq/_state/control-plane-hardening/agy-auto-probe.log`.
4. Run `_shared/bin/verify-hq-setup.sh` (expect exit 0, 100% PASS across all existing and new checks).
5. Run both live `_shared/bin/run-verified-task.sh` smoke directions (save full outputs to `/root/hq/_state/control-plane-hardening/smoke-results.log`) and verify zero leftover `build-*.patch` files.
6. Verify clean `git status` across `/root/hq`, `/root/hq/workbench`, `/root/hq/programs/program-a`, and `/root/hq/programs/program-b`.
7. Complete independent Antigravity Neon High audit against exact `/root/hq/_state/control-plane-hardening/SPEC.md` and record `AUDIT_REPORT.md`, `STATE.md`, and `VERIFICATION_DOSSIER.md`.
## Owner clarification during the live probe

Move exactly the seven installer command entries (ollama, huggingface-cli download, hf_transfer, docker pull, docker build, npm install -g, pipx install) from deny to ask in the interactive settings. Retain 29 denies, 14 approval rules and the existing allow array. Strict runs must continue denying these commands. Back up settings.json before this edit.

The owner selected native CLI policy for all interactive host-execution decisions after explicit vault, control-plane, installer, and disk checks. Interactive clean host commands return `allow`, including for the two wrappers. Strict mode alone may issue a host-execution `auto_approve` for those two wrappers. A native approval prompt is a valid result.
