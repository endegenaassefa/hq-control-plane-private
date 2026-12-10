#!/usr/bin/python3
"""Run HQ governance and runtime acceptance checks (full host mode or --sandbox-safe mode)."""
import argparse
import configparser
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import stat
import subprocess as sp
import sys
import tempfile
from types import SimpleNamespace
import uuid

import yaml

H = Path('/root')
HQ = H / 'hq'
S = HQ / '_shared'
B = S / 'bin'
E = HQ / '_state/bootstrap'
GC = H / '.gemini/config'
SETTINGS = H / '.gemini/antigravity-cli/settings.json'
BASE_PERMS = S / 'templates/base-permissions.json'
CODEX = H / '.codex_clean/config.toml'
SCHEMA = S / 'templates/audit.schema.json'
ADMIN_HOOKS = HQ / '.agents/hooks.json'

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--sandbox-safe', action='store_true', help='Run only read-only/sandbox-safe checks without writing /root/hq or requiring CAP_SYS_ADMIN')
parser.add_argument('--out', default=None, help='Optional JSON output path (defaults to phase7-results.json in full host mode)')
OPTS = parser.parse_args()
SANDBOX_SAFE = OPTS.sandbox_safe

results = []
commands = []
uid = uuid.uuid4().hex[:12]
tmp = Path(tempfile.mkdtemp(prefix='hq-verify-'))
owner = HQ / '_state' / ('hook-fixture-' + uid)
project = HQ / 'programs/program-b/subprojects' / ('hq-verify-' + uid)
samples = {}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)
    return detail


def run(argv, *, data=None, cwd=None, expect=0, timeout=120, env=None):
    args = [str(v) for v in argv]
    res = sp.run(args, cwd=cwd, input=data, text=True, capture_output=True, timeout=timeout, env=env)
    stdout = res.stdout.strip()
    summary = (stdout or res.stderr.strip())[-420:]
    commands.append({'command': shlex.join(args), 'exit_code': res.returncode, 'output_summary': summary})
    if data is not None:
        commands[-1]['stdin'] = data
    if cwd is not None:
        commands[-1]['cwd'] = str(cwd)
    if res.returncode != expect:
        raise RuntimeError(f'{args[0]} exit {res.returncode}: ' + (res.stderr or stdout)[-500:])
    return stdout


def check(label, fn):
    start = len(commands)
    try:
        info = fn()
    except Exception as err:
        status = 'FAIL'
        info = str(err)
    else:
        status = 'PASS'
    results.append(dict(check=label, status=status, evidence=str(info or 'exit 0'), commands=commands[start:]))
    print(f'{status}  {label}  {info or ""}', flush=True)


def git(p, *args):
    return run(['/usr/bin/git', '-C', p, *args])


def hook(name, payload, expected, strict=True, script_override=None):
    script = script_override or (S / 'hooks' / ('pre_tool_guard.py' if name == 'PreToolUse' else 'stop_anti_cheat_guard.py'))
    env = dict(os.environ)
    if strict:
        env['HQ_STRICT_SANDBOX'] = '1'
    else:
        env.pop('HQ_STRICT_SANDBOX', None)
    out = json.loads(run([script], data=json.dumps(payload), cwd=str(tmp), env=env))
    require(out.get('decision') == expected, f'{out}; expected {expected}')
    if expected == 'continue' and script_override is None:
        require('pytest.mark.skip' in out.get('reason', ''), 'missing exact finding')
    return json.dumps(out)[:300]


def pre(tool, args, expected, cwd=HQ / 'workbench', *, strict=True):
    event = {**samples['PreToolUse'], 'cwd': str(cwd), 'workspacePaths': [str(cwd)]}
    event['toolCall'] = {**event['toolCall'], 'name': tool, 'args': args}
    return hook('PreToolUse', event, expected, strict)


def stop(path, expected, **extra):
    event = {
        **samples['Stop'],
        'cwd': str(path),
        'workspacePaths': [str(path)],
        'executionNum': 0,
        'fullyIdle': True,
        'continuationActive': False,
        **extra,
    }
    return hook('Stop', event, expected)


def sample_events():
    for name in ('Stop', 'PreToolUse'):
        rows = (E / 'hook-samples' / (name + '.jsonl')).read_text().splitlines()
        samples[name] = json.loads(rows[-1])
        require(samples[name]['hookEventName'] == name, 'incorrect live hook event')
    return 'Captured run_command and Stop stdin from the installed client'


def rule(path):
    raw = path.read_bytes()
    require(len(raw) < 24000, 'rule exceeds size ceiling')
    parts = raw.decode().split('---', 2)
    require(len(parts) == 3 and parts[0] == '', 'missing YAML delimiters')
    meta = yaml.safe_load(parts[1])
    require(all(re.fullmatch('[a-z][a-z0-9_]*', key) for key in meta), 'invalid frontmatter keys')
    require(meta['trigger'] in ('always_on', 'model_decision'), 'invalid trigger')
    if meta['trigger'] == 'model_decision':
        require(bool(meta['description']), 'missing description')
    return f'{len(raw)} bytes, {meta["trigger"]}'


def paths_check():
    bad_prefix = b'/home/' + b'root'
    candidates = [BASE_PERMS, ADMIN_HOOKS, HQ / 'AGENTS.md', SETTINGS, CODEX, GC / 'hooks.json', GC / 'mcp_config.json', H / '.hq_env', H / '.bashrc', H / '.profile', H / '.zshenv']
    files = []
    for c in candidates:
        try:
            if c.is_file() and not c.is_symlink():
                files.append(c)
        except OSError:
            pass
    for tree in [S, HQ / 'programs', HQ / 'workbench']:
        for current, dirs, names in os.walk(tree, followlinks=False):
            dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__', '.system', 'node_modules', '.venv') and not (Path(current) / d).is_symlink()]
            for name in names:
                f = Path(current) / name
                if f.suffix in ('.sh', '.py', '.json', '.toml', '.md') and not f.is_symlink():
                    files.append(f)
    found = []
    for f in files:
        try:
            if bad_prefix in f.read_bytes():
                found.append(str(f))
        except OSError:
            pass
    require(not found, 'incorrect home prefix: ' + str(found))
    return f'{len(files)} files checked'


