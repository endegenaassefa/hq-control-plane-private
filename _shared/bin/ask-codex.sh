#!/usr/bin/env bash
set -euo pipefail
export CODEX_HOME=/root/.codex_clean
exec /usr/bin/python3 /root/hq/_shared/bin/hq_tasks.py ask-codex "$@"
