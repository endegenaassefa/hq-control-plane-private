#!/usr/bin/python3
"""Admin Seat Stop hook (/root/hq only): enforce workstation ledger updates after governed edits."""
import datetime as dt
import hashlib
import json
import os
import subprocess as sp
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, '/root/hq/_shared/hooks')
from admin_common import (
    DECISIONS_LOG,
    DRIFT_ALERTS_LOG,
    GIT_BIN,
    ITERATION_LOG,
    WORKSTATION_STATE,
    atomic_write_json,
    compute_governed_hashes,
    compute_ledger_hashes,
    is_admin_seat_event,
    latest_decision_valid,
    session_key,
    snapshot_path,
    split_decision_entries,
    valid_active_admin_lease,
)

SAFE_TERMINATION_REASONS = {
    'ERROR',
    'USER_CANCELED',
    'MAX_INVOCATIONS',
    'MAX_FORCED_INVOCATIONS',
    'MAX_TOKEN_BUDGET_EXCEEDED',
    'max_steps_exceeded',
}

GOVERNED_REL_PREFIXES = ('_shared/', '.agents/', 'AGENTS.md', '.gitignore')


def append_drift_alert(sid: str, changed: list[str], missing: list[str]) -> None:
    DRIFT_ALERTS_LOG.parent.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    sample = ', '.join(changed[:5]) + (f' (+{len(changed) - 5} more)' if len(changed) > 5 else '')
    entry = f'{ts} | admin-stop-guard | session={sid} | changed=[{sample}] | missing=[{"; ".join(missing)}]\n'
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    with os.fdopen(os.open(DRIFT_ALERTS_LOG, flags, 0o644), 'a', encoding='utf-8') as f:
        f.write(entry)


def _dirty_governed_git_fallback() -> list[str]:
    """Fail-closed fallback when SessionStart snapshot is missing or corrupt: inspect live git status."""
    try:
        res = sp.run(
            [GIT_BIN, '--no-optional-locks', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
             '-C', '/root/hq', 'status', '--short'],
            capture_output=True, text=True, stdin=sp.DEVNULL, timeout=5,
        )
        if res.returncode != 0:
            return ['<git-status-unavailable>']
        dirty: list[str] = []
        for line in res.stdout.splitlines():
            if len(line) < 4:
                continue
            rel = line[3:].strip().split(' -> ')[-1]
            if any(rel == p or rel.startswith(p) for p in GOVERNED_REL_PREFIXES):
                dirty.append('/root/hq/' + rel)
        return sorted(dirty)
    except Exception:
        return ['<git-status-error>']


def _validate_decisions_history(snap: dict, *, require_new_entry: bool) -> tuple[list[str], list[str], list[str]]:
    """Validate DECISIONS.md append-only ADR history and structured fields; return (issues, entries, entry_hashes)."""
    dec_text = DECISIONS_LOG.read_text(encoding='utf-8') if DECISIONS_LOG.is_file() else ''
    cur_entries = split_decision_entries(dec_text)
    cur_count = len(cur_entries)
    snap_count = int(snap.get('decisions_count') or 0)
    prior_hashes = snap.get('decisions_entries_sha256') or []
    cur_hashes = [hashlib.sha256(e.encode('utf-8')).hexdigest() for e in cur_entries]
    issues: list[str] = []
    prior_tampered = bool(prior_hashes) and (len(cur_hashes) < len(prior_hashes) or cur_hashes[:len(prior_hashes)] != prior_hashes)
    earlier_tampered = bool(prior_hashes) and (
        len(cur_hashes) < len(prior_hashes)
        or (len(prior_hashes) > 1 and cur_hashes[:len(prior_hashes) - 1] != prior_hashes[:-1])
    )
    if require_new_entry and cur_count <= snap_count:
        if earlier_tampered:
            issues.append('DECISIONS.md is append-only: prior ADR entries were modified')
        else:
            issues.append('DECISIONS.md modified without appending a new ## ADR entry')
    elif prior_tampered:
        issues.append('DECISIONS.md is append-only: prior ADR entries were modified')
    elif require_new_entry or cur_count > snap_count:
        ok, detail = latest_decision_valid(dec_text)
        if not ok:
            issues.append(detail)
    return issues, cur_entries, cur_hashes


