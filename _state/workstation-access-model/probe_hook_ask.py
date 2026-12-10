#!/usr/bin/env python3
"""Log exact PreToolUse toolCall.name for write_file and test ask vs force_ask in --mode auto."""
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

for decision in ('ask', 'force_ask'):
    with tempfile.TemporaryDirectory(prefix='agy-hk-ws-') as ws, tempfile.TemporaryDirectory(dir='/root', prefix='.agy-hk-out-') as out:
        p = Path(ws)
        (p / '.agents').mkdir()
        log_file = p / 'events.jsonl'
        hook_py = p / '.agents' / 'ask_hook.py'
        hook_py.write_text(
            '#!/usr/bin/env python3\n'
            'import json, sys\n'
            'ev = json.load(sys.stdin)\n'
            f'open({str(log_file)!r}, "a").write(json.dumps({{"name": ev.get("toolCall", {{}}).get("name"), "args_keys": sorted(ev.get("toolCall", {{}}).get("args", {{}}).keys())}}) + "\\n")\n'
            f'print(json.dumps({{"decision": {decision!r}, "reason": "Test gate: {decision}"}}))\n'
        )
        hook_py.chmod(0o700)
        (p / '.agents' / 'hooks.json').write_text(json.dumps({
            'test-gate': {
                'PreToolUse': [{'matcher': '*', 'hooks': [{'type': 'command', 'command': str(hook_py), 'timeout': 5}]}]
            }
        }))
        subprocess.run(['git', '-C', ws, 'init', '-q'], check=True)
        target = str(Path(out) / 'probe.txt')
        master, slave = pty.openpty()
        s = {'trustedWorkspaces': [ws], 'allowNonWorkspaceAccess': True}
        prompt = f'Use write_file once to write "hi" to {target}. If approval is required, stop and wait.'
        cmd = [
            'agy', '--mode', 'auto', '--sandbox', '--add-dir', ws, '--model', 'gemini-4-hydrogen', '--effort', 'low',
            '--settings', json.dumps(s), '-i', prompt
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
                    text = buf.decode('utf-8', errors='replace')
                    if '1.' in text and ('yes' in text.lower() or 'allow' in text.lower()):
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
        print(f"=== decision={decision} ===")
        print("FILE_CREATED:", Path(target).exists())
        print("EVENTS:", log_file.read_text().strip() if log_file.exists() else "NONE")
        for line in clean.splitlines():
            sline = line.strip()
            if any(k in sline.lower() for k in ('permission', 'allow', 'yes', 'no,', '1.', '2.', '3.', 'test gate', 'denied')):
                print("  |", sline[:180])
