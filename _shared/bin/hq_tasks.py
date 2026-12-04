#!/usr/bin/python3
"""Shared implementation of the HQ command-line wrappers."""
import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import stat
import subprocess as sp
import sys
import tempfile

import jsonschema

HQ = Path('/root/hq')
BIN = HQ / '_shared/bin'
SCHEMA = HQ / '_shared/templates/audit.schema.json'
ROOTS = [HQ / 'programs/program-a', HQ / 'programs/program-b', HQ / 'workbench']
EFFORTS = ('low', 'medium', 'high', 'xhigh')
os.environ['CODEX_HOME'] = '/root/.codex_clean'
os.umask(0o077)


def git(where, *args, binary=False):
    return sp.check_output(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null', '-C', str(where), *args],
                           text=not binary, stdin=sp.DEVNULL)


def atomic(path, data):
    if path.is_symlink():
        raise ValueError(f'Refusing output symlink {path}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data.encode())
    os.replace(out.name, path)


def append_record(path, data):
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, 0o600), 'a') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f'Refusing linked or special record {path}')
        stream.write(data)


def inputs(directory, spec, audit=False):
    project = Path(directory).resolve(strict=True)
    smoke = audit and project.parent == Path('/tmp') and project.name.startswith('hq-live-smoke-') and project.stat().st_uid == os.getuid() and stat.S_IMODE(project.stat().st_mode) == 0o700
    if not (any(project.is_relative_to(root) for root in ROOTS) or smoke):
        raise ValueError('Project must be in an approved HQ program/workbench or private live smoke directory')
    spec = Path(spec).resolve(strict=True)
    if not spec.is_relative_to(project) or spec.name != 'SPEC.md' or not spec.is_file():
        raise ValueError('Expected an actual SPEC.md in the project')
    return project, spec


def model_check(model, effort):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', model) or effort not in EFFORTS:
        raise ValueError('Invalid model or effort')


def report_ok(report):
    jsonschema.validate(report, json.loads(SCHEMA.read_text()))
    if report['verdict'] == 'PASS':
        if (not report['requirement_checks'] or not report['commands_executed']
                or any(row['status'] != 'PASS' for row in report['requirement_checks'])
                or any(report[k] for k in ('cheating_or_mocks_found', 'critical_bugs', 'spec_ambiguities'))):
            raise ValueError('PASS contradicts its evidence or contains no actual verification')
    return report


def audit_prompt(spec):
    return (f'Read the original approved specification directly at {spec}. '
            'Audit the project in your current working directory. Execute the real acceptance commands '
            'and record actual exit codes and concise outputs. Check every requirement, untracked and '
            'uncommitted work, hardcoded results, mocks, stubs, and skipped tests. Never change source '
            'or acceptance criteria. You are the independent verifier in an approved host-supervised run. '
            'Do not invoke any other agent or wrapper. Return every schema field honestly. Fail if evidence is missing.')


def agy(project, prompt, model, effort, timeout, audit):
    model_check(model, effort)
    if not 1 <= timeout <= 3600:
        raise ValueError('Timeout must be between 1 and 3600 seconds')
    cmd = ['/root/research-os/.bin/agy', '--add-dir', str(project), '--sandbox', '--mode', 'auto', '--model', model, '--effort', effort,
           '--output-format', 'json', '--print-timeout', f'{timeout}s']
    if audit:
        cmd.extend(['--json-schema', SCHEMA.read_text()])
    raw = bounded_run(cmd + ['-p', prompt], cwd=project, timeout=timeout,
                      stdout=sp.PIPE, env={**os.environ, 'HQ_STRICT_SANDBOX':'1'}).stdout
    result = json.loads(raw)
    if result.get('denied_actions'):
        print('Antigravity denied actions:', json.dumps(result['denied_actions']), file=sys.stderr)
        raise SystemExit(2)
    if result.get('status') not in (None, 'SUCCESS'):
        raise ValueError(f"Antigravity status {result['status']}")
    print(f"Antigravity status {result.get('status')}; denied_actions {len(result.get('denied_actions') or [])}",file=sys.stderr)
    if audit:
        if not result.get('structured_output'):
            print('Antigravity returned no structured_output', file=sys.stderr)
            raise SystemExit(3)
        return report_ok(result['structured_output'])
    return result


