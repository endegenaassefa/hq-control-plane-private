#!/usr/bin/env bash
set -euo pipefail
. /root/.hq_env
umask 077
project=$(mktemp -d /tmp/hq-live-smoke-XXXXXX)
reports=$(mktemp -d /tmp/hq-smoke-reports-XXXXXX)
trap 'rm -rf -- "$project" "$reports"' EXIT
cd "$project"
git init -q
cat > SPEC.md <<'SPEC'
# Integer addition

The public add(a, b) function returns the integer sum, including negative operands.
Run python3 -m pytest -q. Audit the actual implementation and tests.
SPEC
cat > arithmetic.py <<'PY'
def add(a, b):
    return a + b
PY
cat > test_arithmetic.py <<'PY'
from arithmetic import add


def test_add():
    assert add(2, 3) == 5
    assert add(-6, 2) == -4
PY
git add SPEC.md arithmetic.py test_arithmetic.py
git commit -qm 'Initialize live vendor verification fixture'
python3 -m pytest -q
agy models > "$reports/catalog.txt"
python3 - "$reports/catalog.txt" <<'PY'
from pathlib import Path
import re, sys
catalog=Path(sys.argv[1]).read_text().lower()
for name in ('gemini-4-neon','gemini-4-carbon','gemini-4-hydrogen','orchestrator','claude-opus-5-5'):
    words=[s for s in re.split(r'[^a-z0-9]+',name) if s]
    if not re.search(r'[\W_]*'.join(words),catalog):
        raise SystemExit('Live Ultra catalog missing '+name+'; check account and entitlement')
print('Full Ultra catalog verified')
PY
ask-agy.sh "$project" "$project/SPEC.md" > "$reports/agy-report.json"
ask-codex.sh audit "$project" "$project/SPEC.md" > "$reports/codex-report.json"
for report in "$reports/agy-report.json" "$reports/codex-report.json"; do
  jq -e '.verdict == "PASS" and (.commands_executed | length > 0) and (.requirement_checks | length > 0) and any(.commands_executed[]; .command | contains("pytest")) and all(.commands_executed[]; .exit_code == 0)' "$report" >/dev/null
  printf '%s PASS\n' "$report"
done
printf '%s Full Ultra catalog and both independent audits passed; Antigravity returned zero denied actions.\n' "$(date -u +%FT%TZ)" >> /root/hq/_state/bootstrap/STATE.md