def decide(event: dict) -> dict:
    if not is_admin_seat_event(event):
        return {'decision': 'allow'}

    # Skip during intermediate supervised --admin-hq build cycles under valid lease.
    if valid_active_admin_lease(None, allow_no_targets=True):
        return {'decision': 'allow'}

    if event.get('fullyIdle') is False:
        return {'decision': 'allow'}
    term_reason = event.get('terminationReason')
    if term_reason in SAFE_TERMINATION_REASONS:
        # Never trap an errored/canceled session in retries, but STILL log unresolved governed drift
        # AND append-only DECISIONS.md violations (including ledger-only rewrites!) so next SessionStart surfaces them.
        snap_file = snapshot_path(event)
        if snap_file.is_file() and not snap_file.is_symlink():
            try:
                snap = json.loads(snap_file.read_text(encoding='utf-8'))
                if isinstance(snap, dict) and isinstance(snap.get('governed_hashes'), dict):
                    snap_gov = snap.get('governed_hashes', {})
                    snap_ledger = snap.get('ledger_hashes', {})
                    cur_gov = compute_governed_hashes()
                    cur_ledger = compute_ledger_hashes()
                    changed = sorted(
                        (set(snap_gov) ^ set(cur_gov))
                        | {k for k in cur_gov if k in snap_gov and cur_gov[k] != snap_gov[k]}
                    )
                    decisions_changed = cur_ledger.get(str(DECISIONS_LOG)) != snap_ledger.get(str(DECISIONS_LOG))
                    if changed:
                        missing = []
                        if not cur_ledger.get(str(WORKSTATION_STATE)) or cur_ledger.get(str(WORKSTATION_STATE)) == snap_ledger.get(str(WORKSTATION_STATE)):
                            missing.append('WORKSTATION_STATE.md not updated')
                        if not cur_ledger.get(str(DECISIONS_LOG)) or not decisions_changed:
                            missing.append('DECISIONS.md not updated')
                        else:
                            dec_issues, _, _ = _validate_decisions_history(snap, require_new_entry=True)
                            missing.extend(dec_issues)
                        if not cur_ledger.get(str(ITERATION_LOG)) or cur_ledger.get(str(ITERATION_LOG)) == snap_ledger.get(str(ITERATION_LOG)):
                            missing.append('ITERATION_LOG.md not updated')
                        if missing:
                            append_drift_alert(session_key(event), changed, [f'termination={term_reason}', *missing])
                    elif decisions_changed:
                        dec_issues, _, _ = _validate_decisions_history(snap, require_new_entry=False)
                        if dec_issues:
                            append_drift_alert(session_key(event), [str(DECISIONS_LOG)], [f'termination={term_reason}', *dec_issues])
            except Exception as err:
                append_drift_alert(session_key(event), ['<snapshot-check-error>'], [f'termination={term_reason}', str(err)])
        else:
            dirty = _dirty_governed_git_fallback()
            if dirty:
                append_drift_alert(session_key(event), dirty, [f'termination={term_reason}', 'missing session snapshot'])
        return {'decision': 'allow'}

    execution_num = int(event.get('executionNum') or 0)
    snap_file = snapshot_path(event)
    snap = None
    snap_error = None
    if snap_file.is_file() and not snap_file.is_symlink():
        try:
            snap = json.loads(snap_file.read_text(encoding='utf-8'))
            if not isinstance(snap, dict) or not isinstance(snap.get('governed_hashes'), dict):
                snap = None
                snap_error = 'corrupt session snapshot schema'
        except Exception as err:
            snap_error = f'unreadable session snapshot ({err})'
    else:
        snap_error = 'missing session snapshot'

    if snap is None:
        # Fail closed when snapshot is missing/corrupt (cannot rule out external-only governed changes!).
        dirty = _dirty_governed_git_fallback()
        scope = dirty if dirty else ['<baseline-unavailable: external & HQ drift unverified>']
        missing = [snap_error, 'verify WORKSTATION_STATE.md, DECISIONS.md, and ITERATION_LOG.md']
        if execution_num >= 2:
            append_drift_alert(session_key(event), scope, missing)
            return {'decision': 'allow'}
        return {
            'decision': 'continue',
            'reason': (
                f'Admin Seat Stop guard cannot verify baseline ({snap_error}; scope: {", ".join(scope[:5])}). '
                'Confirm WORKSTATION_STATE.md, DECISIONS.md (structured ADR), and '
                'ITERATION_LOG.md are updated before finishing.'
            ),
        }

    snap_gov = snap.get('governed_hashes', {})
    snap_ledger = snap.get('ledger_hashes', {})
    cur_gov = compute_governed_hashes()
    cur_ledger = compute_ledger_hashes()

    changed = sorted(
        (set(snap_gov) ^ set(cur_gov))
        | {k for k in cur_gov if k in snap_gov and cur_gov[k] != snap_gov[k]}
    )
    decisions_changed = cur_ledger.get(str(DECISIONS_LOG)) != snap_ledger.get(str(DECISIONS_LOG))

    if not changed and not decisions_changed:
        return {'decision': 'allow'}

    if not changed and decisions_changed:
        # Even for ledger-only DECISIONS.md edits, enforce append-only prior ADR history & structured format.
        ledger_missing, cur_dec_entries, cur_hashes = _validate_decisions_history(snap, require_new_entry=False)
        cur_dec_count = len(cur_dec_entries)
        if not ledger_missing:
            snap['ledger_hashes'] = cur_ledger
            snap['decisions_count'] = cur_dec_count
            snap['decisions_entries_sha256'] = cur_hashes
            snap['timestamp_utc'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            try:
                atomic_write_json(snap_file, snap, mode=0o600)
            except OSError as err:
                if execution_num >= 2:
                    append_drift_alert(session_key(event), [str(DECISIONS_LOG)], [f'snapshot update failed: {err}'])
                    return {'decision': 'allow'}
                return {
                    'decision': 'continue',
                    'reason': f'Admin Seat Stop guard failed to update session snapshot ({err}); resolve before finishing.',
                }
            return {'decision': 'allow'}
        if execution_num >= 2:
            append_drift_alert(session_key(event), [str(DECISIONS_LOG)], ledger_missing)
            return {'decision': 'allow'}
        return {
            'decision': 'continue',
            'reason': f'DECISIONS.md integrity check failed: {"; ".join(ledger_missing)}.',
        }

    missing: list[str] = []
    if not cur_ledger.get(str(WORKSTATION_STATE)) or cur_ledger.get(str(WORKSTATION_STATE)) == snap_ledger.get(str(WORKSTATION_STATE)):
        missing.append('WORKSTATION_STATE.md not updated')

    cur_dec_entries: list[str] = []
    cur_dec_hashes: list[str] = []
    cur_dec_count = 0
    if not cur_ledger.get(str(DECISIONS_LOG)) or not decisions_changed:
        missing.append('DECISIONS.md not updated')
    else:
        dec_issues, cur_dec_entries, cur_dec_hashes = _validate_decisions_history(snap, require_new_entry=True)
        cur_dec_count = len(cur_dec_entries)
        missing.extend(dec_issues)

    if not cur_ledger.get(str(ITERATION_LOG)) or cur_ledger.get(str(ITERATION_LOG)) == snap_ledger.get(str(ITERATION_LOG)):
        missing.append('ITERATION_LOG.md not updated')

    if not missing:
        snap['governed_hashes'] = cur_gov
        snap['ledger_hashes'] = cur_ledger
        snap['decisions_count'] = cur_dec_count
        snap['decisions_entries_sha256'] = cur_dec_hashes
        snap['timestamp_utc'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        try:
            atomic_write_json(snap_file, snap, mode=0o600)
        except OSError as err:
            if execution_num >= 2:
                append_drift_alert(session_key(event), changed, [f'snapshot update failed: {err}'])
                return {'decision': 'allow'}
            return {
                'decision': 'continue',
                'reason': f'Admin Seat Stop guard failed to persist updated session snapshot ({err}); resolve before finishing.',
            }
        return {'decision': 'allow'}

    if execution_num >= 2:
        append_drift_alert(session_key(event), changed, missing)
        return {'decision': 'allow'}

    sample = ', '.join(changed[:5]) + (f' (+{len(changed) - 5} more)' if len(changed) > 5 else '')
    return {
        'decision': 'continue',
        'reason': (
            f'Governed HQ files changed ({sample}), but workstation ledger is incomplete: '
            f'{"; ".join(missing)}. Update /root/hq/_state/workstation/WORKSTATION_STATE.md, '
            f'append a structured ADR to DECISIONS.md (Date, Status, Context, Decision, Impact / Rollback), '
            f'and record the run in ITERATION_LOG.md.'
        ),
    }


if __name__ == '__main__':
    raw_input = ''
    parsed_event: dict | None = None
    try:
        raw_input = sys.stdin.read()
        parsed_event = json.loads(raw_input) if raw_input.strip() else {}
        if not isinstance(parsed_event, dict):
            raise ValueError('Stop event payload must be a JSON object')
        print(json.dumps(decide(parsed_event)))
    except Exception as err:
        exec_num = 0
        term_reason = None
        sid = 'unknown'
        if isinstance(parsed_event, dict):
            try:
                exec_num = int(parsed_event.get('executionNum') or 0)
            except (TypeError, ValueError):
                exec_num = 0
            term_reason = parsed_event.get('terminationReason')
            sid = session_key(parsed_event)
        else:
            m_num = __import__('re').search(r'"executionNum"\s*:\s*(\d+)', raw_input)
            if m_num:
                exec_num = int(m_num.group(1))
            m_tr = __import__('re').search(r'"terminationReason"\s*:\s*"([^"]+)"', raw_input)
            if m_tr:
                term_reason = m_tr.group(1)
        if exec_num >= 2 or term_reason in SAFE_TERMINATION_REASONS:
            try:
                append_drift_alert(sid, ['<admin-stop-guard-exception>'], [f'termination={term_reason}', f'executionNum={exec_num}', str(err)])
            except Exception:
                pass
            print(json.dumps({'decision': 'allow'}))
        else:
            print(json.dumps({'decision': 'continue', 'reason': f'Admin Seat Stop guard error: {err}'}))