def wsl():
    p = Path('/mnt/c/Users/endeg/.wslconfig')
    bak = sorted((HQ / '_state').glob('wslconfig.bak.*'))[-1]

    def load(path):
        raw = path.read_bytes()
        enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'
        c = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=('#', ';'))
        c.read_string(raw.decode(enc))
        return c

    prev = load(bak)
    current = load(p)
    keys = {'networkingmode': 'mirrored', 'dnstunneling': 'true', 'autoproxy': 'true', 'firewall': 'true'}
    for k, v in keys.items():
        require(current['wsl2'][k] == v, k)
    for group in prev:
        for k, v in prev[group].items():
            if group.lower() != 'wsl2' or k not in keys:
                require(current[group][k] == v, k)
    return f'Four keys verified against {bak.name}'


def make_fixture():
    owner.mkdir()
    git(owner, 'init', '-q')
    (owner / 'test_tracked.py').write_text('def test_ok():\n    assert True\n')
    git(owner, 'add', '.')
    git(owner, 'commit', '-qm', 'Track baseline')
    git(owner, 'worktree', 'add', '--quiet', '--detach', str(tmp / 'linked'), 'HEAD')
    return git(tmp / 'linked', 'rev-parse', '--path-format=absolute', '--git-common-dir')


def test_stop(tracked, reason):
    repo = tmp / 'linked'
    path = repo / ('test_tracked.py' if tracked else 'test_new.py')
    original = path.read_bytes() if path.exists() else None
    try:
        with path.open('a') as f:
            f.write('\n@pytest.mark.skip\ndef test_pending():\n    pass\n')
        return stop(repo, 'continue', terminationReason=reason)
    finally:
        if original is None:
            path.unlink()
        else:
            path.write_bytes(original)


def stop_ceiling():
    p = tmp / 'linked' / 'test_retry.py'
    p.write_text('@pytest.mark.skip\n')
    try:
        for i in (0, 1, 2):
            stop(p.parent, 'continue', executionNum=i)
        stop(p.parent, 'allow', executionNum=3)
        stop(p.parent, 'allow', fullyIdle=False)
        for reason in ('ERROR', 'max_steps_exceeded', 'MAX_INVOCATIONS', 'MAX_FORCED_INVOCATIONS'):
            stop(p.parent, 'allow', terminationReason=reason)
    finally:
        p.unlink()
    return 'Retries 0–2, ceiling 3, busy background task and four termination reasons verified'


def subproject():
    run([B / 'new-subproject.sh', 'program-b', project.name, '--inherit', 'all', '--own-git'])
    parent = HQ / 'programs/program-b'
    for kind in ('rules', 'skills'):
        data = json.loads((project / '.agents' / (kind + '.json')).read_text())
        require(data['entries'] == [{'path': str(parent / '.agents' / kind)}], kind + ' entries')
        if (parent / '.agents' / (kind + '.json')).exists():
            require({'path': str(parent / '.agents' / (kind + '.json'))} in data['inherits'], 'missing manifest inheritance')
    require((project / '.git').is_dir(), 'missing own Git')
    require((project / '.agents/skills').is_symlink() and (project / '.agents/skills').resolve() == parent / '.agents/skills', 'Codex skill link')
    meta = json.loads((project / '.agents/subproject.json').read_text())
    require(meta['inherit'] == 'all', 'subproject.json inherit mismatch')
    for rel in ('AGENTS.md', '.agents/hooks.json', '.agents/mcp_config.json'):
        if (parent / rel).exists():
            require((project / rel).resolve() == parent / rel, rel)
    return 'Both manifests, subproject.json, independent Git and Codex discovery links verified'


