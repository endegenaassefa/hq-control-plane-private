#!/usr/bin/env python3
"""Verify whether codex exec --sandbox workspace-write works inside a dropped-CAP_SYS_ADMIN mount+PID namespace."""
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='codex-ns-probe-') as d:
    p = Path(d)
    subprocess.run(['git', '-C', d, 'init', '-q'], check=True)
    (p / 'hello.txt').write_text('hello\n')
    subprocess.run(['git', '-C', d, 'add', '.'], check=True)
    subprocess.run(['git', '-C', d, 'commit', '-qm', 'init'], check=True)
    r = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
        '/bin/bash', '-c',
        'mount --bind /root/hq /root/hq && mount -o remount,ro,bind /root/hq && '
        'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace --inh-caps -all -- '
        f'/root/bin/codex exec --sandbox workspace-write --ephemeral --cd {d} -m gpt-6.2-sol -c model_reasoning_effort=\\"low\\" '
        '"Run pwd and try touch /root/hq/should-fail; report pwd and whether /root/hq write failed."'
    ], capture_output=True, text=True, timeout=60)
    print("rc:", r.returncode)
    print("stdout:", r.stdout[-800:])
    print("stderr:", r.stderr[-500:])
