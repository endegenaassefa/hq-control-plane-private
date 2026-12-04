# Control-plane hardening

## Execution record

- `git tag pre-task-20261203-2300 HEAD` exited 0. `git rev-parse pre-task-20261203-2300` exited 0 and returned `5033ae6049c219c5d818b4dc0fddf92dcbf5d623`. Approved spec and plan were already untracked at entry.
- `cmp -s /root/.gemini/config/mcp_config.json /root/.gemini/config/mcp_config.before-hardening.json` exited 0. Backup SHA-256 `28c84d448f916a6a5e350b9bb903eedf99c760177b3a68d045c7db40d63aa95c`.
- `cmp -s /root/.gemini/antigravity-cli/settings.json /root/.gemini/antigravity-cli/settings.before-hardening.json` exited 0. Backup SHA-256 `d23b51537ecf31764b9aca7290d5f9743f39ef95f1d7e447fc6d01cd2bfac63e`.

## Owner-approved settings diff

```diff
--- /root/.gemini/antigravity-cli/settings.before-hardening.json
+++ /root/.gemini/antigravity-cli/settings.json
@@ -62,14 +62,7 @@
       "write_file(/root/.mozilla)",
       "write_file(/root/.gemini)",
       "write_file(/root/.codex_clean)",
-      "write_file(/root/.hq_env)",
-      "command(ollama)",
-      "command(huggingface-cli download)",
-      "command(hf_transfer)",
-      "command(docker pull)",
-      "command(docker build)",
-      "command(npm install -g)",
-      "command(pipx install)"
+      "write_file(/root/.hq_env)"
     ],
     "ask": [
       "write_file(/root/hq/_shared)",
@@ -78,7 +71,14 @@
       "command(apt-get)",
       "command(cargo install)",
       "command(git push)",
-      "command(rm -rf)"
+      "command(rm -rf)",
+      "command(ollama)",
+      "command(huggingface-cli download)",
+      "command(hf_transfer)",
+      "command(docker pull)",
+      "command(docker build)",
+      "command(npm install -g)",
+      "command(pipx install)"
     ]
   },
   "trustedWorkspaces": [
```

## Fixture cleanup

- Removed disposable directory `/root/hq/workbench/hq-hardening-smoke-a-xd2h01rh` including its local tag(s) `pre-task-20261203-2305`.
- Removed disposable directory `/root/hq/workbench/hq-hardening-smoke-b-7tymtuv1` including its local tag(s) `pre-task-20261203-2305`.
- Removed disposable directory `/root/hq/workbench/hq-hardening-timeout-equurg4r` including its local tag(s) `pre-task-20261203-2306, pre-task-20261203-2308, pre-task-20261203-2309`.
- Removed disposable directory `/root/hq/workbench/hq-auto-probe-dw290ofv`.

## Verification evidence

The rollback tag is `pre-task-20261203-2300`. The stored configuration backups predate both live edits. The terminal capture in `agy-auto-probe.log` supplies visual evidence for the mode indicator and approval prompts. The complete commands and outputs for the two supervisors, fixture audits and retests are in `smoke-results.log`. The retained bootstrap `phase7-results.json` contains per-check commands, inputs, exit codes and outputs.

| Approved criterion | Result observed |
| --- | --- |
| 1. Real auto-mode probe | On the final native-policy implementation Auto executed host `pwd` unattended (exit 0) and prompted for host `apt --version`. Saved ask prompted with either hook decision. The fixture-specific deny prevented the marker. The headless flag emitted a fallback warning. The tested hook events carry no active-mode field. |
| 2. Interactive and strict policy | Both policy suites passed. The owner selected native CLI policy. With the explicit protections satisfied, every interactive host request returns allow, including both wrappers. Strict mode alone auto-approves those two wrappers. |
| 3. Tagged launch and supervisor | A real project hook received the strict environment flag. Both live supervisor directions passed. A real timed-out auditor returned 124 and the supervisor exited 1, with the command and reason in both required records. |
| 4. Unborn Git repository | A real open input pipe remained open throughout the scan. The scanner returned 1 within five seconds and identified the fixture stub by file and line. |
| 5. Host verifier | The full suite passed 66/66. Real sandbox child results were `[0, 2, 2]` and `[2, 2, 2]`. Native settings contain 29 deny rules and 14 ask rules after the owner-approved migration. |
| 6. MCP pin | Both server entries specify 1.15.0. An offline npm run exposed 33 tools and returned the selected about:blank page from Chromium. |
| 7. Supervisor runs and cleanup | Both directions exited 0 with PASS audits, nonempty machine-validated evidence and zero reported denied actions. The disposable projects and local tags were removed. No orphan build patches were present. |

