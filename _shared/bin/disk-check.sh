#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  --clean-safe)
    find /tmp -mindepth 1 -maxdepth 1 -user "$(id -u)" \( -name 'playwright*' -o -name 'puppeteer*' -o -name 'agy-*' \) -exec rm -rf --one-file-system -- {} +
    du -sh -- /root/.cache/ai-shared/* ;;
  '') ;;
  *) exit 64 ;;
esac
result=0
for disk in / /mnt/c; do
  bytes=$(df -B1 --output=avail -- "$disk" | tail -1)
  printf '%s %s bytes free\n' "$disk" "$bytes"
  (( bytes >= 20000000000 )) || result=1
done
exit "$result"
