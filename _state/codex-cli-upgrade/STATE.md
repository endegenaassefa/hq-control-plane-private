# Milestone State: `codex-cli-upgrade`

- **Last updated (UTC):** `2026-12-13T19:09:00Z`
- **Status:** `COMPLETED & INDEPENDENTLY VERIFIED (PASS)`
- **Specification:** `/root/hq/_state/codex-cli-upgrade/SPEC.md`
- **Routing Plan:** `/root/hq/_state/codex-cli-upgrade/DYNAMIC_ROUTING_PLAN.md`
- **Rollback Tag:** `pre-task-20261213-1843` (`0b8eaba03fee99ae6702ed74637fbb6436f2be8e`)
- **Backup Manifest:** `/root/hq/_state/codex-cli-upgrade/backups/manifest.json` (`openai-codex-0.174.0.tar.gz`, SHA-256 `2facdba68adc3af877f163e9ac59ceaaa654fa0c28920f217964f15aef8f5f18`, 158,010,332 bytes)

## Completed Steps & Evidence
1. **Host pre-flight & backup (`AC-1`):** `disk-check.sh` exit `0` (`/` 573,935,747,072 bytes free, `/mnt/c` 56,841,297,920 bytes free); `pgrep -af '@openai/codex|/bin/codex'` returned 0 running Codex CLI processes; tag `pre-task-20261213-1843` created; full NVM `@openai/codex@0.174.0` tarball, ledger backups, and untouched SHA-256 baseline fingerprints written to `backups/manifest.json`.
2. **In-place NVM upgrade (`AC-2`):** Installed `@openai/codex@0.177.4` with Node `v24.20.0`, `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm`, `--prefix /root/.nvm/versions/node/v24.20.0`, `--include=optional` -> exit `0` (`changed 2 packages in 9s`). Nested `@openai/codex-linux-x64@0.177.4-linux-x64` installed and executable (native binary SHA-256 `3a06dba71debee8e224a2456767df20081b94478eae5341af05a8ba5f132885f`).
3. **Binary & symlink resolution (`AC-3`):** Unchanged `/root/research-os/.local/codex-native`, `/root/bin/codex`, `/root/hq/_shared/bin/hq-lane --codex`, and disposable-fixture `/root/bin/codex-legacy` all exit `0` and output `codex-cli 0.177.4`.
4. **Zero drift (`AC-4`):** Post-upgrade SHA-256 and `git status` verification confirmed 0 drift on `/root/.codex_clean/config.toml`, `/root/hq/_shared/bin/hq_tasks.py`, `/root/hq/_shared/bin/verify_lanes.py`, `/root/hq/_shared/bin/verify_sandboxes.py`, `/root/cli-separation/*`, `/root/bin/*`, `/root/research-os/.local/codex-native`, and `/root/hq/programs/program-a` (`75a3f21` + ops files), `program-b`, and `workbench`.
5. **Ledgers refreshed (`AC-5`):** Atomically updated `/root/hq/_state/CAPABILITY_LEDGER.md` (`last_verified_utc: "2026-12-13T18:45:00Z"`, `agy 1.5.30`, `codex-cli 0.177.4`, `GPT-6.3 Astra`, live `agy usage --json` & `agy models`) via `tempfile.NamedTemporaryFile(dir=/root/hq/_state) + flush + os.fsync(file) + chmod 0644 + os.replace() + os.fsync(parent_dir)` (`device=2080`, pre-upgrade inode `11181` -> new inode `202141`, SHA-256 `e2a11ed4dcbb713ada74adce6aabc547fdd091e153ae1e2b9c8d0e502132b9b0`), and updated `WORKSTATION_STATE.md`, append-only `DECISIONS.md` (`ADR-0015`), and `ITERATION_LOG.md`.
6. **Four host verification suites (`AC-6`):**
   - `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`: exit `0` (`RESULT: 45 passed, 0 failed`)
   - `/usr/bin/python3 /root/hq/_shared/bin/verify_admin_seat.py`: exit `0` (`5/5 PASS`)
   - `/usr/bin/python3 /root/hq/_shared/bin/verify_lanes.py`: exit `0` (`6/6 PASS`, incl. live nested `codex exec` on `codex-cli 0.177.4`)
   - `/root/hq/_shared/bin/verify-hq-setup.sh`: exit `0` (`75/75 PASS`, incl. `Codex doctor 19 ok · 1 idle · 1 notes · 1 warn · 0 fail degraded`, `Root sandbox enforcement for both CLIs` PASS, `Disk floors` `/` 573,594,877,952 bytes free & `/mnt/c` 56,675,024,896 bytes free)
7. **Audit Cycle 1 & Repair Cycle 1 (`AC-7`):**
   - Cycle 1 (`audit-codex-astra-xhigh-cycle-1.json`, `gpt-6.2-astra` `xhigh` on upgraded `codex-cli 0.177.4`, 64 commands): AC-1/2/3/4/6 **PASS**, 0 cheating/mocks, 0 SPEC ambiguities; flagged AC-5/AC-7 `FAIL` because `CAPABILITY_LEDGER.md` was originally written in-place on pre-upgrade inode `11181`.
   - Repair Cycle 1 (`2026-12-13T19:02:27Z`): atomically replaced `/root/hq/_state/CAPABILITY_LEDGER.md` onto new inode `202141` via `tempfile` + `fsync` + `os.replace()` + directory `fsync` and recorded exact inode/SHA-256 evidence in `host-verification-receipt.json`, `STATE.md`, and `VERIFICATION_DOSSIER.md`.
   - Cycle 2 (`audit-codex-astra-xhigh.json` & `AUDIT_REPORT.md`, `gpt-6.2-astra` `xhigh` on upgraded `codex-cli 0.177.4`, 64 commands, exit `0`): **PASS** across all 7/7 AC (`AC-1`..`AC-7`), `verify-hq-setup.sh --sandbox-safe` 44/44 PASS live, 0 cheating/mocks, 0 critical bugs, 0 SPEC ambiguities.

## Closeout Status
- Complete. No open blockers or queued decisions. Rollback tag `pre-task-20261213-1843` and NVM backup archive remain preserved under `/root/hq/_state/codex-cli-upgrade/backups/`.
