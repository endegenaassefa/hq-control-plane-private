#!/usr/bin/env python3
"""Read-only architectural probes on agy 1.5.24 namespaces, sandbox mounts, and settings persistence."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='agy-probe-') as d:
    # 1. Test if agy --sandbox works inside outer unshare with CAP_SYS_ADMIN dropped
    r1 = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
        '/bin/bash', '-c',
        'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace --inh-caps -all -- '
        'agy --sandbox --model gemini-4-hydrogen --effort low --print-timeout 45s --output-format json '
        '-p "Run pwd using run_command without BypassSandbox. Report the exact output or error."'
    ], cwd=d, capture_output=True, text=True, timeout=60)
    print("=== PROBE 1: agy --sandbox inside dropped-CAP_SYS_ADMIN mount+pid ns ===")
    print("rc:", r1.returncode)
    print("stdout:", r1.stdout[-900:])
    print("stderr:", r1.stderr[-400:])

    # 2. Test if agy --sandbox works inside unshare --user --map-root-user --mount
    #    (where CAP_SYS_ADMIN is dropped in init_user_ns? Wait: inside a child userns, can bwrap/agy create nested userns?)
    r2 = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
        '/bin/bash', '-c',
        'mount -t tmpfs -o size=4k,ro tmpfs /mnt && '
        'setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace --inh-caps -all -- '
        'unshare --user --map-root-user --mount -- true'
    ], cwd=d, capture_output=True, text=True, timeout=20)
    print("\n=== PROBE 2: nested userns after dropping CAP_SYS_ADMIN ===")
    print("rc:", r2.returncode, "out:", r2.stdout.strip(), "err:", r2.stderr.strip())

    # 3. Test what Antigravity's built-in sandbox mounts for program-a vs program-b vs Downloads vs .config
    #    when passed lane-specific --settings
    settings = json.loads(Path('/root/.gemini/antigravity-cli/settings.json').read_text())
    perms = settings['permissions']
    perms['allow'] = [r for r in perms['allow'] if r not in (
        'write_file(/root/hq/programs)',
        'write_file(/root/hq/workbench)',
        'write_file(/root/hq/_state)'
    )]
    perms['allow'] += [
        'write_file(/root/hq/programs/program-a)',
        'read_file(/root/Downloads)',
        'read_file(/root/.config)'
    ]
    perms['deny'] += [
        'read_file(/root/hq/programs/program-b)',
        'write_file(/root/hq/_shared)',
        'write_file(/root/hq/_state)'
    ]
    r3 = subprocess.run([
        'agy', '--sandbox', '--add-dir', '/root/hq/programs/program-a',
        '--model', 'gemini-4-hydrogen', '--effort', 'low', '--print-timeout', '45s', '--output-format', 'json',
        '--settings', json.dumps({'permissions': perms}),
        '-p', 'Use run_command once without BypassSandbox to run: grep -E "/root/hq|/root/Downloads|/root/\\.config" /proc/self/mounts. Print the exact lines.'
    ], cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=60)
    print("\n=== PROBE 3: Antigravity native sandbox mounts with lane --settings ===")
    print("rc:", r3.returncode)
    print("stdout:", r3.stdout[-1800:])
    print("stderr:", r3.stderr[-400:])

    # 4. Test what happens on rename() over a single-file bind mount in Linux (sanity check)
    src = Path(d) / 'src.json'
    dst = Path(d) / 'dst.json'
    src.write_text('{"a":1}')
    dst.write_text('{"b":2}')
    r4 = subprocess.run([
        'unshare', '--mount', '--propagation', 'private', '--',
        '/bin/bash', '-c',
        f'mount --bind {src} {dst} && python3 -c "import os; open(\'{dst}.tmp\',\'w\').write(\'x\'); os.replace(\'{dst}.tmp\', \'{dst}\')"'
    ], capture_output=True, text=True, timeout=15)
    print("\n=== PROBE 4: atomic rename over single-file bind mount ===")
    print("rc:", r4.returncode, "err:", r4.stderr.strip())

    # 5. Test if agy CLI supports project-level .gemini/settings.json or workspace settings
    # Check agy help / docs or env vars for settings override
    r5 = subprocess.run(['agy', '--sandbox', '--model', 'gemini-4-hydrogen', '--effort', 'low',
                         '--print-timeout', '30s', '--output-format', 'json', '-p', '/permissions'],
                        cwd='/root/hq/programs/program-a', capture_output=True, text=True, timeout=45)
    print("\n=== PROBE 5: /permissions output ===")
    print("rc:", r5.returncode)
    print("stdout:", r5.stdout[-1200:])
    print("stderr:", r5.stderr[-300:])
