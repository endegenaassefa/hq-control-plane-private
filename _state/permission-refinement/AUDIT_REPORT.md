# Independent permission-refinement audit

- **Auditor**: Antigravity (Gemini 4 Neon), independent opposite vendor to Codex lead (GPT-6.2 Astra High)
- **Date**: 2026-12-04T02:17:11Z
- **Target**: Commit `6a8ee42` against `/root/hq/_state/permission-refinement/SPEC.md`
- **Rollback tag**: `pre-task-20261202-2241`
- **Verdict**: **PASS**

## Requirement-by-requirement verification

| Spec item | Verdict | Evidence |
|---|---|---|
| 1. Exact 5 `ask` removals, 7 retained, unchanged `deny` array | PASS | Owner-executed `jq -s` read-back comparing `settings.before-permission-refinement.json` vs `settings.json` confirmed exact 5 removed (`write_file(/mnt/c/Users)`, `pip install`, `uv pip install`, `npm install`, `pnpm add`), `ask_added: []`, exact 7 retained (`_shared` write rule, `sudo`, `apt`, `apt-get`, `cargo install`, `git push`, `rm -rf`), `deny_identical: true` (36 entries), and `allow_identical: true`. |
| 2. Preserve 2 wrappers, 20 GB floor, approved `auto_approve`, unapproved Windows `allow` | PASS | Code audit of `pre_tool_guard.py` plus live `verify-hq-setup.sh` run on `2026-12-04T02:08:54Z` (63/63 PASS, exit 0) verified exact two-wrapper bypass boundary, real 1 MB tmpfs low-disk precedence check, approved direct write `auto_approve`, and unapproved Windows write `allow`. |
| 3. Defaults off, manifest alone cannot grant capability, sandboxed host writes only, bypass denied elsewhere | PASS | Code audit of `hq-agy` and `pre_tool_guard.py` confirmed default-off behavior, SHA-256 receipts with `(st_dev, st_ino)` checks, symlink/metacharacter/protected-ancestor rejection, fail-closed manifest tamper detection, ignored legacy `allow_unsandboxed_commands` flag, and 8 denied arbitrary bypasses. |
| 4. Hook tests + real subprocess and child-process isolation | PASS | Live `verify-hq-setup.sh` run on `agy 1.5.23` (`2026-12-04T02:08:54Z`) passed `Project sandbox and child isolation across programs`: `program-a` child write results `[0, 2, 2]` and `program-b` `[2, 2, 2]`, separate mount namespaces distinct from host, and host byte comparison passed. Real protected paths were checked only as hook input strings. |
| 5. Update `customize-program`, run verifier, record outputs, commit HQ changes, backup settings | PASS | `customize-program/SKILL.md` documents the `hq-agy` workflow and revocation; HQ changes committed cleanly at `6a8ee42` with rollback tag `pre-task-20261202-2241`; backup `settings.before-permission-refinement.json` validated via read-back; `phase7-results.json` records `63/63 PASS` at `2026-12-04T02:08:54Z` (`agy 1.5.23`, `codex-cli 0.173.0`). |

## Non-blocking hardening notes (for future cleanup if desired)
1. **Exact `ask` set equality in `verify_hq.py`**: `settings_refinement()` checks removal and retention via disjoint/subset assertions rather than exact diff equality (closed manually via `jq -s` above).
2. **Installer ban regex and tests**: `pre_tool_guard.py` catches `npm install -g` but not `npm -g install`, and `verify_hq.py` tests only `npm install -g` among the global-installer patterns.
3. **Prose path-token false positives**: Scanning all string arguments in `pre_tool_guard.py` fails closed safely, though it blocks Markdown edits containing literal control-plane paths in prose.