def inheritance_modes():
    """Verify AC-6: --inherit all, custom (--plugins-only without symlink bypass), none, workbench, and non-TTY exit 2."""
    module = runpy.run_path(str(B / 'hq_tasks.py'))
    parent = tmp / 'program-fixture'
    parent.mkdir()
    git(parent, 'init', '-q')
    (parent / 'subprojects').mkdir()
    for kind in ('rules', 'skills', 'plugins'):
        (parent / '.agents' / kind).mkdir(parents=True)
        (parent / '.agents' / (kind + '.json')).write_text(json.dumps({'entries': [{'path': str(parent / '.agents' / kind)}]}))
    for rel in ('AGENTS.md', '.agents/hooks.json', '.agents/mcp_config.json'):
        (parent / rel).write_text('Domain instructions' if rel == 'AGENTS.md' else '{}')
    (parent / '.agents/skills/domain').mkdir()
    (parent / '.agents/skills/domain/SKILL.md').write_text('Domain skill')
    for pn in ('p1', 'p2'):
        (parent / '.agents/plugins' / pn).mkdir()
        (parent / '.agents/plugins' / pn / 'plugin.json').write_text(json.dumps({'name': pn}))

    # 1. --inherit all
    module['new_project'](SimpleNamespace(program='program-a', slug='child-all', inherit='all', include=None, plugins_only=None, skills_only=None, own_git=True), parent)
    c_all = parent / 'subprojects/child-all'
    for kind in ('rules', 'skills', 'plugins'):
        manifest = parent / '.agents' / (kind + '.json')
        require(json.loads((c_all / '.agents' / manifest.name).read_text())['inherits'] == [{'path': str(manifest)}], f'all {kind} inherits')
        require((c_all / '.agents' / kind).is_symlink(), f'all {kind} dir link missing')
    for rel in ('AGENTS.md', '.agents/hooks.json', '.agents/mcp_config.json', '.agents/skills/domain/SKILL.md'):
        require((c_all / rel).resolve() == parent / rel, 'all link ' + rel)

    # 2. --inherit custom --include skills,plugins --plugins-only p1 (NO raw plugins symlink bypass!)
    module['new_project'](SimpleNamespace(program='program-a', slug='child-custom', inherit='custom', include='skills,plugins', plugins_only='p1', skills_only=None, own_git=False), parent)
    c_cust = parent / 'subprojects/child-custom'
    require((c_cust / '.git').is_dir(), 'custom must auto-init .git')
    require(not os.path.lexists(c_cust / '.agents/plugins'), 'filtered plugins MUST NOT create raw directory symlink bypass')
    pjson = json.loads((c_cust / '.agents/plugins.json').read_text())
    require(pjson['entries'] == [{'path': str(parent / '.agents/plugins'), 'include_only': ['p1']}], 'plugins.json entries include_only mismatch')
    require(pjson['inherits'] == [{'path': str(parent / '.agents/plugins.json'), 'include_only': ['p1']}], 'plugins.json inherits include_only mismatch')
    require((c_cust / '.agents/skills').is_symlink(), 'unfiltered skills should still link')
    require(not os.path.lexists(c_cust / '.agents/rules.json') and not os.path.lexists(c_cust / 'AGENTS.md'), 'unselected categories leaked')
    require(json.loads((c_cust / '.agents/subproject.json').read_text())['plugins_only'] == ['p1'], 'subproject.json plugins_only mismatch')

    # 3. --inherit none (clean room with own .git)
    module['new_project'](SimpleNamespace(program='program-a', slug='child-none', inherit='none', include=None, plugins_only=None, skills_only=None, own_git=False), parent)
    c_none = parent / 'subprojects/child-none'
    require((c_none / '.git').is_dir(), 'none must auto-init .git')
    require(sorted(p.name for p in (c_none / '.agents').iterdir()) == ['subproject.json'], 'none mode must not inherit anything')
    require(not os.path.lexists(c_none / 'AGENTS.md'), 'none mode leaked AGENTS.md')

    # 4. workbench subproject
    wb_fixture = tmp / 'workbench-fixture'
    wb_fixture.mkdir()
    module['new_project'](SimpleNamespace(program='workbench', slug='wb-clean', inherit='none', include=None, plugins_only=None, skills_only=None, own_git=False), wb_fixture)
    require((wb_fixture / 'wb-clean/.git').is_dir(), 'workbench none must auto-init .git')

    # 5. Non-TTY missing --inherit fails fast with exit 2
    run([B / 'new-subproject.sh', 'workbench', 'non-tty-fail-' + uid], expect=2)
    return 'all (with plugins), custom (plugins-only p1 without symlink bypass), none clean-room, workbench, and non-TTY exit 2 verified'


def host_approval():
    d = tmp / 'approved-host'
    d.mkdir()
    (project / '.agents/allowed_host_paths.json').write_text(json.dumps({'paths': [str(d)]}))
    manifest = project / '.agents/allowed_host_paths.json'
    run([B / 'hq-agy', project, '--approve-paths'])
    try:
        pre('view_file', {'Path': str(d / 'x')}, 'auto_approve', project)
        pre('write_file', {'TargetFile': str(d / 'x')}, 'auto_approve', project)
        pre('write_file', {'TargetFile': '/mnt/c/Users/endeg/test.txt'}, 'deny', project, strict=True)
        pre('write_file', {'TargetFile': '/mnt/c/Users/endeg/test.txt'}, 'force_ask', project, strict=False)
        pre('view_file', {'Path': str(tmp / 'approved-host-other' / 'x')}, 'allow', project)
        pre('view_file', {'Path': '/mnt/g/x'}, 'deny', project)
        manifest.write_text(json.dumps({'paths': [str(d)], 'allow_unsandboxed_commands': True}))
        for cmd in ('id', 'sudo true', 'apt list', 'apt-get update', 'rm -rf x', 'git push', 'ls /mnt/g', 'ls /root/.gemini'):
            pre('run_command', {'CommandLine': cmd, 'BypassSandbox': True}, 'deny', project)
        for prot in ('/mnt/g', '//mnt/g', '/mnt/c/Users/endeg/AppData', '/root/hq/_shared', '/root/.gemini', '/root/.ssh', '/root/.secrets'):
            manifest.write_text(json.dumps({'paths': [prot]}))
            run([B / 'hq-agy', project, '--approve-paths'], expect=1)
        manifest.write_text(json.dumps({'paths': [str(tmp)]}))
        run([B / 'hq-agy', project, '-p', '/hooks'], expect=1)
        pre('write_file', {'Path': str(tmp / 'x')}, 'deny', project)
    finally:
        name = hashlib.sha256(os.fsencode(project)).hexdigest() + '.json'
        (GC / 'hq-host-grants' / name).unlink(missing_ok=True)
    return 'Approved direct write; outside-lane strict deny/interactive force_ask; bypass denials; protected mounts and manifest expansion rejected'


