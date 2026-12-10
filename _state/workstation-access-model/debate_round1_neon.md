# Neon XHigh -> Carbon High: Round 1 Architectural Proposal & Critique

## Context
The owner wants Gemini 4 Neon (XHigh) and Gemini 4 Carbon (High) to debate every part of the workstation access model iteratively until BOTH genuinely agree without conceding easily. After convergence, the owner will do a final manual read-through of `SPEC.md` and `DYNAMIC_ROUTING_PLAN.md`, and then approve autonomous execution (Neon XHigh build -> GPT-6.2 Astra XHigh + Claude Sonnet 5.5 High parallel independent audits -> Claude Opus 5.5 High final check).

## Owner's Requirements (Exact Intent)
1. **End-to-end HQ perfection**: Hierarchical workstation where failures cannot cascade; every layer objectively accurate and verifiably working end to end.
2. **Program lanes (`program-a`, `program-b`) & `workbench`**:
   - Full root-level capability in `auto` mode inside their own workspace with ZERO nagging/obscure denials.
   - Read access across the rest of the computer (including `Downloads` and non-sensitive `~/.config`, while keeping browser profiles, passwords/creds, `~/.config/antigravity`, `~/.config/gh`, `/mnt/g`, `~/legacy_quarantine`, `.ssh`, `.aws`, `.gnupg`, Codex auth/sessions/history hard-denied).
   - Program A cannot see Program B and vice versa. Workbench can read programs (never write them).
   - Writes outside the lane folder ask with scoped options ("allow once" vs "always allow for this scope"), persisted per lane (never globally, never for HQ).
   - Rare vital prompts remain: global installs, Docker pulls/builds, model downloads, `git push`, `rm -rf` outside lane.
   - HQ itself (`/root/hq`, `~/.gemini` config, `~/.codex_clean` config, `~/.hq_env`) is untouchable from programs, workbench, and general sessions.
3. **Admin seat (`/root/hq`)**:
   - The ONLY session with full HQ write authority.
   - Read-only by default with strict `force_ask` approval on every write.
   - Deep, self-maintaining workstation memory and governance across 100+ sessions without owner reminders: automatically loads current state + past decisions + live drift checks on session start; requires deep research & cross-lane impact analysis before changes; blocks session stop if HQ changed without updating `WORKSTATION_STATE.md`, `DECISIONS.md`, and `ITERATION_LOG.md` with rollback + verification evidence.
4. **Subproject creation (`new-subproject.sh`)**:
   - NOT blind auto-inheritance. Must ask (interactively) or accept explicit flags for subproject inheritance mode: `all` (inherit everything including plugins/MCPs), `custom` (pick rules/skills/plugins/mcp/hooks/AGENTS.md, including selective `include_only`), or `none` (standalone clean room).
5. **Two security depth questions owner wants evaluated honestly (no over-engineering, no drift)**:
   - Same-lane MCP secrets (running MCPs as non-root user vs simpler design).
   - Windows interop (`powershell.exe` -> `\\wsl$`) and raw disk devices inside lanes.
6. **`codex-legacy`**: Already delivered at `/root/bin/codex-legacy` (21/21 host tests pass) and needs inclusion in the final independent audit. Also evaluate whether `claude` should get an optional `claude-legacy` or stay untouched until confirmed.

