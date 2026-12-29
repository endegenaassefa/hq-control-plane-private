# Decision Queue: `codex-legacy-auth-guard`

- **Status:** ALL DECISIONS RESOLVED (`2026-12-28`)
- **Decision 1 (`2026-12-28`, RESOLVED):** Owner approved **Option A** authorizing unchanged `/root/hq/_shared/bin/verify-hq-setup.sh`'s self-cleaning temporary fixtures in `SPEC.md` (`ADR-0019`, resolving `spec_ambiguities: []` in Cycles 2 & 3).
- **Decision 2 (`2026-12-28`, RESOLVED):** At the 2-cycle circuit breaker following Cycle 3 independent `gpt-6.2-astra` (`xhigh`) audit (`audit-codex-astra-xhigh.json`: AC-1/AC-3/AC-4 **PASS**, 57/57 + 75/75 + 44/44 PASS, 0 SPEC ambiguities, 2 residual AC-2 items), owner approved **Option A** (`ADR-0021`): accept `/root/bin/codex-legacy` as-is under explicit owner waiver of the 2 residual test/pathname items (`AC-2.2c` bash subshell grandchild targeting and unmodified `codex` receiving root-owned `CODEX_HOME` pathname / discarded `run_codex_refresh()` return check) and close out the milestone immediately.
