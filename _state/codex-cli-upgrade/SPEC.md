# Specification: Shared Codex CLI In-Place Upgrade (NVM `v24.20.0`)

- **Milestone:** `codex-cli-upgrade`
- **Status:** `APPROVED (2026-12-13)`
- **Date (UTC):** `2026-12-13`
- **Canonical State Dir:** `/root/hq/_state/codex-cli-upgrade`
- **Target Upgrade:** `@openai/codex` `0.174.0` -> `0.177.4` (live npm `latest` stable as of `2026-12-13`; CLI binary upgrade ONLY)

## 1. Objective
Upgrade the shared global `@openai/codex` package in-place inside NVM Node `v24.20.0` (`/root/.nvm/versions/node/v24.20.0`) from `0.174.0` to the latest stable release `0.177.4` (CLI binary upgrade only), refresh `/root/hq/_state/CAPABILITY_LEDGER.md` and the canonical `/root/hq/_state/workstation/` ledgers, and verify zero regressions across all HQ lanes, `codex-legacy`, `/root/research-os/.local/codex-native`, and Admin Seat governance.

Live host pre-flight snapshot captured `2026-12-13T18:37Z`:
- **Disk free (`/root/hq/_shared/bin/disk-check.sh`, exit `0`):** `/` = `573,935,747,072` bytes (~534.5 GiB), `/mnt/c` = `56,841,297,920` bytes (~52.9 GiB) — both exceed the 20 GB floor.
- **Current Codex CLI:** `/root/bin/codex --version` -> `codex-cli 0.174.0` (`@openai/codex@0.174.0` + nested `@openai/codex-linux-x64@0.174.0-linux-x64`).
- **Live npm registry (`@openai/codex`):** `latest` stable = `0.177.4` (released `2026-12-12`; `optionalDependencies["@openai/codex-linux-x64"] = "npm:@openai/codex@0.177.4-linux-x64"`).
- **Live Antigravity CLI:** `/root/bin/agy --version` -> `1.5.30` (auto-updated `1.5.27 -> 1.5.29 -> 1.5.30` on `2026-12-13`; full 20-entry Ultra catalog confirmed via `agy models`).
- **Live Antigravity quota (`agy usage --json`):** Gemini Models 58% weekly (`58.3%`, resets `2026-12-15T20:49:25Z`) / 99% 5h (`99.0%`, resets `2026-12-13T23:35:40Z`); Claude & GPT 52% weekly (`51.5%`, resets `2026-12-17T05:02:40Z`) / 100% 5h.
- **Existing native symlink:** `/root/research-os/.local/codex-native -> /root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex`.
- **Node runtime discovery:** Admin Seat sanitized `PATH` places `/usr/bin` (Node `v20.20.2`) ahead of NVM; running `/root/.nvm/versions/node/v24.20.0/bin/npm` directly triggers an unsupported Node `v20.20.2` warning from `npm v12.0.2`. The upgrade MUST therefore invoke NVM `v24.20.0`'s own Node executable (`/root/.nvm/versions/node/v24.20.0/bin/node /root/.nvm/versions/node/v24.20.0/lib/node_modules/npm/bin/npm-cli.js`) with `PATH=/root/.nvm/versions/node/v24.20.0/bin:...`, `--prefix /root/.nvm/versions/node/v24.20.0`, `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm`, and `--include=optional`.
- **Existing `programs/program-a` state:** `HEAD` at `75a3f21de159fd87eaeb39d8fa6d379e63fdd6f5` (`baseline-v1-pre-delta`), with 2 pre-existing modified ops files (`05_ops/TIME_LEDGER.csv`, `05_ops/time_and_comms.db`) that must remain 100% untouched byte-for-byte.

