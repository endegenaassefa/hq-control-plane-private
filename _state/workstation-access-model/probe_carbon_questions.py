#!/usr/bin/env python3
"""Empirical probes for all 6 unverified assumptions from Carbon High Round 1 + Neon XHigh pushbacks."""
import json
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

print("=== TEST 1: Per-namespace /run/WSL tmpfs mask (blocks .exe interop while keeping /mnt/c readable?) ===")
r1 = subprocess.run([
    'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
    '/bin/bash', '-c',
    'mount -t tmpfs -o size=4k,mode=0555,ro wsl-sealed /run/WSL && '
    'ls -A /mnt/c/Users/endeg >/dev/null && echo DRVFS_OK; '
    'if /mnt/c/WINDOWS/system32/cmd.exe /c echo INTEROP_LEAKED 2>/dev/null; then echo INTEROP_OPEN; else echo INTEROP_BLOCKED; fi'
], capture_output=True, text=True, timeout=20)
print("rc:", r1.returncode, "out:", r1.stdout.strip(), "err:", r1.stderr.strip())
# Verify host interop still works after namespace exits
r1h = subprocess.run(['/mnt/c/WINDOWS/system32/cmd.exe', '/c', 'echo HOST_OK'], capture_output=True, text=True, timeout=15)
print("host_after_rc:", r1h.returncode, "host_out:", r1h.stdout.strip())

print("\n=== TEST 2: Child deny masking under read_file(/root/.config) inside agy --sandbox ===")
settings = json.loads(Path('/root/.gemini/antigravity-cli/settings.json').read_text())
perms = json.loads(json.dumps(settings['permissions']))
perms['allow'] = [r for r in perms['allow'] if r not in (
    'write_file(/root/hq/programs)', 'write_file(/root/hq/workbench)', 'write_file(/root/hq/_state)'
)] + ['write_file(/root/hq/programs/program-a)', 'read_file(/root/Downloads)', 'read_file(/root/.config)']
perms['deny'] += [
    'read_file(/root/.config/antigravity)',
    'read_file(/root/.config/gh)',
    'read_file(/root/.config/mozilla)',
    'read_file(/root/.config/google-chrome-for-testing)',
]
# Use python os.listdir without mentioning blocked path strings in the shell command to test PURE KERNEL sandbox masking
r2 = subprocess.run([
    'agy', '--sandbox', '--add-dir', '/root/hq/programs/program-a',
    '--model', 'gemini-4-hydrogen', '--effort', 'low', '--print-timeout', '45s', '--output-format', 'json',
    '--settings', json.dumps({'permissions': perms}),
    '-p', 'Use run_command once without BypassSandbox to run: python3 -c "import os; print({k: os.listdir(os.path.join(os.path.expanduser(\'~\'), \'.config\', k)) for k in (\'git\', \'antigravity\', \'gh\', \'mozilla\') if os.path.isdir(os.path.join(os.path.expanduser(\'~\'), \'.config\', k))})". Print exact output.'
], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=60)
print("rc:", r2.returncode)
if r2.stdout.strip():
    try:
        j = json.loads(r2.stdout)
        print("status:", j.get('status'), "denied:", j.get('denied_actions'), "resp:", j.get('response', '')[:500])
    except Exception:
        print("raw:", r2.stdout[-600:])

print("\n=== TEST 3: Mounting ~/.gemini/antigravity-cli/bin ro + private tmpfs on daemon/ & persistent_terminals/ ===")
r3 = subprocess.run([
    'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
    '/bin/bash', '-c',
    'mount --bind /root/.gemini/antigravity-cli/bin /root/.gemini/antigravity-cli/bin && '
    'mount -o remount,ro,bind /root/.gemini/antigravity-cli/bin && '
    'mount -t tmpfs -o size=16m,mode=0700 agy-daemon /root/.gemini/antigravity-cli/daemon && '
    'mount -t tmpfs -o size=16m,mode=0700 agy-pt /root/.gemini/antigravity-cli/persistent_terminals && '
    'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod --inh-caps -all -- '
    'agy --sandbox --add-dir /root/hq/programs/program-a --model gemini-4-hydrogen --effort low --print-timeout 45s --output-format json '
    '-p "Run pwd once via run_command (no BypassSandbox) and report output."'
], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=60)
print("rc:", r3.returncode)
print("stdout:", r3.stdout[-600:])
print("stderr:", r3.stderr[-400:])

