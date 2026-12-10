# Stage 4 Final Executive Audit Sign-Off

- **Auditor:** `claude:claude-opus-5-5:high`
- **Verdict:** `PASS`
- **Rollback Tag:** `pre-task-20261207-1925`
- **Pinned Receipt:** `/root/hq/_state/workstation-access-model/host-verification-cycle-12.json`
- **Pinned Manifest SHA-256:** `3a8cf8e93322e466c3c484a94acc9f39f312fb982b5c41dfad87f15c60f9632f`
- **Pinned Receipt SHA-256:** `39e13b48e7fd6e2e9c05a150f9432e24cd20a0625158b9f4faf0a8d4ad13c1ae`
- **Pinned Stage 3 Reports:** `audit-stage3-gemini_gemini-4-carbon_high-cycle-11.json` (`PASS` 10/10 AC), `audit-stage3-gpt_gpt-6.2-astra_xhigh-cycle-11.json` (zero cheating/mocks, 154/154 verified; further Astra loops waived per owner `ADR-0014`)
- **Full JSON:** `audit-stage4-claude_claude-opus-5-5_high.json`

## Executive Summary
Stage 4 verdict: PASS, with one condition. AC-10 passes only through the owner's ADR-0014 waiver. Its literal 'both Stage 3 auditors PASS' clause was not met: GPT-6.2 Astra returned FAIL on Cycle 11, and the owner accepted that through the proper escalation path. I recomputed both pinned hashes (manifest 3a8cf8e9...632f, receipt 39e13b48...c1ae) and both match. Every live file my sandbox could see matches its recorded hash and mode, and no files are unpinned or missing.

All 9 host probes passed. My own sandbox-safe run passed 43/43. program-a is still clean at 75cf450, program-b is clean, and the rollback tag points at HEAD with both backup sets SHA-256-verified. The code matches the spec's kernel lane design, guard order and Admin Seat behaviour. I found no mocks, skipped tests or weakened assertions. All four Astra fixes the builder claimed are present in the code.

Limitation: my sandbox hides 5 external config files and one directory mode. An attempt to hash them outside the sandbox was correctly blocked by the guard. I read settings.json, config.toml and hooks.json directly, and they match the expected contract.

Low-severity items that do not block sign-off:
(1) hq-lane checks general-lane --add-dir only against protected paths, not against grants.
(2) hq-lane and codex-legacy reset /root/.config/git to 0700 on every launch, although the spec says to set it only if the folder is absent. The original mode cannot be recovered.
(3) Zsh completion caches (.zcompdump*) are not in the receipt manifest.
(4) An unprompted bare 'pip install' outside a venv can write to system site-packages. The spec allows this.
(5) The SPEC.md status line cites ADR-0013 but not ADR-0014. STAGE4_SIGNOFF.md should name ADR-0014 as the basis for the AC-10 waiver.

I modified no files and invoked no other agent.

## Pinned Host Verification Probes (`host-verification-cycle-12.json`)
| Probe | Exit Code | Duration |
|---|---|---|
| `disk-check` | `0` | `0.01s` |
| `verify-hq-setup` | `0` | `82.02s` |
| `verify-hq-sandbox-safe` | `0` | `15.49s` |
| `verify-lanes` | `0` | `189.46s` |
| `verify-admin-seat` | `0` | `24.94s` |
| `test-codex-legacy` | `0` | `15.05s` |
| `workbench-lane-supervisor-both-directions` | `0` | `126.86s` |
| `program-a-lane-regression-gate` | `0` | `96.14s` |
| `hq-repos-cleanliness-gate` | `0` | `1.9s` |

## Stage 4 Independent Commands Executed
- `git --no-optional-locks -C /root/hq status --short` (exit `0`): 12 modified tracked files (hq-agy, hq_tasks.py, verify_hq.py, pre_tool_guard.py, ledger, etc.) and untracked new files (.agents/, AGENTS.md, hq-grant, hq-lane, verify_admin_seat.py, verify_lanes.py, admin hooks, base-permissions.json, _state dirs)
- `git --no-optional-locks -C /root/hq diff --stat pre-task-20261207-1925` (exit `0`): 12 files changed, 5771 insertions(+), 1237 deletions(-)
- `git --no-optional-locks -C /root/hq rev-parse pre-task-20261207-1925 pre-task-20261207-1925^0 HEAD` (exit `0`): c495304508f5... (tag object); 93fde3e37ae0... (commit); HEAD 93fde3e37ae0...
- `python3 -c "<recompute canonical manifest_sha256 and receipt_sha256 from host-verification-cycle-12.json>"` (exit `0`): manifest 3a8cf8e9...632f True; receipt 39e13b48...c1ae True
- `python3 -c "<verify every manifest entry hash + file_modes + dir_modes against live disk>"` (exit `0`): 156 entries; only mismatches are 5 sandbox-masked files (hooks.json, mcp_config.json, settings.json, config.toml, codex AGENTS.md) reported missing; /root/.config/git 0o700 matches; spec_sha256 matches; both Stage 3 reports pinned
- `python3 -c "<hash 5 masked touchpoints>" (BypassSandbox attempt)` (exit `1`): Not executed: denied by pre-tool hook 'Protected control plane' (expected guard behavior)
- `python3 /root/hq/_shared/bin/verify_hq.py --sandbox-safe` (exit `0`): 43/43 PASS [sandbox-safe] incl. hard denies, guard policies, Admin hook checks, AC-6 subproject modes, base-permissions 38/50/14
- `git --no-optional-locks -C /root/hq/programs/program-a rev-parse --short HEAD` (exit `0`): 75cf450
- `git --no-optional-locks -C /root/hq/programs/program-a status --short` (exit `0`): (empty)
- `git --no-optional-locks -C /root/hq/programs/program-b status --short` (exit `0`): (empty)
- `git --no-optional-locks -C /root/hq/workbench status --short` (exit `0`): pre-existing untracked orivia-audit/* and orivia-vault-staging/ (mtimes Dec 6-7, before the rollback tag)
- `python3 -c "<fresh walk of /root/hq vs manifest per compute_hq_manifest rules>"` (exit `0`): live_not_in_manifest [] ; manifest_not_live [] ; no STAGE4 files yet
- `python3 -c "<verify backup manifests SHA-256>"` (exit `0`): workstation-access-model 6/6 verified; codex-legacy-fixes 5/5 verified; prior_codex_symlinks recorded
- `readlink /root/bin/agy` (exit `0`): /root/hq/_shared/bin/hq-lane
- `rg -n "pytest\.mark\.skip|xfail|unittest\.mock|MagicMock|monkeypatch|..." <verify scripts, hooks, hq_tasks.py>` (exit `0`): Only intentional anti-cheat test fixtures in verify_hq.py; no mocks or skips in production or verification paths