## 2. Non-Goals & Hard Guardrails
- **CLI binary upgrade ONLY — zero model-default changes:** Do NOT edit `/root/.codex_clean/config.toml` (keep `model = "gpt-6.2-sol"`, `model_reasoning_effort = "medium"`), `/root/hq/_shared/bin/hq_tasks.py` (keep `gpt-6.2-astra` / `gpt-6.2-sol`), `/root/hq/_shared/bin/verify_lanes.py`, `/root/hq/_shared/bin/verify_sandboxes.py`, or any model pin under `/root/hq/programs/program-a`.
- **Strictly untouched paths:** Do NOT modify `/root/cli-separation/`, `/root/research-os/` (including `.local/codex-native`), `/root/.codex_clean/`, `/root/bin/codex`, `/root/bin/codex-legacy`, `/root/bin/agy`, `/root/.hq_env`, `/root/hq/_shared/`, `/root/hq/programs/program-a`, `/root/hq/programs/program-b`, or `/root/hq/workbench`.
- **Zero silent layout fixes:** If `/root/research-os/.local/codex-native` does not resolve cleanly to the executable `0.177.4` native binary after upgrade, fix NOTHING silently — stop and report the exact layout delta immediately.
- **Zero silent test weakening or flag workarounds:** If Codex `0.177.4` breaks any existing flag (e.g., `-c model_reasoning_effort=...`, `-c check_for_update_on_startup=false`) or verification suite assertion, stop cleanly, preserve evidence, and queue an owner decision rather than patching scripts silently.
- **Vault & cache discipline:** Never read, copy, or modify `/mnt/g`, Google Drive folders, `/root/legacy_quarantine`, `/root/.ssh`, `/root/.aws`, `/root/.gnupg`, `/root/.secrets`, `/root/.codex_clean/{auth.json,sessions,history.jsonl}`, or browser profiles. Keep npm cache strictly under `/root/.cache/ai-shared/npm` and stop if free disk space on `/` or `/mnt/c` drops below 20 GB.

## 3. Concrete Acceptance Criteria
- **AC-1 (Pre-Flight, Rollback Tag & Pre-Upgrade Backup):**
  - Host `/root/hq/_shared/bin/disk-check.sh` exits `0` (`>= 20 GB` free on `/` and `/mnt/c`).
  - Zero running Codex CLI binaries confirmed (`pgrep -af '@openai/codex|/bin/codex'` returns no active Codex CLI processes).
  - Clean `pre-task-YYYYMMDD-HHMM` Git tag created in `/root/hq`.
  - Complete pre-upgrade backup archived under `/root/hq/_state/codex-cli-upgrade/backups/` containing: (a) compressed tarball of `/root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex` (including nested `@openai/codex-linux-x64`), (b) recorded symlink targets of `/root/.nvm/versions/node/v24.20.0/bin/codex` and `/root/research-os/.local/codex-native`, (c) exact before-state SHA-256 manifest of `/root/.codex_clean/config.toml`, `/root/hq/_shared/bin/hq_tasks.py`, `/root/cli-separation/native-binaries.json`, and `/root/hq/programs/program-a` (`HEAD` + `05_ops/TIME_LEDGER.csv` + `05_ops/time_and_comms.db`), and (d) copies of `CAPABILITY_LEDGER.md`, `WORKSTATION_STATE.md`, `DECISIONS.md`, and `ITERATION_LOG.md`.
- **AC-2 (In-Place NVM Upgrade with Unified Cache & Optional Native Dep):**
  - Upgrade executed inside `/root/.nvm/versions/node/v24.20.0` via Node `v24.20.0` (`npm-cli.js`) with `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm`, `--prefix /root/.nvm/versions/node/v24.20.0`, and `--include=optional` targeting `@openai/codex@0.177.4`.
  - `/root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex/package.json` reports `"version": "0.177.4"`.
  - `/root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/package.json` reports `"version": "0.177.4-linux-x64"` and `vendor/x86_64-unknown-linux-musl/bin/codex` exists and is executable.
  - Post-upgrade `/root/hq/_shared/bin/disk-check.sh` exits `0`.
