#!/usr/bin/env python3
"""Test how agy 1.5.24 persists Option 3 (Always allow Persist) when settings.json is bind-mounted vs real dir."""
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

with tempfile.TemporaryDirectory(prefix='agy-persist-') as d:
    p = Path(d)
    ws = p / 'ws'; ws.mkdir()
    copy_settings = p / 'lane_settings.json'
    shutil.copy2('/root/.gemini/antigravity-cli/settings.json', copy_settings)
    data = json.loads(copy_settings.read_text())
    data['trustedWorkspaces'] = list(set(data.get('trustedWorkspaces', []) + [str(ws)]))
    data['permissions']['ask'].append('command(echo persist-probe-xyz)')
    copy_settings.write_text(json.dumps(data, indent=2))
    before_text = copy_settings.read_text()

    master, slave = pty.openpty()
    inner = (
        f'mount --bind {copy_settings} /root/.gemini/antigravity-cli/settings.json && '
        f'cd {ws} && '
        f'agy --mode auto --sandbox --model gemini-4-hydrogen --effort low '
        f'-i "Use run_command once with CommandLine exactly: echo persist-probe-xyz"'
    )
    cmd = ['unshare', '--mount', '--propagation', 'private', '--', '/bin/bash', '-c', inner]
    proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    buf = b''
    sent_3 = False
    deadline = time.time() + 40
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
                if not sent_3 and ('3. yes' in text.lower() or 'persist to' in text.lower()):
                    time.sleep(0.5)
                    os.write(master, b'3\r')
                    sent_3 = True
                    time.sleep(6)
                    while select.select([master], [], [], 0.2)[0]:
                        buf += os.read(master, 8192)
                    break
                if not sent_3 and '1. yes' in text.lower() and '2. no' in text.lower():
                    break
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        proc.wait(timeout=5)
        os.close(master)
    clean = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', buf.decode('utf-8', errors='replace'))
    after_text = copy_settings.read_text()
    print("SENT_3:", sent_3)
    print("SETTINGS_CHANGED:", after_text != before_text)
    if after_text != before_text:
        after_json = json.loads(after_text)
        before_json = json.loads(before_text)
        print("ALLOW_DIFF:", set(after_json['permissions']['allow']) - set(before_json['permissions']['allow']))
    for line in clean.splitlines():
        s = line.strip()
        if any(k in s.lower() for k in ('1.', '2.', '3.', 'persist', 'busy', 'error', 'failed', 'echo persist-probe-xyz', 'allow')):
            print("  |", s[:180])
