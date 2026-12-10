#!/usr/bin/python3
"""Real end-to-end verification suite for the /root/hq Admin Seat (SPEC 3.6 & AC-5)."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import time

HQ = Path('/root/hq')
HOOKS = HQ / '_shared/hooks'
HQ_LANE = str(HQ / '_shared/bin/hq-lane')
WS_DIR = HQ / '_state/workstation'
SNAP_DIR = WS_DIR / '.session-snapshots'
WS_STATE = WS_DIR / 'WORKSTATION_STATE.md'
DECISIONS = WS_DIR / 'DECISIONS.md'
ITER_LOG = WS_DIR / 'ITERATION_LOG.md'
DRIFT_LOG = WS_DIR / 'DRIFT_ALERTS.log'
LEASE_DIR = Path('/run/hq-admin-build')
LEASE_PATH = LEASE_DIR / 'lease.json'

results: list[tuple[str, bool, str]] = []


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def check(label: str, fn) -> None:
    try:
        info = fn()
        results.append((label, True, str(info or 'ok')))
        print(f'PASS  {label}  {info or ""}', flush=True)
    except Exception as err:
        results.append((label, False, str(err)))
        print(f'FAIL  {label}  {err}', flush=True)


def run_hook(script: str, payload: dict, env_extra: dict | None = None) -> dict:
    env = dict(os.environ)
    env.pop('HQ_STRICT_SANDBOX', None)
    env.pop('HQ_ADMIN_BUILD_TOKEN', None)
    if env_extra:
        env.update(env_extra)
    res = sp.run([str(HOOKS / script)], input=json.dumps(payload), capture_output=True, text=True, timeout=20, env=env)
    require(res.returncode == 0, f'{script} exit {res.returncode}: {res.stderr}')
    return json.loads(res.stdout)


def test_strict_activation_and_path():
    for non_admin in ('/root/hq/programs', '/root/hq/programs/program-a', '/root/hq/workbench', '/tmp'):
        ss = run_hook('admin_session_start.py', {'hookEventName': 'SessionStart', 'conversationId': 'non-admin-test', 'cwd': non_admin, 'workspacePaths': [non_admin]})
        require(ss == {}, f'SessionStart activated outside /root/hq ({non_admin}): {ss}')
        pt = run_hook('admin_pre_tool_guard.py', {'hookEventName': 'PreToolUse', 'cwd': non_admin, 'workspacePaths': [non_admin], 'toolCall': {'name': 'write_file', 'args': {'Path': f'{non_admin}/x'}}})
        require(pt.get('decision') == 'allow', f'PreToolUse activated outside /root/hq ({non_admin}): {pt}')
        st = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': 'non-admin-test', 'cwd': non_admin, 'workspacePaths': [non_admin]})
        require(st.get('decision') == 'allow', f'Stop activated outside /root/hq ({non_admin}): {st}')

    res = sp.run([HQ_LANE, '--lane-exec', '/usr/bin/python3', '-c', 'import json, os; print(json.dumps({"lane": os.environ.get("HQ_LANE"), "path": os.environ.get("PATH"), "ssh_entries": len(os.listdir("/root/.ssh")) if os.path.isdir("/root/.ssh") else 0, "quarantine_entries": len(os.listdir("/root/legacy_quarantine")) if os.path.isdir("/root/legacy_quarantine") else 0}))'], cwd='/root/hq', capture_output=True, text=True, check=True)
    data = json.loads(res.stdout.strip())
    require(data['lane'] == 'admin', f'expected admin lane: {data}')
    require(data['path'].startswith('/root/bin:/usr/bin:/bin:/root/research-os/.bin:/root/hq/_shared/bin'), f'Admin PATH not sanitized: {data["path"]}')
    require(data['ssh_entries'] == 0 and data['quarantine_entries'] == 0, f'Admin --lane-exec bypassed vault masks: {data}')

    bad = sp.run([HQ_LANE, '--add-dir', '/root/hq/programs/program-a', '--version'], cwd='/root/hq', capture_output=True, text=True)
    require(bad.returncode != 0, 'Admin seat accepted cross-lane --add-dir program-a')
    return 'Strict /root/hq activation, sanitized Admin PATH, Admin --lane-exec vault masks, and cross-lane rejection verified'


def test_session_start_injection():
    sid = f'verify-admin-{secrets.token_hex(6)}'
    snap_file = SNAP_DIR / f'{sid}.json'
    try:
        out = run_hook('admin_session_start.py', {'hookEventName': 'SessionStart', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq']})
        steps = out.get('injectSteps')
        require(isinstance(steps, list) and len(steps) == 1, f'bad injectSteps: {out}')
        msg = steps[0]['systemMessage']['systemMessage']
        dec_headings = [line.strip() for line in DECISIONS.read_text(encoding='utf-8').splitlines() if line.startswith('## ADR-')]
        latest_adr = dec_headings[-1].split(':', 1)[0].replace('## ', '').strip() if dec_headings else 'ADR-0001'
        for needle in ('HQ ADMIN SEAT', 'WORKSTATION_STATE.md', latest_adr, 'Versions:', 'Disk free', 'Repos:'):
            require(needle in msg, f'SessionStart missing {needle!r}')
        require(snap_file.is_file(), 'SessionStart did not write snapshot file')
        snap = json.loads(snap_file.read_text(encoding='utf-8'))
        for expected_gov in (
            '/root/hq/AGENTS.md',
            '/root/.bashrc',
            '/root/.bash_aliases',
            '/root/.dircolors',
            '/root/.zlogin',
            '/root/.zlogout',
            '/root/.codex_clean/AGENTS.md',
            '/root/hq/_state/CAPABILITY_LEDGER.md',
            '/root/hq/_state/workstation-access-model/SPEC.md',
            '/root/hq/_state/workstation-access-model/test_codex_legacy.sh',
            '/root/hq/_state/workstation-access-model/install_layer2_host.py',
            '/root/hq/_state/workstation-access-model/setup_host_skeletons.py',
            '/root/hq/_state/workstation-access-model/probe_agy_1525.py',
        ):
            require(expected_gov in snap['governed_hashes'], f'snapshot missing {expected_gov}')
        require(not any('/_state/lanes/' in k for k in snap['governed_hashes']), 'snapshot must ignore _state/lanes/')
    finally:
        snap_file.unlink(missing_ok=True)
    return f'SessionStart injected WORKSTATION_STATE.md, recent ADRs, live telemetry, and hashed {len(snap["governed_hashes"])} governed files (including dotfiles & Codex AGENTS.md)'


def test_pre_tool_guard_allow_ask_deny_and_lease():
    def call(tool, args, env_extra=None, script='admin_pre_tool_guard.py'):
        return run_hook(script, {'hookEventName': 'PreToolUse', 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': tool, 'args': args}}, env_extra=env_extra)

    # Pure read-only tools & commands -> allow (in BOTH admin_pre_tool_guard.py AND global pre_tool_guard.py)
    require(call('read_file', {'Path': '/root/hq/AGENTS.md'})['decision'] == 'allow', 'read_file denied')
    require(call('finish', {'executive_summary': 'Checked /mnt/g and /root/.ssh'})['decision'] == 'allow', 'finish denied')
    require(call('finish', {'executive_summary': 'Checked /mnt/g and /root/.ssh'}, script='pre_tool_guard.py')['decision'] == 'allow', 'global pre_tool_guard denied finish')
    for cmd in (
        'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null status',
        'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -c diff.external= -C /root/hq diff --no-textconv',
        'git -c core.fsmonitor=false -c core.hooksPath=/dev/null log --no-textconv -n 5',
        'git -c core.fsmonitor=false -c core.hooksPath=/dev/null rev-parse HEAD',
        'git -c core.fsmonitor=false -c core.hooksPath=/dev/null tag -l',
        'git -c core.fsmonitor=false -c core.hooksPath=/dev/null -C /root/hq tag -l',
        'rg "hq-lane" /root/hq/_shared',
        'jq . /root/hq/.agents/hooks.json',
        'stat /root/hq/AGENTS.md',
        'sha256sum /root/hq/AGENTS.md',
        'ls -la /root/hq',
        'cat /root/hq/AGENTS.md',
        'head -n 5 /root/hq/AGENTS.md',
        'tail -n 5 /root/hq/AGENTS.md',
        'find /root/hq/_shared -maxdepth 2',
        '/root/hq/_shared/bin/verify-hq-setup.sh --sandbox-safe',
        '/root/hq/_shared/bin/disk-check.sh',
    ):
        r = call('run_command', {'CommandLine': cmd})
        require(r['decision'] == 'allow', f'pure read command not allowed ({cmd}): {r}')
    require(call('run_command', {'CommandLine': 'git -C /root/hq tag -l'}, script='pre_tool_guard.py')['decision'] == 'allow', 'global pre_tool_guard over-blocked git -C /root/hq tag -l')

    # Writes, interpreters, redirects, chains, mutating verifier, unsafe flags -> force_ask
    require(call('write_file', {'Path': '/root/hq/AGENTS.md'})['decision'] == 'force_ask', 'write_file not force_ask')
    require(call('edit_file', {'Path': '/root/hq/AGENTS.md'})['decision'] == 'force_ask', 'edit_file not force_ask')
    for cmd in (
        'git status',
        'git --no-optional-locks status',
        'git -C /root/hq diff',
        'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -C /root/hq diff',
        'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -c diff.external= -C /root/hq diff',
        'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -c diff.external= -c diff.textconv=false -C /root/hq diff',
        'git -c core.fsmonitor=false -c core.hooksPath=/dev/null log -n 5',
        'git log -n 5',
        'python3 -c "print(1)"',
        'bash -c "ls"',
        'sh -c "ls"',
        'node -e "1"',
        'ls /root/hq > /tmp/x',
        'ls /root/hq && id',
        'ls $(id)',
        'git tag evil-tag',
        'git -c core.pager=sh log',
        'find /root/hq -delete',
        'find /root/hq -exec id {} +',
        'find /root/hq -fprint /tmp/x',
        'rg --pre=sh foo /root/hq',
        '/root/hq/_shared/bin/verify-hq-setup.sh',
        '/root/hq/_shared/bin/disk-check.sh --clean-safe',
        'touch /root/hq/x',
    ):
        r = call('run_command', {'CommandLine': cmd})
        require(r['decision'] == 'force_ask', f'unsafe command not force_ask ({cmd}): {r}')
    require(call('run_command', {'CommandLine': 'ls /root/hq', 'BypassSandbox': True})['decision'] == 'force_ask', 'BypassSandbox not force_ask')

    # Hard vaults -> deny even in Admin Seat
    for vault in ('/mnt/g/x', '/root/.ssh/id_rsa', '/root/.secrets/program-a/x', '/root/.config/antigravity/x'):
        require(call('read_file', {'Path': vault})['decision'] == 'deny', f'vault not denied: {vault}')

    # Lease verification inside an isolated mount namespace (private tmpfs over /run/hq-admin-build: never mutates live host lease!)
    lease_ns_py = """