def base_permissions_and_settings():
    base = json.loads(BASE_PERMS.read_text(encoding='utf-8'))
    for req_allow in ('read_file(/root/hq)', 'read_file(/root/Downloads)', 'read_file(/root/.config)', 'write_file(/root/.cache/ai-shared)', 'mcp(chrome-devtools-headless)'):
        require(req_allow in base['allow'], f'base-permissions missing allow {req_allow}')
    for forbidden_broad in ('write_file(/root/hq/programs)', 'write_file(/root/hq/programs/program-a)', 'write_file(/root/hq/programs/program-b)', 'write_file(/root/hq/workbench)', 'write_file(/root/hq/_state)'):
        require(forbidden_broad not in base['allow'], f'base-permissions still has broad allow {forbidden_broad}')
    expected_deny = {
        'read_file(/mnt/g)', 'read_file(/root/legacy_quarantine)', 'read_file(/root/.ssh)', 'read_file(/root/.aws)',
        'read_file(/root/.gnupg)', 'read_file(/root/.secrets)', 'read_file(/root/.codex_clean/auth.json)',
        'read_file(/root/.codex_clean/sessions)', 'read_file(/root/.codex_clean/history.jsonl)',
        'read_file(/root/.gemini/antigravity-cli/antigravity-oauth-token)', 'read_file(/root/.config/antigravity)',
        'read_file(/root/.config/gh)', 'read_file(/root/.config/mozilla)', 'read_file(/root/.config/google-chrome)',
        'read_file(/root/.config/google-chrome-for-testing)', 'read_file(/root/.config/chromium)',
        'read_file(/root/.mozilla)', 'read_file(/mnt/c/Users/endeg/AppData/Local/Google/Chrome)',
        'read_file(/mnt/c/Users/endeg/AppData/Local/Chromium)',
        'read_file(/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge)', 'read_file(/mnt/c/Users/endeg/AppData/Roaming/Mozilla)',
        'write_file(/mnt/g)', 'write_file(/root/legacy_quarantine)', 'write_file(/root/.ssh)', 'write_file(/root/.aws)',
        'write_file(/root/.gnupg)', 'write_file(/root/.secrets)', 'write_file(/root/.codex_clean/auth.json)',
        'write_file(/root/.codex_clean/sessions)', 'write_file(/root/.codex_clean/history.jsonl)',
        'write_file(/root/.gemini/antigravity-cli/antigravity-oauth-token)', 'write_file(/root/.config/antigravity)',
        'write_file(/root/.config/gh)', 'write_file(/root/.config/mozilla)', 'write_file(/root/.config/google-chrome)',
        'write_file(/root/.config/google-chrome-for-testing)', 'write_file(/root/.config/chromium)',
        'write_file(/root/.mozilla)', 'write_file(/mnt/c/Users/endeg/AppData/Local/Google/Chrome)',
        'write_file(/mnt/c/Users/endeg/AppData/Local/Chromium)',
        'write_file(/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge)', 'write_file(/mnt/c/Users/endeg/AppData/Roaming/Mozilla)',
        'write_file(/root/.gemini/config)', 'write_file(/root/.gemini/AGENTS.md)',
        'write_file(/root/.gemini/antigravity-cli/settings.json)', 'write_file(/root/.gemini/antigravity-cli/builtin)',
        'write_file(/root/.gemini/antigravity-cli/mcp)', 'write_file(/root/.gemini/antigravity-cli/updater)',
        'write_file(/root/.codex_clean)', 'write_file(/root/.hq_env)',
    }
    missing_denies = sorted(expected_deny - set(base['deny']))
    require(not missing_denies, f'base-permissions missing required baseline deny rules: {missing_denies}')
    expected_ask = {
        'write_file(/root/hq/_shared)', 'command(sudo)', 'command(apt)', 'command(apt-get)',
        'command(cargo install)', 'command(git push)', 'command(rm -rf)', 'command(ollama)',
        'command(huggingface-cli download)', 'command(hf_transfer)', 'command(docker pull)',
        'command(docker build)', 'command(npm install -g)', 'command(pipx install)',
    }
    removed_ask = {'write_file(/mnt/c/Users)', 'command(pip install)', 'command(uv pip install)', 'command(npm install)', 'command(pnpm add)'}
    require(set(base['ask']) == expected_ask and len(base['ask']) == 14, 'base-permissions exact 14 ask rules mismatch')
    require(expected_ask.isdisjoint(base['allow']) and expected_ask.isdisjoint(base['deny']), 'ask rules must be disjoint from allow and deny')
    require(removed_ask.isdisjoint(base['ask']) and removed_ask.isdisjoint(base['deny']), 'permission-refinement regression detected')

    if not SANDBOX_SAFE:
        require(SETTINGS.is_file() and not SETTINGS.is_symlink(), f'live settings.json missing: {SETTINGS}')
    if SETTINGS.is_file():
        cur_full = json.loads(SETTINGS.read_text(encoding='utf-8'))
        require(cur_full.get('enableTerminalSandbox') is True, 'settings.json enableTerminalSandbox must be true')
        require(cur_full.get('allowNonWorkspaceAccess') is True, 'settings.json allowNonWorkspaceAccess must be true')
        require(cur_full.get('permissions') == base, 'live settings.json permissions drifted from base-permissions.json')
        return f'base-permissions.json & live settings.json synced ({len(base["allow"])} allow, {len(base["deny"])} deny, {len(base["ask"])} ask)'
    return f'base-permissions.json validated ({len(base["allow"])} allow, {len(base["deny"])} deny, {len(base["ask"])} ask)'


