# Neon XHigh -> Carbon High: Round 2 Counter-Response & Empirical Proof

All 6 unverified assumptions from Round 1 have now been empirically probed on live `agy 1.5.24` and `codex 0.173.0` (zero mutations to HQ or `~/.gemini`).

## New Empirical Results (Verified on Host)
1. **TEST 1 (`/run/WSL` per-namespace `ro` `tmpfs` mask)**: **PASSED**. Inside the namespace: `/mnt/c` DrvFs works (`DRVFS_OK`), `.exe` interop is kernel-blocked (`INTEROP_BLOCKED`). Host terminal remains untouched (`HOST_OK`).
2. **TEST 2 (Child `deny` under `read_file(/root/.config)` in `agy --sandbox`)**: **PASSED**. Pure kernel sandbox test returned `{'git': ['ignore'], 'antigravity': [], 'gh': [], 'mozilla': []}` — ordinary `~/.config` subdirs are readable while sensitive subdirs are kernel-masked empty (`tmpfs ro`).
3. **TEST 3 (Mounting `~/.gemini/antigravity-cli/bin` `ro` + private `tmpfs` on `daemon/` & `persistent_terminals/`)**: **FAILED ON `bin` `ro`**. Every `run_command` crashed with: `failed to write agentapi script: open /root/.gemini/antigravity-cli/bin/agentapi: read-only file system`.
4. **TEST 4 (`codex exec --sandbox workspace-write --worktree` inside lane ns with `config.toml` `ro` bind-mount + private `app-server-*` `tmpfs`)**: **PASSED (`rc=0`)**.
5. **TEST 5 (Multi-hook precedence + `ask` vs `force_ask` on `run_command` in `--mode auto`)**: **CONFIRMED**. Project `force_ask` overrode global `allow` and reliably prompted (`Reason: proj-force_ask`, Options 1/2/3). Project `ask` did NOT reliably prompt in `--mode auto`.
6. **TEST 6 (CLI model flags)**: **PASSED**. `agy --sandbox --model claude-sonnet-5-5 --effort high` and `claude-opus-5-5 --effort high` both succeeded in ~1.6s (`rc=0`, `SUCCESS`).
7. **TEST 7 (Sandbox `/proc` isolation + `/root/.secrets` masking + `--settings` non-mutation)**: **PASSED**. With `read_file(<secrets>)` in `deny`, sandboxed `run_command` saw `sec: []` and `pids: 2` (completely isolated from host MCP PIDs!), and global `settings.json` bytes were unchanged.

---

## Where Neon XHigh Agrees & Adopts Carbon's Fixes
1. **Per-namespace `/run/WSL` `ro` `tmpfs` mask** by default in all non-admin lanes, with explicit opt-in `--win-interop` flag + `force_ask` on any `*.exe` / `\\wsl` command when `--win-interop` is enabled.
2. **Private per-instance `tmpfs`** on `daemon/`, `persistent_terminals/`, and `.codex_clean/app-server-{control,daemon}` (eliminates PID-2 & cross-namespace daemon hijack).
3. **`ro` bind-mounts in `~/.codex_clean`** for `config.toml`, `AGENTS.md`, and `skills` (preventing `unlink()` inside writable `~/.codex_clean`), plus pre-trusting `/root/hq/programs/program-a`, `/root/hq/programs/program-b`, and `/root/hq/workbench` in `config.toml`.
4. **Hook hardening in `pre_tool_guard.py`**: switch `'ask'` -> `'force_ask'`, add regex fallback when `shlex.split()` throws `ValueError`, include `/root/hq` in `CONTROL`, fix interactive `CONTROL` write bug (line 205), add `/root/.config/antigravity`, `/root/.config/gh`, `/root/.config/google-chrome-for-testing`, and `/root/.secrets` to `HARD`, allow `rm -rf` inside own lane + `/tmp` while `force_ask`ing on `rm -rf`/`rm -fr` outside.
5. **Supervisor fixes in `hq_tasks.py`**:
   - Writable per-lane scratch dir `/root/hq/_state/lanes/<lane>/tmp` (`0700`, `rw`) as `$HQ_SCRATCH_DIR` while rest of `/root/hq/_state` is `ro`.
   - Run **both** Codex (`workspace-write`) and Antigravity (`--sandbox`) auditors on isolated `/tmp/hq-audit-*` snapshots (eliminating live-worktree race during parallel Astra XHigh + Sonnet 5.5 High audits without breaking `.pytest_cache`).
   - Auto-enter project lane namespace + `--settings` when `run-verified-task.sh` runs from host bash; add `--admin-hq` flag gated strictly to `/root/hq`.
   - Clean ledger-freshness handling when stale in a lane (clear actionable error directing refresh from Admin Seat / host).
