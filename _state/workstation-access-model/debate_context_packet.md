# Read-Only Host Configuration Snapshot for Neon <-> Carbon Planning Debate

All non-secret configuration files from outside `/root/hq` are mirrored verbatim below so read-only `/root/hq`-scoped debate sessions never need outside-workspace file reads.

## `/root/.gemini/antigravity-cli/settings.json`
```json
{
  "$schema": "https://antigravity.google/schemas/v1/settings.json",
  "allowNonWorkspaceAccess": true,
  "colorScheme": "solarized dark",
  "enableTerminalSandbox": true,
  "model": "Gemini 4 Neon (XHigh)",
  "notifications": true,
  "permissions": {
    "allow": [
      "read_file(/root/hq)",
      "write_file(/root/hq/programs)",
      "write_file(/root/hq/workbench)",
      "write_file(/root/hq/_state)",
      "write_file(/root/.cache/ai-shared)",
      "command(/root/hq/_shared/bin/ask-codex.sh)",
      "command(/root/hq/_shared/bin/run-verified-task.sh)",
      "command(git status)",
      "command(git diff)",
      "command(git log)",
      "command(git add)",
      "command(git commit)",
      "command(git tag)",
      "command(jq)",
      "command(rg)",
      "command(pytest)",
      "command(python3 -m pytest)",
      "command(python3 -m unittest)",
      "command(npm test)",
      "command(npx vitest run)",
      "command(cargo test)",
      "command(go test)",
      "mcp(chrome-devtools-headless)",
      "read_url(localhost)",
      "execute_url(localhost)"
    ],
    "deny": [
      "read_file(/mnt/g)",
      "read_file(/root/legacy_quarantine)",
      "read_file(/root/.ssh)",
      "read_file(/root/.aws)",
      "read_file(/root/.gnupg)",
      "read_file(/root/.codex_clean/auth.json)",
      "read_file(/root/.codex_clean/sessions)",
      "read_file(/root/.codex_clean/history.jsonl)",
      "read_file(/mnt/c/Users/endeg/AppData/Local/Google/Chrome)",
      "read_file(/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge)",
      "read_file(/mnt/c/Users/endeg/AppData/Roaming/Mozilla)",
      "read_file(/root/.config/google-chrome)",
      "read_file(/root/.mozilla)",
      "write_file(/mnt/g)",
      "write_file(/root/legacy_quarantine)",
      "write_file(/root/.ssh)",
      "write_file(/root/.aws)",
      "write_file(/root/.gnupg)",
      "write_file(/root/.codex_clean/auth.json)",
      "write_file(/root/.codex_clean/sessions)",
      "write_file(/root/.codex_clean/history.jsonl)",
      "write_file(/mnt/c/Users/endeg/AppData/Local/Google/Chrome)",
      "write_file(/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge)",
      "write_file(/mnt/c/Users/endeg/AppData/Roaming/Mozilla)",
      "write_file(/root/.config/google-chrome)",
      "write_file(/root/.mozilla)",
      "write_file(/root/.gemini)",
      "write_file(/root/.codex_clean)",
      "write_file(/root/.hq_env)"
    ],
    "ask": [
      "write_file(/root/hq/_shared)",
      "command(sudo)",
      "command(apt)",
      "command(apt-get)",
      "command(cargo install)",
      "command(git push)",
      "command(rm -rf)",
      "command(ollama)",
      "command(huggingface-cli download)",
      "command(hf_transfer)",
      "command(docker pull)",
      "command(docker build)",
      "command(npm install -g)",
      "command(pipx install)"
    ]
  },
  "trustedWorkspaces": [
    "/root/hq/workbench",
    "/root"
  ]
}
```

## `/root/.gemini/config/hooks.json`
```json
{
  "hq-guards": {
    "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "/root/hq/_shared/hooks/pre_tool_guard.py", "timeout": 10}]}],
    "Stop": [{"type": "command", "command": "/root/hq/_shared/hooks/stop_anti_cheat_guard.py", "timeout": 10}]
  }
}
```

## `/root/.codex_clean/config.toml`
```toml
model = "gpt-6.2-sol"
model_reasoning_effort = "medium"
approval_policy = "on-request"
sandbox_mode = "workspace-write"
project_doc_max_bytes = 65536

[features]
reasoning_effort_override = true
goals = true

[mcp_servers.chrome-devtools-headless]
command = "npx"
args = ["-y", "chrome-devtools-mcp@latest", "--executablePath", "/root/.cache/ai-shared/chrome/chrome/linux-158.0.8127.107/chrome-linux64/chrome", "--headless=true", "--isolated=true", "--chrome-arg=--no-sandbox", "--chrome-arg=--disable-setuid-sandbox", "--chrome-arg=--disable-dev-shm-usage"]

[projects."/root/hq"]
trust_level = "trusted"
```

## Live `/root/.config` inventory
Contains sensitive items: `antigravity/credential-user-scope` (mode 600), `gh/hosts.yml` (mode 600), `mozilla/`, `google-chrome-for-testing/`.
Contains ordinary tool configs: `git/`, `flutter/`, `matplotlib/`, `nextjs-nodejs/`, `create-next-app-nodejs/`, `turborepo/`, `vercel-plugin/`, `configstore/`, etc.

## Live `/root/.gemini/antigravity-cli` inventory
Contains `settings.json`, `antigravity-oauth-token`, `brain/`, `conversations/`, `conversation_summaries.db`, `history.jsonl`, `installation_id`, `jetbox_summaries_proto.pb`, `jetski_state.pbtxt`, `bin/`, `builtin/`, `cache/`, `daemon/`, `log/`, `mcp/`, `persistent_terminals/`, `scratch/`, `updater/`.

## Live `/root/.codex_clean` inventory
Contains `config.toml`, `auth.json`, `AGENTS.md -> /root/hq/_shared/AGENTS.master.md`, `skills -> /root/hq/_shared/skills`, `sessions/`, `worktrees/`, `history.jsonl`, `app-server-control/`, `app-server-daemon/`, `state_5.sqlite`, `logs_2.sqlite`, `thread_history_1.sqlite`, `models_cache.json`, `tmp/`, etc.

## Live `PATH` order
`/root/.gemini/antigravity-cli/bin` -> `/root/bin` -> `/root/research-os/.bin` (actual `agy` binary!) -> `/root/.nvm/versions/node/v24.20.0/bin` -> ... -> `/root/hq/_shared/bin`
Note: `/root/bin/codex` is a symlink to `/root/cli-separation/launch.py`.