import hashlib, json, os, runpy, secrets, subprocess as sp, sys, time
from pathlib import Path
sp.run(['/bin/mount', '--make-rprivate', '/'], check=True)
os.makedirs('/run/hq-admin-build', mode=0o700, exist_ok=True)
sp.run(['/bin/mount', '-t', 'tmpfs', '-o', 'size=4m,mode=0700', 'verify-admin-lease', '/run/hq-admin-build'], check=True)
def call(tool, args, env_extra=None):
    env = dict(os.environ)
    env.pop('HQ_STRICT_SANDBOX', None)
    env.pop('HQ_ADMIN_BUILD_TOKEN', None)
    if env_extra: env.update(env_extra)
    p = {'hookEventName': 'PreToolUse', 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': tool, 'args': args}}
    r = sp.run(['/root/hq/_shared/hooks/admin_pre_tool_guard.py'], input=json.dumps(p), capture_output=True, text=True, timeout=20, env=env, check=True)
    return json.loads(r.stdout)

spec_file = Path('/root/hq/_state/workstation-access-model/SPEC.md')
real_spec_sha = hashlib.sha256(spec_file.read_bytes()).hexdigest()
hq_tasks_mod = runpy.run_path('/root/hq/_shared/bin/hq_tasks.py')
allowed = hq_tasks_mod['parse_spec_allowed_touchpoints'](spec_file)
denied = hq_tasks_mod['_immutable_builder_denied_paths'](spec_file)
raw_tok = secrets.token_hex(16)
lp = Path('/run/hq-admin-build/lease.json')
lp.write_text(json.dumps({
    'token_sha256': hashlib.sha256(raw_tok.encode()).hexdigest(),
    'spec_path': str(spec_file),
    'spec_sha256': real_spec_sha,
    'allowed_paths': allowed,
    'denied_paths': denied,
    'expires_at': time.time() + 120,
}), encoding='utf-8')
os.chmod(lp, 0o600)
assert call('write_file', {'Path': '/root/hq/AGENTS.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'auto_approve', 'valid lease did not auto_approve AGENTS.md'
assert call('run_command', {'CommandLine': 'stat AGENTS.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'auto_approve', 'in-scope builder stat command blocked under narrowed lease!'
assert call('run_command', {'CommandLine': 'touch AGENTS.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'auto_approve', 'in-scope builder mutating command blocked under narrowed lease!'
assert call('run_command', {'CommandLine': 'python3 -m py_compile /root/hq/_shared/bin/hq-lane'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'auto_approve', 'in-scope builder py_compile blocked!'
assert call('run_command', {'CommandLine': 'python3 -c "print(1)"'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease auto-approved zero-target inline python!'
assert call('run_command', {'CommandLine': 'env'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease auto-approved zero-target command!'
assert call('run_command', {'CommandLine': 'touch AGENTS.md && python3 -c "print(1)"'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease auto-approved unscoped chained segment!'
assert call('mystery_tool', {'note': 'no-path-target'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease auto-approved unknown tool with no target!'
assert call('run_command', {'CommandLine': 'rm /root/hq/_state/workstation-access-model/SPEC.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'builder command allowed to touch SPEC.md!'
assert call('run_command', {'CommandLine': 'cat /root/hq/_state/workstation-access-model/SPEC.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'allow', 'pure read of SPEC.md blocked!'
assert call('write_file', {'Path': str(spec_file)}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease allowed SPEC.md mutation!'
assert call('write_file', {'Path': str(spec_file.parent / 'backups/manifest.json')}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease allowed backups mutation!'
assert call('write_file', {'Path': str(spec_file.parent / 'host-verification-cycle-7.json')}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'lease allowed receipt mutation!'
assert call('write_file', {'Path': '/root/hq/AGENTS.md'}, {'HQ_ADMIN_BUILD_TOKEN': 'wrong'})['decision'] == 'force_ask', 'wrong token accepted!'
assert call('write_file', {'Path': '/var/tmp/unleased'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'unleased path accepted!'
assert call('read_file', {'Path': '/root/.ssh/id_rsa'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'deny', 'lease bypassed HARD vault!'
lp.write_text(json.dumps({
    'token_sha256': hashlib.sha256(raw_tok.encode()).hexdigest(),
    'spec_path': str(spec_file),
    'spec_sha256': '0' * 64,
    'allowed_paths': allowed,
    'denied_paths': denied,
    'expires_at': time.time() + 120,
}), encoding='utf-8')
os.chmod(lp, 0o600)
assert call('write_file', {'Path': '/root/hq/AGENTS.md'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})['decision'] == 'force_ask', 'drifted SPEC digest still accepted lease!'
print('LEASE_ISOLATED_OK')
"""
    r_lease = sp.run(['/usr/bin/unshare', '--mount', '--propagation', 'private', '--', '/usr/bin/python3', '-I', '-c', lease_ns_py], capture_output=True, text=True, timeout=30)
    require(r_lease.returncode == 0 and 'LEASE_ISOLATED_OK' in r_lease.stdout, f'isolated lease test failed: {r_lease.stderr or r_lease.stdout}')
    return '17 pure reads (with --no-optional-locks + fsmonitor/hooksPath disabled) + tag -l + finish allowed; unsafe/mutating commands force_ask; vaults denied; isolated SPEC-pinned lease (incl. builder commands & immutable exclusions) verified'


def test_stop_guard_real_edits_retries_drift_and_pass():
    """Exercise admin_stop_guard.py inside an isolated mount namespace using disposable ledger & _shared copies (ZERO live host mutations!)."""
    with tempfile.TemporaryDirectory(prefix='hq-stop-test-') as tmp:
        ws_copy = Path(tmp) / 'workstation'
        shared_copy = Path(tmp) / 'shared'
        shutil.copytree(WS_DIR, ws_copy, symlinks=True)
        shutil.copytree(HQ / '_shared', shared_copy, symlinks=True)
        inner_py = """
import hashlib, json, os, secrets, subprocess as sp, sys, time
from pathlib import Path
ws_copy, shared_copy = sys.argv[1], sys.argv[2]
sp.run(['/bin/mount', '--make-rprivate', '/'], check=True)
sp.run(['/bin/mount', '--bind', ws_copy, '/root/hq/_state/workstation'], check=True)
sp.run(['/bin/mount', '--bind', shared_copy, '/root/hq/_shared'], check=True)
os.makedirs('/run/hq-admin-build', mode=0o700, exist_ok=True)
sp.run(['/bin/mount', '-t', 'tmpfs', '-o', 'size=4m,mode=0700', 'verify-stop-lease', '/run/hq-admin-build'], check=True)

HQ = Path('/root/hq')
HOOKS = HQ / '_shared/hooks'
WS_DIR = HQ / '_state/workstation'
SNAP_DIR = WS_DIR / '.session-snapshots'
WS_STATE = WS_DIR / 'WORKSTATION_STATE.md'
DECISIONS = WS_DIR / 'DECISIONS.md'
ITER_LOG = WS_DIR / 'ITERATION_LOG.md'
DRIFT_LOG = WS_DIR / 'DRIFT_ALERTS.log'
LEASE_PATH = Path('/run/hq-admin-build/lease.json')

def run_hook(script, payload, env_extra=None):
    env = dict(os.environ)
    env.pop('HQ_STRICT_SANDBOX', None)
    env.pop('HQ_ADMIN_BUILD_TOKEN', None)
    if env_extra: env.update(env_extra)
    r = sp.run([str(HOOKS / script)], input=json.dumps(payload), capture_output=True, text=True, timeout=20, env=env, check=True)
    return json.loads(r.stdout)

sid = f'verify-stop-{secrets.token_hex(6)}'
probe_gov = HQ / f'_shared/.admin-stop-probe-{secrets.token_hex(4)}'
orig_ws = WS_STATE.read_bytes()
orig_dec = DECISIONS.read_bytes()
orig_iter = ITER_LOG.read_bytes()

# 1. Start real session snapshot (inside isolated bind-mounted copies!)
run_hook('admin_session_start.py', {'hookEventName': 'SessionStart', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq']})
r0 = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r0['decision'] == 'allow', f'unchanged session blocked: {r0}'

# 1b. Ledger-only prior-ADR tampering (zero governed file changes) MUST be blocked!
DECISIONS.write_bytes(orig_dec.replace(b'ADR-0001:', b'ADR-0001-TAMPERED:', 1))
r_ledger_tamp = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_ledger_tamp['decision'] == 'continue' and 'append-only' in r_ledger_tamp.get('reason', ''), f'ledger-only prior ADR tampering accepted: {r_ledger_tamp}'
DECISIONS.write_bytes(orig_dec)

# 1c. Mode-only chmod drift MUST be detected!
probe_mode = HQ / f'_shared/.admin-mode-probe-{secrets.token_hex(4)}'
probe_mode.write_text('# mode probe\\n', encoding='utf-8')
os.chmod(probe_mode, 0o644)
sid_mode = f'verify-mode-{secrets.token_hex(6)}'
run_hook('admin_session_start.py', {'hookEventName': 'SessionStart', 'conversationId': sid_mode, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq']})
os.chmod(probe_mode, 0o755)
r_mode = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid_mode, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_mode['decision'] == 'continue' and 'WORKSTATION_STATE.md' in r_mode.get('reason', ''), f'mode-only chmod drift missed: {r_mode}'
probe_mode.unlink(missing_ok=True)

# 1c. Ledger-only prior ADR rewrite on USER_CANCELED still returns allow AND logs append-only drift alert!
DECISIONS.write_bytes(orig_dec.replace(b'ADR-0001:', b'ADR-0001-CANCEL-TAMPER:', 1))
r_cancel_tamp = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'USER_CANCELED'})
assert r_cancel_tamp['decision'] == 'allow', f'USER_CANCELED ledger rewrite did not return allow: {r_cancel_tamp}'
assert DRIFT_LOG.is_file() and 'termination=USER_CANCELED' in DRIFT_LOG.read_text(encoding='utf-8') and 'append-only' in DRIFT_LOG.read_text(encoding='utf-8'), 'USER_CANCELED ledger-only ADR rewrite was not logged to DRIFT_ALERTS.log!'
DECISIONS.write_bytes(orig_dec)

# 2. Perform a REAL governed file change in isolated _shared copy
probe_gov.write_text('# real governed test artifact\\n', encoding='utf-8')

# 2a. Error/cancellation termination STILL returns allow (no infinite trap) AND logs unresolved drift to DRIFT_ALERTS.log!
r_err = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'ERROR'})
assert r_err['decision'] == 'allow', f'ERROR termination did not return allow: {r_err}'
assert DRIFT_LOG.is_file() and 'termination=ERROR' in DRIFT_LOG.read_text(encoding='utf-8'), 'ERROR termination did not log unresolved drift!'

# Retries 0 and 1 -> continue
for num in (0, 1):
    rn = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': num, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
    assert rn['decision'] == 'continue' and 'WORKSTATION_STATE.md' in rn.get('reason', ''), f'exec {num} did not continue: {rn}'

# Missing snapshot fail-closed check
r_miss = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': f'missing-{sid}', 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_miss['decision'] == 'continue', f'missing snapshot failed open: {r_miss}'

# Active valid lease -> skips Stop guard (allow)
raw_tok = secrets.token_hex(16)
spec_file = HQ / '_state/workstation-access-model/SPEC.md'
LEASE_PATH.write_text(json.dumps({
    'token_sha256': hashlib.sha256(raw_tok.encode()).hexdigest(),
    'spec_path': str(spec_file),
    'spec_sha256': hashlib.sha256(spec_file.read_bytes()).hexdigest(),
    'allowed_paths': ['/root/hq/_shared'],
    'expires_at': time.time() + 120,
}), encoding='utf-8')
os.chmod(LEASE_PATH, 0o600)
rl = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'}, {'HQ_ADMIN_BUILD_TOKEN': raw_tok})
assert rl['decision'] == 'allow', f'Stop guard did not honor active build lease: {rl}'
LEASE_PATH.unlink(missing_ok=True)

# Retry 2 -> caps at 2, logs to DRIFT_ALERTS.log, returns allow
r2 = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 2, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r2['decision'] == 'allow', f'exec 2 did not cap retry: {r2}'
assert sid in DRIFT_LOG.read_text(encoding='utf-8'), 'Stop retry cap did not log to DRIFT_ALERTS.log'

# Next SessionStart surfaces the unresolved drift alert
sid2 = f'verify-surface-{secrets.token_hex(6)}'
ss2 = run_hook('admin_session_start.py', {'hookEventName': 'SessionStart', 'conversationId': sid2, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq']})
assert 'UNRESOLVED DRIFT ALERTS:' in ss2['injectSteps'][0]['systemMessage']['systemMessage'] and sid in ss2['injectSteps'][0]['systemMessage']['systemMessage'], 'SessionStart did not surface DRIFT_ALERTS.log'

# 3. Updating DECISIONS.md WITHOUT appending a new structured ADR -> STILL continue!
WS_STATE.write_bytes(orig_ws + b'\\n<!-- real-probe -->\\n')
ITER_LOG.write_bytes(orig_iter + b'\\n<!-- real-probe -->\\n')
DECISIONS.write_bytes(orig_dec + b'\\n<!-- whitespace-only edit without new ADR -->\\n')
r_noadr = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_noadr['decision'] == 'continue' and 'without appending a new ## ADR' in r_noadr.get('reason', ''), f'non-ADR DECISIONS edit accepted: {r_noadr}'

# 4. Malformed ADR -> STILL continue!
DECISIONS.write_bytes(orig_dec + b'\\n\\n## ADR-9999: Malformed Probe\\n- **Date:** 2026-12-08\\n- **Status:** TEST\\n')
r_bad = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_bad['decision'] == 'continue' and 'missing fields' in r_bad.get('reason', ''), f'malformed ADR accepted: {r_bad}'

# 4b. Modifying prior ADR history while appending a valid ADR -> STILL continue!
tampered_orig = orig_dec.replace(b'ADR-0001:', b'ADR-0001-TAMPERED:', 1)
DECISIONS.write_bytes(
    tampered_orig
    + b'\\n\\n## ADR-9999: Valid Format Over Tampered History\\n'
    + b'- **Date:** 2026-12-08\\n- **Status:** ACCEPTED\\n- **Context:** Test.\\n- **Decision:** Reject.\\n- **Impact / Rollback:** None.\\n'
)
r_tamp = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert r_tamp['decision'] == 'continue' and 'append-only' in r_tamp.get('reason', ''), f'prior ADR tampering accepted: {r_tamp}'

# 5. Valid structured ADR + real WORKSTATION_STATE & ITERATION_LOG updates -> allow!
DECISIONS.write_bytes(
    orig_dec
    + b'\\n\\n## ADR-9999: Real Stop Guard Verification Probe\\n'
    + b'- **Date:** 2026-12-08\\n- **Status:** ACCEPTED\\n- **Context:** Isolated verification.\\n- **Decision:** Confirmed.\\n- **Impact / Rollback:** Isolated mount ns.\\n'
)
rp = run_hook('admin_stop_guard.py', {'hookEventName': 'Stop', 'conversationId': sid, 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'executionNum': 0, 'fullyIdle': True, 'terminationReason': 'NO_TOOL_CALL'})
assert rp['decision'] == 'allow', f'Stop guard failed after valid ledger & ADR updates: {rp}'

# 6. Outer exception handler honors the 2-retry ceiling (never infinite-loops on corrupt stdin at executionNum >= 2!)
r_exc0 = sp.run([str(HOOKS / 'admin_stop_guard.py')], input='{"executionNum": 0, broken', capture_output=True, text=True, timeout=15)
assert r_exc0.returncode == 0 and json.loads(r_exc0.stdout)['decision'] == 'continue', f'exc0 did not continue: {r_exc0.stdout}'
r_exc2 = sp.run([str(HOOKS / 'admin_stop_guard.py')], input='{"executionNum": 2, broken', capture_output=True, text=True, timeout=15)
assert r_exc2.returncode == 0 and json.loads(r_exc2.stdout)['decision'] == 'allow', f'exc2 bypassed retry ceiling: {r_exc2.stdout}'
print('STOP_ISOLATED_OK')
"""
        res = sp.run(
            ['/usr/bin/unshare', '--mount', '--propagation', 'private', '--', '/usr/bin/python3', '-I', '-c', inner_py, str(ws_copy), str(shared_copy)],
            capture_output=True, text=True, timeout=45,
        )
        require(res.returncode == 0 and 'STOP_ISOLATED_OK' in res.stdout, f'isolated stop guard test failed: {res.stderr or res.stdout}')
    return 'Isolated mount-ns Stop guard test (zero live host ledger mutations): governed edit, mode-only chmod drift, ERROR-termination drift logging, missing-snapshot fail-closed, retries 0-1, lease skip, retry 2 cap + DRIFT_ALERTS surfacing, non-ADR/malformed/tampered ADR reject, and structured ADR pass verified'


def test_admin_codex_ro_and_live_hooks():
    # Interactive codex in /root/hq defaults to kernel-ro /root/hq AND ro control-plane/codex/dotfiles!
    uid = secrets.token_hex(4)
    res = sp.run(
        [HQ_LANE, '--codex', '--lane-exec', '/usr/bin/python3', '-c', f"""
import errno, json, os
def ro_check(p, append=False):
    if append:
        if not os.path.exists(p): return False
    else:
        if not os.path.isdir(os.path.dirname(p)): return False
    try:
        with open(p, 'a' if append else 'w') as f: f.write('')
        if not append: os.unlink(p)
        return False
    except OSError as e:
        return e.errno in (errno.EROFS, errno.EACCES, errno.EPERM)
print(json.dumps({{
    'hq_ro': ro_check('/root/hq/.admin-cx-ro-{uid}'),
    'toml_ro': ro_check('/root/.codex_clean/config.toml', append=True),
    'agents_md_ro': ro_check('/root/.codex_clean/AGENTS.md', append=True),
    'hq_env_ro': ro_check('/root/.hq_env', append=True),
    'bashrc_ro': ro_check('/root/.bashrc', append=True),
    'bin_ro': ro_check('/root/bin/.admin-cx-ro-{uid}'),
    'res_bin_ro': ro_check('/root/research-os/.bin/.admin-cx-ro-{uid}'),
    'agents_dir_ro': ro_check('/root/.agents/.admin-cx-ro-{uid}'),
    'agy_cli_entries': len(os.listdir('/root/.gemini/antigravity-cli')),
    'secrets_entries': len(os.listdir('/root/.secrets')),
}}))
"""],
        cwd='/root/hq', capture_output=True, text=True, timeout=45,
    )
    require(res.returncode == 0, f'admin codex ro probe failed: {res.stderr}')
    data = json.loads(res.stdout.strip().splitlines()[-1])
    for k in ('hq_ro', 'toml_ro', 'agents_md_ro', 'hq_env_ro', 'bashrc_ro', 'bin_ro', 'res_bin_ro', 'agents_dir_ro'):
        require(data[k] is True, f'admin codex ro seal missing on {k}: {data}')
    require(data['agy_cli_entries'] == 0 and data['secrets_entries'] == 0, f'admin codex secret masks leaked: {data}')

    # Live agy /hooks inside /root/hq registers all three Admin Seat hooks
    o_admin = json.loads(sp.run([HQ_LANE, '--output-format', 'json', '--print-timeout', '20s', '-p', '/hooks'], cwd='/root/hq', capture_output=True, text=True, check=True, timeout=35).stdout)
    resp_a = o_admin.get('response', '')
    for fn in ('admin_session_start.py', 'admin_pre_tool_guard.py', 'admin_stop_guard.py'):
        require(fn in resp_a, f'Admin hook {fn} not registered in /root/hq /hooks')

    # Live agy /hooks inside /root/hq/workbench MUST NOT load Admin Seat hooks
    o_wb = json.loads(sp.run([HQ_LANE, '--output-format', 'json', '--print-timeout', '20s', '-p', '/hooks'], cwd='/root/hq/workbench', capture_output=True, text=True, check=True, timeout=35).stdout)
    resp_w = o_wb.get('response', '')
    for fn in ('admin_session_start.py', 'admin_pre_tool_guard.py', 'admin_stop_guard.py'):
        require(fn not in resp_w, f'Admin hook {fn} leaked into /root/hq/workbench!')
    return 'Admin codex ro sealed on /root/hq + config.toml + AGENTS.md + .hq_env + dotfiles + bins + .agents (0/0 masks); live agy /hooks strictly scoped to /root/hq'


check('AC-5 Strict /root/hq activation and sanitized PATH', test_strict_activation_and_path)
check('AC-5 SessionStart state/ADR/telemetry injection & snapshot', test_session_start_injection)
check('AC-5 PreToolUse read-only allowlist, force_ask, vault deny & SPEC-pinned lease', test_pre_tool_guard_allow_ask_deny_and_lease)
check('AC-5 Stop guard real edits, fail-closed missing snapshot, retry cap & real ADR pass', test_stop_guard_real_edits_retries_drift_and_pass)
check('AC-5 Interactive codex ro control seals & live /root/hq vs workbench /hooks', test_admin_codex_ro_and_live_hooks)

passed = all(ok for _, ok, _ in results)
print(f'{sum(ok for _, ok, _ in results)}/{len(results)} PASS')
sys.exit(0 if passed else 1)
