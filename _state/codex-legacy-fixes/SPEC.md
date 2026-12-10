# Specification: `/root/bin/codex-legacy` Auth Bind-Mount & `zsh` PTY Bridge

- **Milestone:** `codex-legacy-fixes`
- **Owner Approved:** `2026-12-08`
- **Canonical State Dir:** `/root/hq/_state/codex-legacy-fixes`

## 1. Objective
Fix two runtime defects in `/root/bin/codex-legacy` without ever reading, copying, printing, hashing, or risking the owner's live `/root/.codex_clean/auth.json` login, while preserving every kernel seal established by `ADR-0004` (`workstation-access-model` SPEC 3.9):

1. **Single-inode auth bind-mount (Bug 1 — sign-in prompt):**
   - Mounting the legacy profile over `/root/.codex_clean` hides `/root/.codex_clean/auth.json`.
   - First test empirically on a disposable `/tmp` fixture how Codex `0.174.0` reads, writes, and refreshes `auth.json` under `ro` single-file bind-mount vs `rw` in-place write vs `rename()` (`EBUSY`), specifically checking for rotating refresh-token hazards.
   - Wire the safest single-inode bind-mount into `/root/bin/codex-legacy`: stage `/root/.codex_clean/auth.json` (verified regular non-symlink file) into a private `tmpfs` mount *before* binding `$home` over `/root/.codex_clean`, then `mount --move` that single inode onto `/root/.codex_clean/auth.json` and unlink the empty staging stub.
   - Fail closed if the target `$home/auth.json` is a symlink or directory (never follow symlinks). Expose zero other files from host `/root/.codex_clean` or `/root/hq`.
   - Support a diagnostic-only `/tmp`-restricted `CODEX_LEGACY_AUTH_SOURCE` override so automated tests exercise real Codex `0.174.0` exclusively against synthetic `/tmp` fixtures and never risk `/root/.codex_clean/auth.json`.
2. **Clean PTY / controlling-terminal bridge (Bug 2 — `[n] suspended codex-legacy` in `zsh`):**
   - Eliminate `[n] + suspended codex-legacy` under interactive `zsh` (`unshare --pid --fork` foreground TTY / `SIGTTIN`/`SIGTTOU`).
   - When both `stdin` (`fd 0`) and `stdout` (`fd 1`) are TTYs, launch via a lightweight host `/usr/bin/python3 -I` PTY supervisor that stays in `zsh`'s foreground process group, sets host TTY raw mode (always restored in `finally:`), synchronizes `TIOCGWINSZ`/`TIOCSWINSZ` on `SIGWINCH`, forwards termination cleanly, preserves non-TTY `stderr` redirection (`!isatty(2)`), and exits with the child's exact exit code/signal status.
   - Inside `unshare --mount --propagation private --pid --fork --mount-proc`, PID 1 calls `os.setsid()` and `fcntl.ioctl(0, termios.TIOCSCTTY, 0)` on the slave PTY before dropping capabilities via `setpriv` and `exec`ing Codex, keeping `/proc` and `/root/hq` fully kernel-sealed and isolating the slave PTY from the host TTY.
   - Non-TTY invocations (`!(isatty(0) && isatty(1))`) bypass the PTY bridge and `exec unshare` directly so piped `stdout`/`stderr` streams remain clean and separate.

## 2. Non-Goals
- Never read, copy, log, hash, or expose contents of `/root/.codex_clean/auth.json` or traverse `/root/legacy_quarantine`.
- Do not modify `/root/hq/_shared/bin/hq-lane`, `/root/hq/programs/program-a` (frozen at `75cf450`), `/root/hq/programs/program-b`, `/root/hq/workbench`, `/root/hq/_state/workstation-access-model/install_layer2_host.py`, or unrelated `workstation-access-model` files.
- Do not disturb or commit pre-existing uncommitted `workstation-access-model` files in `/root/hq`.

