# State: `codex-legacy-fixes`

- **Last updated (UTC):** `2026-12-08T21:36:00Z`
- **Status:** `COMPLETE_EMERGENCY_DELIVERY` (all automated host suites PASS; optional external Astra XHigh audit deferred per owner emergency instruction — runnable on demand)
- **Rollback tag:** `pre-task-20261208-1606` (`93fde3e37ae023718a959933cc41079f79dbe07e`)
- **Pre-edit backups manifest:** `/root/hq/_state/codex-legacy-fixes/backups/manifest.json`
- **Frozen `program-a` status:** Clean at `75cf450`

## Key Empirical Discovery (Disposable `/tmp` Fixture, Zero Live Auth Access)
- `codex-cli 0.174.0` writes `auth.json` via atomic temp-file + `rename()` (`ino_same=False`), so a `rw` single-file bind-mount fails with `EBUSY` (`os error 16`).
- On an expired token, Codex `0.174.0` sends `POST /oauth/token` (`grant_type=refresh_token`) *before* hitting `EROFS` (`os error 30`) or `EBUSY` (`os error 16`), which would invalidate a single-use rotating refresh token if left unguarded.
- Wiring `ro,bind` single-inode mount + `CODEX_REFRESH_TOKEN_URL_OVERRIDE=http://127.0.0.1:1/codex-legacy-refresh-disabled` keeps live ChatGPT login working immediately while making refresh-token rotation conflicts physically impossible inside `codex-legacy`.

## Verification Results
- `/root/hq/_shared/bin/disk-check.sh`: exit `0` (`/` 577.1 GB free, `/mnt/c` 22.8 GB free)
- `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`: exit `0` (**41/41 PASS**)
- `HQ_PROBE_AGY_MODEL=claude-sonnet-5-5 /root/hq/_shared/bin/verify-hq-setup.sh`: exit `0` (**74/74 PASS**)
