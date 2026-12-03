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
import shutil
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
    return sp.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(where), *args],
                           text=not binary, stdin=sp.DEVNULL)


def atomic(path, data):
    if path.is_symlink():
        raise ValueError(f'Refusing output symlink {path}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data.encode())
    os.replace(out.name, path)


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
            'or acceptance criteria. Return every schema field honestly. Fail if evidence is missing.')


def agy(project, prompt, model, effort, timeout, audit):
    model_check(model, effort)
    if not 1 <= timeout <= 3600:
        raise ValueError('Timeout must be between 1 and 3600 seconds')
    cmd = ['agy', '--add-dir', str(project), '--sandbox', '--model', model, '--effort', effort,
           '--output-format', 'json', '--print-timeout', f'{timeout}s']
    if audit:
        cmd.extend(['--json-schema', SCHEMA.read_text()])
    raw = sp.check_output(cmd + ['-p', prompt], cwd=project, stdin=sp.DEVNULL, timeout=timeout + 30)
    result = json.loads(raw)
    if result.get('denied_actions'):
        print('Antigravity denied actions:', json.dumps(result['denied_actions']), file=sys.stderr)
        raise SystemExit(2)
    if result.get('status') not in (None, 'SUCCESS'):
        raise ValueError(f"Antigravity status {result['status']}")
    if audit:
        if not result.get('structured_output'):
            print('Antigravity returned no structured_output', file=sys.stderr)
            raise SystemExit(3)
        return report_ok(result['structured_output'])
    return result


def snapshot(project, dest):
    """Clone HEAD, then reconstruct the current index/worktree including deletions and untracked files."""
    root = Path(git(project, 'rev-parse', '--show-toplevel').strip())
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


def codex(project, spec, model, effort, audit, feedback=''):
    model_check(model, effort)
    with tempfile.TemporaryDirectory(prefix='hq-audit-' if audit else 'hq-build-',
                                     dir='/tmp' if audit else HQ / '_state') as tmp:
        scratch = Path(tmp)
        clone = scratch / 'repo'
        work = snapshot(project, clone)
        cmd = ['codex', 'exec', '--sandbox', 'workspace-write', '-m', model,
               '-c', f'model_reasoning_effort="{effort}"', '--cd', str(work)]
        if audit:
            output = scratch / 'audit.json'
            sp.run(cmd + ['--output-schema', str(SCHEMA), '-o', str(output), audit_prompt(spec)],
                   cwd=work, check=True, stdin=sp.DEVNULL, stdout=sys.stderr)
            return report_ok(json.loads(output.read_text()))
        git(clone, 'add', '-A')
        git(clone, 'commit', '--allow-empty', '-qm', 'Snapshot approved working state')
        base = git(clone, 'rev-parse', 'HEAD').strip()
        prompt = (f'Read {spec} directly. Implement it inside the managed worktree, within project '
                  f'{work.relative_to(clone)}. Preserve SPEC.md, perform the real tests and record evidence. '
                  f'Prior independent findings: {feedback}')
        sp.run(cmd + ['--worktree', prompt], cwd=work, check=True, stdin=sp.DEVNULL, stdout=sys.stderr)
        paths = [Path(os.fsdecode(field[9:])) for field in git(clone, 'worktree', 'list', '--porcelain', '-z', binary=True).split(b'\0')
                 if field.startswith(b'worktree ') and Path(os.fsdecode(field[9:])) != clone]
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
        return {'status': 'SUCCESS', 'changed_files': len(list(filter(None, changed.split(b'\0'))))}