## 3. Concrete Acceptance Criteria
- **AC-1 (Disposable Codex `0.174.0` auth probe):** Empirical `/tmp` fixture test proves Codex `0.174.0`'s exact `auth.json` read/write/refresh behavior (`ro` bind-mount vs `rw` bind-mount vs `rename()` `EBUSY` and refresh-token safety) with zero access to `/root/.codex_clean/auth.json`.
- **AC-2 (Single-inode auth mount & zero cross-file leakage):** Inside `codex-legacy`, `/root/.codex_clean/auth.json` is a single-inode bind-mount of the auth source (verified via `/proc/self/mountinfo` without reading real `auth.json` contents), `$home/auth.json` symlink/directory targets fail closed, invalid/non-`/tmp` `CODEX_LEGACY_AUTH_SOURCE` values fail closed, and zero other host `/root/.codex_clean` files (`config.toml`, `sessions/`, `history.jsonl`, `AGENTS.md`, `skills/`) or `/root/hq` files are visible.
- **AC-3 (Interactive `zsh` PTY bridge):** Running `codex-legacy` from a real interactive `zsh -i` session with job control (`MONITOR`) in a PTY—including real Codex TUI startup, `SIGWINCH` window resize, and clean exit—produces zero `[n] + suspended` messages, leaves `jobs` empty, restores host TTY `termios` cleanly, and keeps `/proc` (isolated PID namespace) and `/root/hq` kernel-sealed. Non-TTY piped invocations stay unbridged with separate `stdout`/`stderr`.
- **AC-4 (Zero regression across all 33 existing seals & HQ checks):** All 33 existing checks in `/root/hq/_state/workstation-access-model/test_codex_legacy.sh` plus new auth-mount, symlink-rejection, non-`/tmp` override rejection, and `zsh -i` PTY/resize/termios tests PASS (real Codex checks use disposable `/tmp` `CODEX_LEGACY_AUTH_SOURCE`). `/root/hq/_shared/bin/verify-hq-setup.sh` (`--sandbox-safe` and full host suite) passes cleanly.
- **AC-5 (Admin Seat governance, rollback & independent audit):** Pre-edit SHA-256 backups saved at `/root/hq/_state/codex-legacy-fixes/backups/manifest.json`; rollback tag `pre-task-YYYYMMDD-HHMM` created in `/root/hq`; independent opposite-vendor audit (`GPT-6.2 Astra XHigh`) PASS recorded in `/root/hq/_state/codex-legacy-fixes/VERIFICATION_DOSSIER.md` and `STATE.md`; `/root/hq/_state/workstation/{WORKSTATION_STATE.md,DECISIONS.md,ITERATION_LOG.md}` updated (`ADR-0008`).

## 4. External Host Touchpoints & Governed Files
- **External host file (backed up before edit):** `/root/bin/codex-legacy`
- **HQ governed/state files (backed up before edit):**
  - `/root/hq/_state/workstation-access-model/test_codex_legacy.sh`
  - `/root/hq/_state/workstation/WORKSTATION_STATE.md`
  - `/root/hq/_state/workstation/DECISIONS.md`
  - `/root/hq/_state/workstation/ITERATION_LOG.md`
- **New milestone artifacts:** `/root/hq/_state/codex-legacy-fixes/{SPEC.md,DYNAMIC_ROUTING_PLAN.md,STATE.md,VERIFICATION_DOSSIER.md,backups/}`
- **Never touched:** `/root/.codex_clean/auth.json` contents, `/root/legacy_quarantine`, `/mnt/g`, personal vaults, `/root/hq/programs/*`, `/root/hq/workbench`.

## 5. Verification Commands
1. `/root/hq/_shared/bin/disk-check.sh` (host) and `git -C /root/hq tag pre-task-YYYYMMDD-HHMM`
2. Disposable `/tmp` Codex `0.174.0` `auth.json` + interactive `zsh -i` reproduction probe
3. `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`
4. `/root/hq/_shared/bin/verify-hq-setup.sh --sandbox-safe` and host `/root/hq/_shared/bin/verify-hq-setup.sh`
5. Independent opposite-vendor audit (`gpt-6.2-astra`, `xhigh`) passing `/root/hq/_state/codex-legacy-fixes/SPEC.md`
