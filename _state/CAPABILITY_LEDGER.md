---
last_verified_utc: "2026-12-13T18:45:00Z"
max_age_hours: 96
---
# Capability ledger

Refreshed December 13 UTC (`2026-12-13T18:45:00Z`) from live host probes and vendor release notes. Recheck every 96 hours and before using any unlisted capability. API prices are per million input/output tokens in USD and do not measure subscription quota directly.

## Local runtime

WSL2 Ubuntu 22.04.5 runs as root with home `/root`. Live host probes on December 13 UTC (`2026-12-13T18:45:00Z`) returned `agy 1.5.30` (auto-updated `1.5.27 -> 1.5.29 -> 1.5.30` on Dec 13) and `codex-cli 0.177.4` (upgraded in-place from `0.174.0` in NVM `v24.20.0` using Node `v24.20.0`, `NPM_CONFIG_CACHE=/root/.cache/ai-shared/npm`, and `--include=optional`, installing nested `@openai/codex-linux-x64@0.177.4-linux-x64`; `/root/research-os/.local/codex-native`, `/root/bin/codex`, `hq-lane --codex`, and `/root/bin/codex-legacy` all resolve cleanly to `codex-cli 0.177.4`). Live Codex `0.177.4` help confirms `--sandbox`, `--worktree`, `--output-schema`, `-o`, `--ephemeral`, `--cloud` on `exec`, plus `doctor` and `sandbox`. Live `agy` on `1.5.28+` confirms `--sandbox`, `--add-dir`, `--settings` (transient session-only settings), separate `--model`/`--effort`, `--output-format`, `--json-schema`, `--print-timeout`, `agy usage` (`--json`, `--output-format stream-json`), and `agy login`/`logout`.

Live host `agy models` on `2026-12-13T18:37:00Z` confirmed full 20-entry Ultra catalog availability: `gemini-4-neon-{low,medium,high,xhigh}`, `gemini-4-carbon-{low,medium,high}`, `gemini-4-hydrogen-{low,medium,high,xhigh}`, `gemini-pro-orchestrator{,-neon,-argon}`, `claude-opus-5-5-{low,medium,high}`, and `claude-sonnet-5-5-{low,medium,high}`. Live host `agy usage --json` on `2026-12-13T18:37:00Z` reported:
- **Gemini Models:** 58% weekly remaining (`58.3%`, resets `2026-12-15T20:49:25Z`), 99% 5-hour remaining (`99.0%`, resets `2026-12-13T23:35:40Z`).
- **Claude and GPT models:** 52% weekly remaining (`51.5%`, resets `2026-12-17T05:02:40Z`), 100% 5-hour remaining.

Running `agy models` or `agy usage --json` directly from inside an outer Antigravity sandbox still fails with `open /root/.gemini/antigravity-cli/installation_id: read-only file system`, confirming the sandbox boundary blocks `.gemini` writes and local server startup.

