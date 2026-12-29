# Specification: `codex-legacy-auth-guard` (Minimal Surgical Scope — Option B)

- **Target Milestone State Dir (on Admin Seat execution):** `/root/hq/_state/codex-legacy-auth-guard`
- **Status:** Locked to Owner Scope (Option B — Fast, Minimal, `/root/bin/codex-legacy` Only)
- **Root Incident (`2026-12-28`):** `codex-legacy` timed out after 20s (`timed out waiting for cloud config bundle after 20s`) because `ADR-0008` mounts `/root/.codex_clean/auth.json` read-only and blocks refresh (`CODEX_REFRESH_TOKEN_URL_OVERRIDE=http://127.0.0.1:1/codex-legacy-refresh-disabled`) so rotating refresh tokens cannot be burned. Running normal `codex doctor` auto-refreshed the expired access token cleanly and immediately restored `codex-legacy` (`19 ok · 0 fail`) with zero logout.

## 1. Objective
Make two surgical additions strictly inside `/root/bin/codex-legacy` so `codex-legacy` never hits that 20-second expiry hang again and never risks logging out the owner's `$500/month` Codex CLI login—without modifying `/root/hq/_shared/*`, cross-vendor verification, or the running `pc-reclamation-step3` backup/cleanup job:

1. **Serialized pre-launch token-freshness guard inside `/root/bin/codex-legacy`:**
   - Before entering `codex-legacy`'s `ro` mount namespace, inspect ONLY the numeric JWT `exp` timestamp from the `access_token` JWT payload in memory (without parsing `refresh_token` into a Python object and never printing, logging, copying, or exposing any token bytes).
   - If expired or within `<= 300s` (5 minutes) of expiry (aligned to `codex-cli 0.177.4`'s native `proactive_expiry` window per explicit owner approval on `2026-12-28`, keeping 100% of OAuth refresh inside the official unmodified `codex` binary without reading `refresh_token` in wrapper code), acquire an exclusive `flock` lock (with an end-to-end `< 5s` deadline covering both lock wait and refresh, and keeping the lock descriptor inherited by the refresh child so parallel terminals can never race on OpenAI's single-use rotating refresh token), re-check `exp`, and run one quiet host-side normal `codex` refresh (writable `/root/.codex_clean`) so the renewed access + refresh tokens save atomically before launching `codex-legacy` with its existing `ro` bind-mount and `CODEX_REFRESH_TOKEN_URL_OVERRIDE` intact.
   - If `300s < remaining <= 3600s` (5–60 minutes left), emit a single non-blocking plain-English stderr advisory notice and launch cleanly with **0** refresh calls.
   - If refresh fails or times out (e.g., offline), fail fast (`< 5s` end-to-end, including queued callers) with a clear plain-English message confirming this launcher did not delete stored credentials and warning **never** to run `codex logout`.
2. **Fail-closed `codex-legacy logout` block:**
   - Refuse `codex-legacy logout` (excluding `--help`) with exit non-zero and a clear warning unless `CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1` is explicitly set.

## 2. Non-Goals & Hard Boundaries
- **ZERO edits** to `/root/hq/_shared/*` (`hq-lane`, `hq_tasks.py`, `ask-codex.sh`, hooks, permissions, or cross-vendor verification).
- **ZERO interference** with the running `pc-reclamation-step3` Wave 2/3 backup/cleanup processes.
- **ZERO logout, ZERO re-login, and ZERO reading/copying/logging/hashing of live `/root/.codex_clean/auth.json` by any agent or `test_codex_legacy.sh` test.** All new tests run strictly against disposable `/tmp` fake JWT fixtures and a local `/tmp` loopback mock OAuth server. (In normal operation, `/root/bin/codex-legacy` extracts only the numeric `exp` claim from the `access_token` JWT payload in memory; unchanged `/root/hq/_shared/bin/verify-hq-setup.sh` runs standard `codex doctor` and `verify_sandboxes.py`.)
- Do not restore Windows `/mnt/c/Users/endeg/.codex` (WSL `codex`, `codex-legacy`, and cross-vendor verification all run in WSL `/root/.codex_clean` and do not use Windows `C:\Users\endeg\.codex`).
- Do not install packages, upgrade `@openai/codex` (`0.177.4`), or make any persistent edits to `programs/program-a`, `programs/program-b`, `workbench`, `/mnt/c/*`, or `/root/legacy_quarantine`. Per owner Option A alignment (`2026-12-28`), running the unchanged host `/root/hq/_shared/bin/verify-hq-setup.sh` suite is explicitly authorized to create and delete its own built-in self-cleaning temporary test fixtures (`verify_project_mounts.py`, `subproject()`, and canary checks under `programs/program-a/subprojects/`, `programs/program-b/subprojects/`, `/mnt/c/Users/endeg/`, and `/root/.gemini/config/`), provided zero persistent changes remain and before/after Git `HEAD` + full `status --porcelain=v1 -uall` across all repositories and live `/root/.codex_clean/auth.json` metadata (`os.lstat`) remain identical.

