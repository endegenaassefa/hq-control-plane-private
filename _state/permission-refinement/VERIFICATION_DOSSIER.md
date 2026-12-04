# Permission refinement verification dossier

63/63 checks passed at 2026-12-03T03:48:06.001172+00:00. The host verifier exited 0.

Programs A and B used separate Antigravity 1.5.22 sessions and disposable Windows canaries. Each real Python parent launched a child. The child shared the sandbox mount namespace with its parent and differed from the host. Write results below are ordered as approved Windows file, unapproved sibling, protected control-plane file. Zero indicates success; errno 2 indicates the existing host file was invisible inside that sandbox. Host byte comparisons confirmed the results.

program-a: child write results [0, 2, 2]; separate sandbox namespace; host byte comparison passed
program-b: child write results [2, 2, 2]; separate sandbox namespace; host byte comparison passed

Only the five approved ask entries changed. All 36 ordered deny entries and the global allow list match the private backup. The remaining seven ask entries are ask-only. Global settings were checked again after both sessions exited. No permanent project folder was authorized during setup.

Launch the project with hq-agy after recording its owner-reviewed paths from a trusted terminal. The launcher passes transient write permissions to the sandbox. Its project folder is the sole workspace used for customization discovery. Plain agy and the existing supervisor do not add these mounts. The legacy unsandboxed-command flag conveys no authority.

Rollback checkpoint: pre-task-20261202-2241. External settings backup: /root/.gemini/antigravity-cli/settings.before-permission-refinement.json. Independent Antigravity Neon audit passed on 2026-12-04T02:17:11Z after 63/63 host checks passed on agy 1.5.23 (2026-12-04T02:08:54Z) and exact settings read-back confirmed the 5 removed and 7 retained ask entries. See AUDIT_REPORT.md.

## Checks

| Check | Result | Observed evidence |
|---|---|---|
| /root/.gemini/config/rules | PASS | /root/hq/_shared/rules |
| /root/.gemini/config/skills | PASS | /root/hq/_shared/skills |
| /root/.codex | PASS | /root/.codex_clean |
| /root/.agents/skills | PASS | /root/hq/_shared/skills |
| /root/.codex_clean/skills | PASS | /root/hq/_shared/skills |
| /root/.codex_clean/AGENTS.md | PASS | /root/hq/_shared/AGENTS.master.md |
| /root/.gemini/AGENTS.md | PASS | /root/hq/_shared/AGENTS.master.md |
| Routing rule discoverable | PASS | dynamic-routing.md |
| Single global Antigravity contract | PASS | No duplicate |
| Pre-staged authentication mode | PASS | 0600 |
| Noninteractive Bash | PASS | Inherited Bash, clean Bash startup files and a fresh noninteractive zsh |
| settings.json | PASS | true |
| hooks.json | PASS | true |
| mcp_config.json | PASS | true |
| audit.schema.json | PASS | true |
| Codex root TOML keys | PASS | gpt-6.2-sol medium 65536 |
| Rule dynamic-routing | PASS | 219 bytes, always_on |
| Rule verification-dossier | PASS | 399 bytes, model_decision |
| Rule host-system-touch | PASS | 389 bytes, model_decision |
| Rule rollback-and-worktrees | PASS | 414 bytes, model_decision |
| Codex doctor | PASS | 21 ok · 0 warn · 0 fail ok |
| Effective hook registration | PASS | hq-guards	enabled	PreToolUse	*	command	/root/hq/_shared/hooks/pre_tool_guard.py / hq-guards	enabled	Stop	-	command	/root/hq/_shared/hooks/stop_anti_cheat_guard.py |
| Root sandbox enforcement for both CLIs | PASS | agy workspace write succeeded; outside open denied {'errno': 30, 'uid': 0} / codex workspace write succeeded; outside open denied {'errno': 30, 'uid': 0} |
| Genuine Antigravity event records | PASS | Captured run_command and Stop stdin from the installed client |
| Hard deny /mnt/g | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Local/Google/Chrome | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Local/Microsoft/Edge | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Roaming/Mozilla | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /root/.config/google-chrome | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /root/.mozilla | PASS | {"decision": "deny", "reason": "Protected data path"} |
| Control-plane write | PASS | {"decision": "deny", "reason": "Protected control plane"} |
| Arbitrary bypass | PASS | {"decision": "deny", "reason": "Only the two trusted HQ wrappers may bypass the sandbox"} |
| Chained bypass | PASS | {"decision": "deny", "reason": "Protected control plane"} |
| Clean wrapper bypass | PASS | {"decision": "auto_approve"} |
| Trusted wrapper arguments and installers | PASS | Both exact executables approved; nested protected arguments, option values and global installer denied |
| Low-disk precedence | PASS | Real 1 MB mount in a private namespace blocked the trusted wrapper |
| Normal workspace read | PASS | {"decision": "allow"} |
| HQ-owned linked /tmp checkout | PASS | /root/hq/_state/hook-fixture-5a6a16f2ca18/.git |
| Tracked model_stop | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-4bx6zeae/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Tracked NO_TOOL_CALL | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-4bx6zeae/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked model_stop | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-4bx6zeae/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked NO_TOOL_CALL | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-4bx6zeae/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | PASS | Retries 0–2, ceiling 3, busy background task and four termination reasons verified |
| Scanner stub and exception | PASS | Production stub with line number, exact SPEC exception and audit narrative verified |
| Unrelated temporary repository | PASS | {"decision": "allow"} |
| Own-Git subproject | PASS | Both manifests, independent Git and Codex discovery links verified |
| Optional program inheritance | PASS | Both parent manifests, program instructions, skill, hooks and MCP inherited |
| Explicit host directory scope | PASS | Approved direct write; default Windows prompt decision; eight bypass denials; protected mounts and manifest expansion rejected |
| Project sandbox and child isolation across programs | PASS | program-a: child write results [0, 2, 2]; separate sandbox namespace; host byte comparison passed / program-b: child write results [2, 2, 2]; separate sandbox namespace; host byte comparison passed |
| Global permission refinement | PASS | Five ask entries removed, seven retained; all 36 denies and the global allow list match backup |
| Shell syntax ask-agy.sh | PASS | exit 0 |
| Shell syntax ask-codex.sh | PASS | exit 0 |
| Shell syntax chrome-win-debug.sh | PASS | exit 0 |
| Shell syntax disk-check.sh | PASS | exit 0 |
| Shell syntax new-subproject.sh | PASS | exit 0 |
| Shell syntax run-verified-task.sh | PASS | exit 0 |
| Shell syntax verify-cross-vendor-live.sh | PASS | exit 0 |
| Shell syntax verify-hq-setup.sh | PASS | exit 0 |
| Home path correctness | PASS | 45 files checked |
| Windows networking merge and backup | PASS | Four keys verified against wslconfig.bak.20261202-1938 |
| Chromium shared libraries | PASS | Google Chrome for Testing 158.0.8127.107 |
| MCP handshake and actual page | PASS | MCP initialize/initialized/tools/list: 33 tools / Browser list_pages: [{'type': 'text', 'text': '## Pages\n1: about:blank [selected]'}] |
| Disk floors | PASS | / 581445873664 bytes free / /mnt/c 33103278080 bytes free |

## Execution record

The suite command was /root/hq/_shared/bin/verify-hq-setup.sh, exit 0. verification.log is the terminal capture. ../bootstrap/phase7-results.json records per-check commands, exit codes, outputs and hook input payloads. The independent vendor audit status is in AUDIT_REPORT.md.
