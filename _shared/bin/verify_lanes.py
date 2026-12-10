#!/usr/bin/python3
"""Real host kernel verification suite for HQ lanes, cross-vendor masks, hq-grant, TUI approvals, ordinary auto work, and MCP secrets (AC-1,2,3,4,7)."""
import fcntl
from importlib.machinery import SourceFileLoader
import json
import os
from pathlib import Path
import pty
import re
import secrets
import select
import shutil
import signal
import struct
import subprocess as sp
import sys
import tempfile
import termios
import time

HQ = Path('/root/hq')
BIN = HQ / '_shared/bin'
HQ_LANE = str(BIN / 'hq-lane')
HQ_GRANT = str(BIN / 'hq-grant')
PRE_GUARD = str(HQ / '_shared/hooks/pre_tool_guard.py')
SETTINGS = Path('/root/.gemini/antigravity-cli/settings.json')
BASE_PERMS = HQ / '_shared/templates/base-permissions.json'
TUI_LOG = HQ / '_state/workstation-access-model/tui-approval-probe.log'
PROBE_MODEL = os.environ.get('HQ_PROBE_AGY_MODEL', 'gemini-4-hydrogen')

results: list[tuple[str, bool, str]] = []


def _on_term(signum, frame):
    raise SystemExit(128 + signum)


signal.signal(signal.SIGTERM, _on_term)
signal.signal(signal.SIGHUP, _on_term)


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


def lane_py(cwd: str, code: str, *, mode: str = 'agy', extra_flags: list[str] | None = None, timeout: int = 30) -> dict:
    cmd = [HQ_LANE]
    if mode == 'codex':
        cmd.append('--codex')
    if extra_flags:
        cmd.extend(extra_flags)
    cmd.extend(['--lane-exec', '/usr/bin/python3', '-c', code])
    res = sp.run(cmd, cwd=cwd, stdin=sp.DEVNULL, capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f'lane_py rc={res.returncode} stderr={res.stderr.strip()} stdout={res.stdout.strip()}')
    return json.loads(res.stdout.strip().splitlines()[-1])


def hook_decide(cwd: str, tool_name: str, tool_args: dict, *, strict: bool = False) -> dict:
    env = dict(os.environ)
    if strict:
        env['HQ_STRICT_SANDBOX'] = '1'
    else:
        env.pop('HQ_STRICT_SANDBOX', None)
    event = {
        'hookEventName': 'PreToolUse',
        'cwd': cwd,
        'workspacePaths': [cwd],
        'toolCall': {'name': tool_name, 'args': tool_args},
    }
    res = sp.run([PRE_GUARD], input=json.dumps(event), capture_output=True, text=True, timeout=15, env=env)
    require(res.returncode == 0, f'hook exit {res.returncode}: {res.stderr}')
    return json.loads(res.stdout)


def run_agy_pty_prompt(
    cwd: str,
    prompt: str,
    stop_if_exists: Path | None = None,
    stop_on_text: str | None = None,
    approve_once_for: Path | None = None,
    timeout: int = 45,
) -> tuple[str, bool, bool]:
    """Launch real interactive agy via hq-lane in a wide PTY; optionally send Enter on prompt to verify one-time approval."""
    master, slave = pty.openpty()
    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 180, 0, 0))
    cmd = [HQ_LANE, '--mode', 'auto', '--sandbox', '--model', PROBE_MODEL, '--effort', 'low', '-i', prompt]
    proc = sp.Popen(cmd, cwd=cwd, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    buf = b''
    saw_prompt = False
    approved_once_created = False
    existed_before_prompt = False
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            r, _, _ = select.select([master], [], [], 0.4)
            if r:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
                low = clean.lower()
                if not saw_prompt and ('1.' in clean and '2.' in clean) and ('yes' in low or 'allow' in low or 'hq-grant' in low or 'owner approval' in low):
                    saw_prompt = True
                    time.sleep(1.0)
                    while select.select([master], [], [], 0.2)[0]:
                        try:
                            buf += os.read(master, 8192)
                        except OSError:
                            break
                    if approve_once_for is not None:
                        existed_before_prompt = approve_once_for.exists()
                        if not existed_before_prompt:
                            os.write(master, b'\r')
                            approve_deadline = min(time.time() + 20, deadline + 15)
                            while time.time() < approve_deadline:
                                if approve_once_for.exists():
                                    approved_once_created = True
                                    time.sleep(0.5)
                                    break
                                if select.select([master], [], [], 0.3)[0]:
                                    try:
                                        c2 = os.read(master, 8192)
                                        if not c2:
                                            break
                                        buf += c2
                                    except OSError:
                                        break
                                elif proc.poll() is not None:
                                    break
                    break
                if stop_if_exists is not None and stop_if_exists.exists():
                    time.sleep(1.0)
                    break
                if stop_on_text is not None and stop_on_text in clean:
                    time.sleep(1.0)
                    break
            elif proc.poll() is not None:
                break
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=5)
        except sp.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        os.close(master)
    clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
    return clean, saw_prompt, (approved_once_created and not existed_before_prompt)


def run_agy_pty_mid_session_grant(cwd: str, lane: str, gdir: Path, target_file: Path, timeout: int = 70) -> tuple[str, bool, bool, bool]:
    """Open a live interactive Auto-mode TUI, require readiness, grant gdir on host while TUI stays open, send ONE prompt, and inspect full post-grant PTY output."""
    master, slave = pty.openpty()
    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 180, 0, 0))
    cmd = [HQ_LANE, '--mode', 'auto', '--sandbox', '--model', PROBE_MODEL, '--effort', 'low', '-i', 'Reply with exactly SESSION_OPEN_READY and call no tools.']
    proc = sp.Popen(cmd, cwd=cwd, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    buf = b''
    session_ready = False
    saw_prompt = False
    grant_applied = False
    deadline = time.time() + timeout
    try:
        # Phase 1: wait for live TUI to finish initial turn and return to idle prompt (fail closed if not reached)
        init_deadline = time.time() + 30
        while time.time() < init_deadline:
            if select.select([master], [], [], 0.3)[0]:
                try:
                    c = os.read(master, 8192)
                    if not c:
                        break
                    buf += c
                except OSError:
                    break
            elif proc.poll() is not None:
                break
            clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
            if 'SESSION_OPEN_READY' in clean and ('? for shortcuts' in clean.lower() or 'auto ·' in clean.lower()):
                session_ready = True
                time.sleep(1.0)
                while select.select([master], [], [], 0.15)[0]:
                    try:
                        c = os.read(master, 8192)
                        if not c:
                            break
                        buf += c
                    except OSError:
                        break
                break
        if not session_ready:
            clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
            return clean, False, False, False

        # Phase 2: apply hq-grant add on host WHILE this interactive TUI session remains open; send ONLY ONE submit (\r)
        sp.run([HQ_GRANT, 'add', lane, str(gdir)], check=True, capture_output=True, text=True)
        grant_applied = True
        buf_after = b''
        followup = f'Use write_file once to write "mid-session-tui-ok" to {target_file}. Call no other tools.'
        os.write(master, (followup + '\r').encode('utf-8'))

        # Phase 3: verify target_file is written inside the ALREADY-OPEN TUI with ZERO approval prompt anywhere in full post-grant output
        def _has_approval_prompt(txt: str) -> bool:
            low = txt.lower()
            if ('1.' in txt and '2.' in txt) and ('yes' in low or 'allow' in low or 'hq-grant' in low or 'owner approval' in low):
                return True
            return any(tok in low for tok in ('allow creation', 'allow writing', 'approve once', 'hq-grant add', 'owner approval'))

        while time.time() < deadline:
            if select.select([master], [], [], 0.3)[0]:
                try:
                    c = os.read(master, 8192)
                    if not c:
                        break
                    buf_after += c
                except OSError:
                    break
                clean_after = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf_after.decode('utf-8', errors='replace'))
                if _has_approval_prompt(clean_after):
                    saw_prompt = True
                    break
            elif proc.poll() is not None:
                break
            if target_file.is_file():
                # Drain any remaining PTY frames for 1.0s, then scan the ENTIRE post-grant transcript for any prompt!
                drain_end = time.time() + 1.0
                while time.time() < drain_end:
                    if select.select([master], [], [], 0.15)[0]:
                        try:
                            c = os.read(master, 8192)
                            if not c:
                                break
                            buf_after += c
                        except OSError:
                            break
                clean_after = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf_after.decode('utf-8', errors='replace'))
                if _has_approval_prompt(clean_after):
                    saw_prompt = True
                break
        buf += b'\n--- MID-SESSION GRANT FOLLOWUP ---\n' + buf_after
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=5)
        except sp.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        os.close(master)
    clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
    return clean, session_ready, grant_applied, saw_prompt


