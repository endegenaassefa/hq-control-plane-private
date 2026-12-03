---
last_verified_utc: "2026-12-02T19:00:00Z"
max_age_hours: 96
---
# Capability ledger

The timestamp is the owner's December 2 baseline. Recheck every 96 hours and before using any unlisted capability. Local probes ran December 2 Eastern. Account entitlements, actual headroom and billing switches require the owner's signed-in account. API prices are per million input/output tokens, in USD. They do not measure subscription quota directly.

## Local runtime

WSL2 Ubuntu 22.04.5 runs as root with home /root. Live version probes returned codex-cli 0.173.0 and agy 1.5.20. Both Codex help commands expose workspace-write, --worktree, --output-schema and -o on exec. Antigravity help exposes --sandbox, --add-dir, separate --model/--effort, --output-format, --json-schema and --print-timeout. The live agy models listing exposed only four Hydrogen effort variants. Confirm Neon, Carbon, Orchestrator and Opus after owner authentication before selecting them.

Codex 0.173.0 shares MCP connections by default and accommodates servers that require initialize first. Supported synchronous command/MCP hooks accept onFailure = "block" so failed PreToolUse checks block execution. This release capability does not automatically install Antigravity hooks in Codex. [Release notes](https://developers.openai.com/codex/changelog/)

## Google models and account baseline

| Model | Context and effort | API input/output | Routing |
|---|---|---|---|
| gemini-4-carbon | 1M context, 64K default / 1M long decode; low, medium (default), high | $4/$20 | Architecture, security reasoning, multimodal precision |
| gemini-4-neon | 1M; low, medium, high (default), xhigh | $3/$15 | Frontier builds and independent audits |
| gemini-4-hydrogen | 1M; low, medium, high (default), xhigh | $1.50/$7.50 | Fast execution, roughly 173 tokens/s |

Owner research baseline for Dec 1–2. Unverified locally: default model burn, throughput and account entitlements. Neon default high reportedly burns about 32% less per task than Carbon. SWE-sweep reported 39.0% in the provider harness versus 12.8% in Mini-SWE. Never use Hydrogen xhigh for routine work. Owner's Artificial Analysis comparison lists 304M output tokens versus Carbon 205M (+48.3%) and Hydrogen high 110M. [Provider benchmark](https://deepmind.google/models/gemini/)

Use Orchestrator for standard features, fixes and refactors when available. CLI effort is fixed. In Settings > Models > Orchestrator Settings explicitly check planner Neon or Carbon and the executor. Reserve Claude Opus 5.5 for executive UX/product critique and tie-breakers. The owner's plan baseline is paid non-trial Ultra 5x at $99.99/month with 5-hour rolling and weekly limits. November 30 picker removals in the baseline are gemini-3.8-flash, gemini-4-argon, gpt-oss-120b and claude-4.6. Flash and Argon may still be available in Gemini API / AI Studio. [Orchestrator configuration](https://antigravity.google/docs/cli/features)

Owner billing baseline, Unverified on this account: useG1Credits defaults false and may disappear on serialization. Check overages OFF in /config and Account Billing. Included $40/month AI Studio API credits require an initial prepaid deposit (documented $5, varies by region) and pause at zero prepaid balance. Never activate paid overages as a routing fallback.

## Antigravity operation

Shift+Tab cycles default, accept-edits, auto and plan when available. Auto uses the terminal sandbox and evaluates external commands. Outside-workspace reads default to allowed since 1.5.14 unless denied. Sandboxing depends on OS support. [Settings](https://antigravity.google/docs/settings)

Use /grill-me to clarify, /plan to design and /goal for sustained work. /boost applies worker, challenger, fixer and verifier to one problem. /swarm suits independent splits and multiplies quota usage. /teamwork adds Critic, Challenger, Auditor and Success Auditor across milestones. /learn records lessons. /rewind rolls back conversation and workspace edits; /fork branches the conversation. Use /browser, /permissions and /hooks to inspect tools and policy.

December 1 terms clause 6 permits calling the unmodified Antigravity CLI headlessly as a subagent. Keep authentication inside the official client. OAuth extraction, raw model proxies and entitlement pooling are prohibited. [Google Antigravity terms](https://antigravity.google/terms)

Pass an absolute --add-dir so headless project customizations load. Use separate model and effort flags. An outer sandbox can block the local port and logging under .gemini. A SUCCESS envelope can contain denied_actions. Inspect it before using structured_output. Avoid --disable-slash-commands with plan mode. Use --print-timeout 300s for Neon high. On personal Ultra use scoped command permissions and a PreToolUse hook for narrowly approved wrapper calls. The owner's baseline reserves unsandboxed(...) rules for Business/Enterprise.

Rules need snake_case frontmatter. Keep files below 24 KB. Discovery scans one level and stops at a Git boundary. Manifest entries contain absolute directory paths; inherits points to a manifest. Hook groups have names; read event cwd/workspacePaths instead of assuming process cwd. PreToolUse must return an explicit decision. Stop requests further work with continue and reason. [Hook formats](https://antigravity.google/docs/build-plugins)

## OpenAI operation

Owner Work pool baseline $500/month, account balance Unverified. Sol uses 500K Codex context in the baseline, Astra 272K; API windows are 1.05M with 922K input and 128K output. Sol costs $2/$10, Astra $8/$40. The full-request cliff above 272K input doubles input and multiplies output by 1.5. Use low/medium/high/xhigh for these wrappers; avoid none/minimal. Codex v0.172.0 defaulted unset Sol to low in the supplied baseline; this profile sets medium. Start a fresh Astra thread for audits, invariants and cross-service defects. Avoid switching a long Sol thread to Astra. [Pricing](https://developers.openai.com/api/docs/pricing) · [Model specification](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

Use codex exec for headless work. The owner baseline dates removal of codex mcp-server to 0.154.0; the local CLI lists no such command. exec --remote connects to a user-hosted app server. Hosted execution uses codex cloud exec. Double Esc rewinds chat only; use --worktree or /worktree for risky changes. --trust persists project trust; restrict to HQ. Place root TOML keys before tables. The default project document budget is 32 KiB; this profile sets 65536 bytes.

## Disk and browser

For owner-directed compaction: sudo fstrim -av, then wsl --shutdown from Windows, then wsl --manage Ubuntu-22.04 --compact on supported WSL (baseline 3.0.1+). The alternate diskpart procedure attaches the correct stopped VHDX read-only before compact vdisk. Never use --set-sparse true. Keep headless Chromium in the unified WSL cache. Pass Chrome flags with --chrome-arg. Chrome 136+ requires a separate user-data directory for remote debugging. Use C:\Temp\chrome-agent-debug with --browser-url=http://127.0.0.1:9222 on demand; --autoConnect does not bridge WSL and Windows. [Chrome debugging behavior](https://developer.chrome.com/blog/remote-debugging-port)

## Routing decisions

1. Resolve ambiguity in plan mode and approve SPEC.md. Identify domain, expected context, isolation, visual evidence and cost of failure.
2. Read current picker and quota headroom for both vendors. If either auditor is unavailable, queue a choice; never silently substitute a same-vendor audit.
3. Routine bounded fix: choose Sol medium workspace-write or available Hydrogen medium auto according to quota. Audit with Neon high or Sol medium respectively. For standard multi-step features use configured Orchestrator auto if both roles are available.
4. Difficult architecture/multimodal UI: Carbon high plan then auto, with fresh Astra high audit. For cross-service invariants choose Astra high workspace-write with independent Neon high audit. For larger implementation context use Sol medium/high or Neon high and break the audit into independently testable milestones before crossing an auditor's context limit.
5. For user interfaces require isolated Chromium proof. For high verification stakes raise auditor effort and require executable acceptance tests. For budget pressure lower routine lead effort, preserve independent verification and stage milestones. Record lead vendor, model, effort, mode, verifier, headroom and the reason in the routing plan.

Post-auth status: the full Ultra 5x catalog awaits verification by verify-cross-vendor-live.sh after Manual Step 2. The pre-auth listing does not change the Neon high audit default.
