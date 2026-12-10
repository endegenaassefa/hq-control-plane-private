#!/usr/bin/env python3
"""Test nested unshare --user --map-root-user --mount running codex exec with antigravity-cli masked."""
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='cx-nested-') as d:
    p = Path(d)
    subprocess.run(['git', '-C', d, 'init', '-q'], check=True)
    (p / 'a.txt').write_text('x\n')
    subprocess.run(['git', '-C', d, 'add', '.'], check=True)
    subprocess.run(['git', '-C', d, 'commit', '-qm', 'init'], check=True)

    inner = p / 'inner.sh'
    inner.write_text(
        '#!/bin/bash\nset -euo pipefail\n'
        'mount -t tmpfs -o size=4k,ro tmpfs /root/.gemini/antigravity-cli\n'
        f'exec /root/bin/codex exec --sandbox workspace-write --ephemeral --cd {d} '
        '-m gpt-6.2-sol -c model_reasoning_effort="low" '
        '"Run ls -A /root/.gemini/antigravity-cli | wc -l and python3 -c \\"import os; print(os.getuid(), 1+1)\\". Report both outputs."\n'
    )
    inner.chmod(0o700)

    r = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
        '/bin/bash', '-c',
        f'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod --inh-caps -all -- '
        f'unshare --user --map-root-user --mount -- {inner}'
    ], capture_output=True, text=True, timeout=60)
    print("rc:", r.returncode)
    print("stdout:", r.stdout[-600:])
    print("stderr:", r.stderr[-400:])
