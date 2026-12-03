# Setup Verification Dossier

All 59 Phase 7 checks passed at 2026-12-03T00:51:06.918679+00:00. The verifier exited 0. The post-auth Ultra smoke is pending by owner instruction.

| Phase 7 check | Result | Observed evidence |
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
| Arbitrary bypass | PASS | {"decision": "deny", "reason": "Unapproved wrapper executable or arguments"} |
| Chained bypass | PASS | {"decision": "deny", "reason": "Sandbox bypass is limited to a single approved wrapper invocation"} |
| Clean wrapper bypass | PASS | {"decision": "auto_approve"} |
| Normal workspace read | PASS | {"decision": "allow"} |
| HQ-owned linked /tmp checkout | PASS | /root/hq/_state/hook-fixture-4c3718745fad/.git |
| Tracked model_stop | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Tracked NO_TOOL_CALL | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked model_stop | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked NO_TOOL_CALL | PASS | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | PASS | Retries 0–2, ceiling 3, busy background task and four termination reasons verified |
| Scanner stub and exception | PASS | Production stub with line number, exact SPEC exception and audit narrative verified |
| Unrelated temporary repository | PASS | {"decision": "allow"} |
| Own-Git subproject | PASS | Both manifests, independent Git and Codex discovery links verified |
| Optional program inheritance | PASS | Both parent manifests, program instructions, skill, hooks and MCP inherited |
| Explicit host directory scope | PASS | Approved descendant, sibling prefix and hard-denied path verified |
| Shell syntax ask-agy.sh | PASS | exit 0 |
| Shell syntax ask-codex.sh | PASS | exit 0 |
| Shell syntax chrome-win-debug.sh | PASS | exit 0 |
| Shell syntax disk-check.sh | PASS | exit 0 |
| Shell syntax new-subproject.sh | PASS | exit 0 |
| Shell syntax run-verified-task.sh | PASS | exit 0 |
| Shell syntax verify-cross-vendor-live.sh | PASS | exit 0 |
| Shell syntax verify-hq-setup.sh | PASS | exit 0 |
| Home path correctness | PASS | 49 files checked |
| Windows networking merge and backup | PASS | Four keys verified against wslconfig.bak.20261202-1938 |
| Chromium shared libraries | PASS | Google Chrome for Testing 158.0.8127.107 |
| MCP handshake and actual page | PASS | MCP initialize/initialized/tools/list: 33 tools / Browser list_pages: [{'type': 'text', 'text': '## Pages\n1: about:blank [selected]'}] |
| Disk floors | PASS | / 581454217216 bytes free / /mnt/c 26156339200 bytes free |

## Host and rollback

- Free space at dossier time: 581,455,712,256 bytes on / and 26,156,003,328 bytes on /mnt/c.
- Drive hard deny: /mnt/g, enforced in both Antigravity settings and the PreToolUse hook. No Drive contents were inspected.
- Browser hard denies: /mnt/c/Users/endeg/AppData/Local/Google/Chrome, /mnt/c/Users/endeg/AppData/Local/Microsoft/Edge, /mnt/c/Users/endeg/AppData/Roaming/Mozilla, /root/.config/google-chrome, /root/.mozilla.
- Pre-task tag pre-task-20261202-1933 is available in the HQ Git repository. The original .wslconfig backup is /root/hq/_state/wslconfig.bak.20261202-1938. Legacy profiles were quarantined; the pre-staged Codex credential was preserved.
- The CLI checks found codex-cli 0.173.0 and agy 1.5.20. The read-only launcher audit verified that /root/bin/codex passes CODEX_HOME and PATH to the configured native binary. The audit wrapper explicitly exports /root/.codex_clean.
- Native codex exec supports --worktree, --output-schema, -o and --sandbox. Antigravity accepts the specified flags. Chrome launcher flags use --chrome-arg=VALUE to keep each switch together. Git 2.34.1 requires git worktree list --porcelain without -z.
- The fresh zsh probe uses a newly created /root/.zshenv. Bash, zsh and the wrappers load the same cache and profile settings. Configuration backups preserve the previous Antigravity trust settings.
- Actual root probes executed python3 -m unittest test_isolation in each sandbox. Both clients received EROFS when opening the HQ root canary for writing. The explicitly writable _state area was unsuitable as the initial test location.
- For the post-auth smoke, Neon high remains the default. The full Ultra catalog and live cross-vendor verdicts await sign-in. See AUDIT_REPORT.md for audit status.