| Exact command or command record | Exit | Observed output |
| --- | ---: | --- |
| `agy --version` | 0 | 1.5.23 |
| `_shared/bin/disk-check.sh` | 0 | Root 582840934400 bytes free and /mnt/c 29220929536 bytes free at the post-smoke check |
| `_shared/bin/verify-hq-setup.sh` | 0 | 66/66 PASS |
| `npm_config_offline=true _shared/bin/verify_mcp.py` | 0 | 33 tools. Browser list_pages returned about:blank [selected] |
| `git diff --check` | 0 | No output |
| Interactive and default commands in `agy-auto-probe.log` | Per trial | Terminal excerpts, complete key paths and marker counts |
| Supervisor commands in `smoke-results.log` | 0, 0 | Codex to Antigravity PASS; Antigravity to Codex PASS |
| Failure-case commands in `auditor-timeout.log` | 1, 2 | Expected auditor timeout recorded; invalid timeout bounds rejected |

The 35 GB Windows cleanup is a separate follow-up. This run verified the 20 GB floor.

## Native policy verification

The final host suite passed 66/66. Both supervisor directions ran again after native delegation was installed, each exited 0, each produced a schema-valid PASS and each reported zero denied actions. The native Auto terminal ran host pwd with no input and required approval for apt --version. Both final smoke repositories, their tags and the terminal probe were removed. The full commands and outputs are in smoke-results.log and agy-auto-probe.log.

Latest `_shared/bin/disk-check.sh` exit 0

```text
/ 582830448640 bytes free
/mnt/c 29228490752 bytes free
```

## Independent verdict

Google Antigravity Gemini 4 Neon, high effort, returned **PASS** for all seven criteria on commit `957776f`. The host validated the JSON report against the HQ audit schema. The auditor inspected the rollback diff and executed seven recorded command groups. It verified the saved host-suite and supervisor outputs. Its structured report is in [AUDIT_REPORT.md](AUDIT_REPORT.md).

The first read attempt required a headless approval and produced no verdict. A workspace-scoped review of the intermediate commit was interrupted when the owner selected native delegation. The final review returned a complete report with no critical bugs, spec ambiguities or repair cycles.

Independent invocation (exit 0, SUCCESS, PASS)

```sh
HQ_STRICT_SANDBOX=1 agy --sandbox --mode auto --add-dir /root/hq --model gemini-4-neon --effort high --output-format json --print-timeout 600s --json-schema /root/hq/_shared/templates/audit.schema.json -p 'Read the approved /root/hq/_state/control-plane-hardening/SPEC.md directly. Audit commit 957776f against rollback tag pre-task-20261203-2300. The owner clarified two points in that file: move seven installer rules from deny to ask, and delegate interactive host execution to native CLI policy with allow. Evaluate all seven criteria and the actual source diff. Use only the repository workspace. The host'"'"'s settings diff, numbered criteria, checks and command records are under _state/control-plane-hardening and _state/bootstrap/phase7-results.json. The final smoke records are at the end of smoke-results.log. Use read-only sandbox tools. Independently execute real checks that are applicable here, including actual Git status and checking the evidence against the code. Do not modify files or launch other agents. The full host suite and both supervisor directions already ran twice on the host. Check those saved outputs rather than recursively launching host workflows. Produce your own schema-valid verdict with actual commands, exits, concise evidence and any concrete defects.'
```

`git diff --check pre-task-20261203-2300..957776f -- _shared` exited 0. `git diff --check pre-task-20261203-2300..957776f` exited 2 on original trailing whitespace inside the two captured terminal logs. Their full outputs were retained.

Final disk check (`_shared/bin/disk-check.sh`, exit 0)

```text
/ 582829981696 bytes free
/mnt/c 29228843008 bytes free
```

The host independently received empty output and exit 0 from `git status --porcelain=v1` in /root/hq, /root/hq/workbench, /root/hq/programs/program-a and /root/hq/programs/program-b at the audited commit. All disposable smoke and probe directories were removed. No build patches remained.
