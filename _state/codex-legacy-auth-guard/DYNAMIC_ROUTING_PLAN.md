# Dynamic Routing Plan: `codex-legacy-auth-guard` (Option B — Fast Surgical Scope)

- **Exact SPEC Path (draft):** `/root/.gemini/antigravity-cli/brain/8a18eb08-caab-4e30-9b10-f85c9544d741/SPEC.md` (copy verbatim to `/root/hq/_state/codex-legacy-auth-guard/SPEC.md` on Admin Seat execution)
- **Ledger Freshness Check (`/root/hq/_state/CAPABILITY_LEDGER.md`):**
  - `last_verified_utc`: `2026-12-24T22:00:22Z` (`max_age_hours: 96`)
  - Current UTC system clock: `2026-12-28T19:50:55Z`
  - **Age:** `93.8 hours` (**FRESH** — expires `2026-12-28T22:00:22Z` / `5:00 PM EST`; if execution starts after `5:00 PM EST`, refresh the ledger first).

## 1. Task Profile & Isolation
- **Scope:** Single runtime file (`/root/bin/codex-legacy`) + its existing test suite (`test_codex_legacy.sh`) + workstation ledgers (`< 25K` tokens context, zero UI, zero `_shared/` changes, zero impact on `pc-reclamation-step3` or cross-vendor verification).
- **Consequence of Failure:** High (auth refresh race prevention for `$500/month` Codex CLI login).
- **Execution Seat:** Must execute from **`/root/hq` Admin Seat** (`cd /root/hq && agy`), because this `general` lane (`cwd=/root`) intentionally kernel-locks `/root/hq` and `/root/bin` read-only.

## 2. Routing Selection
- **Lead Engine:**
  - **Vendor / CLI:** Google Antigravity (`agy 1.6.4`)
  - **Model:** `gemini-4-neon` (`Gemini Neon`)
  - **Effort:** `high` (fast, bounded 1-file shell/Python hardening per owner speed preference)
  - **Mode:** `auto` inside `/root/hq` Admin Seat
  - **Known Headroom:** Dec 24 ledger baseline `96%` weekly / `96%` 5h; live Dec 28 headroom `Unknown` inside sandbox (verify on host before run; never enable overages).
  - **Reason:** Fast and precise for a single-file Linux `flock`/JWT-expiry/mount-namespace change without unnecessary overhead.
- **Independent Opposite-Vendor Verifier:**
  - **Vendor / CLI:** OpenAI Codex CLI (`codex-cli 0.177.4`)
  - **Model:** `gpt-6.2-astra` (HQ pinned default per `ADR-0015`)
  - **Effort:** `xhigh`
  - **Mode:** `read-only` (passing literal `SPEC.md` path via existing HQ cross-vendor tooling; zero Stage 4 Opus pass needed since `/root/hq/_shared/*` is 100% untouched).
  - **Known Headroom:** ChatGPT Work `$500/month` pool verified live and healthy (`codex doctor` `19 ok`, `2026-12-28T19:36Z`); exact dollar balance `Unknown` (`Unverified` on `0.177.4`).
  - **Reason:** High-rigor opposite-vendor review of concurrency locking and auth-preservation invariants while preserving exact existing cross-vendor verification workflows.

## 3. Blockers & Fix Budget
- **Blockers:** Run from `/root/hq` Admin Seat (`cd /root/hq && agy`) and confirm the tightened Option B artifacts; refresh `CAPABILITY_LEDGER.md` only if started after `5:00 PM EST` today.
- **Executable Acceptance Checks:** `disk-check.sh`, expanded `test_codex_legacy.sh` (disposable `/tmp` mock-OAuth fresh/expired/3-way-race/offline + `logout` refusal), `verify-hq-setup.sh`, and `git -C /root/hq diff _shared/` empty check.
- **Fix Budget & Circuit Breaker:** Up to **2** automated audit-fix cycles; stop on a 3rd failure or any `SPEC.md` ambiguity and log one entry in `DECISION_QUEUE.md`.