def snapshot(project, dest):
    """Clone HEAD, then reconstruct the current index/worktree including deletions and untracked files."""
    root = Path(git(project, 'rev-parse', '--show-toplevel').strip())
    if not (any(root.is_relative_to(p) for p in ROOTS) or root==project and project.parent==Path('/tmp')):
        raise ValueError('Snapshot crosses the approved repository boundary')
    sp.run(['git', '-c', 'core.hooksPath=/dev/null', 'clone', '--quiet', '--no-local',
            '--no-checkout', '--', str(root), str(dest)], check=True, stdout=sys.stderr)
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
    return dest / project.relative_to(root)


@contextlib.contextmanager
def build_directory():
    scratch = Path(tempfile.mkdtemp(prefix='hq-build-', dir=HQ/'_state'))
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


def codex(project, spec, model, effort, audit, feedback='', timeout=600):
    model_check(model, effort)
    location = tempfile.TemporaryDirectory(prefix='hq-audit-', dir='/tmp') if audit else build_directory()
    with location as tmp:
        scratch = Path(tmp)
        clone = scratch / 'repo'
        work = snapshot(project, clone)
        cmd = ['/root/bin/codex', 'exec', '--sandbox', 'workspace-write', '-m', model,
               '-c', f'model_reasoning_effort="{effort}"', '--cd', str(work)]
        if audit:
            output = scratch / 'audit.json'
            bounded_run(cmd + ['--output-schema', str(SCHEMA), '-o', str(output), audit_prompt(spec)],
                        cwd=work, timeout=timeout, stdout=sys.stderr)
            return report_ok(json.loads(output.read_text()))
        git(clone, 'add', '-A')
        git(clone, 'commit', '--allow-empty', '-qm', 'Snapshot approved working state')
        base = git(clone, 'rev-parse', 'HEAD').strip()
        prompt = (f'Read {spec} directly. Implement it inside the managed worktree, within project '
                  f'{work.relative_to(clone)}. Preserve SPEC.md, perform the real tests and record evidence. '
                  f'The host supervisor owns all tagging, routing and independent audit. Do not invoke another agent, create an audit report, or queue decisions on its behalf. Prior independent findings: {feedback}')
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
            # Preserve independently useful results if a concurrent edit prevents application.
            with tempfile.NamedTemporaryFile(dir=HQ / '_state', prefix='build-', suffix='.patch', delete=False) as backup:
                backup.write(patch)
            sp.run(['git', '-C', str(root), 'apply', '--check', backup.name], check=True)
            sp.run(['git', '-C', str(root), 'apply', backup.name], check=True)
            Path(backup.name).unlink()
        git(clone, 'worktree', 'remove', '--force', str(tree))
        return {'status': 'SUCCESS', 'changed_files': len(list(filter(None, changed.split(b'\0'))))}


def new_project(o, parent):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', o.slug):
        raise ValueError('Use a lowercase, hyphenated project slug')
    dest = (parent if o.program == 'workbench' else parent / 'subprojects') / o.slug
    if dest.resolve() != dest or os.path.lexists(dest):
        raise ValueError(f'Project already exists or path is redirected: {dest}')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        p = Path(tmp) / o.slug
        p.mkdir()
        for name, sections in {'SPEC':['Objective','Non-goals','Acceptance criteria','External host touchpoints','Verification commands'],
                'STATE':['Current milestone','Executed commands and results','Next action'],
                'VERIFICATION_DOSSIER':['Requirement checks','Commands, exit codes and evidence','Visual proof','Independent verdict and rollback tag']}.items():
            (p / (name+'.md')).write_text('# '+name+'\n\n'+'\n\n'.join('## '+s for s in sections)+'\n')
        if o.own_git:
            git(p, 'init', '-q')
            if o.program != 'workbench':
                agents = p / '.agents'
                agents.mkdir()
                for kind in ('skills','rules'):
                    src = parent / '.agents' / kind
                    data = {'entries':[{'path':str(src)}]}
                    manifest = src.with_suffix('.json')
                    if manifest.is_file():
                        data['inherits'] = [{'path':str(manifest)}]
                    (agents / (kind+'.json')).write_text(json.dumps(data,indent=2)+'\n')
                # Link the directory so skills added after scaffolding are also discovered.
                (agents/'skills').symlink_to(parent/'.agents/skills')
                for rel in ('AGENTS.md','.agents/hooks.json','.agents/mcp_config.json'):
                    if (parent/rel).is_file():
                        (p/rel).symlink_to(parent/rel)
            git(p, 'add', '-A')
            git(p, 'commit', '-qm', 'Initialize subproject specification and inheritance')
        p.rename(dest)
    print(dest)


