#!/usr/bin/env python3
"""Verify .agents/settings.json discovery and selective ~/.config unmasking with sensitive subdirs still masked."""
import json
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='agy-probe2-') as d:
    p = Path(d)
    (p / '.agents').mkdir()
    (p / '.agents' / 'settings.json').write_text(json.dumps({'permissions': {'allow': ['command(echo agents-marker)']}}))
    r1 = subprocess.run([
        'agy', '--sandbox', '--model', 'gemini-4-hydrogen', '--effort', 'low',
        '--print-timeout', '25s', '--output-format', 'json', '-p', '/permissions'
    ], cwd=d, capture_output=True, text=True, timeout=40)
    print("agents-marker in /permissions:", 'agents-marker' in r1.stdout)

    settings = json.loads(Path('/root/.gemini/antigravity-cli/settings.json').read_text())
    perms = settings['permissions']
    perms['allow'] = [r for r in perms['allow'] if r not in (
        'write_file(/root/hq/programs)', 'write_file(/root/hq/workbench)', 'write_file(/root/hq/_state)'
    )]
    perms['allow'] += ['write_file(/root/hq/programs/program-a)', 'read_file(/root/Downloads)', 'read_file(/root/.config)']
    perms['deny'] += [
        'read_file(/root/.config/antigravity)',
        'read_file(/root/.config/gh)',
        'read_file(/root/.config/mozilla)',
        'read_file(/root/.config/google-chrome-for-testing)',
        'write_file(/root/.config/antigravity)',
        'write_file(/root/.config/gh)',
        'write_file(/root/.config/mozilla)',
        'write_file(/root/.config/google-chrome-for-testing)',
    ]
    r2 = subprocess.run([
        'agy', '--sandbox', '--add-dir', '/root/hq/programs/program-a',
        '--model', 'gemini-4-hydrogen', '--effort', 'low', '--print-timeout', '45s', '--output-format', 'json',
        '--settings', json.dumps({'permissions': perms}),
        '-p', 'Use run_command once without BypassSandbox to run: grep -E "/root/\\.config|/root/Downloads" /proc/self/mounts && ls -A /root/.config/antigravity /root/.config/gh /root/.config/mozilla 2>&1. Print exact output.'
    ], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=60)
    print("rc:", r2.returncode)
    print("stdout:", r2.stdout[-1800:])
    print("stderr:", r2.stderr[-300:])
