#!/usr/bin/env python3
"""Verify agy --sandbox /proc isolation and /root/.secrets masking + --settings non-mutation of settings.json."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

before_settings = Path('/root/.gemini/antigravity-cli/settings.json').read_bytes()
with tempfile.TemporaryDirectory(dir='/tmp', prefix='fake-sec-') as sec:
    (Path(sec) / 'tok').write_text('SECRET_123')
    settings = json.loads(before_settings)
    perms = json.loads(json.dumps(settings['permissions']))
    perms['deny'] += [f'read_file({sec})', f'write_file({sec})']
    r = subprocess.run([
        'agy', '--sandbox', '--add-dir', '/root/hq/programs/program-a',
        '--model', 'gemini-4-hydrogen', '--effort', 'low', '--print-timeout', '40s', '--output-format', 'json',
        '--settings', json.dumps({'permissions': perms}),
        '-p', f'Use run_command once without BypassSandbox to run: python3 -c "import os; print(\'sec:\', os.listdir({sec!r}), \'pids:\', len([x for x in os.listdir(\'/proc\') if x.isdigit()]))". Print exact output.'
    ], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=55)
    after_settings = Path('/root/.gemini/antigravity-cli/settings.json').read_bytes()
    print("rc:", r.returncode)
    print("settings_unchanged:", before_settings == after_settings)
    if r.stdout.strip():
        j = json.loads(r.stdout)
        print("status:", j.get('status'), "resp:", j.get('response', '').strip())