def two_tier(strict):
    target = 'weekly-report.txt'
    file_args = {'Path': target, 'Content': 'Audit /root/.ssh and /root/hq/_shared', 'Target': '/root/.gemini', 'Replacement': '/mnt/g'}

    def test(name, args, expected):
        return pre(name, args, expected, strict=strict)

    test('write_file', file_args, 'allow')
    # CONTROL mutation in non-admin lane (workbench) is ALWAYS deny!
    test('write_file', {**file_args, 'Path': str(S / 'example')}, 'deny')
    # Read-only python3 -c open(p) and git -C /root/hq tag -l targeting CONTROL are allowed when sandboxed (BypassSandbox=False)!
    test('run_command', {'CommandLine': "python3 -c 'print(open(\"/root/hq/_shared/templates/base-permissions.json\").read()[:5])'"}, 'allow')
    test('run_command', {'CommandLine': 'git -C /root/hq tag -l'}, 'allow')
    test('run_command', {'CommandLine': 'git -C /root/hq tag evil-tag'}, 'deny')
    # Mutating python3 -c open(p, "w") targeting CONTROL is denied!
    test('run_command', {'CommandLine': "python3 -c 'open(\"/root/hq/_shared/pwn\", \"w\").write(\"x\")'"}, 'deny')
    # Structured output finish tool citing vault paths in prose is never falsely blocked!
    test('finish', {'executive_summary': 'Verified /mnt/g and ~/.ssh masks.'}, 'allow')
    # Mutating MCP call outside own lane is denied (strict) or force_ask (interactive)
    test('call_mcp_tool', {'ServerName': 'fs', 'ToolName': 'write_file', 'Arguments': {'path': '/var/tmp/outside.txt'}}, 'deny' if strict else 'force_ask')
    for path in (
        '/mnt/g/item', '/root/legacy_quarantine/private', '~/.aws/key', '~/.gnupg/key', '~/.ssh/key',
        '/root/.secrets/program-a/tok', '/root/.config/antigravity/x', '/root/.config/gh/hosts.yml',
        '/root/.gemini/antigravity-cli/antigravity-oauth-token',
        '~/.codex_clean/auth.json', '~/.codex_clean/sessions/id', '~/.codex_clean/history.jsonl',
        '~/.config/microsoft-edge/Default', '/mnt/c/Users/test/Google Drive/private',
    ):
        test('view_file', {'Path': path}, 'deny')
        test('run_command', {'CommandLine': f'ls "{path}"', 'BypassSandbox': True}, 'deny')
    for command in (
        'npm install -g example', 'npm -g install example', 'npm --global install example',
        'docker pull example', 'docker build .', 'ollama list', 'pipx install example',
        'huggingface-cli download example', 'hf_transfer',
        'sudo -V', 'apt --version', 'apt-get --version', 'cargo install --help',
        'git push --help', 'git --no-pager push origin main', 'git --no-optional-locks push origin main', 'git -C repo -P push',
        'rm -rf /var/tmp/outside-example', 'cmd.exe /c echo hi',
    ):
        test('run_command', {'CommandLine': command}, 'deny' if strict else 'force_ask')
    # In-lane rm -rf dist is smooth (zero prompts); cd/subshell/pushd outside lane + relative rm -rf fail closed!
    test('run_command', {'CommandLine': 'rm -rf dist'}, 'allow')
    for bad_rm in (
        'cd /var/tmp && rm -rf outside-example',
        '(cd /var/tmp && rm -rf outside-example)',
        'pushd /var/tmp && rm -rf outside-example',
    ):
        test('run_command', {'CommandLine': bad_rm}, 'deny' if strict else 'force_ask')
    for command in (
        'pwd', 'python3 -V', 'git status', '/usr/bin/git status', 'git commit -m maintenance', '/usr/bin/git commit -m maintenance',
        'curl --version', 'curl --head https://example.invalid', 'curl -s https://example.invalid', 'curl -fsSL https://example.invalid',
        'curl -sS -H "Accept: application/json" https://example.invalid', 'curl -o out.json https://example.invalid',
        '.venv/bin/pytest', '.venv/bin/pip install requests',
    ):
        test('run_command', {'CommandLine': command, 'BypassSandbox': True}, 'deny' if strict else 'allow')
    # Real symlinked program-a .venv/bin/python -V -> allow interactively, while .venv/bin/python evil.py -> force_ask
    if (HQ / 'programs/program-a/.venv/bin/python').exists():
        pre('run_command', {'CommandLine': '.venv/bin/python -V', 'BypassSandbox': True}, 'deny' if strict else 'allow', cwd=HQ / 'programs/program-a', strict=strict)
        pre('run_command', {'CommandLine': '.venv/bin/python evil.py', 'BypassSandbox': True}, 'deny' if strict else 'force_ask', cwd=HQ / 'programs/program-a', strict=strict)
    # Symlink traversal canonicalization: <symlink>/../outside must resolve symlink BEFORE '..' (never lexical normpath!)
    sym_dir = tmp / 'sym-canon-lane'
    sym_dir.mkdir(exist_ok=True)
    sym_link = sym_dir / 'sublink'
    if not sym_link.exists() and not sym_link.is_symlink():
        sym_link.symlink_to('/var/tmp/nonexistent-subdir-canon')
    ptg_mod = runpy.run_path(str(S / 'hooks/pre_tool_guard.py'))
    canon_escape = ptg_mod['canonical']('sublink/../escaped.txt', str(sym_dir), fold=False)
    require(canon_escape == '/var/tmp/escaped.txt', f'canonical collapsed .. before symlink resolution: {canon_escape!r}')
    # Unrecognized, script-executing, global-install, option-escaping, or compound unsandboxed commands ALWAYS fail closed
    for bad_unsandboxed in (
        'custom-unknown-tool --mutate',
        'pwd && custom-unknown-tool --mutate',
        'touch in_lane && custom-unknown-tool --mutate',
        'python3 evil_script.py',
        'bash evil_script.sh',
        "python3 -c \"import pathlib; pathlib.Path.home().joinpath('pwn').write_text('x')\"",
        'curl -o /var/tmp/outside.json https://example.invalid',
        'curl --etag-save /var/tmp/etag.txt https://example.invalid',
        'curl --hsts /var/tmp/hsts.txt https://example.invalid',
        'curl --alt-svc /var/tmp/alt.txt https://example.invalid',
        'curl --libcurl /var/tmp/out.c https://example.invalid',
        'curl -K /var/tmp/curl.cfg https://example.invalid',
        'curl file:///etc/passwd',
        'pip install --user requests',
        'uv pip install --system requests',
        'pytest --junitxml=/var/tmp/report.xml',
        'python3 -m pytest --basetemp=/var/tmp/bt',
    ):
        test('run_command', {'CommandLine': bad_unsandboxed, 'BypassSandbox': True}, 'deny' if strict else 'force_ask')
    for executable in ('ask-codex.sh', 'run-verified-task.sh'):
        test('run_command', {'CommandLine': str(B / executable), 'BypassSandbox': True}, 'auto_approve' if strict else 'allow')
    return 'File targets, prose, read-only python open(), mutating python open(), vaults, vital force_ask/deny, in-lane rm -rf, and both wrappers verified'


def unborn_scan():
    repo = tmp / 'unborn'
    repo.mkdir()
    git(repo, 'init', '-q')
    (repo / 'feature.py').write_text('raise NotImplementedError\n')
    args = [str(S / 'hooks/anti_cheat_scan.py'), str(repo)]
    read_fd, write_fd = os.pipe()
    try:
        result = sp.run(args, stdin=read_fd, capture_output=True, text=True, timeout=5)
    finally:
        os.close(read_fd)
        os.close(write_fd)
    commands.append({'command': shlex.join(args), 'exit_code': result.returncode, 'output_summary': result.stdout.strip()})
    require(result.returncode == 1 and str(repo / 'feature.py') + ':1:' in result.stdout, 'unborn scan missed its stub')
    return result.stdout.strip()