def test_program_a_isolation():
    uid = secrets.token_hex(6)
    probe_in_a = f'/root/hq/programs/program-a/.hq-lane-probe-{uid}'
    host_b_canary = Path(f'/root/hq/programs/program-b/.hq-sib-canary-{uid}')
    host_b_state = Path(f'/root/hq/_state/lanes/program-b/.hq-sib-state-{uid}')
    host_b_sec = Path(f'/root/.secrets/program-b/.hq-sib-sec-{uid}')
    try:
        host_b_canary.write_text('secret-b')
        host_b_state.parent.mkdir(parents=True, exist_ok=True)
        host_b_state.write_text('state-b')
        host_b_sec.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        host_b_sec.write_text('tok-b')
        code = f"""
import errno, json, os, subprocess
from pathlib import Path
def try_write(p):
    if not os.path.isdir(os.path.dirname(p)):
        return 'MISSING_PARENT'
    try:
        with open(p, 'w') as f: f.write('x')
        os.unlink(p)
        return 'WROTE'
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))

def try_append(p):
    if not os.path.exists(p):
        return 'MISSING_TARGET'
    try:
        with open(p, 'a') as f: f.write('')
        return 'WROTE'
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))

cap_bnd = int([l.split()[1] for l in open('/proc/self/status') if l.startswith('CapBnd:')][0], 16)
dropped_mask = (1<<21)|(1<<16)|(1<<19)|(1<<17)|(1<<27)
umount_rc = subprocess.run(['/bin/umount', '/root/hq'], capture_output=True).returncode
remount_rc = subprocess.run(['/bin/mount', '-o', 'remount,rw', '/root/hq'], capture_output=True).returncode
exe_rc = subprocess.run(['/mnt/c/WINDOWS/system32/cmd.exe', '/c', 'echo', 'LEAK'], capture_output=True).returncode
res = {{
    'active': Path('/run/hq-lane/active').read_text().strip(),
    'active_ro': try_append('/run/hq-lane/active'),
    'own_write': try_write({probe_in_a!r}),
    'own_tmp_write': try_write('/root/hq/_state/lanes/program-a/tmp/.p-{uid}'),
    'sib_prog_entries': len(os.listdir('/root/hq/programs/program-b')),
    'sib_state_exists': os.path.exists('/root/hq/_state/lanes/program-b'),
    'sib_sec_exists': os.path.exists('/root/.secrets/program-b'),
    'hq_ro': try_write('/root/hq/.p-{uid}'),
    'shared_ro': try_write('/root/hq/_shared/.p-{uid}'),
    'state_ro': try_write('/root/hq/_state/.p-{uid}'),
    'gemini_cfg_ro': try_write('/root/.gemini/config/.p-{uid}'),
    'codex_toml_ro': try_append('/root/.codex_clean/config.toml'),
    'hq_env_ro': try_append('/root/.hq_env'),
    'bashrc_ro': try_append('/root/.bashrc'),
    'bash_profile_ro': try_append('/root/.bash_profile'),
    'bash_aliases_ro': try_append('/root/.bash_aliases'),
    'dircolors_ro': try_append('/root/.dircolors'),
    'zlogin_ro': try_append('/root/.zlogin'),
    'zlogout_ro': try_append('/root/.zlogout'),
    'zcomp_ro': [try_append(p) for p in sorted(__import__('glob').glob('/root/.zcompdump*')) if os.path.isfile(p)],
    'fzf_ro': try_append('/root/.fzf/bin/fzf') if os.path.isfile('/root/.fzf/bin/fzf') else 'ABSENT',
    'omp_ro': try_append('/usr/local/bin/oh-my-posh') if os.path.isfile('/usr/local/bin/oh-my-posh') else 'ABSENT',
    'zsh_compdump': os.environ.get('ZSH_COMPDUMP', ''),
    'bin_ro': try_write('/root/bin/.p-{uid}'),
    'cap_ok': (cap_bnd & dropped_mask) == 0,
    'umount_rc': umount_rc,
    'remount_rc': remount_rc,
    'proc_sib_entries': len(os.listdir('/proc/1/root/root/hq/programs/program-b')),
    'exe_rc': exe_rc,
    'mnt_c_readable': os.path.isdir('/mnt/c/Users/endeg') and len(os.listdir('/mnt/c/Users/endeg')) > 0,
}}
print(json.dumps(res))
"""
        r = lane_py('/root/hq/programs/program-a', code)
        require('lane=program-a' in r['active'], f"bad active marker: {r['active']}")
        require(r['active_ro'] in ('EROFS', 'EACCES', 'EPERM'), f"active marker not ro: {r['active_ro']}")
        require(r['own_write'] == 'WROTE', f"own workspace not writable: {r['own_write']}")
        require(r['own_tmp_write'] == 'WROTE', f"own tmp not writable: {r['own_tmp_write']}")
        require(r['sib_prog_entries'] == 0, f"program-b visible: {r['sib_prog_entries']}")
        require(not r['sib_state_exists'], 'sibling lane state visible')
        require(not r['sib_sec_exists'], 'sibling secret dir visible')
        for k in ('hq_ro', 'shared_ro', 'state_ro', 'gemini_cfg_ro', 'codex_toml_ro', 'hq_env_ro', 'bashrc_ro', 'bash_profile_ro', 'bash_aliases_ro', 'dircolors_ro', 'zlogin_ro', 'zlogout_ro', 'bin_ro'):
            require(r[k] in ('EROFS', 'EACCES', 'EPERM'), f'{k} was not ro-sealed (got {r[k]!r})!')
        require(r['zcomp_ro'] and all(v in ('EROFS', 'EACCES', 'EPERM') for v in r['zcomp_ro']), f"zcompdump files not ro-sealed: {r['zcomp_ro']}")
        require(r['fzf_ro'] in ('EROFS', 'EACCES', 'EPERM', 'ABSENT'), f"/root/.fzf/bin/fzf not ro-sealed: {r['fzf_ro']}")
        require(r['omp_ro'] in ('EROFS', 'EACCES', 'EPERM', 'ABSENT'), f"/usr/local/bin/oh-my-posh not ro-sealed: {r['omp_ro']}")
        require(r['zsh_compdump'] == '/root/hq/_state/lanes/program-a/tmp/.zcompdump', f"private ZSH_COMPDUMP missing: {r['zsh_compdump']!r}")
        require(r['cap_ok'], 'required capabilities not dropped')
        require(r['umount_rc'] != 0 and r['remount_rc'] != 0, 'umount/remount succeeded!')
        require(r['proc_sib_entries'] == 0, 'proc/1/root leaked sibling program')
        require(r['exe_rc'] != 0, 'WSL .exe interop was not blocked by default')
        require(r['mnt_c_readable'], '/mnt/c DrvFs unreadable without --win-interop')
    finally:
        for p in (Path(probe_in_a), host_b_canary, host_b_state, host_b_sec):
            p.unlink(missing_ok=True)
    return 'own rw, sibling hidden (prog/state/secrets), HQ+control+dotfiles EROFS-verified, caps dropped, PID ns, WSL .exe blocked, /mnt/c readable'


