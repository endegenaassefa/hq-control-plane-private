#!/usr/bin/env bash
set -euo pipefail
exec /usr/bin/python3 /root/hq/_shared/bin/hq_tasks.py run-verified-task "$@"
