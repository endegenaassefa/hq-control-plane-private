---
last_verified_utc: "2026-12-04T00:32:08Z"
max_age_hours: 96
---
# Capability ledger

Refreshed December 4 UTC (December 3 Eastern) from the owner's December 2 baseline. Recheck every 96 hours and before using any unlisted capability. Account entitlements, live quota headroom, and billing toggles require checks under the owner's signed-in session outside a restricted sandbox and remain marked Unverified where not directly observed. API prices are per million input/output tokens in USD and do not measure subscription quota directly.

## Local runtime

WSL2 Ubuntu 22.04.5 runs as root with home /root. Live local probes on December 4 UTC (`2026-12-04T00:32:08Z`) returned `agy 1.5.23` (updated from `1.5.20` on Dec 2 and `1.5.22` during permission refinement) and `codex-cli 0.173.0`. Both Codex help commands (verified Dec 2) expose `workspace-write`, `--worktree`, `--output-schema`, and `-o` on `exec`. Live `agy --help` and `agy usage --help` on `1.5.23` (Dec 4 UTC) confirm `--sandbox`, `--add-dir`, `--settings` (transient session-only settings), separate `--model`/`--effort`, `--output-format`, `--json-schema`, `--print-timeout`, and the `agy usage` subcommand (`--json`, `--output-format stream-json`).

Post-auth catalog status: `/root/hq/_state/bootstrap/STATE.md` records at `2026-12-03T23:54:24Z` that `verify-cross-vendor-live.sh` passed with the full Ultra catalog, both independent cross-vendor audits passing, and zero denied actions from Antigravity. Running `agy models` directly from inside an outer Antigravity sandbox on Dec 4 UTC failed because opening its `installation_id` file under `.gemini` hit `read-only file system`, confirming the sandbox boundary blocks `.gemini` writes and local server startup. Exact raw `agy models` text output on `1.5.23` and live `agy usage --json` headroom are therefore Unverified from inside a sandboxed session; run `agy models` and `agy usage --json` from the owner's trusted WSL shell when checking live picker entries or headroom.

Codex `0.173.0` (released Dec 2, 2026; verified still latest on Dec 4 UTC) shares MCP connections by default, accommodates servers requiring `initialize` first, adds custom status-line alignment, and accepts `onFailure = "block"` on synchronous command/MCP hooks so failed `PreToolUse` checks block execution. This release capability does not automatically install Antigravity hooks in Codex. [Release notes](https://developers.openai.com/codex/changelog/)

## Google models and account baseline

| Model | Context and effort | API input/output | Routing |
|---|---|---|---|
| gemini-4-carbon | 1M context, 64K default / 1M long decode; low, medium (default), high | $4/$20 (effective Dec 1) | Architecture, security reasoning, multimodal precision |
| gemini-4-neon | 1M; low, medium, high (default), xhigh | $3/$15 | Frontier builds and independent audits |
| gemini-4-hydrogen | 1M; low, medium, high (default), xhigh | $1.50/$7.50 | Fast execution, roughly 173 tokens/s |

Published Gemini 4 standard pricing and 1M context windows verified Dec 4 UTC (discounted context cache reads also apply; Carbon moved from its introductory half-price tier to $4/$20 on Dec 1). Owner research baseline from Dec 1–2 (locally Unverified): default model burn, throughput, and exact account headroom. Neon default high reportedly burns about 32% less per task than Carbon. SWE-sweep reported 39.0% in the provider harness versus 12.8% in Mini-SWE. Never use Hydrogen xhigh for routine work. Owner's Artificial Analysis comparison lists 304M output tokens versus Carbon 205M (+48.3%) and Hydrogen high 110M. [Provider benchmark](https://deepmind.google/models/gemini/)

Use Orchestrator for standard features, fixes, and refactors when available. CLI effort is fixed. In Settings > Models > Orchestrator Settings explicitly verify planner (Neon or Carbon) and executor (account setting Unverified from sandbox). Reserve Claude Opus 5.5 for executive UX/product critique and tie-breakers. Owner's plan baseline is paid non-trial Ultra 5x at $99.99/month with 5-hour rolling and weekly limits; full Ultra catalog access was confirmed by `verify-cross-vendor-live.sh` on `2026-12-03T23:54:24Z`, while live remaining quota is Unverified. November 30 picker removals in the baseline are `gemini-3.8-flash`, `gemini-4-argon`, `gpt-oss-120b`, and `claude-4.6` (Flash and Argon may still be available in Gemini API / AI Studio). [Orchestrator configuration](https://antigravity.google/docs/cli/features)

Owner billing baseline (Unverified on this account): `useG1Credits` defaults false and may disappear on serialization. Confirm overages are OFF in `/config` and Account Billing. Included $40/month AI Studio API credits require an initial prepaid deposit (documented $5, varies by region) and pause at zero prepaid balance. Never activate paid overages as a routing fallback.

## Antigravity operation

Recent CLI releases (verified Dec 4 UTC): `1.5.21` (Dec 1) added `PostToolUse` `overwriteResult` and mouse-enabled `/diff`; `1.5.22` (Dec 2) added `agy usage` (`--json` and `stream-json`); `1.5.23` (Dec 3) added adaptive color schemes, ACP session forking, remote bash in `--remote-agent`, updated `agy plugin validate`, and YAML frontmatter `description`/`summary` support on standalone `AGENTS.md`/`GEMINI.md` files.

Shift+Tab cycles `default`, `accept-edits`, `auto`, and `plan` when available. `auto` uses the terminal sandbox and evaluates external commands. Outside-workspace reads default to allowed since `1.5.14` unless denied. Sandboxing depends on OS support. [Settings](https://antigravity.google/docs/settings)

Use `/grill-me` to clarify, `/plan` to design, and `/goal` for sustained work. `/boost` applies worker, challenger, fixer, and verifier to one problem. `/swarm` suits independent splits and multiplies quota usage. `/teamwork` adds Critic, Challenger, Auditor, and Success Auditor across milestones. `/learn` records lessons. `/rewind` rolls back conversation and workspace edits; `/fork` branches the conversation. Use `/browser`, `/permissions`, `/hooks`, and `/changelog` to inspect tools, policy, and releases.

December 1 terms (rechecked Dec 4 UTC) clarify account isolation (Antigravity penalties do not ban the broader Google account) and permit calling the unmodified Antigravity CLI headlessly or as a subagent. Keep authentication inside the official client. OAuth extraction, raw model proxies, and entitlement pooling are prohibited. [Google Antigravity terms](https://antigravity.google/terms)

Pass an absolute `--add-dir` so headless project customizations load. Use separate `--model` and `--effort` flags. An outer sandbox blocks local ports and writes under `.gemini`. A `SUCCESS` envelope can contain `denied_actions`; inspect it before using `structured_output`. Avoid `--disable-slash-commands` with plan mode. Use `--print-timeout 300s` for Neon high. On personal Ultra use scoped command permissions, `hq-agy` for session-only approved host write mounts via `--settings`, and a `PreToolUse` hook restricting unsandboxed execution strictly to the two approved HQ wrappers. The owner's baseline reserves `unsandboxed(...)` rules for Business/Enterprise.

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

Post-auth status (verified `2026-12-03T23:54:24Z`): `verify-cross-vendor-live.sh` passed with the full Ultra catalog, both independent cross-vendor audits passing, and zero denied actions from Antigravity. Neon high remains the default Antigravity independent auditor.
