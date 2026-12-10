#!/usr/bin/python3
"""Admin Seat SessionStart hook (/root/hq only): snapshot governed files and inject live state."""
import datetime as dt
import json
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, '/root/hq/_shared/hooks')
from admin_common import (
    DECISIONS_LOG,
    DRIFT_ALERTS_LOG,
    WORKSTATION_STATE,
    atomic_write_json,
    compute_governed_hashes,
    compute_ledger_hashes,
    is_admin_seat_event,
    parse_recent_decisions,
    read_only_drift_telemetry,
    session_key,
    snapshot_path,
    split_decision_entries,
)


def handle(event: dict) -> dict:
    if not is_admin_seat_event(event):
        return {}

    gov_hashes = compute_governed_hashes()
    ledger_hashes = compute_ledger_hashes()
    dec_text = DECISIONS_LOG.read_text(encoding='utf-8') if DECISIONS_LOG.is_file() else ''
    dec_entries = split_decision_entries(dec_text)
    import hashlib
    snap = {
        'timestamp_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'cwd': event.get('cwd', '/root/hq'),
        'governed_hashes': gov_hashes,
        'ledger_hashes': ledger_hashes,
        'decisions_count': len(dec_entries),
        'decisions_entries_sha256': [hashlib.sha256(e.encode('utf-8')).hexdigest() for e in dec_entries],
    }
    snap_err = None
    try:
        atomic_write_json(snapshot_path(event), snap, mode=0o600)
    except OSError as err:
        snap_err = str(err)
        try:
            DRIFT_ALERTS_LOG.parent.mkdir(parents=True, exist_ok=True)
            with DRIFT_ALERTS_LOG.open('a', encoding='utf-8') as f:
                f.write(f"{snap['timestamp_utc']} | admin-session-start | session={session_key(event)} | snapshot_write_failed={snap_err}\n")
        except OSError:
            pass

    telemetry = read_only_drift_telemetry()
    ws_text = WORKSTATION_STATE.read_text(encoding='utf-8').strip() if WORKSTATION_STATE.is_file() else '(WORKSTATION_STATE.md missing)'
    recent_adrs = parse_recent_decisions(limit=10)

    lines = [
        '=== HQ ADMIN SEAT (/root/hq) LIVE GOVERNANCE SNAPSHOT ===',
        f"Snapshot UTC: {snap['timestamp_utc']} | Governed files hashed: {len(gov_hashes)}",
        f"Versions: agy={telemetry['agy_version']} | codex={telemetry['codex_version']}",
        f"Disk free (GB): {json.dumps(telemetry['disk_free_gb'])} | Ledger age (h): {telemetry['ledger_age_hours']}",
        f"Repos: {json.dumps(telemetry['repos'])}",
    ]
    alerts = telemetry.get('unresolved_drift_alerts') or []
    if alerts:
        lines.append('UNRESOLVED DRIFT ALERTS:')
        for a in alerts:
            lines.append(f'  - {a}')
    else:
        lines.append('Drift alerts: none')

    lines.append('')
    lines.append('--- WORKSTATION_STATE.md ---')
    lines.append(ws_text[:8000])

    lines.append('')
    if recent_adrs:
        # Keep all 10 newest ADRs intact (48 KB budget; drop oldest first only if exceeded, never truncate newest).
        budget = 48000
        kept: list[str] = []
        used = 0
        for entry in reversed(recent_adrs):
            cost = len(entry) + (2 if kept else 0)
            if kept and used + cost > budget:
                break
            kept.append(entry)
            used += cost
        kept.reverse()
        lines.append(f'--- RECENT DECISIONS ({len(kept)} latest from DECISIONS.md) ---')
        lines.append('\n\n'.join(kept))
    else:
        lines.append('--- RECENT DECISIONS (0 latest from DECISIONS.md) ---')
        lines.append('(no ADR entries recorded yet)')

    lines.append('')
    lines.append(
        'Admin Seat Policy: Default read-only; all writes/interpreters/mutations require explicit approval. '
        'If you modify any governed HQ or control-plane file, update WORKSTATION_STATE.md, append a structured '
        'ADR to DECISIONS.md (Date, Status, Context, Decision, Impact / Rollback), and update ITERATION_LOG.md before stopping.'
    )

    return {
        'injectSteps': [
            {
                'systemMessage': {
                    'systemMessage': '\n'.join(lines),
                }
            }
        ]
    }


if __name__ == '__main__':
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(handle(payload)))
    except Exception as err:
        print(json.dumps({
            'injectSteps': [{
                'systemMessage': {
                    'systemMessage': f'[HQ ADMIN SEAT WARNING] SessionStart governance hook failed: {err}. Verify WORKSTATION_STATE.md and DECISIONS.md manually.'
                }
            }]
        }))