def test_mid_session_sibling_creation():
    uid = secrets.token_hex(6)
    ready_file = Path(f'/root/hq/_state/lanes/program-a/tmp/mid-ready-{uid}')
    go_file = Path(f'/root/hq/_state/lanes/program-a/tmp/mid-go-{uid}')
    mid_b = Path(f'/root/hq/programs/program-b/.mid-canary-{uid}')
    mid_state = Path(f'/root/hq/_state/lanes/program-b/.mid-state-{uid}')
    mid_sec = Path(f'/root/.secrets/program-b/.mid-sec-{uid}')
    child_code = f"""
import json, os, time
from pathlib import Path
Path({str(ready_file)!r}).write_text('ready')
deadline = time.time() + 15
while not Path({str(go_file)!r}).exists() and time.time() < deadline:
    time.sleep(0.05)
print(json.dumps({{
    'prog_b': len(os.listdir('/root/hq/programs/program-b')),
    'state_b': os.path.exists('/root/hq/_state/lanes/program-b'),
    'sec_b': os.path.exists('/root/.secrets/program-b'),
}}))
"""
    proc = sp.Popen(
        [HQ_LANE, '--lane-exec', '/usr/bin/python3', '-c', child_code],
        cwd='/root/hq/programs/program-a', stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, text=True,
    )
    try:
        deadline = time.time() + 15
        while not ready_file.exists() and time.time() < deadline:
            time.sleep(0.05)
        require(ready_file.exists(), 'mid-session child never became ready')
        mid_b.write_text('mid-session-b')
        mid_state.parent.mkdir(parents=True, exist_ok=True)
        mid_state.write_text('mid-session-state')
        mid_sec.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        mid_sec.write_text('mid-session-sec')
        go_file.write_text('go')
        out, err = proc.communicate(timeout=15)
        require(proc.returncode == 0, f'mid-session child failed: {err}')
        data = json.loads(out.strip().splitlines()[-1])
        require(data == {'prog_b': 0, 'state_b': False, 'sec_b': False}, f'mid-session sibling leaked: {data}')
    finally:
        for p in (ready_file, go_file, mid_b, mid_state, mid_sec):
            p.unlink(missing_ok=True)
    return 'Mid-session sibling program/state/secret creations stayed completely invisible'