def supervisor(o):
    project, spec = inputs(o.project, o.spec)
    if o.lead == o.auditor or not 0 <= o.max_cycles <= 2:
        raise ValueError('Select opposite vendors and 0–2 repair cycles')
    for model, effort in [(o.lead_model,o.lead_effort),(o.auditor_model,o.auditor_effort)]:
        model_check(model, effort)
    sp.run([BIN/'disk-check.sh'], check=True)
    meta = (HQ/'_state/CAPABILITY_LEDGER.md').read_text()
    stamp = re.search(r'^last_verified_utc: "([^"]+)"$',meta,re.M)
    if not o.skip_ledger_check:
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(stamp[1].replace('Z','+00:00'))
        if not 0 <= age.total_seconds() <= 96*3600:
            raise ValueError('Refresh the capability ledger before starting')
    root = Path(git(project,'rev-parse','--show-toplevel').strip())
    if not any(root.is_relative_to(p) for p in ROOTS):
        raise ValueError('Unapproved Git boundary')
    lock = Path(git(root,'rev-parse','--absolute-git-dir').strip()) / 'hq-task.lock'
    with lock.open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = spec.read_bytes()
        tag = 'pre-task-'+dt.datetime.now().strftime('%Y%m%d-%H%M')
        revision = git(root,'rev-parse','HEAD').strip()
        if git(root,'status','--porcelain') and o.lead == 'agy':
            # Preserve the complete pre-build state without changing the owner's working tree or index.
            with tempfile.TemporaryDirectory(dir=HQ/'_state',prefix='checkpoint-') as temp:
                clone=Path(temp)/'repo'
                snapshot(project,clone)
                git(clone,'add','-A')
                git(clone,'commit','--allow-empty','-qm','Capture pre-task working state')
                revision=git(clone,'rev-parse','HEAD').strip()
                git(root,'fetch','--quiet','--no-tags','--no-write-fetch-head',str(clone),revision)
        prefix = tag
        suffix = 1
        while git(root,'tag','-l',tag).strip() and git(root,'rev-parse',tag).strip() != revision:
            suffix += 1
            tag = f'{prefix}-{suffix}'
        if not git(root,'tag','-l',tag).strip():
            git(root,'tag',tag,revision)
        feedback = ''
        for cycle in range(o.max_cycles+1):
            if o.lead == 'agy':
                agy(project,f'Read {spec} directly and implement its approved requirements. Execute real tests. Preserve the spec. The host supervisor owns auditing. Do not invoke another agent or create an audit report. Independent findings: {feedback}',o.lead_model,o.lead_effort,o.lead_timeout,False)
            else:
                codex(project,spec,o.lead_model,o.lead_effort,False,feedback,timeout=o.lead_timeout)
            if spec.read_bytes()!=original:
                reason = 'Builder changed the approved SPEC.md'
                break
            scan = sp.run([HQ/'_shared/hooks/anti_cheat_scan.py', project],capture_output=True,text=True)
            if scan.returncode not in (0,1):
                raise ValueError('Anti-cheat scan failed to execute: '+scan.stderr)
            args = ([BIN/'ask-agy.sh',project,spec] if o.auditor=='agy' else [BIN/'ask-codex.sh','audit',project,spec])
            args += [o.auditor_model, o.auditor_effort]
            if o.auditor == 'agy':
                args.append(str(o.auditor_timeout))
            else:
                args += ['--timeout', str(o.auditor_timeout)]
            result = None
            try:
                result = sp.run(args, stdin=sp.DEVNULL, capture_output=True, text=True,
                                check=True, timeout=o.auditor_timeout + 30)
                if result.stderr:
                    print(result.stderr,end='',file=sys.stderr)
                report = report_ok(json.loads(result.stdout))
            except (sp.SubprocessError, OSError, ValueError, jsonschema.ValidationError) as err:
                code = result.returncode if result is not None else getattr(err, 'returncode', None)
                detail = getattr(err, 'stderr', None) or getattr(err, 'stdout', None) or str(err)
                if isinstance(detail, bytes):
                    detail = detail.decode(errors='replace')
                summary = next((line.strip() for line in reversed(detail.splitlines()) if line.strip()), 'No diagnostic output')
                message = f'Auditor command {shlex.join(map(str,args))}. Exit {code if code is not None else "unavailable"}. {summary[:500]}'
                append_record(project/'STATE.md', f'\n{message}\n')
                append_record(project/'DECISION_QUEUE.md', f'\n[{project.name}] | BLOCKER | {message} | Retry after diagnosing the auditor (recommended) vs defer the task | Pause\n')
                raise SystemExit(1)
            evidence = json.dumps(report,indent=2)+'\n'
            atomic(project/'AUDIT_REPORT.md',evidence)
            atomic(project/f'AUDIT_REPORT.cycle-{cycle+1}.json',evidence)
            feedback = evidence + scan.stdout
            append_record(project/'STATE.md',f'\nAudit {cycle+1}; rollback {tag}; scan exit {scan.returncode}\n{feedback}\n')
            if report['spec_ambiguities']:
                reason = 'SPEC.md ambiguity: '+' '.join(report['spec_ambiguities'])
                break
            if report['verdict']=='PASS' and not scan.returncode:
                atomic(project/'VERIFICATION_DOSSIER.md',f'# Verification dossier\n\nRollback: {tag}\n\nIndependent report: AUDIT_REPORT.md\n\n'+feedback)
                return
            reason = 'Independent or mechanical verification still fails. See AUDIT_REPORT.md and STATE.md.'
        append_record(project/'DECISION_QUEUE.md',f'\n[{project.name}] | BLOCKER | {reason} | Review findings (recommended) vs revise scope | Pause\n')
        raise SystemExit(1)