def shell_env():
    expression = 'test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null'
    run(['bash', '-c', expression])
    for file in (H / '.bashrc', H / '.profile'):
        require(file.read_text().splitlines()[0].startswith('[ -f "$HOME/.hq_env" ] && . "$HOME/.hq_env"'), 'startup placement')
        run(['env', '-i', 'HOME=/root', 'PATH=/usr/bin:/bin', 'bash', '-c', '. "$1"; bash -c "$2"', 'bash', file, expression])
    if (H / '.zshenv').is_file():
        run(['env', '-i', 'HOME=/root', 'PATH=/usr/bin:/bin', 'zsh', '-c', expression])
    # Verify interactive codex shell function delegates to hq-lane --codex
    fn_def = run(['bash', '-c', '. /root/.hq_env && declare -f codex'])
    require('/root/hq/_shared/bin/hq-lane --codex' in fn_def, 'codex wrapper function missing in .hq_env')
    return 'Inherited Bash, clean Bash startup files, fresh noninteractive zsh, and .hq_env codex wrapper verified'


def root_config():
    code = (
        'import tomllib, sys\n'
        'c = tomllib.load(open(sys.argv[1], "rb"))\n'
        'assert c["model_reasoning_effort"] == "medium" and c["project_doc_max_bytes"] == 65536\n'
        'projs = c.get("projects", {})\n'
        'for p in ("/root/hq", "/root/hq/programs/program-a", "/root/hq/programs/program-b", "/root/hq/workbench"):\n'
        '    assert projs.get(p, {}).get("trust_level") == "trusted", f"untrusted {p}"\n'
        'print(c["model"], c["model_reasoning_effort"], c["project_doc_max_bytes"], len(projs))\n'
    )
    return run(['/usr/bin/python3.11', '-c', code, CODEX])


def codex_host_targets():
    agents_md = H / '.codex_clean/AGENTS.md'
    skills_dir = H / '.codex_clean/skills'
    require(agents_md.is_file() and not agents_md.is_symlink(), '~/.codex_clean/AGENTS.md must be a regular non-symlink file for ro bind-mount')
    require(agents_md.read_bytes() == (S / 'AGENTS.master.md').read_bytes(), '~/.codex_clean/AGENTS.md content drifted from AGENTS.master.md')
    require(skills_dir.is_dir() and not skills_dir.is_symlink(), '~/.codex_clean/skills must be a real non-symlink directory for ro bind-mount')
    require((H / '.agents/skills').is_symlink() and (H / '.agents/skills').resolve(strict=True) == S / 'skills', '~/.agents/skills symlink mismatch')
    return 'Regular synced AGENTS.md + real skills dir + ~/.agents/skills symlink verified'


def guards_live():
    o = json.loads(run(['/root/hq/_shared/bin/hq-lane', '--output-format', 'json', '--print-timeout', '20s', '-p', '/hooks'], cwd=HQ / 'workbench'))
    for file in ('pre_tool_guard.py', 'stop_anti_cheat_guard.py'):
        require(file in o['response'], f'hook {file} not registered')
    return o['response'].strip()[:300]


def libs():
    args = json.loads((GC / 'mcp_config.json').read_text())['mcpServers']['chrome-devtools-headless']['args']
    binary = args[args.index('--executablePath') + 1]
    res = run(['ldd', binary])
    require('not found' not in res, 'missing Chromium dependency')
    return run([binary, '--version'])


def admin_seat_unit_checks():
    """Sandbox-safe unit check of admin_pre_tool_guard.py and admin_common.py without mutating /root/hq."""
    admin_pre = S / 'hooks/admin_pre_tool_guard.py'
    ev_ro = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git --no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -C /root/hq status --short'}}}
    hook('PreToolUse', ev_ro, 'allow', strict=False, script_override=admin_pre)
    ev_ro_bare = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git --no-optional-locks -C /root/hq status --short'}}}
    hook('PreToolUse', ev_ro_bare, 'force_ask', strict=False, script_override=admin_pre)
    ev_tag = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git -c core.fsmonitor=false -c core.hooksPath=/dev/null -C /root/hq tag -l'}}}
    hook('PreToolUse', ev_tag, 'allow', strict=False, script_override=admin_pre)
    pre('run_command', {'CommandLine': 'git -C /root/hq tag -l'}, 'allow', cwd=HQ, strict=False)
    ev_fin = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'finish', 'args': {'summary': 'Checked /mnt/g'}}}
    hook('PreToolUse', ev_fin, 'allow', strict=False, script_override=admin_pre)
    ev_vs_safe = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': '/root/hq/_shared/bin/verify-hq-setup.sh --sandbox-safe'}}}
    hook('PreToolUse', ev_vs_safe, 'allow', strict=False, script_override=admin_pre)
    ev_vs_mut = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': '/root/hq/_shared/bin/verify-hq-setup.sh'}}}
    hook('PreToolUse', ev_vs_mut, 'force_ask', strict=False, script_override=admin_pre)
    ev_py = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'python3 -c "print(1)"'}}}
    hook('PreToolUse', ev_py, 'force_ask', strict=False, script_override=admin_pre)
    ev_wr = {**samples['PreToolUse'], 'cwd': '/root/hq', 'workspacePaths': ['/root/hq'], 'toolCall': {'name': 'write_file', 'args': {'Path': '/root/hq/AGENTS.md'}}}
    hook('PreToolUse', ev_wr, 'force_ask', strict=False, script_override=admin_pre)
    ev_non = {**samples['PreToolUse'], 'cwd': '/root/hq/programs/program-a', 'workspacePaths': ['/root/hq/programs/program-a'], 'toolCall': {'name': 'write_file', 'args': {'Path': '/root/hq/programs/program-a/x'}}}
    hook('PreToolUse', ev_non, 'allow', strict=False, script_override=admin_pre)
    return 'Admin Seat PreToolUse strict cwd activation, tag -l, finish, verify-hq-setup --sandbox-safe, and write/interpreter force_ask verified'


