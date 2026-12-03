# HQ bootstrap routing plan

Approved by the owner together with /root/hq/_state/bootstrap/SPEC.md.

| Role | Engine and model | Effort and mode |
|---|---|---|
| Implementation | OpenAI Codex, current Astra High session | High for host permissions, filesystem isolation and verification scripts. Workspace-write for project builds, with the already authorized host setup operations performed by the bootstrap session. |
| Independent verification | Google Antigravity, gemini-4-neon after Ultra sign-in | High, fresh headless session with terminal sandbox and an absolute project directory. |

This is a multi-repository host setup with high consequences from path or permission mistakes. Use serial phases and deterministic host checks. There is no visual UI deliverable. Real browser-process and MCP evidence is required. The spec fits within a fresh thread. No swarm or expanded context is needed.

The ledger was 5.46 hours old when checked. Local agy models returned Hydrogen low, medium, high and xhigh only. Use Hydrogen only for the pre-auth root sandbox probe. Preserve the owner's requested Neon high wrapper default for future authorized accounts. Account quota headroom is unknown. Do not change billing. An unavailable verifier leaves an outstanding audit.

Give the auditor /root/hq/_state/bootstrap/SPEC.md directly. Have it run available real checks and report denied actions and any host-only evidence separately. Save its exact verdict and commands. Run the host verifier from the authorized WSL account. Keep the post-auth live smoke separate. Allow at most two fix-and-reaudit cycles and stop on specification ambiguity.

For the Stop fixture use a linked checkout as described in SPEC.md. This keeps unrelated temporary repositories outside the production hook.

Approved with owner overrides: continue directly in the current Astra High session. Defer live opposite-vendor verification to Manual Step 2, using Neon high. Keep the full Ultra catalog.
