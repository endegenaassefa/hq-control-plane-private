#!/usr/bin/python3
"""Shared governance helpers for the /root/hq Admin Seat lifecycle hooks."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, '/root/hq/_shared/hooks')
from pre_tool_guard import is_immutable_milestone_evidence, protected, within, within_exact

HQ_ROOT = Path('/root/hq')
WS_STATE_DIR = HQ_ROOT / '_state/workstation'
SNAPSHOTS_DIR = WS_STATE_DIR / '.session-snapshots'
WORKSTATION_STATE = WS_STATE_DIR / 'WORKSTATION_STATE.md'
DECISIONS_LOG = WS_STATE_DIR / 'DECISIONS.md'
ITERATION_LOG = WS_STATE_DIR / 'ITERATION_LOG.md'
DRIFT_ALERTS_LOG = WS_STATE_DIR / 'DRIFT_ALERTS.log'
CAPABILITY_LEDGER = HQ_ROOT / '_state/CAPABILITY_LEDGER.md'
LEASE_PATH = Path('/run/hq-admin-build/lease.json')

GIT_BIN = '/usr/bin/git'
PYTHON_BIN = '/usr/bin/python3'
AGY_BIN = '/root/research-os/.bin/agy'
CODEX_BIN = '/root/bin/codex'

ALL_REPOS = (
    '/root/hq',
    '/root/hq/programs/program-a',
    '/root/hq/programs/program-b',
    '/root/hq/workbench',
)

EXTERNAL_GOVERNED_FILES = (
    '/root/bin/agy',
    '/root/bin/codex-legacy',
    '/root/.hq_env',
    '/root/.gemini/config/hooks.json',
    '/root/.gemini/config/mcp_config.json',
    '/root/.gemini/antigravity-cli/settings.json',
    '/root/.codex_clean/config.toml',
    '/root/.codex_clean/AGENTS.md',
    '/root/.gemini/AGENTS.md',
    '/root/.agents/skills',
    '/root/.bashrc',
    '/root/.bash_profile',
    '/root/.bash_login',
    '/root/.profile',
    '/root/.zshenv',
    '/root/.zshrc',
    '/root/.zprofile',
    '/root/.zlogin',
    '/root/.zlogout',
    '/root/.gitconfig',
    '/root/.bash_aliases',
    '/root/.dircolors',
)

SKIP_DIR_NAMES = {'.git', '__pycache__', '.system', 'node_modules', '.session-snapshots', 'backups'}


def is_admin_seat_event(event: dict) -> bool:
    cwd = event.get('cwd') or next(iter(event.get('workspacePaths', [])), None)
    if not cwd or not isinstance(cwd, str) or not os.path.isabs(cwd):
        return False
    return os.path.realpath(cwd) == '/root/hq'


def session_key(event: dict) -> str:
    raw = str(event.get('conversationId') or 'default')
    cleaned = re.sub(r'[^A-Za-z0-9_.-]', '_', raw).strip('._')
    return (cleaned or 'default')[:96]


def snapshot_path(event: dict) -> Path:
    return SNAPSHOTS_DIR / f'{session_key(event)}.json'


def hash_entry(path: Path) -> str | None:
    try:
        st = os.lstat(path)
        mode_s = oct(stat.S_IMODE(st.st_mode))
        if stat.S_ISLNK(st.st_mode):
            return f'{mode_s}:SYMLINK:{os.readlink(path)}'
        if stat.S_ISREG(st.st_mode):
            h = hashlib.sha256()
            with path.open('rb') as f:
                for chunk in iter(lambda: f.read(65536), b''):
                    h.update(chunk)
            return f'{mode_s}:{h.hexdigest()}'
    except OSError:
        return None
    return None


def compute_governed_hashes() -> dict[str, str]:
    """Hash governed HQ code/config/acceptance scripts (content + POSIX mode) and external control-plane files."""
    hashes: dict[str, str] = {}
    hq_targets = [
        HQ_ROOT / 'AGENTS.md',
        HQ_ROOT / '.gitignore',
        HQ_ROOT / '.agents',
        HQ_ROOT / '_shared',
        CAPABILITY_LEDGER,
        *sorted(HQ_ROOT.glob('_state/*/SPEC.md')),
        *sorted(HQ_ROOT.glob('_state/*/*.sh')),
        *sorted(HQ_ROOT.glob('_state/*/*.py')),
    ]
    for target in hq_targets:
        if target.is_symlink() or target.is_file():
            digest = hash_entry(target)
            if digest is not None:
                hashes[str(target)] = digest
        elif target.is_dir():
            for current, dirs, files in os.walk(target, followlinks=False):
                cur_p = Path(current)
                dirs[:] = sorted(
                    d for d in dirs
                    if d not in SKIP_DIR_NAMES and not (cur_p / d).is_symlink()
                )
                for d in sorted(os.listdir(cur_p)):
                    dp = cur_p / d
                    if dp.is_symlink():
                        digest = hash_entry(dp)
                        if digest is not None:
                            hashes[str(dp)] = digest
                for fn in sorted(files):
                    if fn.endswith('.pyc'):
                        continue
                    fp = cur_p / fn
                    digest = hash_entry(fp)
                    if digest is not None:
                        hashes[str(fp)] = digest

    for ext in EXTERNAL_GOVERNED_FILES:
        p = Path(ext)
        if os.path.lexists(p):
            digest = hash_entry(p)
            if digest is not None:
                hashes[ext] = digest
    return hashes


def compute_ledger_hashes() -> dict[str, str]:
    out: dict[str, str] = {}
    for p in (WORKSTATION_STATE, DECISIONS_LOG, ITERATION_LOG):
        out[str(p)] = hash_entry(p) or ''
    return out


def atomic_write_json(path: Path, data: dict, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError(f'Refusing symlink output: {path}')
    with tempfile.NamedTemporaryFile(
        mode='w', dir=path.parent, prefix='.snap-', suffix='.tmp', delete=False, encoding='utf-8'
    ) as tf:
        json.dump(data, tf, indent=2, sort_keys=True)
        tf.write('\n')
        tmp_name = tf.name
    os.chmod(tmp_name, mode)
    os.replace(tmp_name, path)


def valid_active_admin_lease(target_paths: list[str] | None = None, *, allow_no_targets: bool = False) -> bool:
    """Verify /run/hq-admin-build/lease.json against HQ_ADMIN_BUILD_TOKEN.

    Fail closed when target_paths is None or empty unless allow_no_targets=True is passed explicitly
    (reserved solely for non-mutating lifecycle checks such as admin_stop_guard.py).
    """
    token = os.environ.get('HQ_ADMIN_BUILD_TOKEN', '')
    if not token or not LEASE_PATH.is_file() or LEASE_PATH.is_symlink():
        return False
    try:
        st = LEASE_PATH.stat()
        if st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o600:
            return False
        data = json.loads(LEASE_PATH.read_text(encoding='utf-8'))
        if float(data.get('expires_at', 0)) <= time.time():
            return False
        if hashlib.sha256(token.encode('utf-8')).hexdigest() != data.get('token_sha256'):
            return False
        spec_path = data.get('spec_path')
        spec_sha = data.get('spec_sha256')
        if not isinstance(spec_path, str) or not spec_path or not isinstance(spec_sha, str) or not spec_sha:
            return False
        sp_file = Path(spec_path)
        if not sp_file.is_file() or sp_file.is_symlink():
            return False
        if hashlib.sha256(sp_file.read_bytes()).hexdigest() != spec_sha:
            return False
        allowed = data.get('allowed_paths', [])
        denied = data.get('denied_paths', [])
        if not isinstance(allowed, list) or not allowed:
            return False
        if not target_paths:
            return bool(allow_no_targets)
        for p in target_paths:
            if protected(p) or is_immutable_milestone_evidence(p, spec_path):
                return False
            if isinstance(denied, list) and denied and within_exact(p, denied):
                return False
            if not within_exact(p, allowed):
                return False
        return True
    except Exception:
        return False


def split_decision_entries(text: str) -> list[str]:
    lines = text.splitlines()
    entries: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if line.startswith('## '):
            if current is not None:
                entries.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        entries.append(current)
    return ['\n'.join(e).strip() for e in entries if e]


def parse_recent_decisions(limit: int = 10) -> list[str]:
    if not DECISIONS_LOG.is_file():
        return []
    entries = split_decision_entries(DECISIONS_LOG.read_text(encoding='utf-8'))
    return entries[-limit:]


def latest_decision_valid(text: str) -> tuple[bool, str]:
    entries = split_decision_entries(text)
    if not entries:
        return False, 'DECISIONS.md has no ## ADR entries'
    latest = entries[-1]
    required_patterns = (
        ('Date', r'(?im)^-\s*\*\*Date:\*\*\s*\S+'),
        ('Status', r'(?im)^-\s*\*\*Status:\*\*\s*\S+'),
        ('Context', r'(?im)^-\s*\*\*Context:\*\*\s*\S+'),
        ('Decision', r'(?im)^-\s*\*\*Decision:\*\*\s*\S+'),
        ('Impact / Rollback', r'(?im)^-\s*\*\*Impact(?:\s*/\s*Rollback)?:\*\*\s*\S+'),
    )
    missing = [label for label, pat in required_patterns if not re.search(pat, latest)]
    if missing:
        return False, 'Latest DECISIONS.md entry missing fields: ' + ', '.join(missing)
    return True, 'ok'


def _run_ro(argv: list[str], timeout: int = 5) -> str:
    try:
        res = sp.run(argv, capture_output=True, text=True, stdin=sp.DEVNULL, timeout=timeout)
        out = (res.stdout or res.stderr).strip()
        return out.splitlines()[-1] if out else f'(exit {res.returncode})'
    except Exception as err:
        return f'(unavailable: {err})'


def read_only_drift_telemetry() -> dict:
    """Gather read-only workstation telemetry without mutating locks or indexes."""
    agy_ver = _run_ro([AGY_BIN, '--version']) if os.path.exists(AGY_BIN) else '(missing)'
    codex_ver = _run_ro([CODEX_BIN, '--version']) if os.path.exists(CODEX_BIN) else '(missing)'

    root_dev = os.stat('/').st_dev
    disk_root = str(HQ_ROOT) if (os.stat('/root').st_dev == root_dev and os.stat(HQ_ROOT).st_dev != root_dev) else '/'
    disk_free = {
        '/': round(shutil.disk_usage(disk_root).free / (1024 ** 3), 1),
    }
    if os.path.ismount('/mnt/c'):
        disk_free['/mnt/c'] = round(shutil.disk_usage('/mnt/c').free / (1024 ** 3), 1)

    ledger_age_hours: float | None = None
    if CAPABILITY_LEDGER.is_file():
        m = re.search(r'^last_verified_utc:\s*"([^"]+)"$', CAPABILITY_LEDGER.read_text(encoding='utf-8'), re.M)
        if m:
            try:
                ts = dt.datetime.fromisoformat(m.group(1).replace('Z', '+00:00'))
                ledger_age_hours = round((dt.datetime.now(dt.timezone.utc) - ts).total_seconds() / 3600.0, 1)
            except ValueError:
                pass

    repos_status: dict[str, str] = {}
    for repo in ALL_REPOS:
        if not os.path.isdir(repo):
            repos_status[repo] = '(missing)'
            continue
        try:
            res = sp.run(
                [GIT_BIN, '--no-optional-locks', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
                 '-C', repo, 'status', '--short'],
                capture_output=True, text=True, stdin=sp.DEVNULL, timeout=5,
            )
            if res.returncode != 0:
                repos_status[repo] = f'git-error({res.returncode})'
            else:
                dirty = [line for line in res.stdout.splitlines() if line.strip()]
                repos_status[repo] = 'clean' if not dirty else f'dirty ({len(dirty)} item(s))'
        except Exception as err:
            repos_status[repo] = f'error({err})'

    unresolved_alerts: list[str] = []
    if DRIFT_ALERTS_LOG.is_file():
        for line in DRIFT_ALERTS_LOG.read_text(encoding='utf-8').splitlines():
            s = line.strip()
            if s and not s.startswith('#'):
                unresolved_alerts.append(s)

    return {
        'agy_version': agy_ver,
        'codex_version': codex_ver,
        'disk_free_gb': disk_free,
        'ledger_age_hours': ledger_age_hours,
        'repos': repos_status,
        'unresolved_drift_alerts': unresolved_alerts[-10:],
    }