## 3. Concrete Acceptance Criteria
- **AC-1 (Pre-flight, backups & rollback tag):** `/root/hq/_shared/bin/disk-check.sh` exits `0`; Git rollback tag `pre-task-YYYYMMDD-HHMM` created in `/root/hq`; pre-edit SHA-256 backups saved in `/root/hq/_state/codex-legacy-auth-guard/backups/manifest.json`.
- **AC-2 (Serialized pre-launch token-freshness guard):** Disposable `/tmp` fixture + local loopback mock OAuth server proves:
  1. Fresh JWT (`exp > now + 300`, covering both `> now + 3600` silent launch and `300 < remaining <= 3600` non-blocking advisory notice) triggers **0** refresh calls and launches cleanly.
  2. Expired (`exp <= now`) or near-expiry (`exp <= now + 300`) JWT acquires exclusive `flock`, triggers **exactly 1** refresh via official `codex` even across 3 simultaneous launches, atomically persists the rotated token in the isolated `/tmp` fixture, and launches `codex-legacy` with `ro` `auth.json` + `CODEX_REFRESH_TOKEN_URL_OVERRIDE` active.
  3. Unreachable refresh endpoint fails fast (`< 5s`) with plain-English no-logout guidance and leaves the fixture `auth.json` byte-identical.
- **AC-3 (Fail-closed `codex-legacy logout` guard):** `codex-legacy logout` exits non-zero without removing the disposable fixture `auth.json`; `CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1` bypass works on the disposable fixture; `codex-legacy logout --help` stays non-destructive.
- **AC-4 (Zero regression & zero control-plane drift):** Expanded `/root/hq/_state/workstation-access-model/test_codex_legacy.sh` and `/root/hq/_shared/bin/verify-hq-setup.sh` (explicitly authorized to run its own built-in self-cleaning temporary fixtures per §2) both exit `0`; `git -C /root/hq diff _shared/` is empty; before/after Git `HEAD` + porcelain baselines for `program-a`, `program-b`, and `workbench` and live `/root/.codex_clean/auth.json` `lstat` metadata remain identical with zero persistent edits.
- **AC-5 (Independent cross-vendor audit & ledgers):** Opposite-vendor Codex `gpt-6.2-astra` (`xhigh`, `read-only`) audits against this literal `SPEC.md` path and returns `PASS`; `STATE.md`, `VERIFICATION_DOSSIER.md`, and `/root/hq/_state/workstation/{WORKSTATION_STATE.md,DECISIONS.md,ITERATION_LOG.md}` updated.

## 4. Declared Host & HQ Paths (per `host-system-touch.md`)
- **Backed up & modified (Admin Seat only):**
  - `/root/bin/codex-legacy`
  - `/root/hq/_state/workstation-access-model/test_codex_legacy.sh`
  - `/root/hq/_state/workstation/{WORKSTATION_STATE.md,DECISIONS.md,ITERATION_LOG.md}`
  - `/root/hq/_state/codex-legacy-auth-guard/{SPEC.md,DYNAMIC_ROUTING_PLAN.md,STATE.md,VERIFICATION_DOSSIER.md,AUDIT_REPORT.md,backups/}`
- **Strictly untouched (zero persistent edits; unchanged `verify-hq-setup.sh` self-cleaning temp fixtures explicitly authorized per §2):** `/root/hq/_shared/*`, `/root/.codex_clean/{auth.json,sessions,history.jsonl}`, `/root/legacy_quarantine`, `/mnt/c/*`, `/mnt/g`, browser profiles, `/root/hq/programs/*`, `/root/hq/workbench/*`.

## 5. Verification Commands
1. `/root/hq/_shared/bin/disk-check.sh`
2. `/usr/bin/git -C /root/hq tag pre-task-YYYYMMDD-HHMM`
3. `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`
4. `/root/hq/_shared/bin/verify-hq-setup.sh`
5. Opposite-vendor audit via `/root/hq/_shared/bin/ask-codex.sh` / `hq_tasks.py` (`gpt-6.2-astra`, `xhigh`, `read-only`) passing literal `SPEC.md` path
