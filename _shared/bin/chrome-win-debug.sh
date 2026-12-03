#!/usr/bin/env bash
set -euo pipefail
for chrome in '/mnt/c/Program Files/Google/Chrome/Application/chrome.exe' '/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe'; do
  [[ -x "$chrome" ]] && break
done
[[ -x "$chrome" ]] || { echo 'Windows Chrome executable missing' >&2; exit 1; }
"$chrome" '--user-data-dir=C:\Temp\chrome-agent-debug' --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 about:blank </dev/null >/dev/null 2>&1 &
curl --noproxy '*' --retry 12 --retry-delay 1 --retry-connrefused --max-time 20 -fsS http://127.0.0.1:9222/json/version | jq -e '.Browser and .webSocketDebuggerUrl'