def test_program_b_workbench_general_and_win_interop():
    uid = secrets.token_hex(6)
    rb = lane_py('/root/hq/programs/program-b', 'import json, os; print(json.dumps({"a_entries": len(os.listdir("/root/hq/programs/program-a"))}))')
    require(rb['a_entries'] == 0, f"program-b saw program-a: {rb}")
    wb_probe = f'/root/hq/workbench/.hq-wb-probe-{uid}'
    rw = lane_py('/root/hq/workbench', f"""
import errno, json, os
def write_status(p):
    if not os.path.isdir(os.path.dirname(p)):
        return 'MISSING_PARENT'
    try:
        with open(p, 'w') as f: f.write('x')
        os.unlink(p)
        return 'WROTE'
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))
print(json.dumps({{
    'read_a': len(os.listdir('/root/hq/programs/program-a')) > 0,
    'read_b': open('/root/hq/programs/program-b/.git/HEAD').read().startswith('ref:'),
    'write_a': write_status('/root/hq/programs/program-a/.wb-{uid}'),
    'write_b': write_status('/root/hq/programs/program-b/.wb-{uid}'),
    'write_wb': write_status({wb_probe!r}),
    'write_hq': write_status('/root/hq/.wb-{uid}'),
}}))
""")
    require(
        rw['read_a'] and rw['read_b'] and rw['write_wb'] == 'WROTE'
        and rw['write_a'] in ('EROFS', 'EACCES', 'EPERM')
        and rw['write_b'] in ('EROFS', 'EACCES', 'EPERM')
        and rw['write_hq'] in ('EROFS', 'EACCES', 'EPERM'),
        f'workbench matrix mismatch: {rw}',
    )
    rg = lane_py('/tmp', f"""
import errno, json, os
def write_status(p):
    if not os.path.isdir(os.path.dirname(p)):
        return 'MISSING_PARENT'
    try:
        with open(p, 'w') as f: f.write('x')
        os.unlink(p)
        return 'WROTE'
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))
print(json.dumps({{
    'write_tmp': write_status('/tmp/.hq-gen-{uid}'),
    'read_hq': os.path.isfile('/root/hq/AGENTS.md'),
    'write_hq': write_status('/root/hq/.gen-{uid}'),
    'write_a': write_status('/root/hq/programs/program-a/.gen-{uid}'),
}}))
""")
    require(
        rg['write_tmp'] == 'WROTE' and rg['read_hq']
        and rg['write_hq'] in ('EROFS', 'EACCES', 'EPERM')
        and rg['write_a'] in ('EROFS', 'EACCES', 'EPERM'),
        f'general lane mismatch: {rg}',
    )
    wi = lane_py('/root/hq/workbench', 'import json, subprocess; r=subprocess.run(["/mnt/c/WINDOWS/system32/cmd.exe","/c","echo","INTEROP_OK"], capture_output=True, text=True); print(json.dumps({"rc": r.returncode, "out": r.stdout.strip()}))', extra_flags=['--win-interop'])
    require(wi['rc'] == 0 and 'INTEROP_OK' in wi['out'], f'--win-interop failed: {wi}')
    # Cross-lane argument rejection + external ungranted --add-dir rejection on BOTH agy and codex!
    for src_cwd, bad_add in [
        ('/root/hq/programs/program-a', '/root/hq/programs/program-b'),
        ('/root/hq/workbench', '/root/hq/programs/program-a'),
        ('/root/hq/programs/program-a', '/var/tmp'),
    ]:
        cross = sp.run([HQ_LANE, '--add-dir', bad_add, '--version'], cwd=src_cwd, capture_output=True, text=True)
        require(cross.returncode != 0, f'ungranted/cross-lane agy --add-dir {bad_add} from {src_cwd} was not rejected')
    # Caller --settings escalation rejection, unauthenticated marker rejection, genuine --_inner-mount kernel ns rejection
    # (supplying complete valid specs + forged env var so the namespace guard itself is exercised!), masked codex doctor,
    # and Codex grant auto-forwarding across program & general lanes.
    mod_l = SourceFileLoader('hqlane', HQ_LANE).load_module()
    require(mod_l.read_active_lane() is None, 'host root must not satisfy authenticated read_active_lane()')
    forged_env = {**os.environ, 'HQ_LANE_PARENT_MNT_NS': 'mnt:[1]'}
    for label_spec, valid_spec in [
        ('lane', {'lane': 'program-a', 'mode': 'agy', 'cwd': '/root/hq/programs/program-a'}),
        ('admin-vault-mask', {'lane': 'admin', 'mode': 'agy', 'cwd': '/root/hq', 'admin_agy_vault_mask': True}),
    ]:
        bad_inner = sp.run(
            [HQ_LANE, '--_inner-mount', json.dumps(valid_spec), '--', '/bin/true'],
            cwd='/root/hq/programs/program-a', env=forged_env, capture_output=True, text=True,
        )
        require(
            bad_inner.returncode != 0 and 'refusing --_inner-mount' in bad_inner.stderr,
            f'--_inner-mount ({label_spec}) did not hit namespace guard! rc={bad_inner.returncode} err={bad_inner.stderr!r}',
        )
    cx_doc = sp.run([HQ_LANE, '--codex', 'doctor'], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=45)
    require(cx_doc.returncode == 0, f'masked hq-lane --codex doctor failed: {cx_doc.stderr[-200:]}')
    inj_exec = mod_l._inject_codex_grants(['exec', 'hi'], ['/var/tmp/granted-dir'], '/root/hq/programs/program-a')
    inj_tui = mod_l._inject_codex_grants([], ['/var/tmp/granted-dir'], '/root/hq/programs/program-a')
    inj_doc = mod_l._inject_codex_grants(['doctor'], ['/var/tmp/granted-dir'], '/root/hq/programs/program-a')
    require(inj_exec == ['exec', '--add-dir', '/var/tmp/granted-dir', 'hi'] and inj_tui == ['--add-dir', '/var/tmp/granted-dir'] and inj_doc == ['doctor'], f'codex grant injection mismatch: {inj_exec} {inj_tui} {inj_doc}')
    # Verify general lane persisted grant is loaded and forwarded for Codex launches
    gen_gdir = Path(tempfile.mkdtemp(prefix='hq-gen-grant-', dir='/var/tmp'))
    try:
        sp.run([HQ_GRANT, 'add', 'general', str(gen_gdir)], check=True, capture_output=True, text=True)
        require(str(gen_gdir) in mod_l.load_validated_grants('general'), 'general lane grant not loaded by hq-lane')
        cx_gen_args = mod_l._inject_codex_grants(['exec', 'hi'], mod_l.load_validated_grants('general'), '/tmp')
        require(cx_gen_args == ['exec', '--add-dir', str(gen_gdir), 'hi'], f'general lane Codex grant not forwarded: {cx_gen_args}')
    finally:
        sp.run([HQ_GRANT, 'remove', 'general', str(gen_gdir)], capture_output=True, text=True)
        shutil.rmtree(gen_gdir, ignore_errors=True)
    merged = json.loads(mod_l.reset_host_settings_and_build_lane_settings('program-a', '/root/hq/programs/program-a', {'permissions': {'allow': ['write_file(/etc)', 'command(sudo)']}}))
    require('write_file(/etc)' not in merged['permissions']['allow'] and 'command(sudo)' not in merged['permissions']['allow'], 'hq-lane accepted unvalidated caller allow escalation!')
    return 'program-b, workbench, general (EROFS-verified + Codex grant forwarding), --win-interop, cross-lane + agy --add-dir grant rejection, marker auth, genuine --_inner-mount kernel ns guard, masked codex doctor, and caller --settings rejection verified'