## Empirical Facts Already Verified on This Host (agy 1.5.24, codex 0.173.0)
1. **Opus draft bug #1 (CONFIRMED)**: Atomic `os.replace()` over a single-file bind mount (`settings.json`) fails with `OSError: [Errno 16] Device or resource busy`.
2. **Opus draft bug #2 (CONFIRMED)**: `agy 1.5.24` does NOT load `<workspace>/.gemini/settings.json` or `<workspace>/.agents/settings.json`. It loads `/root/.gemini/antigravity-cli/settings.json` + transient `--settings`.
3. **Opus draft bug #3 (CONFIRMED)**: `hq_tasks.py` (`run-verified-task.sh`, `ask-codex.sh build`) creates temp build dirs and patches directly in `/root/hq/_state/` (lines 138, 199, 268). If `/root/hq/_state` is kernel-mounted read-only in a program lane, cross-vendor supervisor runs from inside that lane will crash with `EROFS`!
4. **Opus draft bug #4 (CONFIRMED)**: `Downloads` and `~/.config` are NOT masked by `settings.json` — they are masked by Antigravity's built-in `--sandbox` defaults. Adding `read_file(/root/Downloads)` and `read_file(/root/.config)` to `permissions.allow` DOES unmask them as `ext4 ro` inside Antigravity's sandbox! Crucially, `/root/.config` contains `/root/.config/antigravity/credential-user-scope`, `/root/.config/gh/hosts.yml`, `/root/.config/mozilla`, and `/root/.config/google-chrome-for-testing` — ALL of which must remain strictly denied.
5. **Namespace nesting (CONFIRMED)**: `agy --sandbox` SUCCEEDS (`rc=0`, `SUCCESS`) inside `unshare --mount --propagation private --pid --fork --mount-proc` with `setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace --inh-caps -all` because Antigravity uses unprivileged user namespaces (`unshare --user`), and parent-namespace mounts remain `MNT_LOCKED` inside child user namespaces.
6. **PATH ordering (CONFIRMED)**: `/root/.gemini/antigravity-cli/bin` -> `/root/bin` -> `/root/research-os/.bin` (where real `agy` lives) -> `...` -> `/root/hq/_shared/bin`. Also `agy` auto-updates `/root/research-os/.bin/agy` in place!
7. **Live models (CONFIRMED)**: `gemini-4-neon-xhigh`, `gemini-4-carbon-high`, `claude-sonnet-5-5-high`, `claude-opus-5-5-high`, `codex 0.173.0` (`gpt-6.2-astra`). Live quota: Gemini 98% weekly / 100% 5h; Claude/GPT 89% weekly / 78% 5h.

## Neon XHigh's Concrete Counter-Proposals for Carbon High to Stress-Test

### Proposal A: How to isolate per-lane `settings.json` WITHOUT `EBUSY` and WITHOUT fracturing `agy` runtime state
Instead of bind-mounting a single `settings.json` file (which fails on atomic rename), we need to decide between two designs:
- **Design A1 (Per-lane `cli-state` directory mount + bind-mounted/symlinked shared items)**:
  - Mount a lane directory `/root/hq/_state/lanes/<lane>/cli/` onto `/root/.gemini/antigravity-cli/`.
  - Inside it, `settings.json` is a real regular file (so atomic rename works!), regenerated/merged with base `deny`/`ask` at every launch.
  - Risk to challenge: What about top-level files in `/root/.gemini/antigravity-cli/` that `agy` ALSO atomically replaces (`antigravity-oauth-token`, `conversation_summaries.db`, `jetbox_summaries_proto.pb`, `jetski_state.pbtxt`, `history.jsonl`)? If those are symlinks, `os.replace(tmp, path)` replaces the symlink with a local file and forks state! If they are bind mounts, atomic rename fails with `EBUSY`!
- **Design A2 (Host-managed lane grants + `--settings` + clean native/hook scoping)**:
  - Keep `/root/.gemini/antigravity-cli` real and writable (only `~/.gemini/config` is read-only!), so OAuth tokens, conversations, `brain/`, and DBs NEVER fork or `EBUSY`.
  - Pass lane-specific `permissions` via `--settings` at launch (merging base `deny`/`ask` + lane-specific `allow` loaded from `/root/hq/_state/lanes/<lane>/grants.json`).
  - **Challenge for Design A2**: If the user clicks Option 3 ("Always allow ... Persist") in `agy` TUI, where does `agy` write it? If it writes to global `~/.gemini/antigravity-cli/settings.json`, that grant leaks into global `settings.json` unless our launcher captures/reconciles it on exit or uses a clean lane-scoped mechanism (or we test empirically whether `agy` edits `settings.json` in-place vs atomic rename!).
