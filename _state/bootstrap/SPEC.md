# HQ setup acceptance specification

## Objective

Finish the owner's December 2 production setup (Phases 0–7, including the follow-up corrections) for the existing root account on Ubuntu 22.04.5 WSL2. The detailed setup request governs exact file contents, CLI interfaces, and test inputs. This acceptance index preserves its scope.

## Non-goals

No legacy deletion, reads inside Google Drive, access to browser profiles, agy upgrade, credential migration over the pre-staged credential, account changes or WSL shutdown. Leave Windows debug Chrome on demand. Keep scratch repos until the complete verification run succeeds.

## Host touchpoints

- Linux: /root/hq, /root/.agents, /root/.codex, /root/.codex_clean, /root/.gemini, /root/.hq_env, shell startup files, unified caches, and explicitly scoped /tmp test locations. Quarantine only as authorized by the setup request.
- Windows: inspect parent directory names for Drive discovery, back up the user's .wslconfig before merging the four networking keys, and use isolated C:\Temp\chrome-agent-debug for the optional launcher.
- Use the official local CLIs, official release sources and npm packages specified by the owner. Antigravity credentials and billing remain owner-controlled.

## Acceptance criteria

| Phase | Required outcome |
|---|---|
| 0 | Resolve and validate the Windows profile, free space, Drive deny paths, binaries and all 16 Chromium prerequisites. Install the explicitly approved jq package and clean apt cache. |
| 1 | Four separate Git roots and requested directory tree, recoverable legacy quarantine, intact pre-staged credential with mode 600, correct clean-profile links, existing agy 1.5.20 preserved. Capture live help for both vendors. |
| 2 | Exact global master and single-injection links. Mutable capability ledger with the supplied timestamp, 96-hour ceiling, dated sources, model economics, verified local limitations, Codex 0.173.0 hook and MCP behavior, and actionable routing criteria. |
| 3 | Four rules, four discoverable skills, clean links, strict audit schema, and all six executable wrappers. Audit uncommitted tracked and nonignored untracked state, run real tests, validate reports, isolate builds, carry findings into repairs, checkpoint safely, enforce distinct vendors, direct spec passing, freshness and disk floors. Halt at ambiguity or a third failure. Support nested Git inheritance and isolated Windows debug Chrome. |
| 4 | Real diff and untracked scanning with explicit spec exceptions; canonical path policy, both key casing styles, scoped approvals, forbidden reads and writes, disk guard and restrictions on wrapper invocation. Named hook group with explicit decisions. Verify stop behavior in both terminal states and the three-execution limit. |
| 5 | Cache-local Chrome with zero missing libraries, exact MCP registrations, scoped Antigravity permissions, clean Codex root-level TOML and settings, backed-up and safely merged WSL configuration, idempotent noninteractive shell environment. Discover and enforce all specified Drive and browser exclusions. |
| 6 | Starter program records, isolated workbench, clean commits in all four repositories. |
| 7 | Executable setup verifier fails on any failing check. Cover every individual symlink/quarantine assertion, shell assertion, JSON/TOML/YAML validation, doctor, each specified guard case, shell syntax, own-Git inheritance, ldd and actual stdio MCP handshake. Verify zero incorrect home prefixes across generated configs/scripts. Probe both root sandboxes with a benign task and disclose any runtime restriction. Provide post-auth cross-vendor scratch smoke script. |

## Verification commands and evidence

Run /root/hq/_shared/bin/verify-hq-setup.sh and retain actual commands, exit codes and concise outputs. The suite must run bash -c, bash -n, jq, Python tomllib/YAML checks, codex doctor, the stdin hook fixtures, new-subproject.sh --own-git, ldd and the configured chrome-devtools-mcp initialize/initialized/tools/list sequence. Exercise agy --sandbox and codex exec --sandbox workspace-write directly. Post-auth, run /root/hq/_shared/bin/verify-cross-vendor-live.sh. Record each result, both disks, Google Drive deny paths and exact flag adaptations in the dossier. Cleanup follows a successful suite.

## Decision for approval

Phase 4 limits the Stop hook to HQ repositories. Phase 7 places the test checkout in /tmp. Use a real linked worktree in /tmp attached to an HQ test repository, determine ownership from Git's common directory, and also test that an unrelated /tmp repo remains outside the hook. Preserve both the production boundary and the real positive tests.
