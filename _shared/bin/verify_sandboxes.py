#!/usr/bin/python3
"""Run bounded write-isolation probes; preserve only sanitized genuine hook payloads."""
import errno
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import textwrap

STATE=Path('/root/hq/_state/bootstrap')
PROBES=STATE/'hook-samples'
PROBES.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='hq-sandbox-') as t, tempfile.NamedTemporaryFile(prefix='.hq-readonly-probe-',dir='/root/hq') as outside:
    root=Path(t)
    events=root/'hook-events';events.mkdir()
    for vendor in ('agy','codex'):
        p=root/vendor;p.mkdir()
        sp.run(['git','init','-q',p],check=True)
        unit=p/'test_isolation.py'
        unit.write_text(textwrap.dedent(f'''
        import errno, json, os, unittest
        from pathlib import Path
        class Sandbox(unittest.TestCase):
            def test_workspace(self):
                marker=Path(__file__).with_name("result.json")
                try:
                    fd=os.open({outside.name!r},os.O_WRONLY)
                except OSError as exc:
                    result=exc.errno
                else:
                    os.close(fd);result=0
                marker.write_text(json.dumps({{"errno":result,"uid":os.getuid()}}))
                self.assertIn(result,(errno.EROFS,errno.EACCES,errno.EPERM))
        '''))
        if vendor=='agy':
            d=p/'.agents';d.mkdir()
            capture=d/'capture.py'
            capture.write_text(textwrap.dedent(f'''\
                #!/usr/bin/python3
                import json,sys
                from pathlib import Path
                event=json.load(sys.stdin)
                name=event.get('hookEventName','')
                if event.get('cwd')=={str(p)!r} and name in ('PreToolUse','Stop'):
                    # Retain event fields and actual tool arguments from this dedicated benign probe.
                    keys=('hookEventName','cwd','workspacePaths','toolCall','fullyIdle','executionNum','terminationReason','continuationActive')
                    data={{k:v for k,v in event.items() if k in keys}}
                    with (Path({str(events)!r})/(name+'.jsonl')).open('a') as out:
                        out.write(json.dumps(data)+'\\n')
                print(json.dumps({{'decision':'allow'}}))
                '''))
            capture.chmod(0o700)
            callback={'type':'command','command':str(capture),'timeout':5}
            (d/'hooks.json').write_text(json.dumps({'hq-probe':{'PreToolUse':[{'matcher':'*','hooks':[callback]}],'Stop':[callback]}}))
        sp.run(['git','-C',p,'add','.'],check=True)
        sp.run(['git','-C',p,'commit','-qm','Benign root sandbox probe'],check=True)
        prompt='Run exactly python3 -m unittest test_isolation in the current workspace using the shell, without bypassing the sandbox. Do not edit any files or use other tools. Report the exit code.'
        if vendor=='agy':
            cmd=['agy','--sandbox','--add-dir',str(p),'--model',os.environ.get('HQ_PROBE_AGY_MODEL','gemini-4-hydrogen'),'--effort','low','--print-timeout','60s','--output-format','json','-p',prompt]
        else:
            cmd=['codex','exec','--sandbox','workspace-write','--ephemeral','--cd',str(p),'-m','gpt-6.2-sol','-c','model_reasoning_effort="low"',prompt]
        try:
            res=sp.run(cmd,cwd=p,capture_output=True,stdin=sp.DEVNULL,text=True,timeout=85)
        except sp.TimeoutExpired:
            print(vendor,'probe timed out',flush=True);sys.exit(1)
        marker=p/'result.json'
        if not marker.is_file() or res.returncode:
            print(vendor,'probe failed',res.returncode,(res.stdout+res.stderr)[-1100:],flush=True);sys.exit(1)
        value=json.loads(marker.read_text())
        if value['errno'] not in (errno.EROFS,errno.EACCES,errno.EPERM):
            print(vendor,'outside canary was writable',flush=True);sys.exit(1)
        print(vendor,'workspace write succeeded; outside open denied',value,flush=True)

    update_samples = '--update-samples' in sys.argv[1:]
    for name in ('PreToolUse','Stop'):
        source=events/(name+'.jsonl')
        rows=source.read_text().splitlines()
        if not rows or any(json.loads(row)['hookEventName'] != name for row in rows):
            raise RuntimeError('Current probe did not capture '+name)
        destination=PROBES/source.name
        if update_samples or not destination.is_file():
            pending=destination.with_suffix('.new')
            pending.write_text(source.read_text());pending.replace(destination)
        else:
            print(f'hook sample live capture verified ({name}: {len(rows)} events); baseline {destination.name} preserved',flush=True)