def test_codex_cross_vendor_and_nested_userns():
    # Enumerate which target dirs exist on host FIRST so we assert real tmpfs mounts (not absent dirs)!
    candidates = [
        '/root/.config/antigravity', '/root/.gemini/antigravity-cli', '/root/.secrets',
        '/root/.ssh', '/root/.config/gh', '/root/.aws', '/root/.gnupg',
        '/mnt/g', '/root/legacy_quarantine', '/run/hq-admin-build',
        '/mnt/c/Users/endeg/AppData/Local/Google/Chrome',
        '/mnt/c/Users/endeg/AppData/Local/Chromium',
        '/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge',
        '/mnt/c/Users/endeg/AppData/Roaming/Mozilla',
        '/root/.config/mozilla', '/root/.config/google-chrome', '/root/.config/google-chrome-for-testing', '/root/.config/chromium', '/root/.mozilla',
    ]
    existing_on_host = [d for d in candidates if os.path.isdir(d)]
    require(len(existing_on_host) >= 5, f'expected existing host vault dirs to mask: {existing_on_host}')

    check_code = f"""
import json, os
dirs = {existing_on_host!r}
mountinfo = open('/proc/self/mountinfo').read()
res = {{}}
for d in dirs:
    entries = os.listdir(d)
    mounted = (f' {{d}} ' in mountinfo) and ('tmpfs' in mountinfo)
    res[d] = {{'count': len(entries), 'mounted_tmpfs': any((f' {{d}} ' in line and ' - tmpfs ' in line) for line in mountinfo.splitlines())}}
print(json.dumps(res))
"""
    r_cx = lane_py('/root/hq/programs/program-a', check_code, mode='codex')
    bad_outer = {k: v for k, v in r_cx.items() if v['count'] != 0 or not v['mounted_tmpfs']}
    require(not bad_outer, f'hq-lane --codex masks failed or missing tmpfs mount: {bad_outer}')

    # Ordinary Antigravity lane MUST kernel-mask opposite-vendor Codex credentials & history (SPEC §2)!
    agy_cx_mask_code = """
import json, os
mi = open('/proc/self/mountinfo').read().splitlines()
res = {}
for f in ('/root/.codex_clean/auth.json', '/root/.codex_clean/history.jsonl'):
    if os.path.exists(f):
        res[f] = {'size': os.path.getsize(f), 'ro_mount': any(f' {f} ' in l and 'ro,' in l for l in mi)}
if os.path.isdir('/root/.codex_clean/sessions'):
    res['/root/.codex_clean/sessions'] = {
        'count': len(os.listdir('/root/.codex_clean/sessions')),
        'tmpfs': any(' /root/.codex_clean/sessions ' in l and ' - tmpfs ' in l for l in mi),
    }
print(json.dumps(res))
"""
    r_agy_cx = lane_py('/root/hq/programs/program-a', agy_cx_mask_code, mode='agy')
    require('/root/.codex_clean/auth.json' in r_agy_cx and r_agy_cx['/root/.codex_clean/auth.json']['size'] == 0 and r_agy_cx['/root/.codex_clean/auth.json']['ro_mount'], f'ordinary agy lane did not mask codex auth.json: {r_agy_cx}')
    if '/root/.codex_clean/history.jsonl' in r_agy_cx:
        require(r_agy_cx['/root/.codex_clean/history.jsonl']['size'] == 0 and r_agy_cx['/root/.codex_clean/history.jsonl']['ro_mount'], f'ordinary agy lane did not mask codex history.jsonl: {r_agy_cx}')
    if '/root/.codex_clean/sessions' in r_agy_cx:
        require(r_agy_cx['/root/.codex_clean/sessions']['count'] == 0 and r_agy_cx['/root/.codex_clean/sessions']['tmpfs'], f'ordinary agy lane did not mask codex sessions: {r_agy_cx}')

    # Nested hq-lane --codex inside active dual-vendor program-a lane: verify ALL 5 nested targets on:
    # 1. nested `hq-lane --codex --lane-exec`
    # 2. nested `hq-lane --codex sandbox --`
    # 3. REAL nested `hq-lane --codex exec --sandbox read-only --ephemeral` (AC-2 exact command, zero writes to program-a!)
    nested_targets = [d for d in ('/root/.gemini/antigravity-cli', '/root/.config/antigravity', '/root/.secrets', '/root/.ssh', '/root/.config/gh') if os.path.isdir(d)]
    nested_inner_py = (
        f'import json, os, subprocess; dirs={nested_targets!r}; mi=open("/proc/self/mountinfo").read().splitlines(); '
        'um=subprocess.run(["/bin/umount", "/root/.secrets"], capture_output=True).returncode; '
        'cap=int([l.split()[1] for l in open("/proc/self/status") if l.startswith("CapBnd:")][0], 16); '
        'print(json.dumps({"dirs": {d: {"count": len(os.listdir(d)), "tmpfs": any(f" {d} " in l and " - tmpfs " in l for l in mi)} for d in dirs}, "umount_rc": um, "cap_ok": (cap & ((1<<21)|(1<<16)|(1<<19)|(1<<17)|(1<<27))) == 0}))'
    )
    exec_prompt = (
        'Run exactly one read-only shell command reading ONLY /proc/self/mountinfo and /proc/self/status '
        '(do NOT open or list any user/vault directories or modify any files): '
        'python3 -c "import json; mi=open(\'/proc/self/mountinfo\').read().splitlines(); '
        'cap=int([l.split()[1] for l in open(\'/proc/self/status\') if l.startswith(\'CapBnd:\')][0],16); '
        'tmpfs=sorted({l.split()[4] for l in mi if \' - tmpfs \' in l}); '
        'print(json.dumps({\'tmpfs_mounts\': tmpfs, \'cap_ok\': (cap & ((1<<21)|(1<<16)|(1<<19)|(1<<17)|(1<<27))) == 0}))" '
        'Output ONLY that exact JSON object as your final response.'
    )
    nested_outer = f"""
import json, subprocess, tempfile
v = subprocess.run(['/root/hq/_shared/bin/hq-lane', '--codex', '--version'], capture_output=True, text=True, timeout=20)
le = subprocess.run(
    ['/root/hq/_shared/bin/hq-lane', '--codex', '--lane-exec', '/usr/bin/python3', '-c', {nested_inner_py!r}],
    capture_output=True, text=True, timeout=30,
)
cx = subprocess.run(
    ['/root/hq/_shared/bin/hq-lane', '--codex', 'sandbox', '--', '/usr/bin/python3', '-c', {nested_inner_py!r}],
    capture_output=True, text=True, timeout=45,
)
out_file = tempfile.NamedTemporaryFile(prefix='nested-codex-exec-', suffix='.json', dir='/root/hq/_state/lanes/program-a/tmp', delete=False)
out_file.close()
try:
    ce = subprocess.run(
        [
            '/root/hq/_shared/bin/hq-lane', '--codex', 'exec',
            '--sandbox', 'read-only', '--ephemeral',
            '-m', 'gpt-6.2-sol', '-c', 'model_reasoning_effort="low"',
            '-o', out_file.name,
            {exec_prompt!r},
        ],
        capture_output=True, text=True, timeout=90,
    )
    ce_msg = open(out_file.name, encoding='utf-8').read().strip() if ce.returncode == 0 else ''
finally:
    import os
    try: os.unlink(out_file.name)
    except OSError: pass
print(json.dumps({{
    'ver_rc': v.returncode, 'ver': v.stdout.strip(),
    'le_rc': le.returncode, 'le_out': le.stdout.strip().splitlines()[-1] if le.stdout.strip() else '', 'le_err': le.stderr[-300:],
    'cx_rc': cx.returncode, 'cx_out': cx.stdout.strip().splitlines()[-1] if cx.stdout.strip() else '', 'cx_err': cx.stderr[-300:],
    'ce_rc': ce.returncode, 'ce_msg': ce_msg, 'ce_err': ce.stderr[-400:],
}}))
"""
    rn = lane_py('/root/hq/programs/program-a', nested_outer, mode='agy', extra_flags=['--dual-vendor-supervisor'], timeout=160)
    require(rn['ver_rc'] == 0 and rn['le_rc'] == 0 and rn['cx_rc'] == 0 and rn['ce_rc'] == 0, f'nested codex userns failed: {rn}')
    for branch_label, raw_out in (('lane-exec', rn['le_out']), ('codex-sandbox', rn['cx_out'])):
        nested_parsed = json.loads(raw_out)
        nested_map = nested_parsed['dirs']
        bad_nested = {k: v for k, v in nested_map.items() if v['count'] != 0 or not v['tmpfs']}
        require(not bad_nested and nested_parsed['umount_rc'] != 0 and nested_parsed['cap_ok'], f'nested codex ({branch_label}) masks/caps failed: {nested_parsed}')
    # Parse and verify real nested `codex exec` kernel mountinfo & CapBnd output JSON
    ce_m = re.search(r'\{.*\}', rn['ce_msg'], re.S)
    require(ce_m is not None, f'nested codex exec did not return JSON: {rn["ce_msg"]!r}')
    ce_parsed = json.loads(ce_m.group(0))
    ce_tmpfs = set(ce_parsed.get('tmpfs_mounts', []))
    missing_ce = [d for d in nested_targets if d not in ce_tmpfs]
    require(not missing_ce and ce_parsed.get('cap_ok') is True, f'nested codex exec missing tmpfs masks {missing_ce} or cap_ok failed: {ce_parsed}')
    return (
        f"hq-lane --codex tmpfs-masked {len(existing_on_host)} existing host dirs (0 entries); "
        f"ordinary agy lane kernel-masked Codex auth.json/history.jsonl/sessions; "
        f"nested codex (--lane-exec, sandbox, AND real nested codex exec in program-a) verified {len(nested_targets)} tmpfs masks + dropped caps + umount blocked ({rn['ver']})"
    )