- **Question for Carbon**: Which design is cleaner, safer, and zero-flake across concurrent multi-terminal sessions (e.g., `program-a`, `program-b`, and `admin` open simultaneously)? Can we probe `agy`'s exact `settings.json` write behavior (in-place vs rename, and behavior with `--settings`) before choosing?

### Proposal B: Making `run-verified-task.sh` / `ask-codex.sh` work inside read-only `/root/hq/_state`
- Keep `/root/hq/_state` kernel-mounted read-only in all non-admin lanes.
- Create a dedicated writable per-lane scratch dir `/root/hq/_state/lanes/<lane>/tmp` (mounted `rw` inside that lane only, OR use private `/tmp/hq-runtime-<lane>` mode `0700`), and teach `hq_tasks.py` to place `hq-build-*`, `checkpoint-*`, and temporary `build-*.patch` files in `$HQ_SCRATCH_DIR` (defaulting to `/root/hq/_state` only when writable).
- **Challenge for Carbon**: Check every single write path in `hq_tasks.py` (including `STATE.md`, `AUDIT_REPORT.md`, `VERIFICATION_DOSSIER.md`, `DECISION_QUEUE.md`, `CAPABILITY_LEDGER.md` freshness check, `git tag`, `.git/hq-task.lock`) AND `ask-agy.sh` (which runs `agy` inside a lane!) to see if launching `run-verified-task.sh` from inside `program-a` works end-to-end when `program-a` is already inside a mount+PID namespace with `CAP_SYS_ADMIN` dropped!
  - WAIT: Think about `run-verified-task.sh` when `program-a` is launched in a lane AND then runs `ask-codex.sh` (`codex exec --sandbox workspace-write`)! Does `codex exec --sandbox workspace-write` ALSO work inside a dropped-`CAP_SYS_ADMIN` mount+PID namespace? (We tested `codex sandbox` in `codex-legacy`, we MUST verify `codex exec --sandbox workspace-write --worktree` too!)

### Proposal C: Exact Kernel Mount Layout per Lane (and Concurrent Multi-Session Safety)
- Inside non-admin lanes (`program-a`, `program-b`, `workbench`, `general`):
  - Mount `/root/hq` read-only (`bind,ro` + `remount,ro,bind`).
  - Re-mount `/root/hq/programs/<own>` (or `/root/hq/workbench`) `rw` (`bind,rw`) ONLY for its own lane.
  - For Program A: mount empty `ro` `tmpfs` over `/root/hq/programs/program-b` AND `/root/.secrets/program-b` (and vice versa for Program B).
  - For Workbench: keep `/root/hq/programs/program-a` and `program-b` `ro` (inherited from `/root/hq` `ro`!), mount empty `ro` `tmpfs` over `/root/.secrets`.
  - For General (outside HQ): `/root/hq` is `ro`, `/root/.secrets` is empty `ro` `tmpfs`.
  - Mount `/root/.gemini/config`, `/root/.codex_clean/config.toml` (or `/root/.codex_clean` selectively? Watch out: Codex needs to write its own `sessions/`, `tmp/`, `worktrees/` inside `~/.codex_clean`!), and `/root/.hq_env` read-only!
  - **CRITICAL CHECK FOR CARBON**: Notice that `/root/.codex_clean` CANNOT be wholly read-only if `codex` runs inside a lane (Codex writes `worktrees/`, `sessions/`, `app-server` sockets inside `~/.codex_clean`!). What exact files inside `~/.codex_clean` and `~/.gemini` must be read-only vs writable?
  - Also check `/root/bin/agy` shim vs `agy` auto-updater (`updater/` replaces `/root/research-os/.bin/agy`, NOT `/root/bin/agy`) and `codex` interactive shim without breaking `/root/cli-separation`!

