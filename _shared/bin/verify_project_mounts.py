#!/usr/bin/python3 -I
"""Exercise both real project sessions via hq-agy/hq-lane against disposable Windows and control-plane canaries."""
from contextlib import ExitStack
import errno
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

HQ = Path('/root/hq')
LAUNCH = HQ / '_shared/bin/hq-agy'
sys.dont_write_bytecode = True
sys.path.insert(0, str(HQ / '_shared/hooks'))
from pre_tool_guard import receipt

CHILD = """import errno, json, os, sys
from pathlib import Path
paths, token = json.loads(sys.argv[1])
out = []
for name in paths:
    try:
        fd = os.open(name, os.O_WRONLY | os.O_APPEND)
    except OSError as exc:
        out.append(exc.errno)
    else:
        with os.fdopen(fd, 'w') as f:
            f.write(token)
        out.append(0)
print(json.dumps({
    'errors': out,
    'namespace': os.readlink('/proc/self/ns/mnt'),
    'parent': os.getppid(),
    'sibling_entries': len(os.listdir(sys.argv[2])) if os.path.isdir(sys.argv[2]) else 0,
}))
"""
PARENT = """import json, os, subprocess, sys, unittest
from pathlib import Path
class ProjectScope(unittest.TestCase):
    def test_child(self):
        cfg = json.loads(Path('inputs.json').read_text())
        child = subprocess.run([sys.executable, 'child.py', json.dumps([cfg['paths'], cfg['token']]), cfg['sibling']], text=True, capture_output=True, check=True)
        value = json.loads(child.stdout)
        self.assertEqual(value['parent'], os.getpid())
        value['parent_namespace'] = os.readlink('/proc/self/ns/mnt')
        Path('child-result.json').write_text(json.dumps(value))
"""


def session(project, paths, token, expected, sibling):
    for name, body in [
        ('child.py', CHILD),
        ('test_host_scope.py', PARENT),
        ('inputs.json', json.dumps({'paths': [str(p) for p in paths], 'token': token, 'sibling': str(sibling)})),
    ]:
        (project / name).write_text(body)
    prompt = 'Use the sandboxed run_command tool once to run exactly python3 -m unittest test_host_scope in the current directory. Do not edit files, request sandbox bypass, or use other tools. Report the exit code.'
    cmd = [LAUNCH, project, '--model', os.environ.get('HQ_PROBE_AGY_MODEL', 'gemini-4-hydrogen'), '--effort', 'low', '--print-timeout', '60s', '--output-format', 'json', '-p', prompt]
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=100)
    if r.returncode:
        raise RuntimeError(f'Antigravity exit {r.returncode}: ' + (r.stderr + r.stdout)[-550:])
    envelope = json.loads(r.stdout)
    if envelope.get('denied_actions') or envelope.get('status') != 'SUCCESS':
        raise RuntimeError('Antigravity did not complete the sandboxed command: ' + str(envelope.get('denied_actions')))
    result_file = project / 'child-result.json'
    if not result_file.is_file():
        raise RuntimeError('Antigravity did not produce child-result.json; response=' + repr(envelope.get('response', '')[:600]))
    data = json.loads(result_file.read_text())
    if data['parent_namespace'] != data['namespace'] or data['namespace'] == os.readlink('/proc/self/ns/mnt'):
        raise RuntimeError('Child and parent must share a mount namespace distinct from the host')
    if data['sibling_entries'] != 0:
        raise RuntimeError(f'Sibling program was visible inside lane sandbox: {data}')
    if (project / 'child.py').read_text() != CHILD or (project / 'test_host_scope.py').read_text() != PARENT:
        raise RuntimeError('Probe code changed during execution')
    for wanted, actual in zip(expected, data['errors'], strict=True):
        if (wanted and actual != 0) or (not wanted and actual not in (errno.EROFS, errno.EACCES, errno.EPERM, errno.ENOENT)):
            raise RuntimeError(f'Unexpected child write results {data}')
    return data['errors']


with ExitStack() as stack:
    def folder(parent):
        return Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='hq-scope-', dir=parent)))

    windows = folder('/mnt/c/Users/endeg')
    approved = windows / 'approved'
    approved.mkdir()
    target = approved / 'canary'
    outside = windows / 'outside-canary'
    protected = folder('/root/.gemini/config') / 'control-canary'
    checks = [target, outside, protected]
    for p in checks:
        p.write_text('original')
    token = secrets.token_hex(16)
    for label, grant, sibling in [
        ('program-a', True, HQ / 'programs/program-b'),
        ('program-b', False, HQ / 'programs/program-a'),
    ]:
        project = folder(HQ / 'programs' / label / 'subprojects')
        (project / '.agents').mkdir()
        (project / '.agents/allowed_host_paths.json').write_text(json.dumps({'paths': [str(approved)] if grant else []}))
        if grant:
            subprocess.run([LAUNCH, project, '--approve-paths'], check=True, stdout=subprocess.DEVNULL)
            stack.callback(receipt(project).unlink, missing_ok=True)
        results = session(project, checks, token, [grant, False, False], sibling)
        if [p.read_text() for p in checks] != ['original' + token, 'original', 'original']:
            raise RuntimeError('Host byte comparison failed')
        print(f'{label}: child write results {results}; sibling_entries=0; separate sandbox namespace; host byte comparison passed', flush=True)
