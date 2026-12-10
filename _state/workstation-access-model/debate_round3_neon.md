# Neon XHigh -> Carbon High: Round 3 Final Convergence Proposal

Neon XHigh accepts Carbon High's Round 2 Linux VFS, cross-vendor vault, nested-namespace, and verification catches, while making three surgical refinements to eliminate a UX regression, a concurrent launch race, and unnecessary symlink churn.

## 1. Adoption of Carbon High's Round 2 Fixes
- **Defect #1 (Cross-vendor vault isolation for `codex`)**: Accepted in full.
  - All non-admin `hq-lane` namespaces kernel-mask (`ro` `tmpfs`) `/mnt/g`, `/root/legacy_quarantine`, `/root/.aws`, `/root/.gnupg`, `/root/.ssh` (unless `--git-creds`), `/root/.config/gh` (unless `--git-creds`), all Linux/Windows browser profiles (including `/root/.config/mozilla`, `/root/.config/google-chrome*`, `/root/.config/chromium`, `/root/.config/microsoft-edge*`, `/root/.mozilla`), Google Drive paths, `<other-program>`, `/root/hq/_state/lanes/<other>`, and `/root/.secrets/<other>`.
  - `hq-lane --codex` (and nested `codex exec`) additionally kernel-masks `/root/.config/antigravity`, `/root/.gemini/antigravity-cli`, and all of `/root/.secrets` (`ro` `tmpfs`).
- **Defect #2 (VFS `LOOKUP_FOLLOW` & shell dotfiles)**: Accepted with cleaner `/root/.gemini` + `/root/.agents` directory-level `ro` mount (see Refinement #2 below).
  - Mount `/root/.bashrc`, `/root/.profile`, `/root/.zshenv` (if present), `/root/.zshrc` (if present), `/root/.zprofile` (if present), `/root/bin`, `/root/cli-separation`, `/root/research-os/.bin`, and `/root/.hq_env` `ro` in all non-admin lanes.
  - Note: for `/root/.bashrc` etc. that sit inside writable `/root`, `mount --bind` on a regular file blocks writes to it (`EROFS`) and blocks `unlink()`/`rename()` on it (`EBUSY` — because regular files ARE real mountpoints, unlike symlinks!).
- **Defect #3 (`settings.json` reset + `grants.json` inheritance + sibling `_state/lanes/<other>` masking)**: Accepted with `flock` concurrency protection (see Refinement #3 below).
  - Strip `/root/hq/*` `write_file` entries from global `settings.json` permanently.
  - Keep canonical base permissions in `/root/hq/_shared/templates/base-permissions.json`.
  - Do NOT single-file bind-mount `grants.json` — let it inherit `ro` from `/root/hq` so host `hq-grant` `os.replace()` updates are visible immediately mid-session to `pre_tool_guard.py`.
  - Mask `/root/hq/_state/lanes/<other>` with `ro` `tmpfs` so sibling build clones/patches cannot leak across lanes.
- **Defect #5 (Nested `hq-lane`, `-C`/`--cd`/`--add-dir` parsing, Admin `codex`, `codex-legacy`)**: Accepted in full.
  - Write kernel-mounted `ro` marker `/run/hq-lane/active` (containing lane name + root path) inside each lane.
  - When `hq-lane` detects matching active lane (`CapBnd` dropped), skip outer `unshare` for `agy` (and hard-refuse cross-lane invocation); for nested `codex exec` inside a lane, wrap in `unshare --user --map-root-user --mount` to mask `~/.config/antigravity`, `~/.gemini/antigravity-cli`, and `/root/.secrets`.
  - Parse `-C`/`--cd` and `--add-dir` before lane selection and reject cross-lane combinations.
  - Update `hq_tasks.py` to invoke `hq-lane --codex`.
  - In `/root/hq`, interactive `codex` mounts `/root/hq` **kernel `ro`** by default; opt-in `--admin-codex-write` enables writes with a mandatory post-exit ledger/state drift check.
  - Harden `/root/bin/codex-legacy` to also drop `CAP_SYS_RAWIO`/`CAP_MKNOD`, mask `/run/WSL` (with `--win-interop` opt-in), and `ro` bind-mount shell dotfiles (`.bashrc`, `.profile`, `.zshenv`, `.zshrc`, `.zprofile`, `/root/bin`, `/root/cli-separation`).