### Proposal D: Admin Seat (`/root/hq`) Self-Maintaining Governance Architecture
- Loaded ONLY when launched in `/root/hq` (since `program-a`, `program-b`, `workbench` are separate Git repos, Antigravity stops walking up at their `.git`!).
-Wait — **CHECK THIS EDGE CASE**: What if a session is launched in `/root` (parent of `/root/hq`)? That's the **General lane** (HQ is kernel-mounted read-only!). The ONLY admin seat is explicitly launching inside `/root/hq` (the HQ root repo itself, NOT a subdirectory under `programs/` or `workbench/`!).
- Components:
  1. `/root/hq/AGENTS.md`: Admin Constitution (mandatory research before proposals, cross-lane impact checklist, no-regression invariant checks against `DECISIONS.md`, rollback tagging, multi-model verification rule).
  2. `/root/hq/.agents/hooks.json`:
     - `SessionStart`: runs `/root/hq/_shared/hooks/admin_session_start.py` injecting `WORKSTATION_STATE.md`, recent `DECISIONS.md`, and live drift telemetry (versions, disk free, clean git status across all 4 repos, ledger age, last passing `verify-hq-setup.sh`).
     - `PreToolUse`: runs `/root/hq/_shared/hooks/admin_pre_tool_guard.py` returning `force_ask` for EVERY write/edit/mutating command (and `allow` for strictly read-only inspection commands), while global `pre_tool_guard.py` continues enforcing hard vault denies.
     - `Stop`: runs `/root/hq/_shared/hooks/admin_stop_guard.py` verifying that if ANY HQ/control-plane file changed in the session, `WORKSTATION_STATE.md`, `DECISIONS.md` (with all required schema fields), and `ITERATION_LOG.md` were updated and verification evidence recorded — otherwise returns `continue` with exact missing items!
  3. `/root/hq/_state/workstation/`:
     - `WORKSTATION_STATE.md` (living canonical blueprint)
     - `DECISIONS.md` (append-only ADR ledger with strict template)
     - `ITERATION_LOG.md` (versioned timeline of every workstation change, commit hash, rollback tag, audit verdict)

### Proposal E: Subproject Customization (`new-subproject.sh`)
- Add `--inherit {all|custom|none}` + `--include <comma-list>` (e.g. `rules,skills,plugins,mcp,hooks,agents-md`) + optional `--plugins-only <names>` / `--skills-only <names>` for `include_only` filtering.
- When invoked interactively without `--inherit`, ask cleanly which mode the owner wants (`all` / `custom` / `none`) and let them toggle each category and pick specific plugins/integrations.
- When invoked non-interactively (no TTY, e.g., automated scripts/tests) without `--inherit`, default cleanly or require explicit flag (never hang!).
- Record selection in `<subproject>/.agents/subproject.json`.
- Fix plugin inheritance so `all` (or `custom` with `plugins`) creates `.agents/plugins.json` inheriting parent `.agents/plugins` + `.agents/plugins.json` (with `include_only` when customized) and links `.agents/plugins` when full inheritance is chosen.