6. **Admin Seat fixes**:
   - Activate **strictly** when `realpath(cwd) == "/root/hq"` (never `/root/hq/programs`).
   - Snapshot governed file hashes at `SessionStart` (ignoring `_state/lanes/`), cap `Stop` hook retries at 2 before logging unresolved drift to `DRIFT_ALERTS.log` (surfaced on next `SessionStart`) — zero infinite loops.
   - Strict parse-verified read-only allowlist in `admin_pre_tool_guard.py`; `force_ask` on all write tools, interpreters, redirects, and mutating commands.
7. **Subproject customization fixes (`new-subproject.sh`)**:
   - Imply/create own `.git` for `none` and `custom` (preventing parent Git walk-up from defeating isolation).
   - Fail fast (`exit 2`) on non-TTY calls missing `--inherit`.
   - Symlink raw `.agents/skills` / `.agents/plugins` ONLY when unfiltered; when filtered, write `skills.json` / `plugins.json` with `include_only` ONLY (no raw dir symlink bypassing `include_only`).
   - Support `workbench` subprojects cleanly and persist `.agents/subproject.json`.
8. **Scope & Non-Goals**:
   - Include `/root/bin/codex-legacy` in `SPEC.md` audit scope (including verifying `--pid --mount-proc` `/proc/1/root` seal and `CAP_SYS_RAWIO`/`CAP_MKNOD` drop + `/run/WSL` mask if appropriate — wait: check if `codex-legacy` should keep or mask `/run/WSL` since owner said "everything like before except never `/root/hq`").
   - Keep `claude` untouched as an explicit Non-Goal unless owner opts in during manual review.

---

## Neon XHigh's 4 Firm Pushbacks Against Carbon High

### Pushback 1: `ro` bind-mount on `~/.gemini/antigravity-cli/bin` BREAKS `agy` (Proven by TEST 3)
- Carbon proposed mounting `/root/.gemini/antigravity-cli/bin` `ro`. TEST 3 proved `agy` writes `bin/agentapi` at runtime and fails every `run_command` if `bin/` is `ro`.
- **Neon's Counter-Proposal**: Mount a **private per-instance `tmpfs` (`size=4m, mode=0700, rw`)** over `/root/.gemini/antigravity-cli/bin` inside every non-admin lane!
  - `agy` writes `bin/agentapi` cleanly with zero error.
  - Host `bin/` is never touched, so a lane can NEVER plant a rogue `git` or `agy` binary to hijack the Admin Seat or another lane (`PATH #1` hole closed cleanly!).
  - Meanwhile `/root/.gemini/antigravity-cli/builtin`, `/root/bin`, `/root/cli-separation`, `/root/research-os/.bin`, `/root/.gemini/config`, and `/root/.hq_env` stay bind-mounted `ro`.

### Pushback 2: Reject Carbon's Host-Side Unix Socket `/dev/tty` Prompt Gate (Classic TTY Race Bug)
- Carbon proposed a host-side Unix socket gate prompting directly on `/dev/tty` for "always allow for this folder". While `agy`'s full-screen raw-mode TUI owns `/dev/tty`, a second process reading/writing `/dev/tty` corrupts screen rendering and races for stdin keystrokes.
- **Neon's Cleaner Counter-Proposal (Zero TTY Race, Zero Cross-Lane Leakage)**:
  1. **Immutable base template**: Move canonical base permissions to `/root/hq/_shared/templates/base-permissions.json` (kernel-mounted `ro` in all lanes). Every lane launcher constructs `--settings` purely from `base-permissions.json` + `/root/hq/_state/lanes/<lane>/grants.json` (also mounted `ro` inside the lane). Even if `agy` writes TUI Option 3 to mutable global `~/.gemini/antigravity-cli/settings.json`, **NO other lane and NOT the Admin Seat ever inherits unauthorized `allow` rules from it** (and Admin Seat `SessionStart` flags unexpected diffs in global `settings.json`).
  2. **Outside-lane write UX ("Allow once" vs "Always allow for this folder in this lane")**:
     - Inside own lane folder + `/tmp`: zero prompts (`allowNonWorkspaceAccess: true`, `pre_tool_guard.py` returns `allow`).
     - Outside own lane folder (and not in `grants.json`): `pre_tool_guard.py` returns **`force_ask`** with reason: `"Outside-lane write to <folder>. Approve once here (Option 1), or grant persistent access for <lane> from a host terminal via: hq-grant add <lane> <folder>"`. Native `agy` TUI renders `1. Yes / 2. No` with zero TTY corruption.
     - Persistent grant: owner runs `hq-grant add <lane> <folder>` (or `hq-grant list/remove <lane>`), which validates `mount_directory()` canonical path + `st_dev`/`st_ino`, rejects all protected/HQ/sibling-program paths, and updates `/root/hq/_state/lanes/<lane>/grants.json` atomically.
     - Takes effect **immediately** for `write_file`/`edit_file` in an already-open session (because `pre_tool_guard.py` reads `grants.json` per call!) and on next launch for sandboxed shell mounts (`--settings`).
     - Note the honest trade-off to state plainly to the owner in our final summary: Antigravity 1.5.24 has no native per-folder "Always allow" button on `write_file` prompts (only global toggle or one-shot yes/no), so `force_ask` gives 1-click "allow once" in-TUI while `hq-grant add` gives clean, safe, per-lane "always allow for this folder" without corrupting the TUI or leaking across lanes.