- **AC-3 (Binary & Symlink Resolution Verification):**
  - `/root/research-os/.local/codex-native` symlink target is untouched, resolves cleanly via `readlink -e` to the executable `0.177.4` native binary, and `/root/research-os/.local/codex-native --version` prints `codex-cli 0.177.4`.
  - `/root/bin/codex --version` prints `codex-cli 0.177.4`.
  - `/root/hq/_shared/bin/hq-lane --codex --version` prints `codex-cli 0.177.4`.
  - `/root/bin/codex-legacy --version` (verified with disposable `/tmp` `CODEX_LEGACY_HOME` + `CODEX_LEGACY_AUTH_SOURCE` inside the Admin Seat vault mask and inside `test_codex_legacy.sh`) prints `codex-cli 0.177.4`.
- **AC-4 (Zero Model-Default, Control-Plane, or Program Drift):**
  - Post-upgrade SHA-256 comparison proves zero byte changes to `/root/.codex_clean/config.toml`, `/root/hq/_shared/bin/hq_tasks.py`, `/root/cli-separation/native-binaries.json`, `/root/bin/codex`, `/root/bin/codex-legacy`, `/root/bin/agy`, and `/root/research-os/.local/codex-native` link target.
  - `/root/hq/programs/program-a` remains at exact commit `75a3f21de159fd87eaeb39d8fa6d379e63fdd6f5` with byte-identical `05_ops/TIME_LEDGER.csv` and `05_ops/time_and_comms.db`; `/root/hq/programs/program-b` and `/root/hq/workbench` have zero mutations introduced by this task.
- **AC-5 (Capability Ledger & Workstation Ledgers Updated):**
  - `/root/hq/_state/CAPABILITY_LEDGER.md` atomically updated with current UTC `last_verified_utc` and `max_age_hours: 96`, recording live `agy 1.5.30` (auto-updated `1.5.27 -> 1.5.29 -> 1.5.30`, with `1.5.28`/`1.5.29`/`1.5.30` release highlights), live `codex-cli 0.177.4` (`0.175.0`–`0.177.4` highlights), live `agy usage --json` & `agy models` headroom, and `GPT-6.3 Astra` (`gpt-6.3-astra`: 1.05M context / 922K in / 128K out, $8/$40 <=272K & $16/$60 >272K, `low`/`medium`/`high`/`xhigh`/`max` + Persistent mode, native multimodal, Bedrock/Vertex availability, while explicitly recording that HQ defaults remain pinned to `gpt-6.2-sol`/`gpt-6.2-astra` and live OpenAI Work pool balance remains `Unverified`).
  - `/root/hq/_state/workstation/WORKSTATION_STATE.md` updated with live `agy 1.5.30` and `codex-cli 0.177.4` baseline and milestone record.
  - Structured `## ADR-0015: ...` (`Date`, `Status`, `Context`, `Decision`, `Impact / Rollback`) appended to `/root/hq/_state/workstation/DECISIONS.md` (append-only; prior ADRs byte-identical).
  - Dated verification entry appended to `/root/hq/_state/workstation/ITERATION_LOG.md`.
- **AC-6 (Full Host Regression Verification Suites):**
  - `/root/hq/_shared/bin/verify-hq-setup.sh` (full host run): exit `0`, zero failures (`codex doctor` 0 fail, `verify_sandboxes.py` PASS on `codex-cli 0.177.4` + `agy 1.5.30`).
  - `/usr/bin/python3 /root/hq/_shared/bin/verify_lanes.py`: exit `0`, `6/6 PASS` (including live nested `codex exec` on `0.177.4`).
  - `/usr/bin/python3 /root/hq/_shared/bin/verify_admin_seat.py`: exit `0`, `5/5 PASS`.
  - `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`: exit `0`, `45/45 PASS` (real `codex-cli 0.177.4` in sealed legacy session).
- **AC-7 (Verification Dossier & Independent Opposite-Vendor Audit):**
  - Independent opposite-vendor audit executed via newly upgraded `codex-cli 0.177.4` using pinned `gpt-6.2-astra` (`xhigh`) from an isolated mount+PID namespace (`/tmp/hq-audit-*`, `/root/hq` & `/root/.nvm` read-only, vaults & Antigravity secrets masked), passed the exact path `/root/hq/_state/codex-cli-upgrade/SPEC.md` and schema `/root/hq/_shared/templates/audit.schema.json`, returning `PASS` with zero cheating/mocks/ambiguities.
  - `/root/hq/_state/codex-cli-upgrade/STATE.md`, `AUDIT_REPORT.md`, and `VERIFICATION_DOSSIER.md` record every AC, executed command, exit code, concise output, rollback tag, backup manifest path, and independent audit verdict.

