#!/usr/bin/python3
"""Shared implementation of the HQ command-line wrappers and multi-model orchestration."""
import argparse
import concurrent.futures
import contextlib
import datetime as dt
import fcntl
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import stat
import subprocess as sp
import sys
import tempfile
import time

import jsonschema

sys.path.insert(0, '/root/hq/_shared/hooks')
from pre_tool_guard import protected as is_hard_protected

HQ = Path('/root/hq')
BIN = HQ / '_shared/bin'
SCHEMA = HQ / '_shared/templates/audit.schema.json'
BASE_PERMS_PATH = HQ / '_shared/templates/base-permissions.json'
HQ_LANE = BIN / 'hq-lane'
REAL_AGY = '/root/research-os/.bin/agy'
REAL_CODEX = '/root/bin/codex'
SETTINGS_PATH = Path('/root/.gemini/antigravity-cli/settings.json')
SETTINGS_LOCK = Path('/root/.gemini/antigravity-cli/.hq-settings.lock')
ACTIVE_MARKER = Path('/run/hq-lane/active')
LEASE_DIR = Path('/run/hq-admin-build')
LEASE_PATH = LEASE_DIR / 'lease.json'
ADMIN_BUILD_LOCK = LEASE_DIR / '.admin-build.lock'
HOST_PROBE_LOCK = LEASE_DIR / '.host-probe.lock'
ROOTS = [HQ / 'programs/program-a', HQ / 'programs/program-b', HQ / 'workbench']
EFFORTS = ('low', 'medium', 'high', 'xhigh')
VALID_INHERIT_CATEGORIES = ('rules', 'skills', 'plugins', 'mcp', 'hooks', 'agents-md')
SAFE_SETTINGS_UI_KEYS = ('$schema', 'colorScheme', 'model', 'notifications', 'trustedWorkspaces')

DEFAULT_ADMIN_LEAD = ('agy', 'gemini-4-neon', 'xhigh')
DEFAULT_ADMIN_STAGE3 = 'gpt:gpt-6.2-astra:xhigh,gemini:gemini-4-carbon:high'
DEFAULT_ADMIN_STAGE4 = 'claude:claude-opus-5-5:high'

DOTFILE_MANIFEST_FILES = (
    '/root/.bashrc',
    '/root/.bash_profile',
    '/root/.bash_login',
    '/root/.profile',
    '/root/.zshenv',
    '/root/.zshrc',
    '/root/.zprofile',
    '/root/.zlogin',
    '/root/.zlogout',
    '/root/.gitconfig',
    '/root/.bash_aliases',
    '/root/.dircolors',
)

EXTERNAL_MANIFEST_FILES = (
    '/root/bin/agy',
    '/root/bin/codex-legacy',
    '/root/.hq_env',
    '/root/.gemini/config/hooks.json',
    '/root/.gemini/config/mcp_config.json',
    '/root/.gemini/antigravity-cli/settings.json',
    '/root/.codex_clean/config.toml',
    '/root/.codex_clean/AGENTS.md',
    '/root/.gemini/AGENTS.md',
    '/root/.agents/skills',
    *DOTFILE_MANIFEST_FILES,
)

ADMIN_AUDITOR_HARD_MASKS = (
    '/mnt/g',
    '/root/legacy_quarantine',
    '/root/.ssh',
    '/root/.aws',
    '/root/.gnupg',
    '/root/.config/gh',
    '/root/.secrets',
    '/run/hq-admin-build',
    '/run/WSL',
    '/mnt/c/Users/endeg/AppData/Local/Google/Chrome',
    '/mnt/c/Users/endeg/AppData/Local/Chromium',
    '/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge',
    '/mnt/c/Users/endeg/AppData/Roaming/Mozilla',
    '/root/.config/mozilla',
    '/root/.config/google-chrome',
    '/root/.config/google-chrome-for-testing',
    '/root/.config/chromium',
    '/root/.mozilla',
)

ADMIN_AUDITOR_HARD_GLOBS = (
    '/mnt/c/Users/*/AppData/Local/Google/Chrome*',
    '/mnt/c/Users/*/AppData/Local/Chromium*',
    '/mnt/c/Users/*/AppData/Local/Microsoft/Edge*',
    '/mnt/c/Users/*/AppData/Roaming/Mozilla',
    '/mnt/c/Users/*/AppData/Local/Mozilla',
    '/root/.config/google-chrome*',
    '/root/.config/microsoft-edge*',
    '/home/*/.config/google-chrome*',
    '/home/*/.config/chromium',
    '/home/*/.config/microsoft-edge*',
    '/home/*/.config/mozilla',
    '/home/*/.mozilla',
)

os.environ['CODEX_HOME'] = '/root/.codex_clean'
os.umask(0o077)


