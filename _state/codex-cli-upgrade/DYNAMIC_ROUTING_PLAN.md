# Dynamic Routing Plan: Shared Codex CLI In-Place Upgrade (NVM `v24.20.0`)

- **Exact spec path:** `/root/hq/_state/codex-cli-upgrade/SPEC.md`
- **Date (UTC):** `2026-12-13`
- **Status:** `APPROVED (2026-12-13)`

## 1. Capability Ledger & Live Headroom Check
- **Ledger source:** `/root/hq/_state/CAPABILITY_LEDGER.md`
- **Ledger timestamp:** `2026-12-09T18:41:00Z` (~96.0 hours old at routing time — right at the 96-hour freshness ceiling; live vendor probes and changelog research were executed on `2026-12-13T18:37Z` and the ledger refresh is a mandatory deliverable of this milestone).
- **Live runtime verified (`2026-12-13T18:37Z`):**
  - `agy`: `1.5.30` (auto-updated `1.5.27 -> 1.5.29 -> 1.5.30` on `2026-12-13`)
  - `codex`: `codex-cli 0.174.0` installed; npm `latest` stable = `@openai/codex@0.177.4` (`@openai/codex-linux-x64@0.177.4-linux-x64`)
  - Host disk (`/root/hq/_shared/bin/disk-check.sh`): `/` 534.5 GiB free, `/mnt/c` 52.9 GiB free (exit `0`)
  - Full 20-entry Ultra catalog confirmed via live `agy models`
- **Live headroom (`agy usage --json`, `2026-12-13T18:37Z`):**
  - **Gemini Models:** 58% weekly remaining (`58.3%`, resets `2026-12-15T20:49:25Z`), 99% 5-hour remaining (`99.0%`, resets `2026-12-13T23:35:40Z`).
  - **Claude and GPT models (Antigravity):** 52% weekly remaining (`51.5%`, resets `2026-12-17T05:02:40Z`), 100% 5-hour remaining.
  - **OpenAI Codex Work pool:** Baseline $500/month, live balance & headroom `Unverified` locally (overages OFF; never silently switch vendors or enable overages).

## 2. Task Profile & Routing Assignment
- **Profile:** Bounded host package upgrade (`@openai/codex` in NVM `v24.20.0`), documentation/ledger updates, and full host regression verification. Expected context well below the 272K long-context cliff. No browser/UI changes (terminal command transcripts and SHA-256 proofs supply objective evidence). High operational stakes because NVM `v24.20.0`'s `@openai/codex` backs `/root/bin/codex`, `/root/bin/codex-legacy`, `hq-lane --codex`, and `/root/research-os/.local/codex-native`.