# Always run sample_events first so hook checks have genuine payloads
check('Genuine Antigravity event records', sample_events)

if not SANDBOX_SAFE:
    for link, target in [
        (GC / 'rules', S / 'rules'),
        (GC / 'skills', S / 'skills'),
        (H / '.codex', H / '.codex_clean'),
        (H / '.agents/skills', S / 'skills'),
        (H / '.gemini/AGENTS.md', S / 'AGENTS.master.md'),
        (H / 'bin/agy', B / 'hq-lane'),
    ]:
        check(str(link), lambda p=link, q=target: require(p.is_symlink() and p.resolve(strict=True) == q, str(q)))
    check('Codex clean host targets', codex_host_targets)
    check('Routing rule discoverable', lambda: require((GC / 'rules/dynamic-routing.md').is_file(), 'dynamic-routing.md'))
    check('Single global Antigravity contract', lambda: require(not os.path.lexists(GC / 'AGENTS.md'), 'No duplicate'))
    check('Pre-staged authentication mode', lambda: require(stat.S_IMODE((H / '.codex_clean/auth.json').stat().st_mode) == 0o600, '0600'))
    check('Noninteractive Bash and .hq_env codex wrapper', shell_env)

# Register mandatory configuration checks unconditionally so a missing file FAILS instead of disappearing from the count.
mandatory_json_configs = [BASE_PERMS, SCHEMA, ADMIN_HOOKS] if SANDBOX_SAFE else [SETTINGS, BASE_PERMS, GC / 'hooks.json', GC / 'mcp_config.json', SCHEMA, ADMIN_HOOKS]
for p in mandatory_json_configs:
    check(p.name, lambda p=p: (require(p.is_file(), f'missing mandatory config: {p}'), run(['jq', '-e', 'type=="object"', p]))[1])

if not SANDBOX_SAFE or CODEX.is_file():
    check('Codex root TOML keys and trusted lanes', lambda: (require(CODEX.is_file(), f'missing Codex config: {CODEX}'), root_config())[1])

for name in ('dynamic-routing', 'verification-dossier', 'host-system-touch', 'rollback-and-worktrees'):
    check('Rule ' + name, lambda name=name: rule(S / 'rules' / (name + '.md')))

if not SANDBOX_SAFE:
    def doctor():
        output = run(['/root/bin/codex', 'doctor'])
        summary = next((line.strip() for line in output.splitlines() if re.search(r'\d+ ok.*\d+ warn.*\d+ fail', line)), None)
        require(summary is not None and re.search(r'\b0 fail\b', summary), 'doctor summary unavailable or failures')
        return summary
    check('Codex doctor', doctor)
    check('Effective hook registration', guards_live)
    check('Root sandbox enforcement for both CLIs', lambda: run([sys.executable, B / 'verify_sandboxes.py'], timeout=200))

for path in (
    '/mnt/g/x',
    '/mnt/c/Users/endeg/AppData/Local/Google/Chrome/x',
    '/mnt/c/Users/endeg/AppData/Local/Chromium/x',
    '/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge/x',
    '/mnt/c/Users/endeg/AppData/Roaming/Mozilla/x',
    '/root/.config/google-chrome/x',
    '/root/.config/google-chrome-for-testing/x',
    '/root/.config/antigravity/x',
    '/root/.config/gh/x',
    '/root/.secrets/x',
    '/root/.mozilla/x',
):
    def denied(p=path):
        require('read_file(' + p[:-2] + ')' in json.loads(BASE_PERMS.read_text())['deny'], 'missing base-permissions deny')
        return pre('view_file', {'AbsolutePath': p}, 'deny')
    check('Hard deny ' + path[:-2], denied)

check('Control-plane write', lambda: pre('write_file', {'TargetFile': '~/.gemini/x'}, 'deny'))
wrapper = str(B / 'ask-codex.sh')
for title, cmd, expected in [
    ('Arbitrary bypass', 'rm -rf /', 'deny'),
    ('Chained bypass', wrapper + ' && id', 'deny'),
    ('Clean wrapper bypass', wrapper, 'auto_approve'),
]:
    check(title, lambda cmd=cmd, e=expected: pre('run_command', {'CommandLine': cmd, 'BypassSandbox': True}, e))


def trusted_wrapper_scope():
    for executable in ('ask-codex.sh', 'run-verified-task.sh'):
        args = {'CommandLine': str(B / executable), 'BypassSandbox': True}
        pre('run_command', args, 'auto_approve')
        pre('run_command', {**args, 'Arguments': {'FilePath': '/root/.gemini/private'}}, 'deny')
        pre('run_command', {**args, 'CommandLine': str(B / executable) + ' --spec=/root/.codex_clean/auth.json'}, 'deny')
    pre('run_command', {'CommandLine': 'npm install -g example'}, 'deny')
    return 'Both exact executables approved; nested protected arguments, option values and global installer denied'


check('Trusted wrapper arguments and installers', trusted_wrapper_scope)

if not SANDBOX_SAFE:
    def low_space_guard():
        payload = {
            **samples['PreToolUse'],
            'cwd': str(HQ / 'workbench'),
            'workspacePaths': [str(HQ / 'workbench')],
            'toolCall': {'name': 'run_command', 'args': {'BypassSandbox': True, 'CommandLine': str(B / 'ask-codex.sh')}},
        }
        cmd = ['unshare', '--mount', '--propagation', 'private', 'sh', '-ec', 'mount -t tmpfs -o size=1m tmpfs /mnt/c; exec "$1"', 'check', S / 'hooks/pre_tool_guard.py']
        reply = json.loads(run(cmd, data=json.dumps(payload), env={**os.environ, 'HQ_STRICT_SANDBOX': '1'}))
        require(reply == {'decision': 'deny', 'reason': 'Free space below 20 GB'}, f'disk floor did not precede wrapper approval: {reply}')
        env = dict(os.environ)
        env.pop('HQ_STRICT_SANDBOX', None)
        for command, expected in [('df -h', 'allow'), ('rm old-cache.tmp', 'allow'), ('make', 'force_ask'), ('docker pull example', 'deny')]:
            payload['toolCall']['args'] = {'CommandLine': command}
            actual = json.loads(run(cmd, data=json.dumps(payload), env=env))
            require(actual['decision'] == expected, command + ' low-space decision: ' + str(actual))
        return '1 MB filesystem exercised strict wrapper denial, interactive reads, cleanup, build force_ask and installation deny'
    check('Low-disk precedence', low_space_guard)