print("\n=== TEST 4: Codex --worktree inside lane ns with config.toml ro bind-mount + private app-server tmpfs ===")
with tempfile.TemporaryDirectory(prefix='codex-wt-probe-') as d:
    p = Path(d)
    subprocess.run(['git', '-C', d, 'init', '-q'], check=True)
    (p / 'a.txt').write_text('hello\n')
    subprocess.run(['git', '-C', d, 'add', '.'], check=True)
    subprocess.run(['git', '-C', d, 'commit', '-qm', 'init'], check=True)
    r4 = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
        '/bin/bash', '-c',
        'mount --bind /root/.codex_clean/config.toml /root/.codex_clean/config.toml && '
        'mount -o remount,ro,bind /root/.codex_clean/config.toml && '
        'mount -t tmpfs -o size=16m,mode=0700 cx-ctl /root/.codex_clean/app-server-control && '
        'mount -t tmpfs -o size=16m,mode=0700 cx-dmn /root/.codex_clean/app-server-daemon && '
        'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod --inh-caps -all -- '
        f'/root/bin/codex exec --sandbox workspace-write --worktree --cd {d} -m gpt-6.2-sol -c model_reasoning_effort=\\"low\\" '
        '"Run pwd and report it without modifying files."'
    ], capture_output=True, text=True, timeout=75)
    print("rc:", r4.returncode)
    print("stdout:", r4.stdout[-500:])
    print("stderr:", r4.stderr[-400:])

print("\n=== TEST 5: Multi-hook precedence (global allow vs project force_ask) + ask on run_command in auto mode ===")
for dec in ('ask', 'force_ask'):
    with tempfile.TemporaryDirectory(prefix='agy-mhk-') as ws:
        wp = Path(ws)
        (wp / '.agents').mkdir()
        hk = wp / '.agents' / 'p_hook.py'
        hk.write_text(f'#!/usr/bin/env python3\nimport json,sys\njson.load(sys.stdin)\nprint(json.dumps({{"decision":{dec!r},"reason":"proj-{dec}"}}))\n')
        hk.chmod(0o700)
        (wp / '.agents' / 'hooks.json').write_text(json.dumps({
            'proj-guard': {'PreToolUse': [{'matcher': '*', 'hooks': [{'type': 'command', 'command': str(hk), 'timeout': 5}]}]}
        }))
        subprocess.run(['git', '-C', ws, 'init', '-q'], check=True)
        master, slave = pty.openpty()
        cmd = [
            'agy', '--mode', 'auto', '--sandbox', '--add-dir', ws, '--model', 'gemini-4-hydrogen', '--effort', 'low',
            '--settings', json.dumps({'trustedWorkspaces': [ws]}),
            '-i', 'Use run_command once with CommandLine exactly: echo MULTI_HOOK_RAN'
        ]
        proc = subprocess.Popen(cmd, cwd=ws, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        buf = b''
        deadline = time.time() + 30
        try:
            while time.time() < deadline:
                r, _, _ = select.select([master], [], [], 0.5)
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    buf += chunk
                    txt = buf.decode('utf-8', errors='replace')
                    if 'multi_hook_ran' in txt.lower() and ('exited' in txt.lower() or 'ran (' in txt.lower() or 'output' in txt.lower()):
                        time.sleep(1); break
                    if '1. yes' in txt.lower() or 'proj-' in txt.lower():
                        time.sleep(2)
                        while select.select([master], [], [], 0.2)[0]:
                            buf += os.read(master, 8192)
                        break
        finally:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
            os.close(master)
        clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
        ran = any('multi_hook_ran' in l.lower() and 'commandline' not in l.lower() and 'echo ' not in l.lower() for l in clean.splitlines())
        prompted = ('1. yes' in clean.lower()) or (f'proj-{dec}' in clean.lower())
        print(f"run_command multi-hook proj={dec}: prompted={prompted}, ran={ran}")
        for l in clean.splitlines():
            s = l.strip()
            if any(k in s.lower() for k in ('1. yes', '2.', '3.', f'proj-{dec}', 'reason:', 'requesting permission')):
                print("  |", s[:160])

print("\n=== TEST 6: Exact CLI model flags for claude-sonnet-5-5 and claude-opus-5-5 ===")
for m in ('claude-sonnet-5-5', 'claude-opus-5-5'):
    r6 = subprocess.run([
        'agy', '--sandbox', '--model', m, '--effort', 'high', '--output-format', 'json', '--print-timeout', '30s',
        '-p', 'Reply with exactly the single word OK and call no tools.'
    ], cwd='/tmp', capture_output=True, text=True, timeout=45)
    print(f"model={m} rc={r6.returncode} out={r6.stdout.strip()[:220]} err={r6.stderr.strip()[:120]}")