| Role | Vendor & Engine | Exact Model | Effort | Mode & Isolation | Reason |
|---|---|---|---|---|---|
| **Lead Executor** | Google Antigravity (`agy 1.5.30`) | `gemini-4-neon` | `xhigh` | Interactive `/root/hq` Admin Seat (read-only default; explicit owner approval per mutating tool/command; `pre-task-YYYYMMDD-HHMM` Git tag + NVM tarball/SHA-256 backup) | Direct Admin Seat context, ample Gemini headroom (58% weekly / 99% 5h), zero Claude weekly quota spend (preserving 52% Claude headroom for `program-a`). |
| **Independent Opposite-Vendor Verifier** | OpenAI Codex (`codex-cli 0.177.4` post-upgrade) | `gpt-6.2-astra` | `xhigh` | Isolated read-only mount+PID namespace from `/tmp/hq-audit-*` (mirroring `hq_tasks.py`'s `run_admin_codex_auditor`: `/root/hq`, `/root/bin`, `/root/.nvm` read-only; vaults & Antigravity secrets kernel-masked), passed exact `/root/hq/_state/codex-cli-upgrade/SPEC.md` and `/root/hq/_shared/templates/audit.schema.json` | Strict opposite-vendor audit (`Google` lead -> `OpenAI` verifier); directly proves the upgraded `codex-cli 0.177.4` executes a real structured-schema audit on the pinned `gpt-6.2-astra` model (respecting zero model-default changes); matches ledger guidance for fresh Astra invariant audits; preserves Claude quota. |

## 3. Executable Acceptance Checks & Fix Budget
- **Executable checks:**
  1. Host `/root/hq/_shared/bin/disk-check.sh` (before & after upgrade) + `pre-task-YYYYMMDD-HHMM` tag + NVM backup tarball & SHA-256 manifest (`AC-1`).
  2. Node `v24.20.0` `npm-cli.js install -g --prefix /root/.nvm/versions/node/v24.20.0 --include=optional @openai/codex@0.177.4` with `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm` + package/optional-dep verification (`AC-2`).
  3. `/root/research-os/.local/codex-native --version`, `/root/bin/codex --version`, `/root/hq/_shared/bin/hq-lane --codex --version`, and disposable-fixture `/root/bin/codex-legacy --version` all returning `codex-cli 0.177.4` (`AC-3`).
  4. Before/after SHA-256 and `git status` proofs confirming untouched model pins, `/root/cli-separation`, `/root/research-os`, and `/root/hq/programs/program-a` (`AC-4`).
  5. Updated `CAPABILITY_LEDGER.md`, `WORKSTATION_STATE.md`, append-only `DECISIONS.md` (`ADR-0015`), and `ITERATION_LOG.md` (`AC-5`).
  6. Four full host verification suites: `verify-hq-setup.sh`, `verify_lanes.py` (`6/6`), `verify_admin_seat.py` (`5/5`), and `test_codex_legacy.sh` (`45/45`) (`AC-6`).
  7. Independent `gpt-6.2-astra` (`xhigh`) audit returning `PASS` against `/root/hq/_state/codex-cli-upgrade/SPEC.md` + `STATE.md`, `AUDIT_REPORT.md`, and `VERIFICATION_DOSSIER.md` (`AC-7`).
- **Fix budget & 2-cycle circuit breaker:** Maximum 2 automatic repair + re-audit cycles on audit `FAIL` (strictly within approved ledger/artifact scope; never mutating untouched paths or weakening tests). On a 3rd failure, any `SPEC.md` ambiguity, any `/root/research-os/.local/codex-native` layout break, or any Codex `0.177.4` CLI regression, STOP immediately and record one clear decision in `/root/hq/_state/codex-cli-upgrade/DECISION_QUEUE.md`.

## 4. Assumptions, Risks & Known Constraints
- **Node v20 vs NVM Node v24.20.0 `PATH` hazard:** Admin Seat's sanitized `PATH` puts `/usr/bin/node` (`v20.20.2`) ahead of NVM; running `npm-cli.js` explicitly under `/root/.nvm/versions/node/v24.20.0/bin/node` with `PATH=/root/.nvm/versions/node/v24.20.0/bin:...` eliminates this hazard.
- **Admin Seat vault mask on `codex-legacy --version`:** Because `/root/legacy_quarantine` is kernel-masked inside the Admin Seat, `/root/bin/codex-legacy --version` is verified via a disposable `/tmp` `CODEX_LEGACY_HOME` + `CODEX_LEGACY_AUTH_SOURCE` (matching `test_codex_legacy.sh`), leaving real quarantine and live `auth.json` untouched.
- **Pre-existing `programs/program-a` state:** `HEAD` is `75a3f21` (`baseline-v1-pre-delta`) with 2 pre-existing modified ops files (`05_ops/TIME_LEDGER.csv`, `05_ops/time_and_comms.db`); both are SHA-256 fingerprinted before and after to prove zero mutation from this upgrade.
- **Host execution outside sandbox:** `disk-check.sh`, `npm`, and the 4 host verification suites require `BypassSandbox: true` because the terminal sandbox hides `/root/bin`, `/root/research-os`, `/mnt/c`, network access, and drops `CAP_SYS_ADMIN`.