def git(where, *args, binary=False):
    return sp.check_output(
        ['/usr/bin/git', '--no-optional-locks', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null', '-C', str(where), *args],
        text=not binary,
        stdin=sp.DEVNULL,
    )


def atomic(path, data, mode=0o600):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f'Refusing output symlink {path}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data.encode('utf-8') if isinstance(data, str) else data)
        tmp_name = out.name
    os.chmod(tmp_name, mode)
    os.replace(tmp_name, path)


def atomic_exclusive(path, data, mode=0o444):
    """Publish an immutable file atomically via hard-link (fails closed with FileExistsError if target already exists)."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f'Refusing output symlink {path}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data.encode('utf-8') if isinstance(data, str) else data)
        tmp_name = out.name
    try:
        os.chmod(tmp_name, mode)
        os.link(tmp_name, path)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)


def append_record(path, data):
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, 0o600), 'a') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f'Refusing linked or special record {path}')
        stream.write(data)


def lane_for_project(project: Path | None) -> str:
    if project is None:
        return 'general'
    p = project.resolve()
    for name, root in (('program-a', HQ / 'programs/program-a'), ('program-b', HQ / 'programs/program-b'), ('workbench', HQ / 'workbench')):
        if p == root or p.is_relative_to(root):
            return name
    return 'general'


def scratch_root(project: Path | None = None) -> Path:
    env_dir = os.environ.get('HQ_SCRATCH_DIR', '').strip()
    if env_dir:
        candidate = Path(env_dir)
        if candidate.is_absolute():
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
    if ACTIVE_MARKER.is_file():
        lane = lane_for_project(project)
        d = HQ / '_state/lanes' / lane / 'tmp'
        if d.is_dir():
            return d
    if project is not None:
        lane = lane_for_project(project)
        d = HQ / '_state/lanes' / lane / 'tmp'
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        return d
    return HQ / '_state'


def project_audit_parent(project: Path) -> Path:
    """Place HQ project audit snapshots inside lane-private scratch (kernel-hidden from sibling lanes); /tmp only for external live smokes."""
    if any(project.is_relative_to(r) for r in ROOTS):
        return scratch_root(project)
    return Path('/tmp')


def inputs(directory, spec, audit=False):
    project = Path(directory).resolve(strict=True)
    smoke = (
        audit
        and project.parent == Path('/tmp')
        and project.name.startswith('hq-live-smoke-')
        and project.stat().st_uid == os.getuid()
        and stat.S_IMODE(project.stat().st_mode) == 0o700
    )
    if not (any(project.is_relative_to(root) for root in ROOTS) or smoke):
        raise ValueError('Project must be in an approved HQ program/workbench or private live smoke directory')
    spec = Path(spec).resolve(strict=True)
    if not spec.is_relative_to(project) or spec.name != 'SPEC.md' or not spec.is_file():
        raise ValueError('Expected an actual SPEC.md in the project')
    return project, spec


def model_check(model, effort):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', model) or effort not in EFFORTS:
        raise ValueError(f'Invalid model or effort: {model}:{effort}')


def model_family(model: str, cli: str | None = None) -> str:
    m = model.lower()
    if m.startswith(('gpt-', 'o1', 'o3', 'o4', 'codex')) or cli == 'codex':
        return 'gpt'
    if m.startswith('claude'):
        return 'claude'
    if m.startswith('gemini'):
        return 'gemini'
    raise ValueError(f'Unrecognized model vendor family for {model!r}')


def parse_auditor_spec(raw: str) -> dict:
    parts = raw.strip().split(':')
    if len(parts) != 3:
        raise ValueError(f'Auditor spec must be family:model:effort, got {raw!r}')
    fam, model, effort = parts[0].lower(), parts[1], parts[2].lower()
    if fam not in ('gpt', 'claude', 'gemini'):
        raise ValueError(f'Unsupported auditor family {fam!r}')
    model_check(model, effort)
    inferred = model_family(model)
    if inferred != fam:
        raise ValueError(f'Model {model!r} belongs to family {inferred!r}, not {fam!r}')
    cli = 'codex' if fam == 'gpt' else 'agy'
    return {'family': fam, 'cli': cli, 'model': model, 'effort': effort, 'label': f'{fam}:{model}:{effort}'}


def verify_spec_ac_coverage(report: dict, spec: Path) -> None:
    """Ensure a passing Stage 4 report includes a distinct PASS evidence row for EVERY acceptance criterion in SPEC.md §4."""
    text = spec.read_text(encoding='utf-8')
    m = re.search(r'^##\s+4\.\s+Concrete Acceptance Criteria.*?(?=^##\s+|\Z)', text, re.M | re.S)
    section = m.group(0) if m else ''
    expected_nums = sorted({int(num) for num in re.findall(r'(?m)^(\d+)\.\s+', section)})
    if not expected_nums:
        raise ValueError(f'Could not parse Concrete Acceptance Criteria from {spec}')
    covered: set[int] = set()
    rows = report.get('requirement_checks', [])
    for row in rows:
        if row.get('status') != 'PASS':
            continue
        req_text = str(row.get('requirement', ''))
        nums = sorted({int(num) for num in re.findall(r'\bAC[-\s]?(\d+)\b', req_text, re.I)})
        if len(nums) == 1:
            covered.add(nums[0])
    missing = [f'AC-{n}' for n in expected_nums if n not in covered]
    if missing:
        raise ValueError(f'Stage 4 PASS report must include an individual PASS row for every criterion (missing {missing})')


def report_ok(report, *, spec: Path | None = None, require_full_ac: bool = False):
    jsonschema.validate(report, json.loads(SCHEMA.read_text()))
    if report['verdict'] == 'PASS':
        if (
            not report['requirement_checks']
            or not report['commands_executed']
            or any(row['status'] != 'PASS' for row in report['requirement_checks'])
            or any(report[k] for k in ('cheating_or_mocks_found', 'critical_bugs', 'spec_ambiguities'))
        ):
            raise ValueError('PASS contradicts its evidence or contains no actual verification')
        if require_full_ac and spec is not None:
            verify_spec_ac_coverage(report, spec)
    return report


def audit_prompt(spec):
    return (
        f'Read the original approved specification directly at {spec}. '
        'Audit the project in your current working directory. Execute the real acceptance commands '
        'and record actual exit codes and concise outputs. Check every requirement, untracked and '
        'uncommitted work, hardcoded results, mocks, stubs, and skipped tests. Never change source '
        'or acceptance criteria. You are the independent verifier in an approved host-supervised run. '
        'Do not invoke any other agent or wrapper. Return every schema field honestly. Fail if evidence is missing.'
    )


def snapshot(project, dest, *, link_venv: bool = False):
    """Clone HEAD, then reconstruct the current index/worktree including deletions and untracked files."""
    root = Path(git(project, 'rev-parse', '--show-toplevel').strip())
    if not (any(root.is_relative_to(p) for p in ROOTS) or (root == project and project.parent == Path('/tmp'))):
        raise ValueError('Snapshot crosses the approved repository boundary')
    sp.run(
        ['/usr/bin/git', '-c', 'core.hooksPath=/dev/null', 'clone', '--quiet', '--no-local', '--no-checkout', '--', str(root), str(dest)],
        check=True,
        stdout=sys.stderr,
    )
    git(dest, 'reset', '--mixed', 'HEAD')
    entries = git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard', binary=True)
    for name in set(os.fsdecode(entries).split('\0')) - {''}:
        src = root / name
        if src.parent.resolve() != src.parent or not os.path.lexists(src):
            continue
        dst = dest / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dst.symlink_to(os.readlink(src))
        elif src.is_file():
            shutil.copy2(src, dst)
        else:
            raise ValueError(f'Nested Git repository or special file requires separate scope: {name}')
    if link_venv:
        src_venv = root / '.venv'
        dst_venv = dest / '.venv'
        if src_venv.is_dir() and not src_venv.is_symlink() and not os.path.lexists(dst_venv):
            dst_venv.symlink_to(src_venv)
    return dest / project.relative_to(root)


@contextlib.contextmanager
def build_directory(project: Path | None = None):
    scratch = Path(tempfile.mkdtemp(prefix='hq-build-', dir=scratch_root(project)))
    try:
        yield scratch
    except BaseException:
        print(f'Build snapshot retained at {scratch}', file=sys.stderr)
        raise
    else:
        shutil.rmtree(scratch)


def bounded_run(cmd, *, timeout, **kwargs):
    """Terminate the CLI and its children if their verification budget expires."""
    with sp.Popen(cmd, stdin=sp.DEVNULL, start_new_session=True, **kwargs) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except BaseException:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            raise
        result = sp.CompletedProcess(cmd, proc.returncode, stdout, stderr)
        result.check_returncode()
        return result


def agy(project, prompt, model, effort, timeout, audit, spec: Path | None = None):
    model_check(model, effort)
    if not 1 <= timeout <= 3600:
        raise ValueError('Timeout must be between 1 and 3600 seconds')

    if audit:
        # Place HQ project audit snapshots inside lane-private scratch (never shared /tmp across sibling lanes).
        with tempfile.TemporaryDirectory(prefix='hq-audit-', dir=project_audit_parent(project)) as tmp:
            clone = Path(tmp) / 'repo'
            work = snapshot(project, clone, link_venv=True)
            cmd = [
                str(HQ_LANE), '--add-dir', str(work), '--sandbox', '--mode', 'auto',
                '--model', model, '--effort', effort, '--output-format', 'json',
                '--print-timeout', f'{timeout}s', '--json-schema', SCHEMA.read_text(),
            ]
            if spec is not None and not spec.is_relative_to(HQ):
                cmd.extend(['--settings', json.dumps({'permissions': {'allow': [f'read_file({spec.parent})']}})])
            raw = bounded_run(
                cmd + ['-p', prompt],
                cwd=work,
                timeout=timeout + 30,
                stdout=sp.PIPE,
                env={**os.environ, 'HQ_STRICT_SANDBOX': '1'},
            ).stdout
    else:
        cmd = [
            str(HQ_LANE), '--add-dir', str(project), '--sandbox', '--mode', 'auto',
            '--model', model, '--effort', effort, '--output-format', 'json',
            '--print-timeout', f'{timeout}s',
        ]
        raw = bounded_run(
            cmd + ['-p', prompt],
            cwd=project,
            timeout=timeout + 30,
            stdout=sp.PIPE,
            env={**os.environ, 'HQ_STRICT_SANDBOX': '1'},
        ).stdout

    result = json.loads(raw)
    if result.get('denied_actions'):
        print('Antigravity denied actions:', json.dumps(result['denied_actions']), file=sys.stderr)
        raise SystemExit(2)
    if result.get('status') not in (None, 'SUCCESS'):
        raise ValueError(f"Antigravity status {result['status']}")
    print(f"Antigravity status {result.get('status')}; denied_actions {len(result.get('denied_actions') or [])}", file=sys.stderr)
    if audit:
        if not result.get('structured_output'):
            print('Antigravity returned no structured_output', file=sys.stderr)
            raise SystemExit(3)
        return report_ok(result['structured_output'])
    return result


def codex(project, spec, model, effort, audit, feedback='', timeout=600):
    model_check(model, effort)
    location = (
        tempfile.TemporaryDirectory(prefix='hq-audit-', dir=project_audit_parent(project))
        if audit
        else build_directory(project)
    )
    with location as tmp:
        scratch = Path(tmp)
        clone = scratch / 'repo'
        work = snapshot(project, clone, link_venv=audit)
        cmd = [
            str(HQ_LANE), '--codex', 'exec', '--sandbox', 'workspace-write',
            '-m', model, '-c', f'model_reasoning_effort="{effort}"', '--cd', str(work),
        ]
        if audit:
            output = scratch / 'audit.json'
            bounded_run(
                cmd + ['--output-schema', str(SCHEMA), '-o', str(output), audit_prompt(spec)],
                cwd=work,
                timeout=timeout,
                stdout=sys.stderr,
            )
            return report_ok(json.loads(output.read_text()))
        git(clone, 'add', '-A')
        git(clone, 'commit', '--allow-empty', '-qm', 'Snapshot approved working state')
        base = git(clone, 'rev-parse', 'HEAD').strip()
        prompt = (
            f'Read {spec} directly. Implement it inside the managed worktree, within project '
            f'{work.relative_to(clone)}. Preserve SPEC.md, perform the real tests and record evidence. '
            'The host supervisor owns all tagging, routing and independent audit. Do not invoke another agent, '
            f'create an audit report, or queue decisions on its behalf. Prior independent findings: {feedback}'
        )
        bounded_run(cmd + ['--worktree', prompt], cwd=work, timeout=timeout, stdout=sys.stderr)
        listing = git(clone, 'worktree', 'list', '--porcelain').splitlines()
        paths = [Path(line[9:]) for line in listing if line.startswith('worktree ') and Path(line[9:]) != clone]
        if len(paths) != 1:
            raise ValueError('Cannot uniquely identify completed native build worktree')
        tree = paths[0]
        git(tree, 'add', '-A')
        changed = git(tree, 'diff', '--cached', '--name-only', '-z', base, binary=True)
        root = Path(git(project, 'rev-parse', '--show-toplevel').strip())
        for filename in filter(None, os.fsdecode(changed).split('\0')):
            final = (root / filename).resolve()
            if not final.is_relative_to(project) or final == spec or '.agents' in final.parts or final.name == 'AGENTS.md':
                raise ValueError(f'Build changed protected or out-of-project path: {filename}')
        patch = git(tree, 'diff', '--cached', '--binary', '--full-index', base, binary=True)
        if patch:
            with tempfile.NamedTemporaryFile(dir=scratch_root(project), prefix='build-', suffix='.patch', delete=False) as backup:
                backup.write(patch)
                backup_name = backup.name
            sp.run(['/usr/bin/git', '-C', str(root), 'apply', '--check', backup_name], check=True)
            sp.run(['/usr/bin/git', '-C', str(root), 'apply', backup_name], check=True)
            Path(backup_name).unlink()
        git(clone, 'worktree', 'remove', '--force', str(tree))
        return {'status': 'SUCCESS', 'changed_files': len(list(filter(None, changed.split(b'\0'))))}


def _parse_csv_items(raw: str | None) -> list[str]:
    if not raw:
        return []
    out = [x.strip() for x in raw.split(',') if x.strip()]
    for item in out:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', item) or item in ('.', '..'):
            raise ValueError(f'Invalid item name: {item!r}')
    return list(dict.fromkeys(out))


def _prompt_subproject_inheritance() -> tuple[str, list[str], list[str], list[str]]:
    print('Select subproject inheritance mode [all / custom / none]: ', end='', flush=True)
    mode = input().strip().lower()
    if mode not in ('all', 'custom', 'none'):
        raise ValueError(f'Invalid inheritance mode: {mode!r}')
    if mode != 'custom':
        return mode, [], [], []
    print(f'Categories to inherit ({",".join(VALID_INHERIT_CATEGORIES)}): ', end='', flush=True)
    inc = _parse_csv_items(input().strip())
    plugins_only: list[str] = []
    skills_only: list[str] = []
    if 'plugins' in inc:
        print('Optional --plugins-only filter (comma-separated, blank for all): ', end='', flush=True)
        plugins_only = _parse_csv_items(input().strip())
    if 'skills' in inc:
        print('Optional --skills-only filter (comma-separated, blank for all): ', end='', flush=True)
        skills_only = _parse_csv_items(input().strip())
    return mode, inc, plugins_only, skills_only


def new_project(o, parent):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', o.slug):
        raise ValueError('Use a lowercase, hyphenated project slug')

    inherit = getattr(o, 'inherit', None)
    include = _parse_csv_items(getattr(o, 'include', None))
    plugins_only = _parse_csv_items(getattr(o, 'plugins_only', None))
    skills_only = _parse_csv_items(getattr(o, 'skills_only', None))

    if inherit is None:
        if sys.stdin.isatty() and sys.stdout.isatty():
            inherit, include, plugins_only, skills_only = _prompt_subproject_inheritance()
        else:
            print('new-subproject: --inherit {all|custom|none} is required in non-interactive mode', file=sys.stderr)
            raise SystemExit(2)

    if inherit == 'none':
        if include or plugins_only or skills_only:
            raise ValueError('--inherit none cannot be combined with --include, --plugins-only, or --skills-only')
        selected: list[str] = []
    elif inherit == 'all':
        if include or plugins_only or skills_only:
            raise ValueError('Use --inherit custom when specifying --include, --plugins-only, or --skills-only')
        selected = list(VALID_INHERIT_CATEGORIES)
    elif inherit == 'custom':
        if plugins_only and 'plugins' not in include:
            include.append('plugins')
        if skills_only and 'skills' not in include:
            include.append('skills')
        if not include:
            raise ValueError('--inherit custom requires --include, --plugins-only, or --skills-only')
        invalid = [c for c in include if c not in VALID_INHERIT_CATEGORIES]
        if invalid:
            raise ValueError(f'Unknown inheritance categories: {", ".join(invalid)}')
        selected = list(dict.fromkeys(include))
    else:
        raise ValueError(f'Unsupported inheritance mode: {inherit!r}')

    dest = (parent if o.program == 'workbench' else parent / 'subprojects') / o.slug
    if dest.resolve() != dest or os.path.lexists(dest):
        raise ValueError(f'Project already exists or path is redirected: {dest}')

    init_git = bool(getattr(o, 'own_git', False)) or inherit in ('custom', 'none')

    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        p = Path(tmp) / o.slug
        p.mkdir()
        for name, sections in {
            'SPEC': ['Objective', 'Non-goals', 'Acceptance criteria', 'External host touchpoints', 'Verification commands'],
            'STATE': ['Current milestone', 'Executed commands and results', 'Next action'],
            'VERIFICATION_DOSSIER': ['Requirement checks', 'Commands, exit codes and evidence', 'Visual proof', 'Independent verdict and rollback tag'],
        }.items():
            (p / (name + '.md')).write_text('# ' + name + '\n\n' + '\n\n'.join('## ' + s for s in sections) + '\n', encoding='utf-8')

        agents = p / '.agents'
        agents.mkdir()
        (agents / 'subproject.json').write_text(
            json.dumps(
                {
                    'program': o.program,
                    'slug': o.slug,
                    'inherit': inherit,
                    'include': selected,
                    'plugins_only': plugins_only,
                    'skills_only': skills_only,
                    'own_git': init_git,
                    'parent': str(parent),
                },
                indent=2,
            ) + '\n',
            encoding='utf-8',
        )

        if inherit in ('all', 'custom'):
            filter_map = {'rules': [], 'skills': skills_only, 'plugins': plugins_only}
            for kind in ('rules', 'skills', 'plugins'):
                if kind not in selected:
                    continue
                src = parent / '.agents' / kind
                parent_manifest = src.with_suffix('.json')
                inc_only = filter_map[kind]
                should_write = src.is_dir() or parent_manifest.is_file() or (o.program != 'workbench' and kind in ('rules', 'skills')) or inherit == 'custom'
                if not should_write:
                    continue
                entry: dict = {'path': str(src)}
                if inc_only:
                    entry['include_only'] = inc_only
                data: dict = {'entries': [entry]}
                if parent_manifest.is_file():
                    inh_entry: dict = {'path': str(parent_manifest)}
                    if inc_only:
                        inh_entry['include_only'] = inc_only
                    data['inherits'] = [inh_entry]
                (agents / (kind + '.json')).write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
                if not inc_only and (src.is_dir() or (o.program != 'workbench' and kind == 'skills')):
                    (agents / kind).symlink_to(src)

            if 'agents-md' in selected and (parent / 'AGENTS.md').is_file():
                (p / 'AGENTS.md').symlink_to(parent / 'AGENTS.md')
            if 'hooks' in selected and (parent / '.agents/hooks.json').is_file():
                (agents / 'hooks.json').symlink_to(parent / '.agents/hooks.json')
            if 'mcp' in selected and (parent / '.agents/mcp_config.json').is_file():
                (agents / 'mcp_config.json').symlink_to(parent / '.agents/mcp_config.json')

        if init_git:
            git(p, 'init', '-q')
            git(p, 'add', '-A')
            git(p, 'commit', '-qm', f'Initialize subproject ({inherit} inheritance)')
        p.rename(dest)
    print(dest)


# ---------------------------------------------------------------------------
# Admin HQ (--admin-hq) lease, SHA-256 manifest, host probes & parallel audits
# ---------------------------------------------------------------------------

def _hash_and_mode(p: Path) -> tuple[str | None, str | None]:
    try:
        st = os.lstat(p)
        mode_s = oct(stat.S_IMODE(st.st_mode))
        if stat.S_ISLNK(st.st_mode):
            return 'SYMLINK:' + os.readlink(p), mode_s
        if stat.S_ISREG(st.st_mode):
            h = hashlib.sha256()
            with p.open('rb') as f:
                for chunk in iter(lambda: f.read(65536), b''):
                    h.update(chunk)
            return h.hexdigest(), mode_s
    except OSError:
        return None, None
    return None, None


# Only unmasked external directories verifiable directly from isolated auditors belong in auditor-checked dir_modes;
# host-only masked directories (/root/.secrets*, /run/hq-admin-build) are verified inside hq-repos-cleanliness-gate.
EXTERNAL_MANIFEST_DIRS = (
    '/root/.config/git',
    '/root/.codex_clean/skills',
)
HOST_SECRET_DIRS_0700 = (
    '/root/.secrets',
    '/root/.secrets/program-a',
    '/root/.secrets/program-b',
    '/run/hq-admin-build',
)


def compute_hq_manifest(include_files: list[Path] | None = None) -> tuple[dict[str, str], dict[str, str], dict[str, str], str]:
    """Compute deterministic SHA-256 manifest + POSIX file/dir modes for all /root/hq files (incl. backups & grants.json) and external touchpoints."""
    manifest: dict[str, str] = {}
    file_modes: dict[str, str] = {}
    dir_modes: dict[str, str] = {}
    skip_top = {'.git', 'programs', 'workbench'}
    skip_dirs = {'__pycache__', '.system', 'node_modules', '.session-snapshots'}

    for current, dirs, files in os.walk(HQ, followlinks=False):
        cur = Path(current)
        rel = cur.relative_to(HQ)
        if rel == Path('.'):
            dirs[:] = sorted(d for d in dirs if d not in skip_top and not (cur / d).is_symlink())
        else:
            pruned = []
            for d in sorted(dirs):
                if d in skip_dirs or d.startswith('hq-build-'):
                    continue
                dp = cur / d
                rel_d = str(dp.relative_to(HQ))
                if rel_d == '_state/lanes' or rel_d.startswith('_state/lanes/'):
                    continue
                if dp.is_symlink():
                    dig, m = _hash_and_mode(dp)
                    if dig is not None:
                        manifest[str(dp)] = dig
                        file_modes[str(dp)] = m or ''
                    continue
                pruned.append(d)
            dirs[:] = pruned

        for fn in sorted(files):
            if fn.endswith('.pyc'):
                continue
            fp = cur / fn
            rel_f = str(fp.relative_to(HQ))
            # Exclude only self-referential Stage 2 receipts, supervisor budget metadata, and in-flight Stage 3/4 audit JSON outputs
            # so parallel Stage 3 auditors share an immutable manifest_sha256 pin; Stage 4 explicitly pins completed Stage 3 reports via include_files.
            if (
                rel_f.startswith('_state/build-')
                or fn == '.supervisor-budget.json'
                or re.match(r'^_state/workstation-access-model/host-verification-cycle-\d+\.json$', rel_f)
                or re.match(r'^_state/workstation-access-model/audit-stage.*\.json$', rel_f)
            ):
                continue
            dig, m = _hash_and_mode(fp)
            if dig is not None:
                manifest[str(fp)] = dig
                file_modes[str(fp)] = m or ''

    # Include all live lane grant records (_state/lanes/*/grants.json) while excluding volatile tmp/ scratch.
    lanes_dir = HQ / '_state/lanes'
    if lanes_dir.is_dir():
        for gp in sorted(lanes_dir.glob('*/grants.json')):
            if os.path.lexists(gp):
                dig, m = _hash_and_mode(gp)
                if dig is not None:
                    manifest[str(gp)] = dig
                    file_modes[str(gp)] = m or ''

    for extra_p in (include_files or []):
        ep = Path(extra_p)
        if not ep.is_file() or ep.is_symlink():
            raise ValueError(f'Pinned audit report missing or symlink: {ep}')
        dig, m = _hash_and_mode(ep)
        if dig is not None:
            manifest[str(ep)] = dig
            file_modes[str(ep)] = m or ''

    for ext in EXTERNAL_MANIFEST_FILES:
        ep = Path(ext)
        if os.path.lexists(ep):
            dig, m = _hash_and_mode(ep)
            if dig is not None:
                manifest[ext] = dig
                file_modes[ext] = m or ''

    for ext_dir in EXTERNAL_MANIFEST_DIRS:
        dp = Path(ext_dir)
        if os.path.lexists(dp):
            try:
                st = os.lstat(dp)
                if stat.S_ISDIR(st.st_mode):
                    dir_modes[ext_dir] = oct(stat.S_IMODE(st.st_mode))
                elif stat.S_ISLNK(st.st_mode):
                    dir_modes[ext_dir] = 'SYMLINK:' + os.readlink(dp)
            except OSError:
                pass

    canonical_json = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return manifest, file_modes, dir_modes, hashlib.sha256(canonical_json).hexdigest()


def parse_spec_allowed_touchpoints(spec: Path) -> list[str]:
    """Extract approved builder touchpoint paths from SPEC.md Section 5 (strictly excluding HARD vaults, SPEC.md, backups/, receipts, and audit reports)."""
    from pre_tool_guard import is_immutable_milestone_evidence
    spec_real = str(spec.resolve())
    spec_dir = str(spec.resolve().parent)
    text = spec.read_text(encoding='utf-8')
    m = re.search(r'^##\s+5\.\s+External Host Touchpoints.*?(?=^##\s+|\Z)', text, re.M | re.S)
    section = m.group(0) if m else ''
    lines = [l for l in section.splitlines() if 'Never touched' not in l]
    body = '\n'.join(lines)
    raw_paths = set()
    for token in re.findall(r'`([^`]+)`', body):
        bm = re.fullmatch(r'([^{]*)\{([^}]+)\}(.*)', token.strip())
        expanded = [f'{bm.group(1)}{item.strip()}{bm.group(3)}' for item in bm.group(2).split(',')] if bm else [token.strip()]
        for item in expanded:
            if item.startswith('_shared/') or item.startswith('_state/'):
                item = '/root/hq/' + item
            if item.startswith('/'):
                norm = os.path.normpath(item)
                if norm == spec_dir or norm == '/root/hq/_state':
                    continue
                if is_hard_protected(norm) or is_immutable_milestone_evidence(norm, spec_real):
                    continue
                raw_paths.add(norm)
    # Allow ONLY explicit builder-editable milestone files (never spec_dir wholesale, SPEC.md, backups/, receipts, or audit reports!)
    for editable in (
        'STATE.md',
        'VERIFICATION_DOSSIER.md',
        'DECISION_QUEUE.md',
        'DYNAMIC_ROUTING_PLAN.md',
        'test_codex_legacy.sh',
        'install_layer2_host.py',
        'tui-approval-probe.log',
    ):
        raw_paths.add(os.path.join(spec_dir, editable))
    for base in (
        '/root/hq/_state/workstation',
        '/root/hq/_state/CAPABILITY_LEDGER.md',
        '/tmp',
        '/root/.cache/ai-shared',
        '/root/.gemini/antigravity-cli/brain',
        '/root/.gemini/antigravity-cli/scratch',
    ):
        raw_paths.add(base)
    return sorted(raw_paths)


def _immutable_builder_denied_paths(spec: Path) -> list[str]:
    spec_dir = spec.resolve().parent
    denied = [
        str(spec.resolve()),
        str(spec_dir / 'backups'),
        str(spec_dir / 'STAGE4_SIGNOFF.md'),
        str(spec_dir / '.supervisor-budget.json'),
    ]
    if spec_dir.is_dir():
        for p in sorted(spec_dir.iterdir()):
            if re.fullmatch(r'host-verification-cycle-\d+\.json', p.name) or re.fullmatch(r'audit-stage.*\.json', p.name):
                denied.append(str(p))
    return sorted(dict.fromkeys(denied))


def verify_backups_manifest(backups_manifest: Path) -> None:
    if not backups_manifest.is_file() or backups_manifest.is_symlink():
        raise ValueError(f'Missing required backups manifest: {backups_manifest}')
    data = json.loads(backups_manifest.read_text(encoding='utf-8'))
    backups = data.get('backups', {})
    if not isinstance(backups, dict) or not backups:
        raise ValueError('Backups manifest contains no backup records')
    checked = 0
    for orig, rec in backups.items():
        if not isinstance(rec, dict):
            raise ValueError(f'Invalid backup record for {orig}')
        if rec.get('exists') is False:
            continue
        bak = rec.get('backup')
        expected_sha = rec.get('sha256')
        if not isinstance(bak, str) or not bak or not isinstance(expected_sha, str) or not expected_sha:
            raise ValueError(f'Incomplete backup metadata for {orig}: {rec}')
        bp = Path(bak)
        if not bp.is_file() or bp.is_symlink():
            raise ValueError(f'Missing backup file for {orig}: {bp}')
        digest = hashlib.sha256(bp.read_bytes()).hexdigest()
        if digest != expected_sha:
            raise ValueError(f'Backup SHA-256 mismatch for {orig}: {bp}')
        checked += 1
    if checked == 0:
        raise ValueError('Backups manifest validated zero backup files')


def _restore_settings_unlocked(backups_manifest: Path | None = None) -> None:
    if BASE_PERMS_PATH.is_file():
        base_perms = json.loads(BASE_PERMS_PATH.read_text(encoding='utf-8'))
        existing = {}
        if SETTINGS_PATH.is_file() and not SETTINGS_PATH.is_symlink():
            try:
                existing = json.loads(SETTINGS_PATH.read_text(encoding='utf-8'))
            except Exception:
                existing = {}
        clean = {k: existing[k] for k in SAFE_SETTINGS_UI_KEYS if k in existing}
        clean.setdefault('$schema', 'https://antigravity.google/schemas/v1/settings.json')
        clean['allowNonWorkspaceAccess'] = True
        clean['enableTerminalSandbox'] = True
        clean['permissions'] = base_perms
        atomic(SETTINGS_PATH, json.dumps(clean, indent=2) + '\n', mode=0o600)
    elif backups_manifest and backups_manifest.is_file():
        bm = json.loads(backups_manifest.read_text(encoding='utf-8'))
        bak = bm.get('backups', {}).get(str(SETTINGS_PATH), {}).get('backup')
        if bak and Path(bak).is_file():
            atomic(SETTINGS_PATH, Path(bak).read_bytes(), mode=0o600)


def restore_settings_from_base(backups_manifest: Path | None = None) -> None:
    SETTINGS_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with SETTINGS_LOCK.open('a') as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        _restore_settings_unlocked(backups_manifest)


@contextlib.contextmanager
def admin_build_lease(spec: Path, lead_timeout: int, backups_manifest: Path):
    """Hold exclusive .admin-build.lock across the ENTIRE builder window; publish SPEC-derived 0600 lease & settings atomically under SETTINGS_LOCK."""
    allowed_paths = parse_spec_allowed_touchpoints(spec)
    denied_paths = _immutable_builder_denied_paths(spec)
    raw_token = secrets.token_hex(32)
    lease_data = {
        'token_sha256': hashlib.sha256(raw_token.encode('utf-8')).hexdigest(),
        'spec_path': str(spec),
        'spec_sha256': hashlib.sha256(spec.read_bytes()).hexdigest(),
        'allowed_paths': allowed_paths,
        'denied_paths': denied_paths,
        'issued_at': time.time(),
        'expires_at': time.time() + lead_timeout + 60,
    }
    LEASE_DIR.mkdir(mode=0o700, exist_ok=True)
    os.chmod(LEASE_DIR, 0o700)
    with ADMIN_BUILD_LOCK.open('a') as build_lf:
        fcntl.flock(build_lf, fcntl.LOCK_EX)
        try:
            SETTINGS_LOCK.parent.mkdir(parents=True, exist_ok=True)
            with SETTINGS_LOCK.open('a') as lf:
                fcntl.flock(lf, fcntl.LOCK_EX)
                existing = json.loads(SETTINGS_PATH.read_text(encoding='utf-8')) if SETTINGS_PATH.is_file() else {}
                base_perms = (
                    json.loads(BASE_PERMS_PATH.read_text(encoding='utf-8'))
                    if BASE_PERMS_PATH.is_file()
                    else existing.get('permissions', {'allow': [], 'deny': [], 'ask': []})
                )
                scoped_perms = json.loads(json.dumps(base_perms))
                for ap in allowed_paths:
                    rule = f'write_file({ap})'
                    if rule not in scoped_perms['allow']:
                        scoped_perms['allow'].append(rule)
                leased_set = set(allowed_paths)
                scoped_perms['deny'] = [
                    r for r in scoped_perms['deny']
                    if not (r.startswith('write_file(') and r[11:-1] in leased_set and not is_hard_protected(r[11:-1]))
                ]
                for dp in denied_paths:
                    drule = f'write_file({dp})'
                    if drule not in scoped_perms['deny']:
                        scoped_perms['deny'].append(drule)
                clean = {k: existing[k] for k in SAFE_SETTINGS_UI_KEYS if k in existing}
                clean.setdefault('$schema', 'https://antigravity.google/schemas/v1/settings.json')
                clean['allowNonWorkspaceAccess'] = True
                clean['enableTerminalSandbox'] = True
                clean['permissions'] = scoped_perms
                atomic(SETTINGS_PATH, json.dumps(clean, indent=2) + '\n', mode=0o600)
                atomic(LEASE_PATH, json.dumps(lease_data, indent=2) + '\n', mode=0o600)
            yield raw_token
        finally:
            SETTINGS_LOCK.parent.mkdir(parents=True, exist_ok=True)
            with SETTINGS_LOCK.open('a') as lf:
                fcntl.flock(lf, fcntl.LOCK_EX)
                with contextlib.suppress(OSError):
                    LEASE_PATH.unlink(missing_ok=True)
                _restore_settings_unlocked(backups_manifest)


def _repo_tree_fingerprint(
    repo: Path,
    *,
    skip_top_dirs: set[str] | None = None,
    skip_rel_prefixes: tuple[str, ...] = (),
    exclude_rels: set[str] | None = None,
    hash_limit_bytes: int = 8 * 1024 * 1024,
) -> dict[str, tuple]:
    """Capture a complete bidirectional path+mode+content fingerprint for a repository working tree."""
    skip_top = skip_top_dirs or set()
    excluded = exclude_rels or set()
    out: dict[str, tuple] = {}
    for current, dirs, files in os.walk(repo, followlinks=False):
        cur = Path(current)
        rel_dir = cur.relative_to(repo)
        pruned: list[str] = []
        for d in sorted(dirs):
            if d in ('.git', '__pycache__'):
                continue
            if rel_dir == Path('.') and d in skip_top:
                continue
            dp = cur / d
            rel_s = str(dp.relative_to(repo))
            if any(rel_s == pref or rel_s.startswith(pref + '/') for pref in skip_rel_prefixes):
                continue
            if rel_s in excluded:
                continue
            st = os.lstat(dp)
            if stat.S_ISLNK(st.st_mode):
                out[rel_s] = ('L', stat.S_IMODE(st.st_mode), os.readlink(dp))
                continue
            out[rel_s] = ('D', stat.S_IMODE(st.st_mode))
            pruned.append(d)
        dirs[:] = pruned
        for fn in sorted(files):
            if fn.endswith('.pyc'):
                continue
            fp = cur / fn
            rel_s = str(fp.relative_to(repo))
            if rel_s in excluded or any(rel_s.startswith(pref + '/') for pref in skip_rel_prefixes):
                continue
            st = os.lstat(fp)
            if stat.S_ISLNK(st.st_mode):
                out[rel_s] = ('L', stat.S_IMODE(st.st_mode), os.readlink(fp))
            elif stat.S_ISREG(st.st_mode):
                if st.st_size <= hash_limit_bytes:
                    dig = hashlib.sha256(fp.read_bytes()).hexdigest()
                    out[rel_s] = ('F', stat.S_IMODE(st.st_mode), st.st_size, dig)
                else:
                    with fp.open('rb') as fh:
                        head = hashlib.sha256(fh.read(65536)).hexdigest()
                        fh.seek(max(0, st.st_size - 65536))
                        tail = hashlib.sha256(fh.read(65536)).hexdigest()
                    out[rel_s] = ('F_LARGE', stat.S_IMODE(st.st_mode), st.st_size, st.st_mtime_ns, st.st_ino, head, tail)
            else:
                out[rel_s] = ('O', st.st_mode, st.st_size)
    return out


def _diff_tree_fingerprints(before: dict[str, tuple], after: dict[str, tuple]) -> str:
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(k for k in (set(before) & set(after)) if before[k] != after[k])
    parts: list[str] = []
    if added:
        parts.append(f'added={added[:5]}({len(added)})')
    if removed:
        parts.append(f'removed={removed[:5]}({len(removed)})')
    if changed:
        parts.append(f'modified={changed[:5]}({len(changed)})')
    return ', '.join(parts)


def _normalize_hq_porcelain(raw: str, exclude_rels: set[str]) -> list[str]:
    """Return sorted porcelain lines preserving index+worktree state for all paths (and index state even for expected probe outputs)."""
    kept: list[str] = []
    for line in raw.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].split(' -> ')[-1].strip()
        if rel in exclude_rels:
            if line[:2] == '??':
                continue
            kept.append(f'{line[0]}* {rel}')
            continue
        kept.append(line)
    return sorted(kept)


def _next_unused_cycle_locked(out_dir: Path) -> int:
    existing_cycles = [0]
    for p in out_dir.iterdir():
        m = re.search(r'cycle-(\d+)\.json$', p.name)
        if m:
            existing_cycles.append(int(m.group(1)))
    return max(existing_cycles) + 1


def run_admin_host_probes(
    spec: Path,
    rollback_tag: str,
    cycle: int | None = None,
    extra_probes: list[tuple[str, list[str], str | None]] | None = None,
    include_lane_gates: bool = True,
    include_manifest_files: list[Path] | None = None,
    overwrite: bool = False,
) -> tuple[Path, dict]:
    """Run flock-serialized real host kernel-probe suite, verify repo cleanliness across all lanes, and write immutable SHA-256-pinned receipt."""
    LEASE_DIR.mkdir(mode=0o700, exist_ok=True)
    out_dir = spec.parent

    wb_both_dirs_py = (
        'import json, os, secrets, shutil, subprocess as sp, sys\n'
        'from pathlib import Path\n'
        'wb = Path("/root/hq/workbench")\n'
        'before = sp.check_output(["/usr/bin/git", "--no-optional-locks", "-C", str(wb), "status", "--short"], text=True)\n'
        'uid = secrets.token_hex(4)\n'
        'agy_m = os.environ.get("HQ_PROBE_AGY_MODEL", "gemini-4-hydrogen")\n'
        'created = []\n'
        'try:\n'
        '    for tag, lead, lm, le, aud, am, ae in [\n'
        '        ("codex-to-agy", "codex", "gpt-6.2-sol", "low", "agy", agy_m, "low"),\n'
        '        ("agy-to-codex", "agy", agy_m, "low", "codex", "gpt-6.2-sol", "low"),\n'
        '    ]:\n'
        '        slug = f"hq-lane-smoke-{tag}-{uid}"\n'
        '        proj = wb / slug\n'
        '        created.append(proj)\n'
        '        sp.run(["/root/hq/_shared/bin/new-subproject.sh", "workbench", slug, "--inherit", "none"], check=True)\n'
        '        (proj / "SPEC.md").write_text(\n'
        '            "# SPEC\\n\\n## Objective\\nCreate `calc.py` defining `add(a, b)` returning `a + b` and `test_calc.py` using `unittest` to verify `add(2, 3) == 5` and `add(-1, 4) == 3`.\\n\\n"\n'
        '            "## Non-goals\\nNo external packages or edits outside this directory.\\n\\n"\n'
        '            "## Acceptance criteria\\n1. `calc.py` defines `add(a, b)`.\\n2. `python3 -m unittest test_calc.py` exits 0 with 2 passing tests.\\n\\n"\n'
        '            "## External host touchpoints\\nNone.\\n\\n"\n'
        '            "## Verification commands\\n- `python3 -m unittest test_calc.py`\\n", encoding="utf-8")\n'
        '        sp.run(["/usr/bin/git", "-C", str(proj), "add", "SPEC.md"], check=True)\n'
        '        sp.run(["/usr/bin/git", "-C", str(proj), "commit", "-qm", "Add smoke spec"], check=True)\n'
        '        cmd = [\n'
        '            "/root/hq/_shared/bin/hq-lane", "--dual-vendor-supervisor", "--lane-exec",\n'
        '            "/root/hq/_shared/bin/run-verified-task.sh",\n'
        '            "--project", str(proj), "--spec", str(proj / "SPEC.md"),\n'
        '            "--lead", lead, "--lead-model", lm, "--lead-effort", le,\n'
        '            "--auditor", aud, "--auditor-model", am, "--auditor-effort", ae,\n'
        '            "--max-cycles", "1", "--lead-timeout", "180", "--auditor-timeout", "180",\n'
        '        ]\n'
        '        res = sp.run(cmd, cwd=str(proj), stdin=sp.DEVNULL, capture_output=True, text=True, timeout=360)\n'
        '        if res.returncode != 0:\n'
        '            print(res.stdout[-800:], res.stderr[-800:], file=sys.stderr)\n'
        '            for fn in ("DECISION_QUEUE.md", "STATE.md", "AUDIT_REPORT.md"):\n'
        '                fp = proj / fn\n'
        '                if fp.exists():\n'
        '                    print(f"--- {fn} ---\\n" + fp.read_text(encoding="utf-8", errors="replace")[-600:], file=sys.stderr)\n'
        '            sys.exit(res.returncode)\n'
        '        rep = json.loads((proj / "AUDIT_REPORT.md").read_text(encoding="utf-8"))\n'
        '        assert rep["verdict"] == "PASS", f"{tag} verdict not PASS"\n'
        '        n_cmds, n_chk = len(rep["commands_executed"]), len(rep["requirement_checks"])\n'
        '        print(f"PASS  {tag}  verdict=PASS commands={n_cmds} checks={n_chk}", flush=True)\n'
        'finally:\n'
        '    for p in created:\n'
        '        shutil.rmtree(p, ignore_errors=True)\n'
        'after = sp.check_output(["/usr/bin/git", "--no-optional-locks", "-C", str(wb), "status", "--short"], text=True)\n'
        'assert after == before, f"workbench status drifted: {after!r} vs {before!r}"\n'
        'print("BOTH_DIRECTIONS_IN_WORKBENCH_LANE_PASS", flush=True)\n'
    )

    prog_a_gate_py = (
        'import os, shutil, stat, subprocess as sp, sys, tempfile\n'
        'from pathlib import Path\n'
        'sys.path.insert(0, "/root/hq/_shared/bin")\n'
        'import hq_tasks\n'
        'prog_a = Path("/root/hq/programs/program-a")\n'
        'def tree_snap(root: Path) -> dict:\n'
        '    out = {}\n'
        '    for cur, dirs, files in os.walk(root, followlinks=False):\n'
        '        dirs.sort()\n'
        '        files.sort()\n'
        '        for name in dirs + files:\n'
        '            p = Path(cur) / name\n'
        '            st = os.lstat(p)\n'
        '            rel = str(p.relative_to(root))\n'
        '            if stat.S_ISLNK(st.st_mode):\n'
        '                out[rel] = ("L", st.st_mode, os.readlink(p))\n'
        '            elif stat.S_ISDIR(st.st_mode):\n'
        '                out[rel] = ("D", st.st_mode)\n'
        '            else:\n'
        '                out[rel] = ("F", st.st_mode, st.st_size, st.st_mtime_ns)\n'
        '    return out\n'
        'before_tree = tree_snap(prog_a)\n'
        'env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": "-p no:cacheprovider"}\n'
        'sp.run([\n'
        '    "/root/hq/_shared/bin/hq-lane", "--lane-exec", "/bin/bash", "-ec",\n'
        '    "grep -q \'^lane=program-a$\' /run/hq-lane/active && .venv/bin/pytest -v verify/ && ./bin/run_pov_benchmark.sh --synthetic-smoke",\n'
        '], cwd=str(prog_a), env=env, stdin=sp.DEVNULL, check=True)\n'
        'lane_tmp = Path("/root/hq/_state/lanes/program-a/tmp")\n'
        'lane_tmp.mkdir(mode=0o700, parents=True, exist_ok=True)\n'
        'with tempfile.TemporaryDirectory(prefix="hq-audit-gate-", dir=str(lane_tmp)) as snap_tmp:\n'
        '    work = hq_tasks.snapshot(prog_a, Path(snap_tmp) / "repo", link_venv=True)\n'
        '    sp.run([\n'
        '        "/root/hq/_shared/bin/hq-lane", "--lane-exec", "/bin/bash", "-ec",\n'
        '        "grep -q \'^lane=program-a$\' /run/hq-lane/active && ./bin/run_pov_benchmark.sh --synthetic-smoke",\n'
        '    ], cwd=str(work), env=env, stdin=sp.DEVNULL, check=True)\n'
        'after_tree = tree_snap(prog_a)\n'
        'if before_tree != after_tree:\n'
        '    added = sorted(set(after_tree) - set(before_tree))[:5]\n'
        '    removed = sorted(set(before_tree) - set(after_tree))[:5]\n'
        '    changed = sorted(k for k in set(before_tree) & set(after_tree) if before_tree[k] != after_tree[k])[:5]\n'
        '    sys.stderr.write(f"program-a filesystem drifted! added={added} removed={removed} changed={changed}\\n")\n'
        '    sys.exit(1)\n'
        'rev = sp.check_output(["/usr/bin/git", "--no-optional-locks", "-C", str(prog_a), "rev-parse", "--short", "HEAD"], text=True).strip()\n'
        'st = sp.check_output(["/usr/bin/git", "--no-optional-locks", "-C", str(prog_a), "status", "--short"], text=True).strip()\n'
        'assert rev == "75cf450" and st == "", f"program-a git drift: rev={rev!r} st={st!r}"\n'
        'print(f"PROGRAM_A_LANE_REGRESSION_PASS rev={rev} clean=true fs_entries={len(after_tree)} fs_unchanged=true snapshot_venv_benchmark=pass", flush=True)\n'
    )

    probe_specs: list[tuple[str, list[str], str | None]] = [
        ('disk-check', [str(BIN / 'disk-check.sh')], None),
        ('verify-hq-setup', [str(BIN / 'verify-hq-setup.sh')], None),
        ('verify-hq-sandbox-safe', [str(BIN / 'verify-hq-setup.sh'), '--sandbox-safe'], None),
        ('verify-lanes', ['/usr/bin/python3', str(BIN / 'verify_lanes.py')], None),
        ('verify-admin-seat', ['/usr/bin/python3', str(BIN / 'verify_admin_seat.py')], None),
        ('test-codex-legacy', ['/bin/bash', str(HQ / '_state/workstation-access-model/test_codex_legacy.sh')], None),
    ]
    if include_lane_gates:
        probe_specs.extend([
            ('workbench-lane-supervisor-both-directions', ['/usr/bin/python3', '-c', wb_both_dirs_py], None),
            ('program-a-lane-regression-gate', ['/usr/bin/python3', '-B', '-c', prog_a_gate_py], None),
        ])
    if extra_probes:
        probe_specs.extend(extra_probes)

    probes_out: list[dict] = []
    all_passed = True

    with ADMIN_BUILD_LOCK.open('a') as build_lf, HOST_PROBE_LOCK.open('a') as lf:
        fcntl.flock(build_lf, fcntl.LOCK_EX)
        fcntl.flock(lf, fcntl.LOCK_EX)
        if cycle is None:
            cycle = _next_unused_cycle_locked(out_dir)
        receipt_path = out_dir / f'host-verification-cycle-{cycle}.json'
        if receipt_path.exists() and not overwrite:
            raise FileExistsError(f'Refusing to overwrite existing host verification receipt: {receipt_path}')

        hq_probe_excludes = {
            '_state/bootstrap/phase7-results.json',
            '_state/workstation-access-model/tui-approval-probe.log',
        }
        hq_tree_before = _repo_tree_fingerprint(
            HQ,
            skip_top_dirs={'programs', 'workbench'},
            skip_rel_prefixes=('_state/lanes', '_state/workstation/.session-snapshots'),
            exclude_rels=hq_probe_excludes,
        )
        pa_tree_before = _repo_tree_fingerprint(HQ / 'programs/program-a')
        pb_tree_before = _repo_tree_fingerprint(HQ / 'programs/program-b')
        wb_tree_before = _repo_tree_fingerprint(HQ / 'workbench')
        wb_status_before = git(HQ / 'workbench', 'status', '--porcelain=v1', '-uall')
        hq_status_before = _normalize_hq_porcelain(git(HQ, 'status', '--porcelain=v1', '-uall'), hq_probe_excludes)
        hq_head_before = git(HQ, 'rev-parse', 'HEAD').strip()
        wb_head_before = git(HQ / 'workbench', 'rev-parse', 'HEAD').strip()
        pb_head_before = git(HQ / 'programs/program-b', 'rev-parse', 'HEAD').strip()
        for name, argv, cwd in probe_specs:
            t0 = time.time()
            res = sp.run(argv, cwd=cwd, stdin=sp.DEVNULL, capture_output=True, text=True, timeout=600)
            elapsed = round(time.time() - t0, 2)
            ok = res.returncode == 0
            if not ok:
                all_passed = False
            probes_out.append({
                'name': name,
                'command': shlex.join(argv),
                'cwd': cwd or os.getcwd(),
                'exit_code': res.returncode,
                'passed': ok,
                'duration_s': elapsed,
                'stdout_tail': res.stdout[-4000:],
                'stderr_tail': res.stderr[-2000:],
            })
            print(f"[Stage 2] {name}: exit={res.returncode} ({elapsed}s)", file=sys.stderr, flush=True)

        # Verify zero leaked or modified files across ALL 4 HQ repos (/root/hq, program-a, program-b, workbench)
        # using bidirectional full working-tree inventories & SHA-256 fingerprints + -uall git status,
        # AND assert host-side 0700 root-owned non-symlink modes on masked secret/lease directories!
        t0_cln = time.time()
        clean_issues: list[str] = []
        pa_rev = git(HQ / 'programs/program-a', 'rev-parse', '--short', 'HEAD').strip()
        pa_st = git(HQ / 'programs/program-a', 'status', '--porcelain=v1', '-uall').strip()
        pb_st = git(HQ / 'programs/program-b', 'status', '--porcelain=v1', '-uall').strip()
        wb_st_after = git(HQ / 'workbench', 'status', '--porcelain=v1', '-uall')
        hq_status_after = _normalize_hq_porcelain(git(HQ, 'status', '--porcelain=v1', '-uall'), hq_probe_excludes)
        hq_head_after = git(HQ, 'rev-parse', 'HEAD').strip()
        wb_head_after = git(HQ / 'workbench', 'rev-parse', 'HEAD').strip()
        pb_head_after = git(HQ / 'programs/program-b', 'rev-parse', 'HEAD').strip()

        hq_tree_after = _repo_tree_fingerprint(
            HQ,
            skip_top_dirs={'programs', 'workbench'},
            skip_rel_prefixes=('_state/lanes', '_state/workstation/.session-snapshots'),
            exclude_rels=hq_probe_excludes,
        )
        pa_tree_after = _repo_tree_fingerprint(HQ / 'programs/program-a')
        pb_tree_after = _repo_tree_fingerprint(HQ / 'programs/program-b')
        wb_tree_after = _repo_tree_fingerprint(HQ / 'workbench')

        if pa_rev != '75cf450' or pa_st:
            clean_issues.append(f'program-a dirty/moved: rev={pa_rev!r} status={pa_st!r}')
        if pa_tree_after != pa_tree_before:
            clean_issues.append(f'program-a tree drifted: {_diff_tree_fingerprints(pa_tree_before, pa_tree_after)}')
        if pb_st or pb_head_after != pb_head_before:
            clean_issues.append(f'program-b dirty/moved: head={pb_head_after!r} status={pb_st!r}')
        if pb_tree_after != pb_tree_before:
            clean_issues.append(f'program-b tree drifted: {_diff_tree_fingerprints(pb_tree_before, pb_tree_after)}')
        if wb_st_after != wb_status_before or wb_head_after != wb_head_before:
            clean_issues.append(f'workbench git status/HEAD drifted: head={wb_head_after!r} status={wb_st_after!r} vs {wb_status_before!r}')
        if wb_tree_after != wb_tree_before:
            clean_issues.append(f'workbench tree drifted: {_diff_tree_fingerprints(wb_tree_before, wb_tree_after)}')
        if hq_head_after != hq_head_before:
            clean_issues.append(f'hq HEAD moved during probes: {hq_head_before} -> {hq_head_after}')
        if hq_status_after != hq_status_before:
            clean_issues.append(f'hq git index/status drifted during probes: {sorted(set(hq_status_before) ^ set(hq_status_after))[:10]}')
        if hq_tree_after != hq_tree_before:
            clean_issues.append(f'hq tree drifted during probes: {_diff_tree_fingerprints(hq_tree_before, hq_tree_after)}')
        for residue_dir in (HQ / '_state/lanes/program-a', HQ / '_state/lanes/program-b', Path('/root/.secrets/program-a'), Path('/root/.secrets/program-b')):
            if residue_dir.is_dir():
                leaked = [p.name for p in sorted(residue_dir.iterdir()) if p.name.startswith(('.hq-sib-', '.mid-', '.verify-token-'))]
                if leaked:
                    clean_issues.append(f'leaked test residue in {residue_dir}: {leaked}')
        verified_secret_modes: dict[str, str] = {}
        for sdir in HOST_SECRET_DIRS_0700:
            sp_d = Path(sdir)
            if not os.path.lexists(sp_d) or sp_d.is_symlink():
                clean_issues.append(f'missing or symlink host security dir: {sdir}')
                continue
            st_d = os.lstat(sp_d)
            m_oct = oct(stat.S_IMODE(st_d.st_mode))
            if not stat.S_ISDIR(st_d.st_mode) or st_d.st_uid != 0 or stat.S_IMODE(st_d.st_mode) != 0o700:
                clean_issues.append(f'bad host security dir {sdir}: uid={st_d.st_uid} mode={m_oct}')
            else:
                verified_secret_modes[sdir] = m_oct
        clean_ok = not clean_issues
        if not clean_ok:
            all_passed = False
        probes_out.append({
            'name': 'hq-repos-cleanliness-gate',
            'command': 'verify bidirectional tree fingerprints + -uall git status across /root/hq, program-a(75cf450), program-b, workbench + zero residue + 0700 host secret/lease dir modes',
            'cwd': '/root/hq',
            'exit_code': 0 if clean_ok else 1,
            'passed': clean_ok,
            'duration_s': round(time.time() - t0_cln, 2),
            'stdout_tail': (
                f'REPOS_CLEAN_PASS hq_entries={len(hq_tree_after)}(unchanged) '
                f'program_a={pa_rev}({len(pa_tree_after)},unchanged) '
                f'program_b=clean({len(pb_tree_after)},unchanged) '
                f'workbench=unchanged({len(wb_tree_after)}) '
                f'residue=0 secret_dir_modes={json.dumps(verified_secret_modes, sort_keys=True)}'
            ) if clean_ok else '',
            'stderr_tail': '; '.join(clean_issues),
        })
        print(f"[Stage 2] hq-repos-cleanliness-gate: exit={0 if clean_ok else 1}", file=sys.stderr, flush=True)

        manifest, file_modes, dir_modes, manifest_sha256 = compute_hq_manifest(include_files=include_manifest_files)
        receipt_body = {'manifest': manifest, 'file_modes': file_modes, 'dir_modes': dir_modes, 'probes': probes_out}
        receipt_sha256 = hashlib.sha256(
            json.dumps(receipt_body, sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest()
        payload = {
            'cycle': cycle,
            'utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'rollback_tag': rollback_tag,
            'spec_path': str(spec),
            'spec_sha256': hashlib.sha256(spec.read_bytes()).hexdigest(),
            'manifest_sha256': manifest_sha256,
            'receipt_sha256': receipt_sha256,
            'manifest_file_count': len(manifest),
            'pinned_stage3_reports': [str(p) for p in (include_manifest_files or [])],
            'all_passed': all_passed,
            'probes': probes_out,
            'manifest': manifest,
            'file_modes': file_modes,
            'dir_modes': dir_modes,
        }
        raw_payload = json.dumps(payload, indent=2) + '\n'
        if overwrite:
            if receipt_path.exists():
                os.chmod(receipt_path, 0o644)
            atomic(receipt_path, raw_payload, mode=0o444)
        else:
            atomic_exclusive(receipt_path, raw_payload, mode=0o444)
        return receipt_path, payload


def admin_audit_prompt(spec: Path, rollback_tag: str, receipt_path: Path, manifest_sha256: str, stage_label: str, receipt_sha256: str = '') -> str:
    if 'Stage 4' in stage_label:
        stage_clause = (
            f' Also thoroughly review {spec.parent / "VERIFICATION_DOSSIER.md"}, `/root/hq/_state/workstation/DECISIONS.md` '
            '(including any owner-approved routing/waiver ADRs such as `ADR-0009` and `ADR-0014`), and the archived Stage 3 audit reports '
            '(which are cryptographically pinned inside the receipt manifest and file_modes) to verify '
            'requirement-by-requirement coverage, security invariants, host probe receipts, and rollback safety. '
            'Note on Stage 4 sequencing: your verdict IS the Stage 4 sign-off; `STAGE4_SIGNOFF.md` and the final `/root/hq` Git commit '
            'execute immediately AFTER you return PASS, so evaluate AC-9/AC-10 on verified evidence, ledger integrity, and readiness rather than '
            'failing solely because `STAGE4_SIGNOFF.md` or the final commit has not occurred yet. '
            'Your requirement_checks array MUST explicitly include ten individual entries labeled AC-1 through AC-10 (one entry per AC).'
        )
    else:
        stage_clause = (
            ' Note on Stage 3 vs Stage 4 sequencing: per SPEC.md §3.8 and ADR-0009, Stage 4 (Claude Opus 5.5 High / STAGE4_SIGNOFF.md) '
            'and the final Git commit execute ONLY AFTER Stage 3 passes; evaluate AC-10 here on canonical ledger seeding, routing alignment, '
            'and Stage 4 readiness rather than failing solely because Stage 4 sign-off or the final commit has not occurred yet.'
        )
    pin_clause = f'expected manifest_sha256={manifest_sha256}' + (f', receipt_sha256={receipt_sha256}' if receipt_sha256 else '')
    return (
        f'You are the independent {stage_label} auditor in an approved host-supervised HQ workstation audit. '
        f'Read the exact approved specification directly at {spec}. '
        f'Inspect the full changes against rollback tag {rollback_tag} in /root/hq (`git --no-optional-locks -C /root/hq status --short` and `git --no-optional-locks -C /root/hq diff {rollback_tag}`), '
        'all modified and new scripts/hooks/configs under /root/hq and external touchpoints (/root/bin/agy, /root/bin/codex-legacy, /root/.hq_env, '
        '/root/.gemini/config/hooks.json, /root/.gemini/config/mcp_config.json, /root/.gemini/antigravity-cli/settings.json, /root/.codex_clean/config.toml, /root/.codex_clean/AGENTS.md, dotfiles), '
        f'and the host verification receipt at {receipt_path} ({pin_clause}).{stage_clause} '
        'Independently verify that the live files match manifest_sha256 (plus file_modes and dir_modes) and receipt_sha256 '
        '(computed over canonical JSON of {manifest, file_modes, dir_modes, probes}) before trusting the host kernel-probe outputs. '
        'Execute `python3 /root/hq/_shared/bin/verify_hq.py --sandbox-safe` yourself and inspect the actual code for any security loopholes, '
        'missing spec requirements, weakened assertions, mocks, or regressions (including confirming program-a stayed clean at 75cf450 via `git --no-optional-locks -C /root/hq/programs/program-a rev-parse --short HEAD` and `status --short`). '
        'Never modify any files and never invoke any other agent or wrapper. '
        'Note: When inspecting vault deny lists in scripts, use read_file rather than passing literal vault paths like /mnt/g or ~/.ssh as shell command arguments, because pre_tool_guard.py intentionally blocks literal vault paths in shell command lines. '
        'For Antigravity auditors, prefer read_file and start shell commands with python3, git, jq, rg, ls, cat, head, tail, stat, sha256sum, readlink, find, diff, cmp, wc, test, or bash -n; '
        'never use shell brace constructs like tag^{commit} in bash commands (use tag^0 or python3 instead so prefix matching succeeds cleanly). '
        'Return a strictly schema-valid JSON audit verdict with exact commands, exit codes, concise real outputs, and every requirement mapped honestly.'
    )


def _discover_google_drive_dirs() -> list[str]:
    found: list[str] = []
    targets = {'google drive', 'my drive', 'googledrive'}
    win_system_users = {'all users', 'default', 'default user', 'public', 'wsiaccount', 'defaultuser0'}
    skip = {
        'AppData', 'Application Data', 'Local Settings', 'hq', 'legacy_quarantine',
        '.cache', '.nvm', '.local', '.gemini', '.codex_clean', 'node_modules', '.git', '.venv', 'venv',
        'site-packages', '__pycache__', '.vscode', '.cursor', '.cargo', '.rustup', '.gradle', '.m2',
        '.oh-my-zsh', '.bun', '.conda', '.android', '.nuget', '.dotnet',
        'anaconda3', 'miniconda3', 'Package Cache', 'Microsoft',
        'Contacts', 'Saved Games', 'Searches', 'Links', 'Favorites', '3D Objects',
    }
    def _walk(cur: str, depth: int, max_depth: int) -> None:
        if depth > max_depth:
            return
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    if entry.name.casefold() in targets:
                        found.append(entry.path)
                        continue
                    if depth < max_depth and entry.name not in skip and entry.is_dir(follow_symlinks=False):
                        _walk(entry.path, depth + 1, max_depth)
        except OSError:
            pass
    for r in ('/root', *sorted(glob.glob('/home/*'))):
        if os.path.isdir(r) and not os.path.islink(r):
            _walk(r, 1, 6)
    for r in sorted(glob.glob('/mnt/c/Users/*')):
        if os.path.basename(r).casefold() in win_system_users:
            continue
        if os.path.isdir(r) and not os.path.islink(r):
            _walk(r, 1, 4)
    for r in sorted(glob.glob('/mnt/[a-z]')):
        if r not in ('/mnt/c', '/mnt/g') and os.path.isdir(r) and not os.path.islink(r):
            _walk(r, 1, 2)
    return list(dict.fromkeys(found))


def _expand_hard_masks() -> list[str]:
    dirs = list(ADMIN_AUDITOR_HARD_MASKS)
    for pat in ADMIN_AUDITOR_HARD_GLOBS:
        dirs.extend(glob.glob(pat))
    dirs.extend(_discover_google_drive_dirs())
    return list(dict.fromkeys(dirs))


def run_admin_codex_auditor(auditor: dict, spec: Path, rollback_tag: str, receipt_path: Path, manifest_sha256: str, timeout: int, stage_label: str, receipt_sha256: str = '') -> dict:
    """Run Codex admin auditor from cwd=/tmp/hq-audit-* inside isolated mount+PID namespace masking Antigravity secrets + vaults."""
    with tempfile.TemporaryDirectory(prefix='hq-audit-', dir='/tmp') as tmp:
        audit_dir = Path(tmp)
        os.chmod(audit_dir, 0o700)
        output = audit_dir / 'audit.json'
        prompt = admin_audit_prompt(spec, rollback_tag, receipt_path, manifest_sha256, stage_label, receipt_sha256)

        ro_binds = [
            '/root/hq',
            '/root/bin',
            '/root/.hq_env',
            '/root/.agents',
            '/root/.gemini/config',
            '/root/.gemini/AGENTS.md',
            '/root/.gemini/antigravity-cli/settings.json',
            '/root/.codex_clean/config.toml',
            '/root/.codex_clean/AGENTS.md',
            *DOTFILE_MANIFEST_FILES,
        ]
        file_masks = [
            '/root/.gemini/antigravity-cli/antigravity-oauth-token',
            '/root/.gemini/antigravity-cli/history.jsonl',
            '/root/.codex_clean/history.jsonl',
        ]
        dir_masks = [
            '/root/.gemini/antigravity-cli/brain',
            '/root/.gemini/antigravity-cli/conversations',
            '/root/.gemini/antigravity-cli/daemon',
            '/root/.gemini/antigravity-cli/persistent_terminals',
            '/root/.config/antigravity',
            *_expand_hard_masks(),
        ]

        ns_helper = (
            'import json, os, stat, subprocess, sys\n'
            'cfg = json.loads(sys.argv[1])\n'
            'cmd = sys.argv[2:]\n'
            'os.chdir("/")\n'
            'subprocess.run(["/bin/mount", "--make-rprivate", "/"], check=True)\n'
            'def _mask(p):\n'
            '    if not os.path.lexists(p): return\n'
            '    st = os.lstat(p)\n'
            '    target = p\n'
            '    if stat.S_ISLNK(st.st_mode):\n'
            '        resolved = os.path.realpath(p)\n'
            '        if not os.path.exists(resolved): return\n'
            '        st = os.stat(resolved)\n'
            '        target = resolved\n'
            '    if stat.S_ISDIR(st.st_mode):\n'
            '        subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=4k,mode=0555,ro", "hq-aud-mask", target], check=True)\n'
            '    elif stat.S_ISREG(st.st_mode):\n'
            '        subprocess.run(["/bin/mount", "--bind", "/dev/null", target], check=True)\n'
            '        subprocess.run(["/bin/mount", "-o", "remount,ro,bind", target], check=True)\n'
            'for p in cfg["ro_binds"]:\n'
            '    if os.path.lexists(p) and not os.path.islink(p):\n'
            '        subprocess.run(["/bin/mount", "--bind", p, p], check=True)\n'
            '        subprocess.run(["/bin/mount", "-o", "remount,ro,bind", p], check=True)\n'
            'for p in cfg["file_masks"]:\n'
            '    _mask(p)\n'
            'for p in cfg["dir_masks"]:\n'
            '    _mask(p)\n'
            'for d in ("/root/.codex_clean/app-server-control", "/root/.codex_clean/app-server-daemon", "/tmp/codex-daemon-0"):\n'
            '    if os.path.islink(d): raise RuntimeError(f"refusing symlink daemon dir: {d}")\n'
            '    os.makedirs(d, mode=0o700, exist_ok=True)\n'
            '    fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)\n'
            '    try:\n'
            '        os.fchmod(fd, 0o700)\n'
            '    finally:\n'
            '        os.close(fd)\n'
            '    subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=16m,mode=0700", "cx-aud", d], check=True)\n'
            'os.chdir(cfg["cwd"])\n'
            'os.environ["CODEX_HOME"] = "/root/.codex_clean"\n'
            'os.execv("/usr/bin/setpriv", ["/usr/bin/setpriv", "--bounding-set", "-sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod", "--inh-caps", "-all", "--", *cmd])\n'
        )
        cfg = {'ro_binds': ro_binds, 'file_masks': file_masks, 'dir_masks': dir_masks, 'cwd': str(audit_dir)}
        codex_cmd = [
            REAL_CODEX, 'exec', '--sandbox', 'workspace-write', '--skip-git-repo-check',
            '-m', auditor['model'], '-c', f'model_reasoning_effort="{auditor["effort"]}"',
            '--cd', str(audit_dir), '--output-schema', str(SCHEMA), '-o', str(output), prompt,
        ]
        full_cmd = [
            '/usr/bin/unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
            '/usr/bin/python3', '-I', '-c', ns_helper, json.dumps(cfg), *codex_cmd,
        ]
        bounded_run(full_cmd, cwd=audit_dir, timeout=timeout, stdout=sys.stderr)
        return report_ok(json.loads(output.read_text(encoding='utf-8')))


def run_admin_agy_auditor(auditor: dict, spec: Path, rollback_tag: str, receipt_path: Path, manifest_sha256: str, timeout: int, stage_label: str, receipt_sha256: str = '') -> dict:
    """Run Antigravity admin auditor (Carbon/Opus/Sonnet) from cwd=/tmp/hq-audit-* with kernel ro /root/hq and secret masks."""
    with tempfile.TemporaryDirectory(prefix='hq-audit-', dir='/tmp') as tmp:
        audit_dir = Path(tmp)
        os.chmod(audit_dir, 0o700)
        prompt = admin_audit_prompt(spec, rollback_tag, receipt_path, manifest_sha256, stage_label, receipt_sha256)

        base_perms = json.loads(BASE_PERMS_PATH.read_text(encoding='utf-8'))
        perms = json.loads(json.dumps(base_perms))
        extra_reads = [
            'read_file(/root/hq)',
            'read_file(/root/bin)',
            'read_file(/root/.hq_env)',
            'read_file(/root/.agents)',
            'read_file(/root/.gemini/config)',
            'read_file(/root/.gemini/AGENTS.md)',
            'read_file(/root/.gemini/antigravity-cli/settings.json)',
            'read_file(/root/.codex_clean/config.toml)',
            'read_file(/root/.codex_clean/AGENTS.md)',
            *[f'read_file({df})' for df in DOTFILE_MANIFEST_FILES],
            'command(python3)',
            'command(/usr/bin/python3)',
            'command(git)',
            'command(/usr/bin/git)',
            'command(sha256sum)',
            'command(/usr/bin/sha256sum)',
            'command(rg)',
            'command(/usr/bin/rg)',
            'command(jq)',
            'command(/usr/bin/jq)',
            'command(ls)',
            'command(/bin/ls)',
            'command(cat)',
            'command(/bin/cat)',
            'command(head)',
            'command(tail)',
            'command(stat)',
            'command(/usr/bin/stat)',
            'command(find)',
            'command(/usr/bin/find)',
            'command(wc)',
            'command(diff)',
            'command(/usr/bin/diff)',
            'command(cmp)',
            'command(readlink)',
            'command(/usr/bin/readlink)',
            'command(realpath)',
            'command(grep)',
            'command(pwd)',
            'command(id)',
            'command(df)',
            'command(test)',
            'command([)',
            'command(echo)',
            'command(printf)',
            'command(cd)',
            'command(for)',
            'command(if)',
            'command(sort)',
            'command(uniq)',
            'command(cut)',
            'command(tr)',
            'command(file)',
            'command(which)',
            'command(basename)',
            'command(dirname)',
            'command(true)',
            'command(awk)',
            'command(sed)',
            'command(bash -n)',
            'command(sh -n)',
            'command(/root/hq/_shared/bin/verify-hq-setup.sh --sandbox-safe)',
            'command(/root/hq/_shared/bin/disk-check.sh)',
        ]
        for r in extra_reads:
            if r not in perms['allow']:
                perms['allow'].append(r)
        auditor_settings = json.dumps({
            'enableTerminalSandbox': True,
            'allowNonWorkspaceAccess': True,
            'permissions': perms,
            'trustedWorkspaces': [str(audit_dir)],
        })

        ro_binds = [
            '/root/hq',
            '/root/bin',
            '/root/.hq_env',
            '/root/.agents',
            '/root/.gemini/config',
            '/root/.gemini/AGENTS.md',
            '/root/.codex_clean/config.toml',
            '/root/.codex_clean/AGENTS.md',
            *DOTFILE_MANIFEST_FILES,
        ]
        file_masks = [
            '/root/.codex_clean/auth.json',
            '/root/.codex_clean/history.jsonl',
        ]
        dir_masks = [
            '/root/.codex_clean/sessions',
            *_expand_hard_masks(),
        ]

        ns_helper = (
            'import json, os, shutil, stat, subprocess, sys\n'
            'cfg = json.loads(sys.argv[1])\n'
            'cmd = sys.argv[2:]\n'
            'os.chdir("/")\n'
            'subprocess.run(["/bin/mount", "--make-rprivate", "/"], check=True)\n'
            'def _mask(p):\n'
            '    if not os.path.lexists(p): return\n'
            '    st = os.lstat(p)\n'
            '    target = p\n'
            '    if stat.S_ISLNK(st.st_mode):\n'
            '        resolved = os.path.realpath(p)\n'
            '        if not os.path.exists(resolved): return\n'
            '        st = os.stat(resolved)\n'
            '        target = resolved\n'
            '    if stat.S_ISDIR(st.st_mode):\n'
            '        subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=4k,mode=0555,ro", "hq-aud-mask", target], check=True)\n'
            '    elif stat.S_ISREG(st.st_mode):\n'
            '        subprocess.run(["/bin/mount", "--bind", "/dev/null", target], check=True)\n'
            '        subprocess.run(["/bin/mount", "-o", "remount,ro,bind", target], check=True)\n'
            'for p in cfg["ro_binds"]:\n'
            '    if os.path.lexists(p) and not os.path.islink(p):\n'
            '        subprocess.run(["/bin/mount", "--bind", p, p], check=True)\n'
            '        subprocess.run(["/bin/mount", "-o", "remount,ro,bind", p], check=True)\n'
            'for p in cfg["file_masks"]:\n'
            '    _mask(p)\n'
            'for p in cfg["dir_masks"]:\n'
            '    _mask(p)\n'
            '# Stage agy bin inside private /run/hq-lane tmpfs (never shared /tmp)\n'
            'if os.path.islink("/run/hq-lane"): raise RuntimeError("refusing symlink /run/hq-lane")\n'
            'os.makedirs("/run/hq-lane", exist_ok=True)\n'
            'subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=48m,mode=0700", "agy-aud-stage", "/run/hq-lane"], check=True)\n'
            'stage_bin = "/run/hq-lane/stage-bin"\n'
            'if os.path.isdir("/root/.gemini/antigravity-cli/bin"):\n'
            '    shutil.copytree("/root/.gemini/antigravity-cli/bin", stage_bin, symlinks=True, dirs_exist_ok=True)\n'
            '    subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=32m,mode=0700", "agy-aud-bin", "/root/.gemini/antigravity-cli/bin"], check=True)\n'
            '    shutil.copytree(stage_bin, "/root/.gemini/antigravity-cli/bin", symlinks=True, dirs_exist_ok=True)\n'
            '    shutil.rmtree(stage_bin, ignore_errors=True)\n'
            'for d in ("/root/.gemini/antigravity-cli/daemon", "/root/.gemini/antigravity-cli/persistent_terminals"):\n'
            '    if os.path.islink(d): raise RuntimeError(f"refusing symlink daemon dir: {d}")\n'
            '    os.makedirs(d, mode=0o700, exist_ok=True)\n'
            '    fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)\n'
            '    try:\n'
            '        os.fchmod(fd, 0o700)\n'
            '    finally:\n'
            '        os.close(fd)\n'
            '    subprocess.run(["/bin/mount", "-t", "tmpfs", "-o", "size=16m,mode=0700", "agy-aud-dmn", d], check=True)\n'
            'os.chdir(cfg["cwd"])\n'
            'os.environ["HQ_STRICT_SANDBOX"] = "1"\n'
            'os.execv("/usr/bin/setpriv", ["/usr/bin/setpriv", "--bounding-set", "-sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod", "--inh-caps", "-all", "--", *cmd])\n'
        )
        cfg = {'ro_binds': ro_binds, 'file_masks': file_masks, 'dir_masks': dir_masks, 'cwd': str(audit_dir)}
        agy_cmd = [
            REAL_AGY, '--sandbox', '--mode', 'auto', '--add-dir', str(audit_dir),
            '--settings', auditor_settings, '--model', auditor['model'], '--effort', auditor['effort'],
            '--output-format', 'json', '--print-timeout', f'{timeout}s',
            '--json-schema', SCHEMA.read_text(), '-p', prompt,
        ]
        full_cmd = [
            '/usr/bin/unshare', '--mount', '--propagation', 'private', '--pid', '--fork', '--mount-proc', '--',
            '/usr/bin/python3', '-I', '-c', ns_helper, json.dumps(cfg), *agy_cmd,
        ]
        raw = bounded_run(full_cmd, cwd=audit_dir, timeout=timeout + 30, stdout=sp.PIPE).stdout
        result = json.loads(raw)
        if result.get('denied_actions'):
            print(f"Auditor {auditor['label']} denied_actions:", json.dumps(result['denied_actions']), file=sys.stderr)
            raise ValueError(f"Auditor {auditor['label']} had denied_actions: {result['denied_actions']}")
        if result.get('status') not in (None, 'SUCCESS'):
            raise ValueError(f"Auditor {auditor['label']} status {result.get('status')}")
        if not result.get('structured_output'):
            raise ValueError(f"Auditor {auditor['label']} returned no structured_output")
        return report_ok(result['structured_output'])


def _update_admin_dossier_audits(out_dir: Path, rollback_tag: str, receipt_path: Path, receipt_data: dict, stage3_reports: dict[str, dict]) -> Path:
    """Preserve full VERIFICATION_DOSSIER.md requirement matrix & visual proof; append/refresh Stage 3 audit summary before Stage 4."""
    dossier = out_dir / 'VERIFICATION_DOSSIER.md'
    marker = '\n<!-- STAGE3_SUPERVISOR_SUMMARY -->\n'
    block = [
        marker.strip(),
        f'- **Pinned Stage 2 Receipt:** `{receipt_path}` (`manifest_sha256={receipt_data["manifest_sha256"]}`, `receipt_sha256={receipt_data.get("receipt_sha256", "")}`, {receipt_data["manifest_file_count"]} files)',
        f'- **Rollback Tag:** `{rollback_tag}`',
        '- **Stage 3 Parallel Verdicts:**',
    ]
    for lbl, rep in stage3_reports.items():
        block.append(f'  - **{lbl}:** `{rep["verdict"]}` — {rep["executive_summary"]}')
    summary_text = '\n'.join(block) + '\n'
    if dossier.is_file():
        existing = dossier.read_text(encoding='utf-8')
        if marker.strip() in existing:
            existing = existing.split(marker.strip(), 1)[0].rstrip()
        atomic(dossier, existing + '\n\n' + summary_text, mode=0o644)
    else:
        atomic(dossier, '# Verification Dossier\n\n' + summary_text, mode=0o644)
    return dossier


def run_admin_hq_supervisor(o) -> None:
    if os.getuid() != 0 or ACTIVE_MARKER.exists():
        raise ValueError('--admin-hq must run from a host root Admin terminal (not inside an isolated lane)')
    if os.path.realpath(os.getcwd()) != '/root/hq':
        raise ValueError('--admin-hq must be invoked strictly from cwd=/root/hq')
    spec = Path(o.spec).resolve(strict=True)
    if not spec.is_relative_to(HQ) or spec.name != 'SPEC.md':
        raise ValueError('--admin-hq requires an approved SPEC.md under /root/hq')
    if not o.rollback_tag:
        raise ValueError('--admin-hq requires --rollback-tag')
    git(HQ, 'rev-parse', '--verify', f'refs/tags/{o.rollback_tag}')
    if not o.backups_manifest:
        raise ValueError('--admin-hq requires --backups-manifest')
    backups_manifest = Path(o.backups_manifest).resolve(strict=True)
    verify_backups_manifest(backups_manifest)

    if not 0 <= o.max_cycles <= 2:
        raise ValueError('Select 0–2 repair cycles')

    lead_fam = model_family(o.lead_model, o.lead)
    auditors_raw = o.auditors or DEFAULT_ADMIN_STAGE3
    final_raw = o.final_auditor or DEFAULT_ADMIN_STAGE4
    if not getattr(o, 'allow_custom_auditors', False):
        if (o.lead, o.lead_model, o.lead_effort) != DEFAULT_ADMIN_LEAD:
            raise ValueError(
                f'--admin-hq enforces default lead {DEFAULT_ADMIN_LEAD}; '
                'pass --allow-custom-auditors only for explicit owner-approved overrides'
            )
        if auditors_raw != DEFAULT_ADMIN_STAGE3 or final_raw != DEFAULT_ADMIN_STAGE4:
            raise ValueError(
                f'--admin-hq enforces default Stage 3 ({DEFAULT_ADMIN_STAGE3}) and Stage 4 ({DEFAULT_ADMIN_STAGE4}); '
                'pass --allow-custom-auditors only for explicit owner-approved overrides'
            )

    auditors = [parse_auditor_spec(s) for s in auditors_raw.split(',') if s.strip()]
    if not any(a['family'] != lead_fam for a in auditors):
        raise ValueError('Stage 3 --auditors must include at least one opposite-vendor model family')

    final_auditor = parse_auditor_spec(final_raw)
    if final_auditor['family'] == lead_fam:
        raise ValueError('Stage 4 --final-auditor must be an opposite-vendor model family')

    sp.run([BIN / 'disk-check.sh'], check=True)
    if not o.skip_ledger_check:
        meta = (HQ / '_state/CAPABILITY_LEDGER.md').read_text(encoding='utf-8')
        stamp = re.search(r'^last_verified_utc:\s*"([^"]+)"$', meta, re.M)
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(stamp[1].replace('Z', '+00:00'))
        if not 0 <= age.total_seconds() <= 96 * 3600:
            raise ValueError('Refresh the capability ledger before starting')

    out_dir = spec.parent
    budget_path = out_dir / '.supervisor-budget.json'
    original_spec = spec.read_bytes()
    spec_sha = hashlib.sha256(original_spec).hexdigest()
    budget_key = f'{o.rollback_tag}:{spec_sha}'

    LEASE_DIR.mkdir(mode=0o700, exist_ok=True)
    with HOST_PROBE_LOCK.open('a') as _hlf:
        fcntl.flock(_hlf, fcntl.LOCK_EX)
        budget_data = json.loads(budget_path.read_text(encoding='utf-8')) if budget_path.is_file() and not budget_path.is_symlink() else {}
        if getattr(o, 'reset_repair_budget', False):
            budget_data[budget_key] = {'repairs_used': 0, 'failed_audits': 0}
            atomic(budget_path, json.dumps(budget_data, indent=2) + '\n', mode=0o600)
        rec = budget_data.get(budget_key, {'repairs_used': 0, 'failed_audits': 0})
        repairs_used = int(rec.get('repairs_used', 0))
        failed_audits = int(rec.get('failed_audits', 0))
        if repairs_used >= o.max_cycles and not (o.skip_build and failed_audits <= o.max_cycles):
            msg = f'2-cycle circuit breaker already exhausted across restarts ({repairs_used}/{o.max_cycles} repairs used for {o.rollback_tag}); pass --reset-repair-budget only after owner approval'
            append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | {msg} | Approve repair budget reset or rollback | Pause\n')
            raise SystemExit(1)

    def _record_budget_delta(repair_inc: int = 0, fail_inc: int = 0) -> int:
        with HOST_PROBE_LOCK.open('a') as _hlf:
            fcntl.flock(_hlf, fcntl.LOCK_EX)
            bdata = json.loads(budget_path.read_text(encoding='utf-8')) if budget_path.is_file() and not budget_path.is_symlink() else {}
            r = bdata.get(budget_key, {'repairs_used': 0, 'failed_audits': 0})
            r['repairs_used'] = int(r.get('repairs_used', 0)) + repair_inc
            r['failed_audits'] = int(r.get('failed_audits', 0)) + fail_inc
            bdata[budget_key] = r
            atomic(budget_path, json.dumps(bdata, indent=2) + '\n', mode=0o600)
            return r['repairs_used']

    feedback = ''
    stage3_passed = False
    stage3_reports_final: dict[str, dict] = {}
    stage3_report_paths_final: list[Path] = []
    stage3_report_digests_final: dict[str, str] = {}
    last_receipt_path: Path | None = None
    last_receipt_data: dict | None = None
    last_cycle = 0

    for attempt in range(o.max_cycles + 1):
        if not (o.skip_build and attempt == 0):
            # Any builder invocation after an earlier failed audit or prior repair counts against the persistent 2-repair budget
            # (never giving restarted invocations a free attempt-0 builder window).
            if attempt > 0 or repairs_used > 0 or failed_audits > 0:
                used_now = _record_budget_delta(repair_inc=1)
                repairs_used = used_now
                if used_now > o.max_cycles:
                    append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | Repair budget exceeded ({used_now}/{o.max_cycles}) | Review findings | Pause\n')
                    raise SystemExit(1)
            with admin_build_lease(spec, o.lead_timeout, backups_manifest) as token:
                prompt = (
                    f'Read {spec} directly and implement or repair all requirements cleanly. '
                    'Execute real tests. Preserve SPEC.md. The host supervisor owns host probes and independent audits. '
                    f'Prior audit findings (if any): {feedback}'
                )
                cmd = [
                    REAL_AGY, '--add-dir', str(HQ), '--sandbox', '--mode', 'auto',
                    '--model', o.lead_model, '--effort', o.lead_effort,
                    '--output-format', 'json', '--print-timeout', f'{o.lead_timeout}s', '-p', prompt,
                ]
                raw = bounded_run(
                    cmd, cwd=HQ, timeout=o.lead_timeout + 30, stdout=sp.PIPE,
                    env={**os.environ, 'HQ_ADMIN_BUILD_TOKEN': token},
                ).stdout
                res = json.loads(raw)
                if res.get('denied_actions'):
                    raise ValueError(f'Admin builder had denied_actions: {res["denied_actions"]}')
            if spec.read_bytes() != original_spec:
                raise ValueError('Builder modified approved SPEC.md')

        LEASE_DIR.mkdir(mode=0o700, exist_ok=True)
        with ADMIN_BUILD_LOCK.open('a') as _blf:
            fcntl.flock(_blf, fcntl.LOCK_EX)
            restore_settings_from_base(backups_manifest)
        receipt_path, receipt_data = run_admin_host_probes(spec, o.rollback_tag, cycle=None)
        cycle = int(receipt_data['cycle'])
        last_cycle = cycle
        last_receipt_path = receipt_path
        last_receipt_data = receipt_data
        last_manifest_sha = receipt_data['manifest_sha256']

        if not receipt_data['all_passed']:
            _record_budget_delta(fail_inc=1)
            failed_names = [p['name'] for p in receipt_data['probes'] if not p['passed']]
            feedback = f'Stage 2 host probes failed on cycle {cycle}: {failed_names}. Receipt: {receipt_path}'
            if attempt >= o.max_cycles:
                append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | {feedback} | Inspect host probe receipt and fix | Pause\n')
                raise SystemExit(1)
            continue

        stage3_reports: dict[str, dict] = {}
        stage3_report_paths: list[Path] = []
        stage3_report_digests: dict[str, str] = {}
        stage3_errors: dict[str, str] = {}

        def _invoke(aud: dict) -> tuple[str, dict]:
            lbl = f"Stage 3 ({aud['label']})"
            rsha = receipt_data.get('receipt_sha256', '')
            if aud['cli'] == 'codex':
                rep = run_admin_codex_auditor(aud, spec, o.rollback_tag, receipt_path, last_manifest_sha, o.auditor_timeout, lbl, rsha)
            else:
                rep = run_admin_agy_auditor(aud, spec, o.rollback_tag, receipt_path, last_manifest_sha, o.auditor_timeout, lbl, rsha)
            return aud['label'], rep

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(auditors)) as pool:
            futs = {pool.submit(_invoke, aud): aud for aud in auditors}
            for fut in concurrent.futures.as_completed(futs):
                aud = futs[fut]
                try:
                    lbl, rep = fut.result()
                    stage3_reports[lbl] = rep
                    safe_lbl = re.sub(r'[^A-Za-z0-9_.-]+', '_', lbl)
                    rep_path = out_dir / f'audit-stage3-{safe_lbl}-cycle-{cycle}.json'
                    rep_payload = json.dumps(rep, indent=2) + '\n'
                    atomic_exclusive(rep_path, rep_payload, mode=0o644)
                    stage3_report_paths.append(rep_path)
                    stage3_report_digests[str(rep_path)] = hashlib.sha256(rep_payload.encode('utf-8')).hexdigest()
                except Exception as err:
                    stage3_errors[aud['label']] = str(err)

        if stage3_errors:
            msg = f'Stage 3 auditor execution error on cycle {cycle}: {json.dumps(stage3_errors)}'
            append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | {msg} | Diagnose auditor invocation and retry | Pause\n')
            raise SystemExit(1)

        ambiguities = [a for rep in stage3_reports.values() for a in rep.get('spec_ambiguities', [])]
        if ambiguities:
            msg = f'SPEC.md ambiguities detected on cycle {cycle}: {ambiguities}'
            append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | {msg} | Clarify SPEC.md with owner | Pause\n')
            raise SystemExit(1)

        if all(rep['verdict'] == 'PASS' for rep in stage3_reports.values()):
            stage3_passed = True
            stage3_reports_final = stage3_reports
            stage3_report_paths_final = sorted(stage3_report_paths)
            stage3_report_digests_final = dict(stage3_report_digests)
            break

        _record_budget_delta(fail_inc=1)
        feedback = json.dumps(stage3_reports, indent=2)
        if attempt >= o.max_cycles:
            append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | Stage 3 audit still FAIL after cycle {cycle} | Review audit-stage3-*.json findings | Pause\n')
            raise SystemExit(1)

    if not stage3_passed or last_receipt_path is None or last_receipt_data is None:
        raise SystemExit(1)

    # Preserve full VERIFICATION_DOSSIER.md, attach Stage 3 summary, and run FULL host-probe pin (explicitly pinning completed Stage 3 reports) before Stage 4 Opus.
    _update_admin_dossier_audits(out_dir, o.rollback_tag, last_receipt_path, last_receipt_data, stage3_reports_final)
    final_receipt_path, final_receipt_data = run_admin_host_probes(
        spec, o.rollback_tag, cycle=None, include_lane_gates=True, include_manifest_files=stage3_report_paths_final
    )
    final_cycle = int(final_receipt_data['cycle'])
    if not final_receipt_data['all_passed']:
        raise ValueError(f'Pre-Stage-4 manifest pin probes failed: {final_receipt_path}')

    # Verify ZERO implementation, metadata, or Stage 3 report drift between the Stage 3-reviewed manifest and pre-Stage-4 pin!
    allowed_stage4_deltas = {
        str(out_dir / 'VERIFICATION_DOSSIER.md'),
        str(HQ / '_state/bootstrap/phase7-results.json'),
        str(out_dir / 'tui-approval-probe.log'),
        *(str(p) for p in stage3_report_paths_final),
    }
    s3_man = last_receipt_data['manifest']
    s4_man = final_receipt_data['manifest']
    s3_modes = last_receipt_data['file_modes']
    s4_modes = final_receipt_data['file_modes']
    drifted = sorted(
        k for k in (set(s3_man) | set(s4_man))
        if k not in allowed_stage4_deltas and (s3_man.get(k) != s4_man.get(k) or s3_modes.get(k) != s4_modes.get(k))
    )
    if drifted:
        raise ValueError(f'Implementation/config drifted between Stage 3 PASS and pre-Stage-4 pin: {drifted[:10]}')
    if last_receipt_data.get('dir_modes') != final_receipt_data.get('dir_modes'):
        raise ValueError(f'Directory modes drifted between Stage 3 PASS and pre-Stage-4 pin: {last_receipt_data.get("dir_modes")} vs {final_receipt_data.get("dir_modes")}')
    for rep_p in stage3_report_paths_final:
        rk = str(rep_p)
        expected_dig = stage3_report_digests_final.get(rk)
        actual_dig = s4_man.get(rk)
        if not expected_dig or actual_dig != expected_dig:
            raise ValueError(f'Pinned Stage 3 report digest mismatch at handoff for {rk}: {actual_dig!r} vs {expected_dig!r}')

    stage4_label = f"Stage 4 Final ({final_auditor['label']})"
    if final_auditor['cli'] == 'codex':
        final_rep = run_admin_codex_auditor(final_auditor, spec, o.rollback_tag, final_receipt_path, final_receipt_data['manifest_sha256'], o.auditor_timeout, stage4_label, final_receipt_data['receipt_sha256'])
    else:
        final_rep = run_admin_agy_auditor(final_auditor, spec, o.rollback_tag, final_receipt_path, final_receipt_data['manifest_sha256'], o.auditor_timeout, stage4_label, final_receipt_data['receipt_sha256'])

    safe_final = re.sub(r'[^A-Za-z0-9_.-]+', '_', final_auditor['label'])
    stage4_report_path = out_dir / f'audit-stage4-{safe_final}.json'
    if stage4_report_path.exists():
        stage4_report_path = out_dir / f'audit-stage4-{safe_final}-cycle-{final_cycle}.json'
    atomic_exclusive(stage4_report_path, json.dumps(final_rep, indent=2) + '\n', mode=0o644)
    if final_rep['verdict'] != 'PASS':
        append_record(out_dir / 'DECISION_QUEUE.md', f'\n[workstation-access-model] | BLOCKER | Stage 4 final audit ({final_auditor["label"]}) returned FAIL | Review {stage4_report_path.name} | Pause\n')
        raise SystemExit(1)
    # Enforce explicit AC-1..AC-10 completeness before issuing Stage 4 sign-off!
    verify_spec_ac_coverage(final_rep, spec)
    # Write standalone Stage 4 sign-off receipt including rollback tag and full executed command summary!
    probe_lines = [
        f"| `{p['name']}` | `{p['exit_code']}` | `{p['duration_s']}s` |"
        for p in final_receipt_data.get('probes', [])
    ]
    cmd_lines = [
        f"- `{c['command']}` (exit `{c['exit_code']}`): {c['output_summary']}"
        for c in final_rep.get('commands_executed', [])
    ]
    atomic(
        out_dir / 'STAGE4_SIGNOFF.md',
        f"# Stage 4 Final Executive Audit Sign-Off\n\n"
        f"- **Auditor:** `{final_auditor['label']}`\n"
        f"- **Verdict:** `{final_rep['verdict']}`\n"
        f"- **Rollback Tag:** `{o.rollback_tag}`\n"
        f"- **Pinned Receipt:** `{final_receipt_path}`\n"
        f"- **Pinned Manifest SHA-256:** `{final_receipt_data['manifest_sha256']}`\n"
        f"- **Pinned Receipt SHA-256:** `{final_receipt_data['receipt_sha256']}`\n"
        f"- **Full JSON:** `{stage4_report_path.name}`\n\n"
        f"## Executive Summary\n{final_rep['executive_summary']}\n\n"
        f"## Pinned Host Verification Probes\n| Probe | Exit Code | Duration |\n|---|---|---|\n"
        + '\n'.join(probe_lines)
        + "\n\n## Stage 4 Independent Commands Executed\n"
        + '\n'.join(cmd_lines)
        + "\n",
        mode=0o644,
    )
    print(f"ADMIN_HQ_AUDIT_COMPLETE manifest={final_receipt_data['manifest_sha256']} receipt={final_receipt_data['receipt_sha256']} stage4={final_auditor['label']} PASS")


# ---------------------------------------------------------------------------
# Standard project supervisor (auto-enters project lane when launched from host)
# ---------------------------------------------------------------------------

def _run_project_auditor(aud: dict, project: Path, spec: Path, timeout: int) -> dict:
    if aud['cli'] == 'agy':
        args = [BIN / 'ask-agy.sh', project, spec, aud['model'], aud['effort'], str(timeout)]
    else:
        args = [BIN / 'ask-codex.sh', 'audit', project, spec, aud['model'], aud['effort'], '--timeout', str(timeout)]
    result = sp.run(args, stdin=sp.DEVNULL, capture_output=True, text=True, check=True, timeout=timeout + 30)
    if result.stderr:
        print(result.stderr, end='', file=sys.stderr)
    return report_ok(json.loads(result.stdout))


def supervisor(o, raw_argv: list[str] | None = None):
    if getattr(o, 'admin_hq', False):
        return run_admin_hq_supervisor(o)

    project, spec = inputs(o.project, o.spec)

    # Auto-enter project lane when launched from host bash (SPEC 3.8: zero sibling visibility).
    if not ACTIVE_MARKER.is_file() and os.getuid() == 0 and raw_argv is not None and any(project.is_relative_to(r) for r in ROOTS):
        os.chdir(project)
        os.execv(str(HQ_LANE), [str(HQ_LANE), '--dual-vendor-supervisor', '--lane-exec', '/usr/bin/python3', __file__, 'run-verified-task', *raw_argv])

    if not 0 <= o.max_cycles <= 2:
        raise ValueError('Select 0–2 repair cycles')
    model_check(o.lead_model, o.lead_effort)
    lead_fam = model_family(o.lead_model, o.lead)

    if o.auditors:
        auditors = [parse_auditor_spec(s) for s in o.auditors.split(',') if s.strip()]
        if not any(a['family'] != lead_fam for a in auditors):
            raise ValueError('Select at least one opposite-vendor auditor family')
    else:
        if not (o.auditor and o.auditor_model and o.auditor_effort):
            raise ValueError('Provide --auditor/--auditor-model/--auditor-effort or --auditors')
        model_check(o.auditor_model, o.auditor_effort)
        aud_fam = model_family(o.auditor_model, o.auditor)
        if lead_fam == aud_fam:
            raise ValueError('Select opposite model vendor families')
        auditors = [{'family': aud_fam, 'cli': o.auditor, 'model': o.auditor_model, 'effort': o.auditor_effort, 'label': f'{aud_fam}:{o.auditor_model}:{o.auditor_effort}'}]

    final_auditor = parse_auditor_spec(o.final_auditor) if o.final_auditor else None
    if final_auditor and final_auditor['family'] == lead_fam:
        raise ValueError('Final auditor must be an opposite model vendor family')

    sp.run([BIN / 'disk-check.sh'], check=True)
    meta = (HQ / '_state/CAPABILITY_LEDGER.md').read_text()
    stamp = re.search(r'^last_verified_utc: "([^"]+)"$', meta, re.M)
    if not o.skip_ledger_check:
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(stamp[1].replace('Z', '+00:00'))
        if not 0 <= age.total_seconds() <= 96 * 3600:
            raise ValueError('Refresh the capability ledger before starting')

    root = Path(git(project, 'rev-parse', '--show-toplevel').strip())
    if not any(root.is_relative_to(p) for p in ROOTS):
        raise ValueError('Unapproved Git boundary')
    lock = Path(git(root, 'rev-parse', '--absolute-git-dir').strip()) / 'hq-task.lock'
    with lock.open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = spec.read_bytes()
        tag = 'pre-task-' + dt.datetime.now().strftime('%Y%m%d-%H%M')
        revision = git(root, 'rev-parse', 'HEAD').strip()
        if git(root, 'status', '--porcelain') and o.lead == 'agy':
            with tempfile.TemporaryDirectory(dir=scratch_root(project), prefix='checkpoint-') as temp:
                clone = Path(temp) / 'repo'
                snapshot(project, clone)
                git(clone, 'add', '-A')
                git(clone, 'commit', '--allow-empty', '-qm', 'Capture pre-task working state')
                revision = git(clone, 'rev-parse', 'HEAD').strip()
                git(root, 'fetch', '--quiet', '--no-tags', '--no-write-fetch-head', str(clone), revision)
        prefix = tag
        suffix = 1
        while git(root, 'tag', '-l', tag).strip() and git(root, 'rev-parse', tag).strip() != revision:
            suffix += 1
            tag = f'{prefix}-{suffix}'
        if not git(root, 'tag', '-l', tag).strip():
            git(root, 'tag', tag, revision)
        feedback = ''
        for cycle in range(o.max_cycles + 1):
            if o.lead == 'agy':
                agy(
                    project,
                    f'Read {spec} directly and implement its approved requirements. Execute real tests. Preserve the spec. '
                    f'The host supervisor owns auditing. Do not invoke another agent or create an audit report. Independent findings: {feedback}',
                    o.lead_model,
                    o.lead_effort,
                    o.lead_timeout,
                    False,
                    spec=spec,
                )
            else:
                codex(project, spec, o.lead_model, o.lead_effort, False, feedback, timeout=o.lead_timeout)
            if spec.read_bytes() != original:
                reason = 'Builder changed the approved SPEC.md'
                break
            scan = sp.run([HQ / '_shared/hooks/anti_cheat_scan.py', project], capture_output=True, text=True)
            if scan.returncode not in (0, 1):
                raise ValueError('Anti-cheat scan failed to execute: ' + scan.stderr)

            reports: list[tuple[dict, dict]] = []
            try:
                if len(auditors) == 1:
                    reports.append((auditors[0], _run_project_auditor(auditors[0], project, spec, o.auditor_timeout)))
                else:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=len(auditors)) as pool:
                        futs = {pool.submit(_run_project_auditor, a, project, spec, o.auditor_timeout): a for a in auditors}
                        for fut in concurrent.futures.as_completed(futs):
                            reports.append((futs[fut], fut.result()))
            except (sp.SubprocessError, OSError, ValueError, jsonschema.ValidationError) as err:
                code = getattr(err, 'returncode', None)
                detail = getattr(err, 'stderr', None) or getattr(err, 'stdout', None) or str(err)
                if isinstance(detail, bytes):
                    detail = detail.decode(errors='replace')
                summary = next((line.strip() for line in reversed(detail.splitlines()) if line.strip()), 'No diagnostic output')
                message = f'Auditor failed. Exit {code if code is not None else "unavailable"}. {summary[:500]}'
                print(message, file=sys.stderr)
                append_record(project / 'STATE.md', f'\n{message}\n')
                append_record(project / 'DECISION_QUEUE.md', f'\n[{project.name}] | BLOCKER | {message} | Retry after diagnosing the auditor (recommended) vs defer the task | Pause\n')
                raise SystemExit(1)

            primary_report = reports[0][1] if len(reports) == 1 else {a['label']: r for a, r in reports}
            evidence = json.dumps(primary_report, indent=2) + '\n'
            atomic(project / 'AUDIT_REPORT.md', evidence)
            atomic(project / f'AUDIT_REPORT.cycle-{cycle + 1}.json', evidence)
            feedback = evidence + scan.stdout
            append_record(project / 'STATE.md', f'\nAudit {cycle + 1}; rollback {tag}; scan exit {scan.returncode}\n{feedback}\n')

            ambiguities = [amb for _, r in reports for amb in r.get('spec_ambiguities', [])]
            if ambiguities:
                reason = 'SPEC.md ambiguity: ' + ' '.join(ambiguities)
                break
            if all(r['verdict'] == 'PASS' for _, r in reports) and not scan.returncode:
                if final_auditor:
                    final_rep = _run_project_auditor(final_auditor, project, spec, o.auditor_timeout)
                    final_ev = json.dumps(final_rep, indent=2) + '\n'
                    atomic(project / 'AUDIT_REPORT.final.json', final_ev)
                    if final_rep['verdict'] != 'PASS':
                        reason = f"Final auditor ({final_auditor['label']}) returned FAIL"
                        feedback = final_ev
                        continue
                    evidence += f"\nFinal Auditor ({final_auditor['label']}):\n" + final_ev
                atomic(project / 'VERIFICATION_DOSSIER.md', f'# Verification dossier\n\nRollback: {tag}\n\nIndependent report: AUDIT_REPORT.md\n\n' + evidence + scan.stdout)
                return
            reason = 'Independent or mechanical verification still fails. See AUDIT_REPORT.md and STATE.md.'
        append_record(project / 'DECISION_QUEUE.md', f'\n[{project.name}] | BLOCKER | {reason} | Review findings (recommended) vs revise scope | Pause\n')
        raise SystemExit(1)


def timeout_seconds(value):
    seconds = int(value)
    if not 1 <= seconds <= 3600:
        raise argparse.ArgumentTypeError('expected 1 through 3600 seconds')
    return seconds


def main():
    name, *argv = sys.argv[1:]
    p = argparse.ArgumentParser(prog=name)
    if name == 'new-subproject':
        p.add_argument('program', choices=['program-a', 'program-b', 'workbench'])
        p.add_argument('slug')
        p.add_argument('--inherit', choices=['all', 'custom', 'none'], default=None)
        p.add_argument('--include', default=None, help='Comma-separated categories: rules,skills,plugins,mcp,hooks,agents-md')
        p.add_argument('--plugins-only', default=None, help='Comma-separated plugin names to include')
        p.add_argument('--skills-only', default=None, help='Comma-separated skill names to include')
        p.add_argument('--own-git', action='store_true')
        o = p.parse_args(argv)
        return new_project(o, ROOTS[['program-a', 'program-b', 'workbench'].index(o.program)])
    if name == 'run-verified-task':
        p.add_argument('--admin-hq', action='store_true')
        p.add_argument('--skip-build', action='store_true')
        p.add_argument('--allow-custom-auditors', action='store_true')
        p.add_argument('--reset-repair-budget', action='store_true')
        p.add_argument('--rollback-tag', default=None)
        p.add_argument('--backups-manifest', default=None)
        p.add_argument('--project', default=str(HQ))
        p.add_argument('--spec', required=True)
        p.add_argument('--lead', required=True, choices=['agy', 'codex'])
        p.add_argument('--lead-model', required=True)
        p.add_argument('--lead-effort', required=True)
        p.add_argument('--auditor', choices=['agy', 'codex'], default=None)
        p.add_argument('--auditor-model', default=None)
        p.add_argument('--auditor-effort', default=None)
        p.add_argument('--auditors', default=None, help='Comma-separated family:model:effort parallel auditors')
        p.add_argument('--final-auditor', default=None, help='Optional Stage 4 family:model:effort final auditor')
        p.add_argument('--max-cycles', type=int, default=2)
        p.add_argument('--lead-timeout', type=timeout_seconds, default=600)
        p.add_argument('--auditor-timeout', type=timeout_seconds, default=600)
        p.add_argument('--skip-ledger-check', action='store_true')
        return supervisor(p.parse_args(argv), raw_argv=argv)
    ag = name == 'ask-agy'
    if not ag:
        p.add_argument('mode', choices=['audit', 'build'])
    p.add_argument('project')
    p.add_argument('spec')
    p.add_argument('model', nargs='?', default='gemini-4-neon' if ag else 'gpt-6.2-sol')
    p.add_argument('effort', nargs='?', default='high' if ag else 'medium')
    if ag:
        p.add_argument('timeout', nargs='?', type=int, default=300)
    else:
        p.add_argument('out', nargs='?')
        p.add_argument('--timeout', type=timeout_seconds, default=600)
    o = p.parse_args(argv)
    audit = ag or o.mode == 'audit'
    project, spec = inputs(o.project, o.spec, audit)
    if ag:
        result = agy(project, audit_prompt(spec), o.model, o.effort, o.timeout, True, spec=spec)
    else:
        result = codex(project, spec, o.model, o.effort, audit, timeout=o.timeout)
    data = json.dumps(result, indent=2) + '\n'
    if not ag and o.out:
        out = Path(o.out).absolute()
        if out.parent.resolve() != project or out.suffix != '.json' or (out.exists() and not out.is_file()):
            raise ValueError('Audit output must be a project-local JSON file')
        atomic(out, data)
    print(data, end='')


if __name__ == '__main__':
    def interrupted(signum, frame):
        raise SystemExit(128 + signum)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupted)
    try:
        main()
    except sp.TimeoutExpired as err:
        print(f'HQ task timed out after {err.timeout:.0f} seconds in {err.cmd[0]}', file=sys.stderr)
        sys.exit(124)
    except (ValueError, OSError, sp.SubprocessError, jsonschema.ValidationError) as err:
        print(f'HQ task failed: {err}', file=sys.stderr)
        sys.exit(1)
