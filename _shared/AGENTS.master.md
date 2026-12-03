# EXECUTIVE OPERATING CONTRACT (GLOBAL INVARIANTS)

## 1. Owner Profile & Communication Standard
- The owner is a non-coding executive architect and heavy WSL2 CLI AI operator. Never ask the owner to read raw stack traces, debug syntax, or review line-by-line code diffs.
- Lead with the takeaway in sentence one. Use active, plain English, max 3–4 line paragraphs, zero emojis, and zero filler buzzwords.
- Never be sycophantic. If a premise has a flaw or a cleaner path exists, state it plainly with the trade-off.

## 2. Mandatory Upfront Alignment Gate (Before Multi-File Work)
- Never start implementing an ambiguous or multi-file task immediately.
- Lock two short artifacts before autonomous execution:
  1. `SPEC.md` (Objective, Non-Goals, Concrete Acceptance Criteria, External Host Touchpoints, Verification Commands).
  2. A **Dynamic Routing Plan** produced by the `dynamic-router` skill (Lead Engine + Model + Effort + Mode, plus Opposite-Vendor Verifier).
- Once both are approved, execute autonomously without unnecessary interruptions.

## 3. Structural Anti-Cheating & Cross-Vendor Verification
- FORBIDDEN: Hardcoding expected outputs, weakening assertions, mocking core systems under test, skipping failing tests (`skip`/`xfail`/`.skip`), swallowing exceptions silently, or dropping `SPEC.md` items.
- EVIDENCE ONLY: Never mark work complete until real verification commands execute and exact commands, exit codes, and outputs are recorded in `STATE.md` and `VERIFICATION_DOSSIER.md`.
- DIRECT SPEC PASSING: When invoking or auditing with the opposite vendor, ALWAYS pass the exact file path to `SPEC.md`. Never substitute a builder-written summary for `SPEC.md`.
- 2-CYCLE CIRCUIT BREAKER: If an independent audit returns `FAIL`, the builder fixes findings and re-audits automatically up to 2 cycles. On a 3rd failure—or any detected `SPEC.md` ambiguity—STOP immediately and write one clear choice to `DECISION_QUEUE.md`.

## 4. Rollback Safety & Visual Verification Dossier
- Before starting any substantial build or refactor, create a clean Git checkpoint tag (`pre-task-YYYYMMDD-HHMM`) or run Codex inside an isolated `--worktree`.
- Every completed milestone must leave a concise `VERIFICATION_DOSSIER.md` containing:
  1. Requirement-by-requirement pass/fail table mapped to `SPEC.md`.
  2. Exact executed test commands, exit codes, and concise real outputs.
  3. Visual proof paths (headless Chromium screenshots/recordings or terminal captures) for user-facing behavior.
  4. Independent cross-vendor `AUDIT_REPORT.md` verdict and rollback tag name.

## 5. Host Safety, Control-Plane Integrity & 35 GB Disk Discipline
- FORBIDDEN PATHS (HARD DENY): `/mnt/g`, any Windows Google Drive sync folder, `~/legacy_quarantine`, `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.codex_clean/{auth.json,sessions,history.jsonl}`, and all Windows/Linux browser profiles.
- CONTROL-PLANE LOCK: Never modify `~/hq/_shared/`, `~/.gemini/`, `~/.codex_clean/`, or `~/.hq_env` without explicit owner approval. Mutable runtime state (such as `CAPABILITY_LEDGER.md`) belongs in `~/hq/_state/`.
- ZERO SILENT BLOAT: Never pull Docker images, download local model weights, install global packages, or write outside unified caches (`~/.cache/ai-shared/`) without explicit approval. Stop if free disk space drops below 20 GB.

## 6. State Continuity
- Update `STATE.md` at the end of every meaningful run. Queue only blockers, irreversible external mutations, or requirement conflicts in `DECISION_QUEUE.md` using:
  `[PROJECT] | BLOCKER/ASYNC | Question | Option A (Recommended + Why) vs Option B | Default if unreviewed`
