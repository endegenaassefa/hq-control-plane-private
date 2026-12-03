#!/usr/bin/python3
import json
from pathlib import Path
import subprocess
import sys


def decide(p):
    if (int(p.get('executionNum',0))>=3 or p.get('fullyIdle') is False or
        str(p.get('terminationReason','')).lower() in ('error','max_steps_exceeded','max_invocations','max_forced_invocations')):
        return {'decision':'allow'}
    cwd=p.get('cwd') or next(iter(p.get('workspacePaths',[])),None)
    if not cwd:
        return {'decision':'allow'}
    project=Path(cwd)
    # Only HQ and private temporary checkouts can qualify.
    if not project.is_absolute() or not any(project.is_relative_to(r) for r in (Path('/root/hq'),Path('/tmp'))):
        return {'decision':'allow'}
    repo=subprocess.run(['git','-C',str(project),'rev-parse','--path-format=absolute','--git-common-dir'],
                        text=True,capture_output=True)
    if repo.returncode or not Path(repo.stdout.strip()).resolve().is_relative_to('/root/hq'):
        return {'decision':'allow'}
    result=subprocess.run([Path(__file__).with_name('anti_cheat_scan.py'),project],capture_output=True,text=True)
    if result.returncode:
        return {'decision':'continue','reason':'Anti-cheat guard blocked completion: '+(result.stdout+result.stderr).strip()+'. Fix all skipped tests/stubs or scan errors before finishing.'}
    return {'decision':'allow'}


if __name__=='__main__':
    try:
        print(json.dumps(decide(json.load(sys.stdin))))
    except (ValueError,OSError,TypeError) as err:
        print(json.dumps({'decision':'continue','reason':'Stop hook input or execution error: '+str(err)}))