## 4. External Host Touchpoints & Governed Files
- **External host paths mutated (backed up prior to edit):**
  - `/root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex`
  - `/root/.nvm/versions/node/v24.20.0/bin/codex` (symlink recreated/verified by npm)
  - `/root/.cache/ai-shared/npm` (unified npm cache)
- **External host paths verified read-only (NEVER mutated):**
  - `/root/research-os/.local/codex-native`
  - `/root/cli-separation/native-binaries.json`
  - `/root/bin/codex`, `/root/bin/codex-legacy`, `/root/bin/agy`
  - `/root/.codex_clean/config.toml`
- **HQ governed/state files updated:**
  - `/root/hq/_state/CAPABILITY_LEDGER.md`
  - `/root/hq/_state/workstation/WORKSTATION_STATE.md`
  - `/root/hq/_state/workstation/DECISIONS.md`
  - `/root/hq/_state/workstation/ITERATION_LOG.md`
- **Milestone state files:**
  - `/root/hq/_state/codex-cli-upgrade/{SPEC.md,DYNAMIC_ROUTING_PLAN.md,STATE.md,VERIFICATION_DOSSIER.md,AUDIT_REPORT.md,audit-codex-astra-xhigh.json,backups/}`

## 5. Verification Commands
1. `/root/hq/_shared/bin/disk-check.sh` (host, before and after upgrade)
2. `git -C /root/hq tag pre-task-YYYYMMDD-HHMM` and pre-upgrade backup + manifest script
3. `PATH=/root/.nvm/versions/node/v24.20.0/bin:/usr/bin:/bin NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm /root/.nvm/versions/node/v24.20.0/bin/node /root/.nvm/versions/node/v24.20.0/lib/node_modules/npm/bin/npm-cli.js install -g --prefix /root/.nvm/versions/node/v24.20.0 --include=optional @openai/codex@0.177.4`
4. Post-upgrade binary/symlink checks:
   - `readlink -f /root/research-os/.local/codex-native` and `/root/research-os/.local/codex-native --version`
   - `/root/bin/codex --version`
   - `/root/hq/_shared/bin/hq-lane --codex --version`
   - Disposable-fixture `/root/bin/codex-legacy --version`
   - SHA-256 & `git status` untouched-scope verification across `/root/.codex_clean/config.toml`, `/root/hq/_shared/bin/hq_tasks.py`, `/root/cli-separation/native-binaries.json`, and `/root/hq/programs/program-a`
5. Host verification suites:
   - `/root/hq/_shared/bin/verify-hq-setup.sh`
   - `/usr/bin/python3 /root/hq/_shared/bin/verify_lanes.py`
   - `/usr/bin/python3 /root/hq/_shared/bin/verify_admin_seat.py`
   - `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`
6. Independent opposite-vendor audit (`gpt-6.2-astra`, `xhigh` via upgraded `codex-cli 0.177.4`) passing exact `/root/hq/_state/codex-cli-upgrade/SPEC.md` and `/root/hq/_shared/templates/audit.schema.json`.

## 6. Rollback Procedure
- **NVM binary rollback:** Extract `/root/hq/_state/codex-cli-upgrade/backups/openai-codex-0.174.0.tar.gz` back into `/root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/codex` (replacing the upgraded directory atomically and verifying `/root/.nvm/versions/node/v24.20.0/bin/codex -> ../lib/node_modules/@openai/codex/bin/codex.js`), or reinstall pinned `@openai/codex@0.174.0` via Node `v24.20.0` with `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm` and `--include=optional`.
- **HQ ledger rollback:** Restore `/root/hq` tracked files to `pre-task-YYYYMMDD-HHMM` (or restore from `/root/hq/_state/codex-cli-upgrade/backups/`).
