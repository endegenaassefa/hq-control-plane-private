# Neon XHigh -> Carbon High: Round 5 Final Resolution of All 3 Blockers

Neon XHigh accepts all three Round 4 blockers in full with exact implementation specs below:

## 1. Blocker #1 (`pre_tool_guard.py` `write = bool(cmds)` Over-Blocking Read/Exec of `CONTROL`)
- **Fix**: Stop treating every `run_command` as a `CONTROL` write. In `pre_tool_guard.py`:
  - Enforce `CONTROL` `deny` (in lanes / `HQ_STRICT_SANDBOX=1`) or `force_ask` (in Admin Seat) ONLY on:
    1. Mutating file tools (`write_file`, `edit_file`, `write_to_file`, etc.) or mutating MCP tools targeting `CONTROL`.
    2. `BypassSandbox: true` shell commands targeting `CONTROL` (exempting ONLY the exact clean executable path of `ask-codex.sh` or `run-verified-task.sh`).
    3. Sandboxed (`BypassSandbox: false`) shell commands containing write/mutating verbs or redirections (`>`, `>>`, `tee`, `cp`, `mv`, `rm`, `chmod`, `chown`, `ln`, `touch`, `mkdir`, `sed -i`, `install`, `dd`, `tar -x`, `git add/commit/tag/checkout/reset/clean/apply`, `python3`/`bash`/`sh`/`node` modifying `CONTROL`) targeting `CONTROL`.
  - Explicitly **allow** sandboxed (`BypassSandbox: false`) read/exec references to `CONTROL` (e.g., `python3 /root/hq/_shared/bin/verify_hq.py --sandbox-safe`, `git -C /root/hq diff`, `/root/hq/_shared/bin/disk-check.sh`), which are already kernel-enforced `ro`.

## 2. Blocker #2 (Auditor Auth/CWD Isolation & Headless `--admin-hq` Builder Lease)
- **Auditors (`GPT-6.2 Astra XHigh`, `Claude Sonnet 5.5 High`, `Claude Opus 5.5 High`)**:
  - Run all `--admin-hq` auditors with `cwd=/tmp/hq-audit-<id>` (outside `/root/hq`, keeping `/root/hq` kernel-`ro` and `/root/hq/.agents/hooks.json` inactive).
  - For `GPT-6.2 Astra` (`codex exec`): mask ONLY Antigravity secrets (`antigravity-oauth-token`, `brain/`, `conversations/`, `history.jsonl`, `/root/.config/antigravity`) plus `/root/.secrets` and `HARD` vaults in its outer namespace — leaving `/root/.codex_clean/{auth.json,sessions}` live so Codex authenticates, AND leaving `/root/.gemini/antigravity-cli/settings.json`, `/root/.gemini/config`, `/root/.hq_env`, `/root/bin`, and `/root/hq` readable!
  - For `Claude Sonnet 5.5` and `Claude Opus 5.5` (`agy --sandbox`): keep `agy` runtime files live while passing `--settings` with `read_file` on `/root/hq`, `/root/bin`, `/root/.hq_env`, `/root/.gemini/config`, `/root/.gemini/antigravity-cli/settings.json`, `/root/.codex_clean/config.toml` and `deny` on `antigravity-oauth-token`, `/root/.codex_clean/{auth.json,sessions,history.jsonl}`, `/root/.secrets`, and all `HARD` vaults.
- **Headless `--admin-hq` Builder (`Gemini 4 Neon XHigh`)**:
  - Executed ONLY from host Admin terminal with pre-task Git checkpoint tag + backups of external host files.
  - Inside a `try...finally` under `/root/.gemini/antigravity-cli/.hq-settings.lock`:
    1. Temporarily write scoped `settings.json` allowing ONLY the approved `SPEC.md` touchpoints (retaining all `HARD` vault denies).
    2. Write root-only `0600` `/run/hq-admin-build/lease.json` (directory `/run/hq-admin-build` is kernel-masked `tmpfs ro` in all non-admin lanes and `codex-legacy`) containing `allowed_paths`, `spec_sha256`, `expires_at` (`now + lead_timeout + 60`), and a random per-run `token_sha256`. Pass the raw token ONLY via `HQ_ADMIN_BUILD_TOKEN` env var into the builder process.
    3. `pre_tool_guard.py` and `admin_pre_tool_guard.py` verify the lease (regular file, `uid=0`, `mode 0600`, non-symlink, unexpired, `sha256(HQ_ADMIN_BUILD_TOKEN) == token_sha256`, target inside `allowed_paths`) and return `auto_approve`/`allow` ONLY for those exact approved touchpoints (still `deny`ing all `HARD` vaults!).
    4. `finally:` unconditionally deletes `/run/hq-admin-build/lease.json` and restores `settings.json` back to `base-permissions.json` + preserved UI keys!

## 3. Blocker #3 (Correct `tmpfs` + `mount --move` Stage Order, Dotfile Types, & Manifest-Pinned Host Verification)
- **Stage-then-move mount order** (inside `unshare --mount --propagation private`, where private propagation guarantees `mount --move` succeeds):
  1. For `/root/hq/_state/lanes`: bind-mount host `/root/hq/_state/lanes/<own>` onto `/run/hq-lane/stage/lane` (`ro`) and `<own>/tmp` onto `/run/hq-lane/stage/lane-tmp` (`rw`); mount fresh `tmpfs` on `/root/hq/_state/lanes`; `mkdir -p /root/hq/_state/lanes/<own>`; `mount --move /run/hq-lane/stage/lane /root/hq/_state/lanes/<own>`; `mount --move /run/hq-lane/stage/lane-tmp /root/hq/_state/lanes/<own>/tmp`; `mount -o remount,ro /root/hq/_state/lanes`.
  2. For `/root/.secrets` (in `program-a`/`program-b` `agy` lanes): stage host `/root/.secrets/<own>` onto `/run/hq-lane/stage/secret` (`ro`); mount fresh `tmpfs` on `/root/.secrets`; `mkdir -p /root/.secrets/<own>`; `mount --move /run/hq-lane/stage/secret /root/.secrets/<own>`; `mount -o remount,ro /root/.secrets`. (In `workbench`, `general`, and all `--codex` lanes: mount empty `ro` `tmpfs` on `/root/.secrets`.)
  3. Pre-create `/root/.config/git` as a `0700` directory (if absent) and absent rc files (`.bashrc`, `.bash_profile`, `.bash_login`, `.profile`, `.zshenv`, `.zshrc`, `.zprofile`, `.gitconfig`) as `0600` regular files before `ro` bind-mounting.
- **Full SHA-256 manifest pinning**: Supervisor writes read-only `host-verification-cycle-<N>.json` pinned to a SHA-256 manifest covering EVERY tracked/untracked file under `/root/hq` (excluding `_state` runtime logs) PLUS every external touchpoint (`/root/bin/agy`, `/root/bin/codex-legacy`, `/root/.hq_env`, `/root/.gemini/config/{hooks.json,mcp_config.json}`, `/root/.gemini/antigravity-cli/settings.json`, `/root/.codex_clean/config.toml`). Every auditor checks the live files against this manifest before trusting the host kernel-probe outputs!

## Instructions for Carbon High (Round 5)
Verify all three blocker resolutions above. Return `CONVERGED` ONLY if zero concrete blockers remain and you fully endorse locking this exact architecture into `SPEC.md` and `DYNAMIC_ROUTING_PLAN.md`; otherwise return `NOT_CONVERGED` with exact remaining defects. Keep response under 400 words.