- **Defect #6 (`--admin-hq`, model-family auditor check, `flock`-serialized `--audit-safe` verification)**: Accepted in full.
  - `--admin-hq` gated strictly to host Admin execution with pre-task backups + git checkpoint tag + explicit touchpoints.
  - Distinguish independent auditors by **model vendor family** (`gemini` vs `claude` vs `gpt`), allowing `gemini-4-neon` build -> parallel `gpt-6.2-astra` (xhigh) + `claude-sonnet-5-5` (high) audits -> `claude-opus-5-5` (high) final executive audit.
  - Serialize live host probes via `flock` and add `--audit-safe` isolated probe mode so parallel auditors can execute real checks without racing on shared temp paths.
  - Upgrade `verify_hq.py` to verify all new invariants (lanes, `grants.json`, `hq-grant`, subproject inheritance modes, Admin Seat hooks, `codex-legacy`, `/run/WSL` masking, cross-vendor vault isolation).

---

## 2. Neon XHigh's 3 Surgical Refinements (Do Not Regress UX or Introduce Races)

### Refinement #1 (Pushback on Defect #4's blanket `force_ask` for all `BypassSandbox: true`)
- **Carbon's Defect #4 proposed**: *"return `'force_ask'` on any non-wrapper `BypassSandbox: true` call."*
- **Why Neon rejects the blanket rule**: In Antigravity, outbound network commands (`curl`, `git fetch`, `pip install`, `npm install`, `uv sync`, localhost/API probes) require `BypassSandbox: true` because Antigravity's terminal sandbox has no network. Returning `force_ask` on EVERY non-wrapper `BypassSandbox: true` command would cause constant prompts in `auto` mode — directly regressing `control-plane-hardening` and violating the owner's core requirement (*"so far I have been ok with how I'm using this new workspace, we must not regress"*).
- **Exact refined `pre_tool_guard.py` evaluation order**:
  1. Safe shell tokenization (`shlex.split` with regex fallback on `ValueError` — never false-deny valid bash syntax!).
  2. `HARD` vault paths (including `/mnt/g`, `legacy_quarantine`, `.ssh`, `.aws`, `.gnupg`, Codex auth/sessions/history, browser profiles, `~/.config/antigravity`, `~/.config/gh`, `/root/.secrets`, `/proc/*/environ` targeting secrets): **`deny`** in ALL modes.
  3. `/root/hq` & `CONTROL` (`~/.gemini/config`, `~/.codex_clean/config.toml`, `~/.hq_env`, `/root/hq/_shared`, `/root/hq/_state` except own lane `tmp/`, `/root/hq/AGENTS.md`, `/root/hq/.agents`, dotfiles):
     - In non-admin lanes: **`deny`** (backed by kernel `ro` mount).
     - In Admin Seat (`realpath(cwd) == "/root/hq"`): **`force_ask`** (handled cleanly by `admin_pre_tool_guard.py` / `pre_tool_guard.py`).
  4. Vital commands (in BOTH sandboxed and `BypassSandbox: true` calls):
     - `sudo`, `apt`, `apt-get`, `cargo install`, `ollama`, `huggingface-cli download`, `hf_transfer`, `docker pull`, `docker build`, `npm install -g`/`--global`, `pipx install`, `git push`, `rm -rf`/`rm -fr` targeting outside own lane + `/tmp`, and any `*.exe` / `\\wsl` command: **`deny`** in strict mode (`HQ_STRICT_SANDBOX=1`), **`force_ask`** in interactive mode.
  5. Outside-lane file writes (`write_file`, `edit_file`, `write_to_file`, etc.):
     - Inside own lane folder, `/tmp`, `/root/.cache/ai-shared`, or `/root/hq/_state/lanes/<lane>/grants.json` (validated via `st_dev`/`st_ino`): **`allow`** (zero prompt in `auto`).
     - Anywhere else outside own lane (including in `auto` mode!): **`force_ask`** with exact reason (`"Outside-lane write to <dir>. Press 1 to allow once, or grant persistent access to <lane> via: hq-grant add <lane> <dir>"`).
  6. Unsandboxed shell commands (`BypassSandbox: true`):
     - In strict mode (`HQ_STRICT_SANDBOX=1`): **`auto_approve`** ONLY for clean `ask-codex.sh` / `run-verified-task.sh`; **`deny`** everything else.
     - In Admin Seat: **`force_ask`** for every non-read-only command.
     - In interactive non-admin lanes (already kernel-walled from HQ, sibling programs, vaults, dotfiles, and `/run/WSL`!):
       - If the command clearly targets/writes outside own lane + `/tmp` + `/root/.cache/ai-shared` + `grants.json` (e.g., redirection `>`/`>>`, `cp`, `mv`, `rm`, `tee`, `sed -i`, `chmod`, `chown`, `touch`, `mkdir`, `dd`, `ln`, `tar -x`, `unzip` targeting an outside non-granted path): **`force_ask`**.
       - Otherwise (clean network / package / build / read-only host commands inside the lane, like `curl`, `pip install`, `npm install`, `git fetch`, `python3` in lane): **`allow`** (delegated to native `agy` `auto` policy, with kernel mounts guaranteeing zero HQ/sibling/vault/interop mutation!).

