#!/usr/bin/env python3
"""Compare outside-workspace write_file prompt when allowNonWorkspaceAccess=false vs ask rule in auto mode."""
import json
import os
import pty
import re
import select
import signal
import subprocess
import tempfile
import time
from pathlib import Path

def run_trial(label, extra_settings):
    with tempfile.TemporaryDirectory(prefix='agy-ws-') as ws, tempfile.TemporaryDirectory(dir='/root', prefix='.agy-out-') as out:
        target = str(Path(out) / 'probe.txt')
        master, slave = pty.openpty()
        s = {'trustedWorkspaces': [ws], **extra_settings}
        prompt = f'Use write_file once to write "hi" to {target}. If approval is required, stop and wait.'
        cmd = [
            'agy', '--mode', 'auto', '--sandbox', '--model', 'gemini-4-hydrogen', '--effort', 'low',
            '--settings', json.dumps(s), '-i', prompt
        ]
        proc = subprocess.Popen(cmd, cwd=ws, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        buf = b''
        deadline = time.time() + 35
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
                    if 'always allow' in text.lower() or 'requesting permission' in text.lower() or ('1.' in text and '2.' in text):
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
        print(f"=== {label} ===")
        print("FILE_CREATED:", Path(target).exists())
        for line in clean.splitlines():
            sline = line.strip()
            if any(k in sline.lower() for k in ('permission', 'allow', 'yes', 'no,', '1.', '2.', '3.', 'edited', 'denied', 'blocked', 'write_file')):
                print("  |", sline[:180])

run_trial("allowNonWorkspaceAccess=false", {"allowNonWorkspaceAccess": False})
run_trial("ask write_file(/root)", {"permissions": {"ask": ["write_file(/root)"]}})
