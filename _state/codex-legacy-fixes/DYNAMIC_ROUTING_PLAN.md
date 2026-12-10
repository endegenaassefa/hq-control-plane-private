# Dynamic Routing Plan: `/root/bin/codex-legacy` Auth Bind-Mount & `zsh` PTY Bridge

- **Exact spec path:** `/root/hq/_state/codex-legacy-fixes/SPEC.md`
- **Date (UTC):** `2026-12-08`
- **Status:** `APPROVED`

## 1. Capability Ledger & Headroom Check
- **Ledger source:** `/root/hq/_state/CAPABILITY_LEDGER.md`
- **Ledger timestamp:** `2026-12-08T10:05:38Z` (10.8 hours old at routing time; well within 96-hour ceiling)
- **Live runtime:** `agy 1.5.26`, `codex-cli 0.174.0`, WSL2 Ubuntu 22.04.5 root (`/root`)
- **Recorded headroom (`2026-12-08T10:05:38Z`):**
  - Gemini Models: 0% weekly (0.15%, resets `2026-12-13T18:47:09Z`), 34% 5h (active in current interactive session)
  - Claude & GPT (Antigravity): 87% weekly (resets `2026-12-11T22:15:55Z`), 100% 5h
  - OpenAI Codex Work pool: baseline $500/month, live balance unverified locally (overages OFF; no silent fallback)

## 2. Routing Assignment

| Role | Vendor & Engine | Exact Model | Effort | Mode & Isolation | Reason |
|---|---|---|---|---|---|
| **Lead Builder** | Google Antigravity (`agy 1.5.26`) | `gemini-4-neon` | `xhigh` | Interactive `/root/hq` Admin Seat (explicit approval per mutating tool/command, rollback tag + SHA-256 file backups) | Direct context of `codex-legacy`, `hq-lane`, and Admin Seat invariants; zero additional Claude quota burn |
| **Independent Opposite-Vendor Verifier** | OpenAI Codex (`codex-cli 0.174.0`) | `gpt-6.2-astra` | `xhigh` | Read-only audit from isolated `/tmp/hq-audit-*` via `/root/hq/_shared/bin/ask-codex.sh` passing exact `/root/hq/_state/codex-legacy-fixes/SPEC.md` and `audit.schema.json` | Strict opposite-vendor verification; `CAPABILITY_LEDGER.md` recommends fresh Astra for security invariants and audits; high login/isolation stakes justify `xhigh`; preserves Claude quota for `program-a` |

## 3. Executable Acceptance Checks & Fix Budget
- **Executable checks:**
  1. Host `/root/hq/_shared/bin/disk-check.sh` + rollback tag `pre-task-YYYYMMDD-HHMM` + SHA-256 backups manifest
  2. Disposable `/tmp` Codex `0.174.0` `auth.json` behavior probe + `zsh -i` reproduction probe
  3. Expanded `/bin/bash /root/hq/_state/workstation-access-model/test_codex_legacy.sh`
  4. `/root/hq/_shared/bin/verify-hq-setup.sh --sandbox-safe` and full host `/root/hq/_shared/bin/verify-hq-setup.sh`
  5. Independent `gpt-6.2-astra` (`xhigh`) audit returning `PASS` against `/root/hq/_state/codex-legacy-fixes/SPEC.md`
- **Fix budget & circuit breaker:** Maximum 2 automatic repair + re-audit cycles on `FAIL`. Stop immediately and record one clear decision in `/root/hq/_state/codex-legacy-fixes/DECISION_QUEUE.md` on a 3rd failure, any spec ambiguity, or any empirical refresh-token hazard discovered during Phase 1.

## 4. Assumptions & Known Constraints
- `/root/hq` has 25 pre-existing uncommitted items from `workstation-access-model` on top of commit `93fde3e`; exact file-level backups under `/root/hq/_state/codex-legacy-fixes/backups/` provide clean rollback alongside the Git tag.
- Host verification commands (`unshare --mount --pid`, `test_codex_legacy.sh`, `verify-hq-setup.sh`, `/root/bin/codex-legacy` access) require running outside the Antigravity terminal sandbox (`BypassSandbox: true`) because the sandbox hides `/root/bin`, `/mnt/c`, and drops `CAP_SYS_ADMIN`.