def timeout_seconds(value):
    seconds = int(value)
    if not 1 <= seconds <= 3600:
        raise argparse.ArgumentTypeError('expected 1 through 3600 seconds')
    return seconds


def main():
    name, *argv = sys.argv[1:]
    p=argparse.ArgumentParser(prog=name)
    if name=='new-subproject':
        p.add_argument('program',choices=['program-a','program-b','workbench'])
        p.add_argument('slug');p.add_argument('--own-git',action='store_true')
        o=p.parse_args(argv)
        return new_project(o, ROOTS[['program-a','program-b','workbench'].index(o.program)])
    if name=='run-verified-task':
        for field in ('project','spec','lead','lead-model','lead-effort','auditor','auditor-model','auditor-effort'):
            p.add_argument('--'+field,required=True,choices=['agy','codex'] if field in ('lead','auditor') else None)
        p.add_argument('--max-cycles',type=int,default=2)
        p.add_argument('--lead-timeout',type=timeout_seconds,default=600)
        p.add_argument('--auditor-timeout',type=timeout_seconds,default=300)
        p.add_argument('--skip-ledger-check',action='store_true')
        return supervisor(p.parse_args(argv))
    ag = name=='ask-agy'
    if not ag:
        p.add_argument('mode',choices=['audit','build'])
    p.add_argument('project');p.add_argument('spec')
    p.add_argument('model',nargs='?',default='gemini-4-neon' if ag else 'gpt-6.2-sol')
    p.add_argument('effort',nargs='?',default='high' if ag else 'medium')
    if ag:
        p.add_argument('timeout',nargs='?',type=int,default=300)
    else:
        p.add_argument('out',nargs='?')
        p.add_argument('--timeout',type=timeout_seconds,default=600)
    o=p.parse_args(argv)
    audit = ag or o.mode=='audit'
    project,spec=inputs(o.project,o.spec,audit)
    if ag:
        result=agy(project,audit_prompt(spec),o.model,o.effort,o.timeout,True)
    else:
        result=codex(project,spec,o.model,o.effort,audit,timeout=o.timeout)
    data=json.dumps(result,indent=2)+'\n'
    if not ag and o.out:
        out=Path(o.out).absolute()
        if out.parent.resolve()!=project or out.suffix!='.json' or out.exists() and not out.is_file():
            raise ValueError('Audit output must be a project-local JSON file')
        atomic(out,data)
    print(data,end='')


if __name__=='__main__':
    def interrupted(signum, frame):
        raise SystemExit(128+signum)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupted)
    try:
        main()
    except sp.TimeoutExpired as err:
        print(f'HQ task timed out after {err.timeout:.0f} seconds in {err.cmd[0]}',file=sys.stderr)
        sys.exit(124)
    except (ValueError, OSError, sp.SubprocessError, jsonschema.ValidationError) as err:
        print(f'HQ task failed: {err}',file=sys.stderr)
        sys.exit(1)