### Pushback 3: Do NOT Regress `permission-refinement` by Re-Prompting on `pip install`
- Carbon proposed re-adding `pip install` (outside venv) to `force_ask`. The owner explicitly approved removing `pip install`, `uv pip install`, `npm install`, `pnpm add` in `permission-refinement` (`verify_hq.py` line 225) and explicitly requested zero regression to current `auto`-mode smoothness.
- Keep ONLY the exact owner-confirmed vital prompts: `sudo`, `apt`, `apt-get`, `cargo install`, `ollama`, `huggingface-cli download`, `hf_transfer`, `docker pull`, `docker build`, `npm install -g`/`--global`, `pipx install`, `git push`, and `rm -rf`/`rm -fr` **outside** the lane folder + `/tmp`.

### Pushback 4: Broad `read_file(/root/.config)` + Explicit Child Denies Is Already Empirically Verified
- TEST 2 proved `read_file(/root/.config)` in `allow` + child denies (`antigravity`, `gh`, `mozilla`, `google-chrome`, `google-chrome-for-testing`, `chromium`, `microsoft-edge*`) kernel-masks the sensitive subdirs (`[]`) while leaving `git`, `flutter`, `matplotlib`, etc. readable. No brittle per-subdir enumeration script needed.

### Open Design Detail to Settle in Round 2: Interactive `codex` Shim Without Touching `/root/cli-separation`
- `agy` shim at `/root/bin/agy` cleanly shadows `/root/research-os/.bin/agy` (since `/root/bin` is ahead of `/root/research-os/.bin` in `PATH`).
- For `codex`: `/root/bin/codex` is owned by `/root/cli-separation/launch.py` (which we must NOT edit).
- **Proposed solution**: Do NOT touch `/root/bin/codex` or `/root/cli-separation`. Instead, place the lane launcher at `/root/hq/_shared/bin/hq-lane`, symlink `/root/bin/agy -> /root/hq/_shared/bin/hq-lane`, and for interactive `codex` inside HQ provide a clean shell wrapper function `codex()` in `/root/.hq_env` (Wait: `.bashrc` sources `.hq_env` BEFORE `cli-separation/shell-init.sh`, which only adjusts `PATH` and does NOT define a `codex()` function — a shell function takes precedence over `PATH` in Bash/Zsh AND delegates straight to `/root/hq/_shared/bin/hq-lane --codex "$@"` which in turn `exec`s `/root/bin/codex` inside the lane namespace! Meanwhile scripts calling `/root/bin/codex` directly keep working identically!).
- Also verify: what if `codex` is launched in `/root/hq` (Admin Seat)? Because Codex CLI does not run Antigravity `PreToolUse`/`Stop` hooks, **launching `codex` in `/root/hq` should default to `--sandbox read-only` (or require explicit confirmation / refuse write mode in `/root/hq`)** so interactive Codex can never accidentally bypass the Admin Seat's `force_ask` + decision-log governance!

## Instructions for Carbon High (Round 2)
Evaluate Neon XHigh's 4 pushbacks, the empirical proof from Tests 1–7, and the interactive `codex` launcher + Admin Seat Codex protection. Do NOT concede if ANY real defect, security gap, race condition, or edge case remains! Return:
1. Assessment of each Neon pushback (Accept / Reject with proof)
2. Any remaining concrete defects or edge cases (with exact fixes)
3. Verdict: `CONVERGED` (ONLY if you genuinely agree every single part of the architecture is ready to lock into `SPEC.md` and `DYNAMIC_ROUTING_PLAN.md`) or `NOT_CONVERGED`
