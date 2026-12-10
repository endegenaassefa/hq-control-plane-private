---
last_verified_utc: "2026-12-09T18:41:00Z"
max_age_hours: 96
---
# Capability ledger

Refreshed December 9 UTC (`2026-12-09T18:41:00Z`) from live host probes and vendor release notes. Recheck every 96 hours and before using any unlisted capability. API prices are per million input/output tokens in USD and do not measure subscription quota directly.

## Local runtime

WSL2 Ubuntu 22.04.5 runs as root with home `/root`. Live host probes on December 9 UTC (`2026-12-09T18:41:00Z`) returned `agy 1.5.27` (updated from `1.5.25`/`1.5.26` on Dec 8) and `codex-cli 0.174.0` (updated from `0.173.0`; upstream `0.175.0` released Dec 2026 while local host remains pinned/installed at `0.174.0`). Both Codex help commands expose `workspace-write`, `--worktree`, `--output-schema`, and `-o` on `exec`. Live `agy` on `1.5.25+` confirms `--sandbox`, `--add-dir`, `--settings` (transient session-only settings), separate `--model`/`--effort`, `--output-format`, `--json-schema`, `--print-timeout`, and `agy usage` (`--json`, `--output-format stream-json`).

Live host `agy models` on `2026-12-09T18:41:00Z` confirmed full Ultra catalog availability: `gemini-4-neon-{low,medium,high,xhigh}`, `gemini-4-carbon-{low,medium,high}`, `gemini-4-hydrogen-{low,medium,high,xhigh}`, `gemini-pro-orchestrator{,-neon,-argon}`, `claude-opus-5-5-{low,medium,high}`, and `claude-sonnet-5-5-{low,medium,high}`. Live host `agy usage --json` on `2026-12-09T18:41:00Z` reported:
- **Gemini Models:** 98% weekly remaining (`98.2%`, resets `2026-12-15T20:49:25Z`), 99% 5-hour remaining (`99.0%`, resets `2026-12-09T23:39:29Z`).
- **Claude and GPT models:** 100% weekly remaining, 100% 5-hour remaining.

Running `agy models` or `agy usage --json` directly from inside an outer Antigravity sandbox still fails with `open /root/.gemini/antigravity-cli/installation_id: read-only file system`, confirming the sandbox boundary blocks `.gemini` writes and local server startup.