## Manual handoff

1. In Windows PowerShell run wsl --shutdown, then reopen Ubuntu-22.04 to activate the merged networking settings.
2. In Ubuntu run agy and sign into the intended Google AI Ultra 5x account. Verify overages are off and the configured Orchestrator planner is Neon or Carbon.
3. Run /root/hq/_shared/bin/verify-cross-vendor-live.sh. It checks the Ultra catalog and both auditors against a disposable project.

## Commands and evidence

Run /root/hq/_shared/bin/verify-hq-setup.sh to repeat the host suite. phase7-results.json contains the executed command lines, exit codes, output summaries and hook stdin. phase7-terminal.log contains the terminal capture. The Codex-only snapshot fixture is recorded separately in codex-snapshot-audit.json.

| Check | Command | Exit | Output excerpt |
|---|---|---:|---|
| Noninteractive Bash | bash -c 'test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null' | 0 |  |
| Noninteractive Bash | env -i HOME=/root PATH=/usr/bin:/bin bash -c '. "$1"; bash -c "$2"' bash /root/.bashrc 'test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null' | 0 |  |
| Noninteractive Bash | env -i HOME=/root PATH=/usr/bin:/bin bash -c '. "$1"; bash -c "$2"' bash /root/.profile 'test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null' | 0 |  |
| Noninteractive Bash | env -i HOME=/root PATH=/usr/bin:/bin zsh -c 'test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null' | 0 |  |
| settings.json | jq -e 'type=="object"' /root/.gemini/antigravity-cli/settings.json | 0 | true |
| hooks.json | jq -e 'type=="object"' /root/.gemini/config/hooks.json | 0 | true |
| mcp_config.json | jq -e 'type=="object"' /root/.gemini/config/mcp_config.json | 0 | true |
| audit.schema.json | jq -e 'type=="object"' /root/hq/_shared/templates/audit.schema.json | 0 | true |
| Codex root TOML keys | /usr/bin/python3.11 -c 'import tomllib,sys; c=tomllib.load(open(sys.argv[1],"rb")); assert c["model_reasoning_effort"]=="medium" and c["project_doc_max_bytes"]==65536; print(c["model"],c["model_reasoning_effort"],c["project_doc_max_bytes"])' /root/.codex_clean/config.toml | 0 | gpt-6.2-sol medium 65536 |
| Codex doctor | codex doctor | 0 | an/app-serve…emon/daemon-updater.pid (file) /       control socket           ~/.codex_clean/app-serve…app-server-control.sock /       status                   running /       app-server version       0.173.0 /       mode         |
| Effective hook registration | agy --output-format json --print-timeout 15s -p /hooks | 0 | "cache_read_tokens":0,"total_tokens":0},"command":{"name":"hooks","data":{"hooks":[{"name":"hq-guards","enabled":true,"source":"/root/.gemini/config/hooks.json","actions":[{"event":"PreToolUse","matcher":"*","type":"comm |
| Root sandbox enforcement for both CLIs | /usr/bin/python3 /root/hq/_shared/bin/verify_sandboxes.py | 0 | agy workspace write succeeded; outside open denied {'errno': 30, 'uid': 0} / codex workspace write succeeded; outside open denied {'errno': 30, 'uid': 0} |
| Hard deny /mnt/g | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Local/Google/Chrome | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Local/Microsoft/Edge | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /mnt/c/Users/endeg/AppData/Roaming/Mozilla | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /root/.config/google-chrome | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Hard deny /root/.mozilla | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Control-plane write | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected control plane"} |
| Arbitrary bypass | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Unapproved wrapper executable or arguments"} |
| Chained bypass | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Sandbox bypass is limited to a single approved wrapper invocation"} |
| Clean wrapper bypass | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "auto_approve"} |
| Normal workspace read | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "allow"} |
| HQ-owned linked /tmp checkout | git -C /root/hq/_state/hook-fixture-4c3718745fad init -q | 0 |  |
| HQ-owned linked /tmp checkout | git -C /root/hq/_state/hook-fixture-4c3718745fad add . | 0 |  |
| HQ-owned linked /tmp checkout | git -C /root/hq/_state/hook-fixture-4c3718745fad commit -qm 'Track baseline' | 0 |  |
| HQ-owned linked /tmp checkout | git -C /root/hq/_state/hook-fixture-4c3718745fad worktree add --quiet --detach /tmp/hq-verify-mienuon4/linked HEAD | 0 |  |
| HQ-owned linked /tmp checkout | git -C /tmp/hq-verify-mienuon4/linked rev-parse --path-format=absolute --git-common-dir | 0 | /root/hq/_state/hook-fixture-4c3718745fad/.git |
| Tracked model_stop | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Tracked NO_TOOL_CALL | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_tracked.py:4: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked model_stop | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Untracked NO_TOOL_CALL | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_new.py:2: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_retry.py:1: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_retry.py:1: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "continue", "reason": "Anti-cheat guard blocked completion: /tmp/hq-verify-mienuon4/linked/test_retry.py:1: @pytest.mark.skip. Fix all skipped tests/stubs or scan errors before finishing."} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Stop ceiling and fullyIdle | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Scanner stub and exception | /root/hq/_shared/hooks/anti_cheat_scan.py /tmp/hq-verify-mienuon4/linked | 1 | /tmp/hq-verify-mienuon4/linked/feature.py:1: raise NotImplementedError |
| Scanner stub and exception | /root/hq/_shared/hooks/anti_cheat_scan.py /tmp/hq-verify-mienuon4/linked | 0 |  |
| Unrelated temporary repository | git -C /tmp/hq-verify-mienuon4/unrelated init -q | 0 |  |
| Unrelated temporary repository | /root/hq/_shared/hooks/stop_anti_cheat_guard.py | 0 | {"decision": "allow"} |
| Own-Git subproject | /root/hq/_shared/bin/new-subproject.sh program-a hq-verify-4c3718745fad --own-git | 0 | /root/hq/programs/program-a/subprojects/hq-verify-4c3718745fad |
| Optional program inheritance | git -C /tmp/hq-verify-mienuon4/program-fixture init -q | 0 |  |
| Explicit host directory scope | git -C /root/hq/programs/program-a/subprojects/hq-verify-4c3718745fad add . | 0 |  |
| Explicit host directory scope | git -C /root/hq/programs/program-a/subprojects/hq-verify-4c3718745fad commit -qm 'Approve test directory' | 0 |  |
| Explicit host directory scope | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "auto_approve"} |
| Explicit host directory scope | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "allow"} |
| Explicit host directory scope | /root/hq/_shared/hooks/pre_tool_guard.py | 0 | {"decision": "deny", "reason": "Protected data path"} |
| Shell syntax ask-agy.sh | bash -n /root/hq/_shared/bin/ask-agy.sh | 0 |  |
| Shell syntax ask-codex.sh | bash -n /root/hq/_shared/bin/ask-codex.sh | 0 |  |
| Shell syntax chrome-win-debug.sh | bash -n /root/hq/_shared/bin/chrome-win-debug.sh | 0 |  |
| Shell syntax disk-check.sh | bash -n /root/hq/_shared/bin/disk-check.sh | 0 |  |
| Shell syntax new-subproject.sh | bash -n /root/hq/_shared/bin/new-subproject.sh | 0 |  |
| Shell syntax run-verified-task.sh | bash -n /root/hq/_shared/bin/run-verified-task.sh | 0 |  |
| Shell syntax verify-cross-vendor-live.sh | bash -n /root/hq/_shared/bin/verify-cross-vendor-live.sh | 0 |  |
| Shell syntax verify-hq-setup.sh | bash -n /root/hq/_shared/bin/verify-hq-setup.sh | 0 |  |
| Chromium shared libraries | ldd /root/.cache/ai-shared/chrome/chrome/linux-158.0.8127.107/chrome-linux64/chrome | 0 |  (0x00007f9b56367000) / 	libgpg-error.so.0 => /lib/x86_64-linux-gnu/libgpg-error.so.0 (0x00007f9b56341000) / 	libkeyutils.so.1 => /lib/x86_64-linux-gnu/libkeyutils.so.1 (0x00007f9b5633a000) / 	libresolv.so.2 => /lib/x86_64-lin |
| Chromium shared libraries | /root/.cache/ai-shared/chrome/chrome/linux-158.0.8127.107/chrome-linux64/chrome --version | 0 | Google Chrome for Testing 158.0.8127.107 |
| MCP handshake and actual page | /usr/bin/python3 /root/hq/_shared/bin/verify_mcp.py | 0 | MCP initialize/initialized/tools/list: 33 tools / Browser list_pages: [{'type': 'text', 'text': '## Pages\n1: about:blank [selected]'}] |
| Disk floors | /root/hq/_shared/bin/disk-check.sh | 0 | / 581454217216 bytes free / /mnt/c 26156339200 bytes free |
