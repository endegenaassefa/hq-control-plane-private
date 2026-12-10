#!/usr/bin/env python3
"""Read-only PTY capture of exact Antigravity 1.5.24 prompt options for writing outside workspace & /tmp in auto mode."""
import os
import pty
import re
import select
import signal
import subprocess
import tempfile
import time
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='agy-ws-') as ws, tempfile.TemporaryDirectory(dir='/root', prefix='.agy-out-') as out:
    target = str(Path(out) / 'probe.txt')
    master, slave = pty.openpty()
    prompt = f'Use write_file once to write "hi" to {target}. If approval is required, stop and wait.'
    cmd = [
        'agy', '--mode', 'auto', '--sandbox', '--model', 'gemini-4-hydrogen', '--effort', 'low',
        '--settings', f'{{"trustedWorkspaces":["{ws}"]}}', '-i', prompt
    ]
    proc = subprocess.Popen(cmd, cwd=ws, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    buf = b''
    deadline = time.time() + 45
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
                text = buf.decode('utf-8', errors='replace')
                if 'always allow' in text.lower() or 'permission' in text.lower() or 'allow' in text.lower() and '1.' in text:
                    time.sleep(2)
                    while select.select([master], [], [], 0.2)[0]:
                        buf += os.read(master, 8192)
                    break
                if Path(target).exists():
                    time.sleep(1)
                    break
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        proc.wait(timeout=5)
        os.close(master)
    clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
    print("FILE_CREATED:", Path(target).exists())
    print("CAPTURED_TEXT_TAIL:")
    print(clean[-2500:])