def new_project(o):
    parent = ROOTS[['program-a', 'program-b', 'workbench'].index(o.program)]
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
                        data['inherits'] = [str(manifest)]
                    (agents / (kind+'.json')).write_text(json.dumps(data,indent=2)+'\n')
                # Link the directory so skills added after scaffolding are also discovered.
                (agents/'skills').symlink_to(parent/'.agents/skills')
                for rel in ('AGENTS.md','.agents/hooks.json','.agents/mcp_config.json'):
                    if (parent/rel).is_file():
                        (p/rel).symlink_to(parent/rel)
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
        if git(root,'status','--porcelain'):
            if o.lead == 'agy':
                raise ValueError('Antigravity needs a clean checkpoint before an in-place build')
            tag = 'isolated native Codex worktree'
        elif git(root,'tag','-l',tag).strip():
            if git(root,'rev-parse',tag) != git(root,'rev-parse','HEAD'):
                raise ValueError('Checkpoint tag collision')
        else:
            git(root,'tag',tag)
        feedback = ''
        for cycle in range(o.max_cycles+1):
            if o.lead == 'agy':
                agy(project,f'Read {spec} directly and implement its approved requirements. Execute real tests. Preserve the spec. Independent findings: {feedback}',o.lead_model,o.lead_effort,300,False)
            else:
                codex(project,spec,o.lead_model,o.lead_effort,False,feedback)
            if spec.read_bytes()!=original:
                reason = 'Builder changed the approved SPEC.md'
                break
            scan = sp.run([HQ/'_shared/hooks/anti_cheat_scan.py', project],capture_output=True,text=True)
            if scan.returncode not in (0,1):
                raise ValueError('Anti-cheat scan failed to execute: '+scan.stderr)
            args = ([BIN/'ask-agy.sh',project,spec] if o.auditor=='agy' else [BIN/'ask-codex.sh','audit',project,spec])
            report = report_ok(json.loads(sp.check_output(args+[o.auditor_model,o.auditor_effort],text=True)))
            evidence = json.dumps(report,indent=2)+'\n'
            atomic(project/'AUDIT_REPORT.md',evidence)
            atomic(project/f'AUDIT_REPORT.cycle-{cycle+1}.json',evidence)
            feedback = evidence + scan.stdout
            with (project/'STATE.md').open('a') as state:
                state.write(f'\nAudit {cycle+1}; rollback {tag}; scan exit {scan.returncode}\n{feedback}\n')
            if report['spec_ambiguities']:
                reason = 'SPEC.md ambiguity: '+' '.join(report['spec_ambiguities'])
                break
            if report['verdict']=='PASS' and not scan.returncode:
                atomic(project/'VERIFICATION_DOSSIER.md',f'# Verification dossier\n\nRollback: {tag}\n\nIndependent report: AUDIT_REPORT.md\n\n'+feedback)
                return
            reason = 'Independent or mechanical verification still fails. See AUDIT_REPORT.md and STATE.md.'
        with (project/'DECISION_QUEUE.md').open('a') as queue:
            queue.write(f'\n[{project.name}] | BLOCKER | {reason} | Review findings (recommended) vs revise scope | Pause\n')
        raise SystemExit(1)


def main():
    name, *argv = sys.argv[1:]
    p=argparse.ArgumentParser(prog=name)
    if name=='new-subproject':
        p.add_argument('program',choices=['program-a','program-b','workbench'])
        p.add_argument('slug');p.add_argument('--own-git',action='store_true')
        return new_project(p.parse_args(argv))
    if name=='run-verified-task':
        for field in ('project','spec','lead','lead-model','lead-effort','auditor','auditor-model','auditor-effort'):
            p.add_argument('--'+field,required=True,choices=['agy','codex'] if field in ('lead','auditor') else None)
        p.add_argument('--max-cycles',type=int,default=2)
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
    o=p.parse_args(argv)
    audit = ag or o.mode=='audit'
    project,spec=inputs(o.project,o.spec,audit)
    if ag:
        result=agy(project,audit_prompt(spec),o.model,o.effort,o.timeout,True)
    else:
        result=codex(project,spec,o.model,o.effort,audit)
    data=json.dumps(result,indent=2)+'\n'
    if not ag and o.out:
        out=Path(o.out).absolute()
        if out.parent.resolve()!=project or out.suffix!='.json' or out.exists() and not out.is_file():
            raise ValueError('Audit output must be a project-local JSON file')
        atomic(out,data)
    print(data,end='')


if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, sp.SubprocessError, jsonschema.ValidationError) as err:
        print(f'HQ task failed: {err}',file=sys.stderr)
        sys.exit(1)