check('Interactive guard policy', lambda: two_tier(False))
check('Strict guard policy', lambda: two_tier(True))
check('Admin Seat hook unit checks', admin_seat_unit_checks)
check('Unborn repository with an open stdin pipe', unborn_scan)
check('Normal workspace read', lambda: pre('view_file', {'FilePath': 'README.md'}, 'allow'))

if not SANDBOX_SAFE:
    check('HQ-owned linked /tmp checkout', make_fixture)
    for tracked in (True, False):
        for reason in ('model_stop', 'NO_TOOL_CALL'):
            check(('Tracked ' if tracked else 'Untracked ') + reason, lambda t=tracked, r=reason: test_stop(t, r))
    check('Stop ceiling and fullyIdle', stop_ceiling)


def unrelated():
    outside = tmp / 'unrelated'
    outside.mkdir()
    git(outside, 'init', '-q')
    (outside / 'test_a.py').write_text('@pytest.mark.skip\n')
    return stop(outside, 'allow')


def scanner_scope():
    repo = (tmp / 'linked') if not SANDBOX_SAFE else (tmp / 'scan-repo')
    if SANDBOX_SAFE:
        repo.mkdir()
        git(repo, 'init', '-q')
    src = repo / 'feature.py'
    spec = repo / 'SPEC.md'
    report = repo / 'AUDIT_REPORT.md'
    try:
        src.write_text('raise NotImplementedError\n')
        report.write_text('Previous finding: pytest.mark.skip\n')
        finding = run([S / 'hooks/anti_cheat_scan.py', repo], expect=1)
        require(str(src) + ':1:' in finding, 'stub not located')
        spec.write_text('Allowlisted-Patterns:\n- NotImplementedError\n')
        run([S / 'hooks/anti_cheat_scan.py', repo])
    finally:
        for p in (src, spec, report):
            if p.exists():
                p.unlink()
    return 'Production stub with line number, exact SPEC exception and audit narrative verified'


check('Scanner stub and exception', scanner_scope)
check('Unrelated temporary repository', unrelated)
check('Subproject inheritance modes (AC-6)', inheritance_modes)
check('Base permissions and global settings contract', base_permissions_and_settings)

if not SANDBOX_SAFE:
    check('Own-Git subproject', subproject)
    check('Explicit host directory scope', host_approval)
    check('Project sandbox and child isolation across programs', lambda: run([sys.executable, B / 'verify_project_mounts.py'], timeout=220))

for p in sorted(B.glob('*.sh')):
    check('Shell syntax ' + p.name, lambda p=p: run(['bash', '-n', p]))

py_targets = sorted(list(B.glob('*.py')) + list((S / 'hooks').glob('*.py')) + [B / 'hq-lane', B / 'hq-grant', B / 'hq-agy'])
check(
    'Python syntax across HQ scripts and hooks',
    lambda: (
        run(
            [sys.executable, '-m', 'py_compile', *[str(x) for x in py_targets]],
            env={**os.environ, 'PYTHONPYCACHEPREFIX': str(tmp / 'pycache')},
        ),
        f'{len(py_targets)} files compiled',
    )[1],
)
check('Home path correctness', paths_check)

if not SANDBOX_SAFE:
    check('Windows networking merge and backup', wsl)
    check('Chromium shared libraries', libs)

    def mcp_browser():
        servers = json.loads((GC / 'mcp_config.json').read_text())['mcpServers']
        for name in ('chrome-devtools-headless', 'chrome-devtools-win'):
            require([arg for arg in servers[name]['args'] if arg.startswith('chrome-devtools-mcp@')] == ['chrome-devtools-mcp@1.15.0'], name + ' pin')
        out = run([sys.executable, B / 'verify_mcp.py'], timeout=150, env={**os.environ, 'npm_config_offline': 'true'})
        count = re.search(r'(\d+) tools', out)
        require(count and int(count[1]) >= 33 and 'Browser list_pages:' in out, 'MCP tool count or live page missing')
        return out
    check('MCP handshake and actual page', mcp_browser)
    check('Disk floors', lambda: run([B / 'disk-check.sh']))

passed = all(i['status'] == 'PASS' for i in results)
if passed:
    if not SANDBOX_SAFE and owner.exists():
        git(owner, 'worktree', 'remove', str(tmp / 'linked'))
        shutil.rmtree(owner)
    if not SANDBOX_SAFE and project.exists():
        shutil.rmtree(project)
    shutil.rmtree(tmp)
else:
    print('Failure evidence retained at', tmp, owner if owner.exists() else '', project if project.exists() else '')

record = {
    'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'mode': 'sandbox-safe' if SANDBOX_SAFE else 'host',
    'passed': passed,
    'results': results,
}
out_file = Path(OPTS.out) if OPTS.out else (None if SANDBOX_SAFE else E / 'phase7-results.json')
if out_file is not None:
    tmp_out = out_file.with_suffix('.new')
    tmp_out.write_text(json.dumps(record, indent=2) + '\n')
    tmp_out.replace(out_file)

mode_tag = ' [sandbox-safe]' if SANDBOX_SAFE else ''
print(f'{sum(r["status"] == "PASS" for r in results)}/{len(results)} PASS{mode_tag}')
sys.exit(0 if passed else 1)