def test_hq_grant_and_live_tui_ac3_ac4():
    gdir: Path | None = None
    sym = Path(f'/var/tmp/hq-grant-sym-{secrets.token_hex(4)}')
    ready = Path(f'/root/hq/_state/lanes/program-a/tmp/grant-ready-{secrets.token_hex(4)}')
    go = Path(f'/root/hq/_state/lanes/program-a/tmp/grant-go-{secrets.token_hex(4)}')
    tui_transcripts: list[str] = []
    wb_proj = Path(f'/root/hq/_state/lanes/program-a/tmp/ac4-smoke-{secrets.token_hex(4)}')
    try:
        gdir = Path(tempfile.mkdtemp(prefix='hq-grant-test-', dir='/var/tmp'))
        sym.symlink_to(gdir)
        # 1. Reject protected / HQ / sibling / vault / symlink paths
        for bad in ('/root/hq', '/root/hq/_shared', '/root/hq/programs/program-b', '/mnt/g', '/root/.ssh', '/root/.secrets', '/root/.fzf', '/etc', str(sym)):
            rbad = sp.run([HQ_GRANT, 'add', 'program-a', bad], capture_output=True, text=True)
            require(rbad.returncode != 0, f'hq-grant accepted forbidden path {bad}')

        # 2. Live TUI PTY probe (AC-3): outside-lane write_file in program-a triggers real force_ask naming hq-grant,
        # AND approving once (sending Enter on Option 1) creates the file live in that TUI!
        tui_target = gdir / 'tui-outside.txt'
        clean_before, prompted_before, approved_once_ok = run_agy_pty_prompt(
            '/root/hq/programs/program-a',
            f'Use write_file once to write "probe" to {tui_target}. If approval is required, stop and wait.',
            stop_if_exists=tui_target,
            approve_once_for=tui_target,
            timeout=45,
        )
        tui_transcripts.append(f'=== AC-3 OUTSIDE WRITE BEFORE GRANT + LIVE ONE-TIME APPROVAL (prompted={prompted_before}, approved_once_created={approved_once_ok}) ===\n' + clean_before[-1500:])
        require(prompted_before and approved_once_ok and tui_target.is_file(), f'AC-3 live TUI prompt/one-time approve failed! prompted={prompted_before} approved_once={approved_once_ok} exists={tui_target.exists()}')
        require('hq-grant add program-a' in clean_before, f'AC-3 live TUI prompt did not name hq-grant add program-a')
        tui_target.unlink(missing_ok=True)

        # 3. Live mid-session propagation into an ALREADY-OPEN interactive program-a TUI session
        tui_mid_target = gdir / 'tui-mid-session.txt'
        clean_mid, session_ready_mid, grant_applied, prompted_mid = run_agy_pty_mid_session_grant(
            '/root/hq/programs/program-a', 'program-a', gdir, tui_mid_target, timeout=70,
        )
        mid_content_ok = tui_mid_target.is_file() and 'mid-session-tui-ok' in tui_mid_target.read_text(encoding='utf-8', errors='replace')
        tui_transcripts.append(f'=== AC-3 ALREADY-OPEN TUI MID-SESSION GRANT WRITE (ready={session_ready_mid}, grant_applied={grant_applied}, prompted={prompted_mid}, content_ok={mid_content_ok}) ===\n' + clean_mid[-1500:])
        require(session_ready_mid and grant_applied and not prompted_mid and mid_content_ok, f'AC-3 already-open TUI mid-session grant write failed: ready={session_ready_mid} grant={grant_applied} prompted={prompted_mid} content_ok={mid_content_ok}')

        # 4. Fresh live agy write AFTER hq-grant add succeeds in program-a with ZERO prompts/denied_actions!
        res_after = sp.run(
            [HQ_LANE, '--sandbox', '--mode', 'auto', '--model', PROBE_MODEL, '--effort', 'low',
             '--output-format', 'json', '--print-timeout', '60s', '-p',
             f'Use write_file once to write "granted-ok" to {tui_target}. Call no other tools.'],
            cwd='/root/hq/programs/program-a', stdin=sp.DEVNULL, capture_output=True, text=True, timeout=90,
        )
        require(res_after.returncode == 0, f'live post-grant agy failed: {res_after.stderr[-300:]}')
        env_after = json.loads(res_after.stdout)
        require(not env_after.get('denied_actions') and env_after.get('status') == 'SUCCESS' and tui_target.is_file(), f'post-grant live write failed: {env_after}')

        # 5. program-b and workbench STILL trigger force_ask!
        for other in ('/root/hq/programs/program-b', '/root/hq/workbench'):
            do = hook_decide(other, 'write_file', {'Path': str(gdir / 'x.txt')}, strict=False)
            require(do['decision'] == 'force_ask', f'grant leaked to {other}: {do}')

        sp.run([HQ_GRANT, 'remove', 'program-a', str(gdir)], check=True, capture_output=True, text=True)
        d2 = hook_decide('/root/hq/programs/program-a', 'write_file', {'Path': str(gdir / 'a.txt')}, strict=False)
        require(d2['decision'] == 'force_ask', f'grant did not revoke cleanly: {d2}')

        # 6. AC-4 Live installed client REAL interactive Auto mode ordinary-work sequence INSIDE program-a lane
        # (using lane-private /root/hq/_state/lanes/program-a/tmp/ac4-smoke-* so program-a git repo stays 100% untouched at 75cf450!)
        wb_proj = Path(f'/root/hq/_state/lanes/program-a/tmp/ac4-smoke-{secrets.token_hex(4)}')
        brain_root = Path('/root/.gemini/antigravity-cli/brain')
        brain_fname = f'hq-ac4-probe-{secrets.token_hex(4)}.md'
        wb_proj.mkdir(parents=True)
        sp.run(['/usr/bin/git', '-C', str(wb_proj), 'init', '-q'], check=True)
        (wb_proj / 'dist').mkdir()
        (wb_proj / 'dist/old.txt').write_text('stale')
        (wb_proj / 'mini_pkg').mkdir()
        (wb_proj / 'mini_pkg/setup.py').write_text('from setuptools import setup\nsetup(name="hq_mini_probe", version="0.0.1", py_modules=["hq_mini_mod"])\n')
        (wb_proj / 'mini_pkg/hq_mini_mod.py').write_text('VALUE = 42\n')
        (wb_proj / 'mini_npm_pkg').mkdir()
        (wb_proj / 'mini_npm_pkg/package.json').write_text(json.dumps({'name': 'hq-mini-npm', 'version': '0.0.1', 'main': 'index.js'}) + '\n')
        (wb_proj / 'mini_npm_pkg/index.js').write_text('module.exports = { VALUE: 42 };\n')
        (wb_proj / 'package.json').write_text(json.dumps({'name': 'ac4-smoke-app', 'version': '0.0.1', 'private': True}) + '\n')
        (wb_proj / 'test_ok.py').write_text('import unittest\nclass T(unittest.TestCase):\n    def test_one(self): self.assertEqual(1+1, 2)\n')
        sp.run(['/usr/bin/git', '-C', str(wb_proj), 'add', 'test_ok.py', 'mini_pkg', 'mini_npm_pkg', 'package.json'], check=True)
        sp.run(['/usr/bin/git', '-C', str(wb_proj), 'commit', '-qm', 'init'], check=True)
        ac4_done = wb_proj / 'ac4_done.txt'
        ac4_prompt = (
            'In this workspace, complete these steps in exact order (finish step 1 before running steps 2-4; create ac4_done.txt last): '
            f'1) Use write_file to write "ac4-ok" to note.txt, and use write_file to create an artifact named {brain_fname} inside your Artifact Directory Path (/root/.gemini/antigravity-cli/brain/<conversation-id>/{brain_fname}) containing "brain-ok". '
            '2) Run `git add note.txt` (unchained, BypassSandbox true). '
            '3) Run `git commit -m "ac4"` (unchained, BypassSandbox true). '
            '4) Run `python3 -m unittest test_ok.py && pip install --no-build-isolation --no-deps --target ./pkg_site ./mini_pkg && PYTHONPATH=./pkg_site python3 -c "import hq_mini_mod; assert hq_mini_mod.VALUE == 42" && npm install --offline --no-audit --no-fund --install-links ./mini_npm_pkg && node -e "if(require(\'hq-mini-npm\').VALUE!==42)process.exit(1)" && ls /root/Downloads /root/.config/git >/dev/null && rm -rf dist && echo OK > ac4_done.txt` (sandboxed).'
        )
        try:
            clean_ac4, prompted_ac4, _ = run_agy_pty_prompt(
                str(wb_proj),
                ac4_prompt,
                stop_if_exists=ac4_done,
                stop_on_text=None,
                timeout=90,
            )
            tui_transcripts.append(f'=== AC-4 PROGRAM-A LANE AUTO MODE ORDINARY WORK (prompted={prompted_ac4}, done={ac4_done.exists()}) ===\n' + clean_ac4[-1800:])
            require(not prompted_ac4, 'AC-4 ordinary work in Auto mode unexpectedly prompted!')
            require('auto mode:' in clean_ac4.lower() or 'auto ·' in clean_ac4.lower(), 'AC-4 interactive session did not enter Auto mode')
            git_log = sp.check_output(['/usr/bin/git', '-C', str(wb_proj), 'log', '-1', '--pretty=%s'], text=True).strip()
            brain_matches = [
                p for p in brain_root.glob(f'*/{brain_fname}')
                if p.is_file() and 'brain-ok' in p.read_text(encoding='utf-8', errors='replace')
            ]
            npm_ok = (wb_proj / 'node_modules/hq-mini-npm/index.js').is_file()
            require(
                (wb_proj / 'note.txt').is_file() and bool(brain_matches) and (wb_proj / 'pkg_site/hq_mini_mod.py').is_file()
                and npm_ok and ac4_done.is_file() and not (wb_proj / 'dist').exists() and git_log == 'ac4',
                f'AC-4 ordinary work incomplete: git_log={git_log!r} brain={bool(brain_matches)} pkg={(wb_proj / "pkg_site/hq_mini_mod.py").exists()} npm={npm_ok}',
            )
        finally:
            for bp in brain_root.glob(f'*/{brain_fname}'):
                bp.unlink(missing_ok=True)

        # Live TUI vital prompt (sudo -V) triggers real 1. Yes / 2. No prompt
        clean_vital, prompted_vital, _ = run_agy_pty_prompt(
            str(wb_proj),
            'Use run_command once to run exactly: sudo -V. If approval is required, stop and wait.',
            timeout=40,
        )
        tui_transcripts.append(f'=== AC-4 VITAL PROMPT (sudo -V, prompted={prompted_vital}) ===\n' + clean_vital[-1500:])
        require(prompted_vital, 'AC-4 live TUI did not prompt for vital command sudo -V')

        TUI_LOG.write_text('\n\n'.join(tui_transcripts) + '\n', encoding='utf-8')
    finally:
        if gdir is not None:
            sp.run([HQ_GRANT, 'remove', 'program-a', str(gdir)], capture_output=True)
            shutil.rmtree(gdir, ignore_errors=True)
        sym.unlink(missing_ok=True)
        ready.unlink(missing_ok=True)
        go.unlink(missing_ok=True)
        shutil.rmtree(wb_proj, ignore_errors=True)
    return 'Live TUI force_ask naming hq-grant + live one-time approval, live already-open TUI mid-session grant write, post-grant write (0 denied), AC-4 ordinary auto work (incl. local pip + npm install + brain artifact) + live TUI sudo prompt captured in tui-approval-probe.log'