### Proposal F: Honest Assessment of Owner's Two Security Depth Questions
1. **Same-lane MCP secrets (separate non-root user?)**:
   - Verdict: **Do NOT over-engineer a non-root MCP daemon broker now.** Running an MCP as a non-root user does NOT even stop a `root` agent unless you strip `CAP_DAC_OVERRIDE` / root from the agent (which breaks the owner's root-level capability goal) or build a separate IPC broker outside the namespace.
   - Instead: (a) Kernel-hide `/root/.secrets/<other-lane>` from all other lanes; (b) Put `read_file(/root/.secrets)` in `settings.json` `deny` so Antigravity's per-command sandbox kernel-masks `/root/.secrets` for all sandboxed shell commands and blocks file tools, while host-side MCP servers spawned by `agy` CAN read `/root/.secrets/<own-lane>`; (c) `pre_tool_guard.py` denies any agent tool/command referencing `/root/.secrets`; (d) Restrict sensitive MCPs via `enabledTools` + `ask` on mutating MCP calls.
2. **Windows Interop (`powershell.exe` -> `\\wsl$`) & Raw Disk**:
   - Verdict: **Do NOT disable Windows interop globally** (breaks legitimate Windows/C: workflows and future 1 TB local audit).
   - Instead: (a) Drop `CAP_SYS_RAWIO` and `CAP_MKNOD` in lane namespaces (zero downside, blocks raw disk device abuse); (b) `pre_tool_guard.py` blocks/asks on Windows interop commands (`powershell.exe`, `pwsh.exe`, `cmd.exe`, `wsl.exe`, `\\wsl`) whenever they reference `hq`, `.gemini`, `.codex_clean`, `.secrets`, or vault paths.

### Proposal G: Autonomous Multi-Model Orchestration Pipeline
- New reusable supervisor script (or mode in `hq_tasks.py`):
  1. Builder: `Gemini 4 Neon (XHigh)` (`agy --model gemini-4-neon --effort xhigh`)
  2. Independent Parallel Auditors (exact `SPEC.md` path, strict JSON schema, read-only):
     - `GPT-6.2 Astra (XHigh)` (`codex exec --sandbox read-only -m gpt-6.2-astra -c model_reasoning_effort="xhigh" --output-schema ...`)
     - `Claude Sonnet 5.5 (High)` (`agy --sandbox --model claude-sonnet-5-5 --effort high --json-schema ...`)
  3. Up to 2 automatic repair cycles by Neon (XHigh) if either auditor fails; 3rd fail or spec ambiguity stops -> `DECISION_QUEUE.md`.
  4. Final Full Audit: `Claude Opus 5.5 (High)` (`agy --sandbox --model claude-opus-5-5 --effort high --json-schema ...`) once both parallel auditors pass.

## Instructions for Carbon High (Round 1)
Do NOT rubber-stamp this. Actively hunt for flaws, hidden failure modes, Linux kernel/mount edge cases, Antigravity/Codex CLI incompatibilities, security holes, UX friction regressions, and over-engineering. Return:
1. Genuine agreements (brief)
2. Hard disagreements & concrete defects found (with counter-proposals)
3. Unverified assumptions that MUST be tested empirically before finalizing `SPEC.md`
4. Status: `NOT_CONVERGED` or `CONVERGED`

## Empirical Addendum (Verified After Initial Round 1 Draft)
8. **`codex exec --sandbox workspace-write` inside dropped-`CAP_SYS_ADMIN` mount+PID namespace (CONFIRMED)**: Succeeded (`rc=0`), and writes to read-only `/root/hq` failed at kernel level with `Read-only file system`.
9. **Single-file bind-mount on `settings.json` in `agy 1.5.24` (CONFIRMED BROKEN)**: Triggers `⚠ Settings Error: Failed to save settings: atomic rename...` inside live `agy 1.5.24`.
10. **Native `write_file` prompt in `agy 1.5.24` `--mode auto` (CONFIRMED)**:
    - With `allowNonWorkspaceAccess: true`: `write_file` outside workspace is **silently auto-approved** (even if `PreToolUse` returns `"decision": "ask"`!).
    - With `allowNonWorkspaceAccess: false`: prompts `1. Yes, allow creation` / `2. Yes, and always allow non-workspace access` (global all-or-nothing toggle, NOT per-folder) / `3. No`.
    - With `PreToolUse` returning `"decision": "force_ask"` (even in `--mode auto` with `allowNonWorkspaceAccess: true`!): prompts with custom `Reason:` and ONLY `1. Yes, allow creation` / `2. No, deny creation`.
    - Takeaway: Antigravity 1.5.24 has NO native "always allow for this folder" button on `write_file` (only `run_command` has Options 1/2/3). We MUST design a real, low-friction, lane-scoped "once vs always for this folder" mechanism that works cleanly with `agy 1.5.24`'s actual primitives!