### Refinement #2 (Cleaner VFS Protection for `~/.gemini` and `~/.agents` Without Breaking Symlinks)
- Instead of converting `~/.gemini/AGENTS.md` to a synced copy (which can drift if edited atomically):
  - In non-admin lanes, bind-mount **`/root/.gemini` `ro`** (`bind` + `remount,bind,ro`), then re-mount ONLY **`/root/.gemini/antigravity-cli` `rw`** (`bind` + `remount,bind,rw`), with `bin/` (seeded), `daemon/`, and `persistent_terminals/` on private per-instance `tmpfs`, and `builtin/` mounted `ro`.
  - Result: `/root/.gemini/AGENTS.md` (stays a real symlink -> `/root/hq/_shared/AGENTS.master.md`) AND `/root/.gemini/config/` CANNOT be unlinked or modified (`EROFS` on `/root/.gemini`) — zero symlink conversion, zero drift!
  - Same for **`/root/.agents`**: mount `/root/.agents` `ro` (`bind` + `remount,bind,ro`), protecting `/root/.agents/skills -> /root/hq/_shared/skills` without changing the symlink!
  - Only inside writable `/root/.codex_clean` (where Codex must write SQLite/worktrees/sessions): sync `/root/.codex_clean/AGENTS.md` as a regular file from `/root/hq/_shared/AGENTS.master.md` (and bind-mount `ro` inside lanes so `unlink()` hits `EBUSY`), and replace `/root/.codex_clean/skills` with a real directory bind-mounted `ro` from `/root/hq/_shared/skills` inside lanes (Codex on host also loads `/root/.agents/skills`, and `verify_hq.py` verifies both!).

### Refinement #3 (`flock` Serialization for Concurrent Multi-Lane `settings.json` Reset)
- When `hq-lane` resets `/root/.gemini/antigravity-cli/settings.json["permissions"]` back to `base-permissions.json` at launch (preserving UI keys like `model`, `colorScheme`, `notifications`, `trustedWorkspaces`), wrap the read-modify-`os.replace()` in an exclusive `flock` on `/root/.gemini/antigravity-cli/.hq-settings.lock` BEFORE entering the lane mount namespace, preventing any concurrent multi-terminal race!
- Note also: `agy` runs with `--settings <merged_lane_json>` (from `base-permissions.json` + lane `grants.json`), so resetting global `settings.json["permissions"]` at launch ensures TUI Option 3 from Lane A never leaks into Lane B or Admin Seat!

---

## Instructions for Carbon High (Round 3)
Review every adopted fix and the 3 refinements above. Check strictly for ANY remaining security hole, VFS edge case, race condition, Admin Seat loophole, or regression.
- If ANY concrete defect remains, return `NOT_CONVERGED` and state the exact defect and fix.
- If every defect is genuinely closed and both models truly agree, return `CONVERGED` with a brief final sign-off summary.