Recent Codex CLI releases (verified Dec 13 UTC against official changelog):
- `0.177.4` (Dec 12, 2026; live local version): post-launch stability patch (`rust-v0.177.3...rust-v0.177.4`).
- `0.177.3` (Dec 11, 2026): makes `GPT-6.3 Astra` (`gpt-6.3-astra`) the default model in the bundled catalog, expands Bedrock & Vertex AI availability, and hides unsupported Persistent/Fast options on Bedrock/Vertex.
- `0.177.0` (Dec 11, 2026): `/plugins` Cloud search with autocomplete, seamless switching between active conversations, side chats, and Command Center tasks preserving state, and expanded Vim mode bindings (`3w`, `2dd`, `P`, `X`, `S`).
- `0.176.1` (Dec 11, 2026): backend synchronization and stability fixes.
- `0.175.0` (Dec 9, 2026): adds `codex exec --cloud` for scripted/CI Cloud runs, removes legacy `codex cloud`/`codex apply`, expands `/diff` across full Git worktrees, adds `tui.max_conversation_width`, provider rate limits in `/status`, and plugin `hooks` in `plugin.json`.
- `0.174.0` (Dec 4, 2026): native Codex Cloud CLI sessions (`codex --cloud`, `codex resume --cloud`, `--env`), dockable TUI workspace (`features.tui_workspace`), side-by-side `/diff`, tabbed `/status`, stricter symlink/junction sandbox enforcement, cryptographically verified remote plugin archives, and `ripgrep 16.0.0`. [Release notes](https://developers.openai.com/codex/changelog/) · [GitHub releases](https://github.com/openai/codex/releases)

## Google models and account baseline

| Model | Context and effort | API input/output | Routing |
|---|---|---|---|
| gemini-4-carbon | 1M context, 64K default / 1M long decode; low, medium (default), high | $4/$20 (effective Dec 1) | Architecture, security reasoning, multimodal precision |
| gemini-4-neon | 1M; low, medium, high (default), xhigh | $3/$15 | Frontier builds and independent audits |
| gemini-4-hydrogen | 1M; low, medium, high (default), xhigh | $1.50/$7.50 | Fast execution, roughly 173 tokens/s |

Published Gemini 4 standard pricing and 1M context windows verified Dec 4 UTC (discounted context cache reads also apply; Carbon moved from its introductory half-price tier to $4/$20 on Dec 1). Owner research baseline from Dec 1–2 (locally Unverified): default model burn and throughput. Neon default high reportedly burns about 32% less per task than Carbon. Never use Hydrogen xhigh for routine work. [Provider benchmark](https://deepmind.google/models/gemini/)

Use Orchestrator for standard features, fixes, and refactors when available. CLI effort is fixed. Reserve Claude Opus 5.5 for executive UX/product critique, final full audits, and tie-breakers. Owner's plan baseline is paid non-trial Ultra 5x at $99.99/month with 5-hour rolling and weekly limits (full Ultra catalog and live headroom verified `2026-12-13T18:37:00Z`). November 30 picker removals in the baseline are `gemini-3.8-flash`, `gemini-4-argon`, `gpt-oss-120b`, and `claude-4.6`. [Orchestrator configuration](https://antigravity.google/docs/cli/features)

Owner billing baseline (Unverified on this account): `useG1Credits` defaults false and may disappear on serialization. Confirm overages are OFF in `/config` and Account Billing. Included $40/month AI Studio API credits require an initial prepaid deposit (documented $5, varies by region) and pause at zero prepaid balance. Never activate paid overages as a routing fallback.

## Antigravity operation

Recent CLI releases (verified Dec 13 UTC from live `agy changelog`):
- `1.5.24`–`1.5.27` (Dec 2026): workspace protections security fix enforcing `.env`/`.git`/`.vscode`/`~/.gemini`/`settings.json` boundaries and `force_ask` across non-strict modes (`1.5.24`); `AGY_CLI_GRAPHICS=kitty` & Remote Control OAuth fixes (`1.5.25`); HTTP MCP in `agy acp` & `/credentials` (`1.5.26`); native multimodal audio/video/PDF in `agy acp`, local CLI server hardening, `PreToolUse` hook fix, and atomic file-backed OAuth storage (`1.5.27`).
- `1.5.28` (Dec 10, 2026): top-level `agy login` (`--no-browser`, `--status`) and `agy logout`, opt-in `usageIndicators` (`context`, `quota`, `reset`), OSC 9;4 progress (`AGY_CLI_OSC94`), dynamic Orchestrator catalog resolution, `/swarm board` in `--remote-agent`, per-turn `agy acp` forking, `/codesearch` removed, default `GOMAXPROCS` cap at `4`, and `force_ask` restricted strictly to one-time confirmation.
- `1.5.29` (Dec 11, 2026): `f:`/`-f:` file-path filters in `/diff` search, `c` prompt-copy shortcut in transcript mode, inline Markdown rendering for local HTML `<agent-embed>` widgets, `additionalAllowedUnauthenticatedHTTPHosts` for plugin auth, `mcp_config.json` written `0600`, `--json-schema` external `$ref`/`$schema` block, symlink-hardened `deny`/`ask` matching, `write_file` fail-closed stat errors, and OAuth/Remote Control race fixes.
- `1.5.30` (Dec 12, 2026; live local version): bundled Python runtime fallback for official first-party local MCP servers when no usable `python3` is on `PATH`, rounded `%` context divider (`ctx 42%`) aligned with auto-compaction ceiling, POSIX shell prefix-allow hardening requiring exact match when execution-hijacking env vars (`PATH`, `HOME`, `LD_*`, `NODE_OPTIONS`, `PYTHONPATH`, `GIT_CONFIG*`, etc.) are set, `execute_url` enterprise browser MCP enforcement, `PreToolUse` hooks exiting `0` without `decision` defaulting to `"allow"` (explicit deny/org hooks stay fail-closed), `agy acp` `settings.json` permission fix, leading `~` expansion in customization JSONs, and built-in skills excluded from the 20K user customization budget.

Shift+Tab cycles `default`, `accept-edits`, `auto`, and `plan` when available. `auto` uses the terminal sandbox and evaluates external commands. Outside-workspace reads default to allowed since `1.5.14` unless denied. Sandboxing depends on OS support. [Settings](https://antigravity.google/docs/settings)

Use `/grill-me` to clarify, `/plan` to design, and `/goal` for sustained work. `/boost` applies worker, challenger, fixer, and verifier to one problem. `/swarm` suits independent splits and multiplies quota usage. `/teamwork` adds Critic, Challenger, Auditor, and Success Auditor across milestones. `/learn` records lessons. `/rewind` rolls back conversation and workspace edits; `/fork` branches the conversation. Use `/browser`, `/permissions`, `/hooks`, and `/changelog` to inspect tools, policy, and releases.

December 1 terms (rechecked Dec 4 UTC) clarify account isolation (Antigravity penalties do not ban the broader Google account) and permit calling the unmodified Antigravity CLI headlessly or as a subagent. Keep authentication inside the official client. OAuth extraction, raw model proxies, and entitlement pooling are prohibited. [Google Antigravity terms](https://antigravity.google/terms)

Pass an absolute `--add-dir` so headless project customizations load. Use separate `--model` and `--effort` flags. An outer sandbox blocks local ports and writes under `.gemini`. A `SUCCESS` envelope can contain `denied_actions`; inspect it before using `structured_output`. Avoid `--disable-slash-commands` with plan mode. Use `--print-timeout 300s` for Neon high. On `1.5.24+`, built-in file tools enforce hardcoded system protection boundaries on `~/.gemini/antigravity-cli/settings.json` and honor `force_ask` across non-strict modes.

Rules need `snake_case` frontmatter and must stay below 24 KB. Discovery scans one level and stops at a Git boundary. Manifest entries contain absolute directory paths; `inherits` points to a manifest. Hook groups have names; read event `cwd`/`workspacePaths` instead of assuming process `cwd`. `PreToolUse` must return an explicit decision. `Stop` requests further work with `continue` and `reason`. [Hook formats](https://antigravity.google/docs/build-plugins)

## OpenAI operation

Owner Work pool baseline $500/month (live balance and headroom Unverified).

Published OpenAI flagship & Codex model specs (verified Dec 13 UTC):
- **`gpt-6.3-astra` (`GPT-6.3 Astra`, released Dec 2026):** Flagship reasoning, coding, visual design, and agentic research model; default in Codex CLI `0.177.3+` bundled catalog, also available via Responses/Chat Completions API, Amazon Bedrock, and Google Vertex AI. Context window: 1.05M total (922K max input / 128K max output). API pricing: `$8/$40` per 1M input/output (`$0.40` cached input, `$10` 30-min cache writes) up to 272K input; full-request long-context tier above 272K input is `$16/$60` (`$0.80` cached input, `$20` cache writes). Supports fixed reasoning efforts `low`/`medium`/`high` (default)/`xhigh`/`max` (`none` returns HTTP 400), Fast mode (no Ultrafast), **Persistent mode** (omit reasoning effort for autonomous runs up to 24h), native text/image/audio input, and `video_read` in Responses API. **Local account access:** `Unverified` on this Work pool until explicitly tested; HQ defaults remain explicitly pinned to `gpt-6.2-sol` / `gpt-6.2-astra` per `ADR-0015`. [GPT-6.3 Astra model docs](https://developers.openai.com/api/docs/models/gpt-6.3-astra) · [Pricing](https://developers.openai.com/api/docs/pricing)
- **`gpt-6.2-sol` & `gpt-6.2-astra` (active HQ pinned defaults):** Sol uses 500K Codex context in the baseline, Astra 272K; published API windows are 1.05M with 922K input and 128K output (rechecked Dec 4 UTC). Sol API pricing is `$2/$10` (`$0.10` cached input), Astra `$8/$40` (`$0.40` cached input). The full-request cliff above 272K input doubles input and multiplies output by 1.5. Use `low`/`medium`/`high`/`xhigh` for these wrappers; avoid `none`/`minimal`. Codex `0.172.0` defaulted unset Sol to `low` in the supplied baseline; `/root/.codex_clean/config.toml` remains explicitly pinned to `model = "gpt-6.2-sol"` and `model_reasoning_effort = "medium"`. On Dec 2, Codex began phasing out `GPT-5.6 Sol` and `GPT-5.6 Terra` from the model picker. Start a fresh Astra thread for audits, invariants, and cross-service defects; avoid switching a long Sol thread to Astra. [GPT-6.2 Astra model docs](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

Use `codex exec` for headless work (`codex exec --cloud` for scripted Cloud runs on `0.175.0+`; legacy `codex cloud` and `codex apply` were removed in `0.175.0`). The owner baseline dates removal of `codex mcp-server` to `0.154.0`; the local CLI lists no such command. `exec --remote` connects to a user-hosted app server. Double Esc rewinds chat only; use `--worktree` or `/worktree` for risky changes. `--trust` persists project trust; restrict to HQ. Place root TOML keys before tables. The default project document budget is 32 KiB; this profile sets `65536` bytes.

## Disk and browser

For owner-directed compaction: `sudo fstrim -av`, then `wsl --shutdown` from Windows, then `wsl --manage Ubuntu-22.04 --compact` on supported WSL (baseline 3.0.1+). The alternate `diskpart` procedure attaches the correct stopped VHDX read-only before `compact vdisk`. Never use `--set-sparse true`. Keep headless Chromium in the unified WSL cache. Pass Chrome flags with `--chrome-arg`. Chrome 136+ requires a separate user-data directory for remote debugging. Use `C:\Temp\chrome-agent-debug` with `--browser-url=http://127.0.0.1:9222` on demand; `--autoConnect` does not bridge WSL and Windows. [Chrome debugging behavior](https://developer.chrome.com/blog/remote-debugging-port)

## Routing decisions

1. Resolve ambiguity in plan mode and approve `SPEC.md`. Identify domain, expected context, isolation, visual evidence, and cost of failure.
2. Read current picker and quota headroom for both vendors. If either auditor is unavailable, queue a choice; never silently substitute a same-vendor audit.
3. Routine bounded fix: choose Sol medium `workspace-write` or available Hydrogen medium `auto` according to quota. Audit with Neon high or Sol medium respectively. For standard multi-step features use configured Orchestrator `auto` if both roles are available.
4. Difficult architecture/multimodal UI: Carbon high `plan` then `auto`, with fresh Astra high audit. For cross-service invariants choose Astra high `workspace-write` with independent Neon high audit. For larger implementation context use Sol medium/high or Neon high and break the audit into independently testable milestones before crossing an auditor's context limit.
5. For user interfaces require isolated Chromium proof. For high verification stakes raise auditor effort and require executable acceptance tests. For budget pressure lower routine lead effort, preserve independent verification, and stage milestones. Record lead vendor, model, effort, mode, verifier, headroom, and the reason in the routing plan.

Live host verification (`2026-12-13T18:45:00Z`): `agy 1.5.30` + `codex-cli 0.177.4`, full Ultra catalog confirmed, Gemini **58% weekly** (`58.3%`, resets `2026-12-15T20:49:25Z`) / **99% 5h** (`99.0%`, resets `2026-12-13T23:35:40Z`), Claude & GPT **52% weekly** (`51.5%`, resets `2026-12-17T05:02:40Z`) / **100% 5h**, disk free `/` 534.2 GiB and `/mnt/c` 52.8 GiB.