Codex `0.174.0` (released Dec 4, 2026; verified live Dec 9 UTC) adds native Codex Cloud CLI sessions (`codex --cloud`, `codex resume --cloud`, `--env`), dockable TUI workspace (`features.tui_workspace`), side-by-side `/diff` and tabbed `/status`, guided Vertex AI / custom HTTPS gateway sign-in, stricter Linux/Windows symlink/junction sandbox enforcement, cryptographically verified remote plugin archives, improved disconnect stream recovery, `codex exec` saved approval/policy inheritance, and `ripgrep 16.0.0`. Upstream Codex `0.175.0` (Dec 2026, not yet installed locally) adds `codex exec --cloud`, removes legacy `codex cloud`/`codex apply`, expands `/diff` across full Git worktrees, adds `tui.max_conversation_width`, and supports plugin `hooks` in `plugin.json`. Codex `0.173.0` (Dec 2) added shared MCP connections and `onFailure = "block"` hooks. [Release notes](https://developers.openai.com/codex/changelog/)

## Google models and account baseline

| Model | Context and effort | API input/output | Routing |
|---|---|---|---|
| gemini-4-carbon | 1M context, 64K default / 1M long decode; low, medium (default), high | $4/$20 (effective Dec 1) | Architecture, security reasoning, multimodal precision |
| gemini-4-neon | 1M; low, medium, high (default), xhigh | $3/$15 | Frontier builds and independent audits |
| gemini-4-hydrogen | 1M; low, medium, high (default), xhigh | $1.50/$7.50 | Fast execution, roughly 173 tokens/s |

Published Gemini 4 standard pricing and 1M context windows verified Dec 4 UTC (discounted context cache reads also apply; Carbon moved from its introductory half-price tier to $4/$20 on Dec 1). Owner research baseline from Dec 1–2 (locally Unverified): default model burn and throughput. Neon default high reportedly burns about 32% less per task than Carbon. Never use Hydrogen xhigh for routine work. [Provider benchmark](https://deepmind.google/models/gemini/)

Use Orchestrator for standard features, fixes, and refactors when available. CLI effort is fixed. Reserve Claude Opus 5.5 for executive UX/product critique, final full audits, and tie-breakers. Owner's plan baseline is paid non-trial Ultra 5x at $99.99/month with 5-hour rolling and weekly limits (full Ultra catalog and live headroom verified `2026-12-09T18:41:00Z`). November 30 picker removals in the baseline are `gemini-3.8-flash`, `gemini-4-argon`, `gpt-oss-120b`, and `claude-4.6`. [Orchestrator configuration](https://antigravity.google/docs/cli/features)

Owner billing baseline (Unverified on this account): `useG1Credits` defaults false and may disappear on serialization. Confirm overages are OFF in `/config` and Account Billing. Included $40/month AI Studio API credits require an initial prepaid deposit (documented $5, varies by region) and pause at zero prepaid balance. Never activate paid overages as a routing fallback.

## Antigravity operation

Recent CLI releases (verified Dec 9 UTC):
- `1.5.21` (Dec 1): `PostToolUse` `overwriteResult`, mouse-enabled `/diff`.
- `1.5.22` (Dec 2): `agy usage` (`--json` and `stream-json`).
- `1.5.23` (Dec 3): adaptive color schemes, ACP session forking, remote bash in `--remote-agent`, updated `agy plugin validate`, YAML frontmatter `description`/`summary` on standalone `AGENTS.md`/`GEMINI.md`.
- `1.5.24` (Dec 2026): `/theme` live preview, voice dictation in `--remote-agent`, Kitty graphics & truecolor in Rex terminal, remote-agent slash/skill routing, batched SSH identity probes, **workspace protections security fix** enforcing built-in boundaries (`.env`, `.git`, `.vscode`, `~/.gemini`, including `settings.json` hardcoded tool protection), explicit `Ask` rules, and `force_ask` hooks across non-strict modes (`default`, `accept-edits`, `auto`), plus scoped auto-resume restricted to headless servers.
- `1.5.25` (Dec 2026): opt-in Kitty graphics passthrough in tmux (`AGY_CLI_GRAPHICS=kitty`, replacing `CLI_GRAPHICS`), cloud project `setup.sh` step in `--remote-agent`, ACP `autoReview` metadata, faster Remote Control reconnect recovery, OS proxy sign-in fixes, Remote Control daemon fallback OAuth preservation when OS keyring is locked, and live `/theme` preview without saving until confirmed.
- `1.5.26` (Dec 8, 2026): HTTP MCP server support (`mcpCapabilities.http`) in `agy acp` default single-process mode with per-session URL/header isolation, plus `/credentials` (`/creds`) slash command and in-chat credential prompt rendering.
- `1.5.27` (Dec 9, 2026; live local version): native multimodal audio/video/PDF prompt support in `agy acp`, local CLI server hardening blocking external shell commands and plugin sidecars from sign-in/plan/data-deletion actions, `PreToolUse` hook fix ensuring `ask`/`force_ask`/`deny` fire on tools lacking static permission resources, adaptive `/theme` picker fix, default project state preservation, 64+ step compaction fix, non-scope 403 error handling fix, and atomic file-backed OAuth credential storage.

Shift+Tab cycles `default`, `accept-edits`, `auto`, and `plan` when available. `auto` uses the terminal sandbox and evaluates external commands. Outside-workspace reads default to allowed since `1.5.14` unless denied. Sandboxing depends on OS support. [Settings](https://antigravity.google/docs/settings)

Use `/grill-me` to clarify, `/plan` to design, and `/goal` for sustained work. `/boost` applies worker, challenger, fixer, and verifier to one problem. `/swarm` suits independent splits and multiplies quota usage. `/teamwork` adds Critic, Challenger, Auditor, and Success Auditor across milestones. `/learn` records lessons. `/rewind` rolls back conversation and workspace edits; `/fork` branches the conversation. Use `/browser`, `/permissions`, `/hooks`, and `/changelog` to inspect tools, policy, and releases.

December 1 terms (rechecked Dec 4 UTC) clarify account isolation (Antigravity penalties do not ban the broader Google account) and permit calling the unmodified Antigravity CLI headlessly or as a subagent. Keep authentication inside the official client. OAuth extraction, raw model proxies, and entitlement pooling are prohibited. [Google Antigravity terms](https://antigravity.google/terms)

Pass an absolute `--add-dir` so headless project customizations load. Use separate `--model` and `--effort` flags. An outer sandbox blocks local ports and writes under `.gemini`. A `SUCCESS` envelope can contain `denied_actions`; inspect it before using `structured_output`. Avoid `--disable-slash-commands` with plan mode. Use `--print-timeout 300s` for Neon high. On `1.5.24+`, built-in file tools enforce hardcoded system protection boundaries on `~/.gemini/antigravity-cli/settings.json` and honor `force_ask` across non-strict modes.

Rules need `snake_case` frontmatter and must stay below 24 KB. Discovery scans one level and stops at a Git boundary. Manifest entries contain absolute directory paths; `inherits` points to a manifest. Hook groups have names; read event `cwd`/`workspacePaths` instead of assuming process `cwd`. `PreToolUse` must return an explicit decision. `Stop` requests further work with `continue` and `reason`. [Hook formats](https://antigravity.google/docs/build-plugins)

## OpenAI operation

Owner Work pool baseline $500/month (live balance and headroom Unverified). Sol uses 500K Codex context in the baseline, Astra 272K; published API windows are 1.05M with 922K input and 128K output (rechecked Dec 4 UTC). Sol API pricing is $2/$10 ($0.10 cached input), Astra $8/$40 ($0.40 cached input). The full-request cliff above 272K input doubles input and multiplies output by 1.5. Use `low`/`medium`/`high`/`xhigh` for these wrappers; avoid `none`/`minimal`. Codex `0.172.0` defaulted unset Sol to `low` in the supplied baseline; this profile sets `medium`. On Dec 2, Codex began phasing out `GPT-5.6 Sol` and `GPT-5.6 Terra` from the model picker. Start a fresh Astra thread for audits, invariants, and cross-service defects; avoid switching a long Sol thread to Astra. [Pricing](https://developers.openai.com/api/docs/pricing) · [Model specification](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

Use `codex exec` for headless work. The owner baseline dates removal of `codex mcp-server` to `0.154.0`; the local CLI lists no such command. `exec --remote` connects to a user-hosted app server. Hosted execution uses `codex cloud exec`. Double Esc rewinds chat only; use `--worktree` or `/worktree` for risky changes. `--trust` persists project trust; restrict to HQ. Place root TOML keys before tables. The default project document budget is 32 KiB; this profile sets `65536` bytes.

## Disk and browser

For owner-directed compaction: `sudo fstrim -av`, then `wsl --shutdown` from Windows, then `wsl --manage Ubuntu-22.04 --compact` on supported WSL (baseline 3.0.1+). The alternate `diskpart` procedure attaches the correct stopped VHDX read-only before `compact vdisk`. Never use `--set-sparse true`. Keep headless Chromium in the unified WSL cache. Pass Chrome flags with `--chrome-arg`. Chrome 136+ requires a separate user-data directory for remote debugging. Use `C:\Temp\chrome-agent-debug` with `--browser-url=http://127.0.0.1:9222` on demand; `--autoConnect` does not bridge WSL and Windows. [Chrome debugging behavior](https://developer.chrome.com/blog/remote-debugging-port)

## Routing decisions

1. Resolve ambiguity in plan mode and approve `SPEC.md`. Identify domain, expected context, isolation, visual evidence, and cost of failure.
2. Read current picker and quota headroom for both vendors. If either auditor is unavailable, queue a choice; never silently substitute a same-vendor audit.
3. Routine bounded fix: choose Sol medium `workspace-write` or available Hydrogen medium `auto` according to quota. Audit with Neon high or Sol medium respectively. For standard multi-step features use configured Orchestrator `auto` if both roles are available.
4. Difficult architecture/multimodal UI: Carbon high `plan` then `auto`, with fresh Astra high audit. For cross-service invariants choose Astra high `workspace-write` with independent Neon high audit. For larger implementation context use Sol medium/high or Neon high and break the audit into independently testable milestones before crossing an auditor's context limit.
5. For user interfaces require isolated Chromium proof. For high verification stakes raise auditor effort and require executable acceptance tests. For budget pressure lower routine lead effort, preserve independent verification, and stage milestones. Record lead vendor, model, effort, mode, verifier, headroom, and the reason in the routing plan.

Live host verification (`2026-12-09T18:41:00Z`): `agy 1.5.27` + `codex-cli 0.174.0`, full Ultra catalog confirmed, Gemini **98% weekly** (`98.2%`, resets `2026-12-15T20:49:25Z`) / **99% 5h** (`99.0%`, resets `2026-12-09T23:39:29Z`), Claude & GPT **100% weekly** / **100% 5h**, disk free `/` 536.4 GB and `/mnt/c` 28.0 GB.