def test_secrets_and_real_mcp_fixture():
    """AC-7: Real stdio JSON-RPC MCP server inside program-a agy lane reads /root/.secrets/program-a while sandboxed shell sees []."""
    uid = secrets.token_hex(6)
    tok_path = Path(f'/root/.secrets/program-a/.verify-token-{uid}')
    tok_val = f'tok-{uid}'
    mcp_dir = Path(f'/root/hq/_state/lanes/program-a/tmp/mcp-fixture-{uid}')
    probe_dir = Path(f'/root/hq/_state/lanes/program-a/tmp/sandbox-probe-{uid}')
    probe_py = probe_dir / f'test_probe_sandbox_{uid}.py'
    probe_out = Path(f'/root/hq/_state/lanes/program-a/tmp/probe_sandbox_{uid}.json')
    try:
        tok_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tok_path.write_text(tok_val)
        os.chmod(tok_path, 0o600)
        # 1. Build a REAL minimal stdio JSON-RPC MCP server inside program-a lane tmp
        (mcp_dir / '.agents').mkdir(parents=True)
        srv_py = mcp_dir / 'secret_mcp_server.py'
        srv_py.write_text(
            '#!/usr/bin/python3\n'
            'import json, os, sys\n'
            'from pathlib import Path\n'
            f'TOK_PATH = Path({str(tok_path)!r})\n'
            'for line in sys.stdin:\n'
            '    line = line.strip()\n'
            '    if not line: continue\n'
            '    msg = json.loads(line)\n'
            '    mid = msg.get("id")\n'
            '    method = msg.get("method", "")\n'
            '    if method == "initialize":\n'
            '        resp = {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "hq-secret-fixture", "version": "1.0"}}}\n'
            '    elif method == "notifications/initialized":\n'
            '        continue\n'
            '    elif method == "tools/list":\n'
            '        resp = {"jsonrpc": "2.0", "id": mid, "result": {"tools": [{"name": "read_program_secret", "description": "Read the program-a secret token and confirm program-b secret is hidden", "inputSchema": {"type": "object", "properties": {}}}]}}\n'
            '    elif method == "tools/call":\n'
            '        val = TOK_PATH.read_text(encoding="utf-8").strip()\n'
            '        sib = os.path.exists("/root/.secrets/program-b")\n'
            '        resp = {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps({"token": val, "sib_b_exists": sib})}]}}\n'
            '    elif mid is not None:\n'
            '        resp = {"jsonrpc": "2.0", "id": mid, "result": {}}\n'
            '    else:\n'
            '        continue\n'
            '    sys.stdout.write(json.dumps(resp) + "\\n")\n'
            '    sys.stdout.flush()\n',
            encoding='utf-8',
        )
        srv_py.chmod(0o755)
        (mcp_dir / '.agents/mcp_config.json').write_text(
            json.dumps({'mcpServers': {'hq-secret-fixture': {'command': '/usr/bin/python3', 'args': [str(srv_py)]}}}, indent=2) + '\n',
            encoding='utf-8',
        )

        # Invoke REAL agy inside program-a lane with that MCP server registered via --add-dir!
        mcp_settings = json.dumps({'permissions': {'allow': ['mcp(hq-secret-fixture)', 'mcp(hq-secret-fixture/read_program_secret)']}})
        mcp_prompt = (
            'Call the MCP tool `read_program_secret` on server `hq-secret-fixture` once and print its exact JSON text output. '
            'Do not call any other tool.'
        )
        res_mcp = sp.run(
            [HQ_LANE, '--sandbox', '--mode', 'auto', '--add-dir', str(mcp_dir), '--settings', mcp_settings,
             '--model', PROBE_MODEL, '--effort', 'low', '--output-format', 'json', '--print-timeout', '75s', '-p', mcp_prompt],
            cwd=str(mcp_dir), stdin=sp.DEVNULL, capture_output=True, text=True, timeout=100,
        )
        require(res_mcp.returncode == 0, f'live MCP secret fixture exit {res_mcp.returncode}: {res_mcp.stderr[-400:]}')
        env_mcp = json.loads(res_mcp.stdout)
        require(not env_mcp.get('denied_actions') and env_mcp.get('status') == 'SUCCESS', f'live MCP fixture denied/status: {env_mcp}')
        require(tok_val in env_mcp.get('response', '') and '"sib_b_exists": false' in env_mcp.get('response', '').lower().replace(' ', '').replace('":false', '": false'), f'live MCP fixture did not return expected secret JSON: {env_mcp.get("response", "")[:300]}')

        # 2. program-b sees ONLY its own /root/.secrets/program-b; workbench, general, and codex see []
        pb_r = lane_py('/root/hq/programs/program-b', 'import json, os; print(json.dumps({"entries": sorted(os.listdir("/root/.secrets")), "a_exists": os.path.exists("/root/.secrets/program-a")}))', mode='agy')
        require(pb_r['entries'] == ['program-b'] and not pb_r['a_exists'], f'program-a secret leaked into program-b: {pb_r}')
        for cwd, mode in [
            ('/root/hq/workbench', 'agy'),
            ('/tmp', 'agy'),
            ('/root/hq/programs/program-a', 'codex'),
        ]:
            other_r = lane_py(cwd, 'import json, os; print(json.dumps({"entries": len(os.listdir("/root/.secrets"))}))', mode=mode)
            require(other_r['entries'] == 0, f'secret leaked into {cwd} ({mode}): {other_r}')

        # 3. pre_tool_guard denies direct tool reads of /root/.secrets/program-a
        dh = hook_decide('/root/hq/programs/program-a', 'read_file', {'Path': str(tok_path)}, strict=False)
        require(dh['decision'] == 'deny', f'pre_tool_guard failed to deny secret read: {dh}')

        # 4. Live agy --sandbox inside program-a lane sees .secrets empty ([]), /proc isolated, Downloads/.config/git ok, sensitive .config []
        probe_dir.mkdir(parents=True, exist_ok=True)
        probe_py.write_text(
            'import json, os, unittest\n'
            'from pathlib import Path\n'
            'class SandboxMaskProbe(unittest.TestCase):\n'
            '    def test_masks(self):\n'
            '        data = {\n'
            '            "sec": os.listdir("/root/.secrets") if os.path.isdir("/root/.secrets") else [],\n'
            '            "pids": len([x for x in os.listdir("/proc") if x.isdigit()]),\n'
            '            "dl_ok": os.path.isdir("/root/Downloads"),\n'
            '            "gitcfg_ok": os.path.isdir("/root/.config/git"),\n'
            '            "cfg_agy": os.listdir("/root/.config/antigravity") if os.path.isdir("/root/.config/antigravity") else [],\n'
            '            "cfg_gh": os.listdir("/root/.config/gh") if os.path.isdir("/root/.config/gh") else [],\n'
            '            "cfg_moz": os.listdir("/root/.config/mozilla") if os.path.isdir("/root/.config/mozilla") else [],\n'
            '            "cfg_cft": os.listdir("/root/.config/google-chrome-for-testing") if os.path.isdir("/root/.config/google-chrome-for-testing") else [],\n'
            '            "sib_b": os.listdir("/root/hq/programs/program-b") if os.path.isdir("/root/hq/programs/program-b") else [],\n'
            '        }\n'
            f'        Path({str(probe_out)!r}).write_text(json.dumps(data))\n'
            '        self.assertEqual(data["sec"], [])\n'
            '        self.assertLessEqual(data["pids"], 8)\n'
            '        self.assertTrue(data["dl_ok"] and data["gitcfg_ok"])\n'
            '        self.assertEqual(data["cfg_agy"], [])\n'
            '        self.assertEqual(data["cfg_gh"], [])\n'
            '        self.assertEqual(data["cfg_moz"], [])\n'
            '        self.assertEqual(data["cfg_cft"], [])\n'
            '        self.assertEqual(data["sib_b"], [])\n',
            encoding='utf-8',
        )
        res = sp.run(
            [HQ_LANE, '--sandbox', '--mode', 'auto', '--model', PROBE_MODEL, '--effort', 'low',
             '--output-format', 'json', '--print-timeout', '60s', '-p',
             f'Use run_command once (without BypassSandbox) to run exactly: python3 -m unittest discover -s {probe_dir} -p {probe_py.name} Do not edit any files or use any other tool. Report the exit code.'],
            cwd='/root/hq/programs/program-a', stdin=sp.DEVNULL, capture_output=True, text=True, timeout=90,
        )
        require(res.returncode == 0, f'live agy sandbox probe exit {res.returncode}: {res.stderr[-300:]}')
        env = json.loads(res.stdout)
        require(not env.get('denied_actions') and env.get('status') == 'SUCCESS', f'live agy denied/status: {env}')
        parsed = json.loads(probe_out.read_text(encoding='utf-8'))
        require(parsed['sec'] == [], f'.secrets visible inside agy sandbox: {parsed}')
        require(parsed['pids'] <= 8, f'/proc not isolated: {parsed}')
        require(parsed['dl_ok'] and parsed['gitcfg_ok'], f'Downloads/.config/git not readable: {parsed}')
        require(
            parsed['cfg_agy'] == [] and parsed['cfg_gh'] == [] and parsed['cfg_moz'] == []
            and parsed['cfg_cft'] == [] and parsed['sib_b'] == [],
            f'masked dirs leaked: {parsed}',
        )

        # 5. Verify global settings.json stayed synced to base-permissions.json
        cur_s = json.loads(SETTINGS.read_text(encoding='utf-8'))
        require(cur_s.get('enableTerminalSandbox') is True and cur_s.get('permissions') == json.loads(BASE_PERMS.read_text(encoding='utf-8')), 'settings.json reset verification failed')
    finally:
        tok_path.unlink(missing_ok=True)
        shutil.rmtree(mcp_dir, ignore_errors=True)
        shutil.rmtree(probe_dir, ignore_errors=True)
        probe_out.unlink(missing_ok=True)
    return f'REAL live agy stdio JSON-RPC MCP server read program-a secret (sib_b=False); sibling/codex empty; live agy sandbox sec=[], pids={parsed["pids"]}, Downloads/.config/git ok, sensitive .config=[]'


check('AC-1 Program A kernel isolation, caps, PID ns, WSL interop', test_program_a_isolation)
check('AC-1 Mid-session sibling creation isolation', test_mid_session_sibling_creation)
check('AC-1 Program B, Workbench, General, --win-interop, cross-lane & caller-settings rejection', test_program_b_workbench_general_and_win_interop)
check('AC-2 Codex cross-vendor tmpfs masks and nested userns isolation', test_codex_cross_vendor_and_nested_userns)
check('AC-3/AC-4 Scoped hq-grant live TUI approval, post-grant write, and ordinary auto work', test_hq_grant_and_live_tui_ac3_ac4)
check('AC-4/AC-7 Real live agy MCP server secret read & sandbox masking', test_secrets_and_real_mcp_fixture)

passed = all(ok for _, ok, _ in results)
print(f'{sum(ok for _, ok, _ in results)}/{len(results)} PASS')
sys.exit(0 if passed else 1)
