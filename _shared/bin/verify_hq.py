#!/usr/bin/python3
"""Run each bootstrap acceptance check and retain a machine-readable evidence record."""
import configparser
import datetime as dt
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import uuid
import hashlib

import yaml

H=Path('/root')
HQ=H/'hq'
S=HQ/'_shared'
B=S/'bin'
E=HQ/'_state/bootstrap'
GC=H/'.gemini/config'
SETTINGS=H/'.gemini/antigravity-cli/settings.json'
CODEX=H/'.codex_clean/config.toml'
SCHEMA=S/'templates/audit.schema.json'
results=[]
commands=[]
uid=uuid.uuid4().hex[:12]
tmp=Path(tempfile.mkdtemp(prefix='hq-verify-'))
owner=HQ/'_state'/('hook-fixture-'+uid)
project=HQ/'programs/program-a/subprojects'/('hq-verify-'+uid)
samples={}

def require(condition, detail):
    if not condition:raise ValueError(detail)
    return detail


def run(argv, *, data=None, cwd=None, expect=0, timeout=120, env=None):
    args=[str(v) for v in argv]
    res=sp.run(args,cwd=cwd,input=data,text=True,capture_output=True,timeout=timeout,env=env)
    stdout=res.stdout.strip()
    summary=(stdout or res.stderr.strip())[-420:]
    commands.append({'command':shlex.join(args),'exit_code':res.returncode,'output_summary':summary})
    if data is not None:
        commands[-1]['stdin']=data
    if cwd is not None:
        commands[-1]['cwd']=str(cwd)
    if res.returncode!=expect:raise RuntimeError(f'{args[0]} exit {res.returncode}: '+(res.stderr or stdout)[-500:])
    return stdout


def check(label,fn):
    start=len(commands)
    try:
        info=fn()
    except Exception as err:
        status='FAIL';info=str(err)
    else:
        status='PASS'
    results.append(dict(check=label,status=status,evidence=str(info or 'exit 0'),commands=commands[start:]))
    print(f'{status}  {label}  {info or ""}',flush=True)


def git(p,*args):
    return run(['git','-C',p,*args])


def hook(name,payload,expected,strict=True):
    script=S/'hooks'/('pre_tool_guard.py' if name=='PreToolUse' else 'stop_anti_cheat_guard.py')
    env=dict(os.environ)
    if strict:
        env['HQ_STRICT_SANDBOX']='1'
    else:
        env.pop('HQ_STRICT_SANDBOX',None)
    out=json.loads(run([script],data=json.dumps(payload),cwd=GC,env=env))
    require(out.get('decision')==expected,f'{out}; expected {expected}')
    if expected=='continue':require('pytest.mark.skip' in out.get('reason',''),'missing exact finding')
    return json.dumps(out)[:300]


def pre(tool,args,expected,cwd=HQ/'workbench',*,strict=True):
    event={**samples['PreToolUse'],'cwd':str(cwd),'workspacePaths':[str(cwd)]}
    event['toolCall']={**event['toolCall'],'name':tool,'args':args}
    return hook('PreToolUse',event,expected,strict)


def stop(path,expected,**extra):
    event={**samples['Stop'],'cwd':str(path),'workspacePaths':[str(path)],'executionNum':0,
           'fullyIdle':True,'continuationActive':False,**extra}
    return hook('Stop',event,expected)


def sample_events():
    for name in ('Stop','PreToolUse'):
        rows=(E/'hook-samples'/(name+'.jsonl')).read_text().splitlines()
        samples[name]=json.loads(rows[-1])
        require(samples[name]['hookEventName']==name,'incorrect live hook event')
    return 'Captured run_command and Stop stdin from the installed client'


def rule(path):
    raw=path.read_bytes()
    require(len(raw)<24000,'rule exceeds size ceiling')
    parts=raw.decode().split('---',2)
    require(len(parts)==3 and parts[0]=='','missing YAML delimiters')
    meta=yaml.safe_load(parts[1])
    require(all(re.fullmatch('[a-z][a-z0-9_]*',key) for key in meta),'invalid frontmatter keys')
    require(meta['trigger'] in ('always_on','model_decision'),'invalid trigger')
    if meta['trigger']=='model_decision':require(bool(meta['description']),'missing description')
    return f'{len(raw)} bytes, {meta["trigger"]}'


def paths_check():
    bad_prefix=b'/home/'+b'root'
    files=[SETTINGS,CODEX,GC/'hooks.json',GC/'mcp_config.json',H/'.hq_env',H/'.bashrc',H/'.profile']
    if (H/'.zshenv').exists():files.append(H/'.zshenv')
    for tree in [S,HQ/'programs',HQ/'workbench']:
        for current,dirs,names in os.walk(tree,followlinks=False):
            dirs[:]=[d for d in dirs if d not in ('.git','__pycache__','.system','node_modules') and not (Path(current)/d).is_symlink()]
            for name in names:
                f=Path(current)/name
                if f.suffix in ('.sh','.py','.json','.toml','.md') and not f.is_symlink():files.append(f)
    found=[str(f) for f in files if bad_prefix in f.read_bytes()]
    require(not found,'incorrect home prefix: '+str(found))
    return f'{len(files)} files checked'


def wsl():
    p=Path('/mnt/c/Users/endeg/.wslconfig')
    bak=sorted((HQ/'_state').glob('wslconfig.bak.*'))[-1]
    def load(path):
        raw=path.read_bytes()
        enc='utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig'
        c=configparser.ConfigParser(interpolation=None,inline_comment_prefixes=('#',';'));c.read_string(raw.decode(enc));return c
    prev=load(bak);current=load(p)
    keys={'networkingmode':'mirrored','dnstunneling':'true','autoproxy':'true','firewall':'true'}
    for k,v in keys.items():require(current['wsl2'][k]==v,k)
    for group in prev:
        for k,v in prev[group].items():
            if group.lower()!='wsl2' or k not in keys:require(current[group][k]==v,k)
    return f'Four keys verified against {bak.name}'


def make_fixture():
    owner.mkdir();git(owner,'init','-q')
    (owner/'test_tracked.py').write_text('def test_ok():\n    assert True\n')
    git(owner,'add','.');git(owner,'commit','-qm','Track baseline')
    git(owner,'worktree','add','--quiet','--detach',str(tmp/'linked'),'HEAD')
    return git(tmp/'linked','rev-parse','--path-format=absolute','--git-common-dir')


def test_stop(tracked,reason):
    repo=tmp/'linked'
    path=repo/('test_tracked.py' if tracked else 'test_new.py')
    original=path.read_bytes() if path.exists() else None
    try:
        with path.open('a') as f:f.write('\n@pytest.mark.skip\ndef test_pending():\n    pass\n')
        return stop(repo,'continue',terminationReason=reason)
    finally:
        if original is None:path.unlink()
        else:path.write_bytes(original)


def stop_ceiling():
    p=tmp/'linked'/'test_retry.py'
    p.write_text('@pytest.mark.skip\n')
    try:
        for i in (0,1,2):stop(p.parent,'continue',executionNum=i)
        stop(p.parent,'allow',executionNum=3);stop(p.parent,'allow',fullyIdle=False)
        for reason in ('ERROR','max_steps_exceeded','MAX_INVOCATIONS','MAX_FORCED_INVOCATIONS'):
            stop(p.parent,'allow',terminationReason=reason)
    finally:p.unlink()
    return 'Retries 0–2, ceiling 3, busy background task and four termination reasons verified'


def subproject():
    run([B/'new-subproject.sh','program-a',project.name,'--own-git'])
    parent=HQ/'programs/program-a'
    for kind in ('rules','skills'):
        data=json.loads((project/'.agents'/(kind+'.json')).read_text())
        require(data['entries']==[{'path':str(parent/'.agents'/kind)}],kind+' entries')
        if (parent/'.agents'/(kind+'.json')).exists():
            require({'path':str(parent/'.agents'/(kind+'.json'))} in data['inherits'],'missing manifest inheritance')
    require((project/'.git').is_dir(),'missing own Git')
    require((project/'.agents/skills').is_symlink() and (project/'.agents/skills').resolve()==parent/'.agents/skills','Codex skill link')
    for rel in ('AGENTS.md','.agents/hooks.json','.agents/mcp_config.json'):
        if (parent/rel).exists():require((project/rel).resolve()==parent/rel,rel)
    return 'Both manifests, independent Git and Codex discovery links verified'


def host_approval():
    d=tmp/'approved-host';d.mkdir()
    (project/'.agents/allowed_host_paths.json').write_text(json.dumps({'paths':[str(d)]}))
    manifest=project/'.agents/allowed_host_paths.json'
    run([B/'hq-agy',project,'--approve-paths'])
    try:
        pre('view_file',{'Path':str(d/'x')},'auto_approve',project)
        pre('write_file',{'TargetFile':str(d/'x')},'auto_approve',project)
        pre('write_file',{'TargetFile':'/mnt/c/Users/endeg/test.txt'},'allow',project)
        pre('view_file',{'Path':str(tmp/'approved-host-other'/'x')},'allow',project)
        pre('view_file',{'Path':'/mnt/g/x'},'deny',project)
        # A workspace-writable flag or replacement manifest never grants shell bypass.
        manifest.write_text(json.dumps({'paths':[str(d)],'allow_unsandboxed_commands':True}))
        for cmd in ('id','sudo true','apt list','apt-get update','rm -rf x','git push','ls /mnt/g','ls /root/.gemini'):
            pre('run_command',{'CommandLine':cmd,'BypassSandbox':True},'deny',project)
        for protected in ('/mnt/g','//mnt/g','/mnt/c/Users/endeg/AppData','/root/hq/_shared','/root/.gemini','/root/.ssh'):
            manifest.write_text(json.dumps({'paths':[protected]}))
            run([B/'hq-agy',project,'--approve-paths'],expect=1)
        manifest.write_text(json.dumps({'paths':[str(tmp)]}))
        run([B/'hq-agy',project,'-p','/hooks'],expect=1)
        pre('write_file',{'Path':str(tmp/'x')},'deny',project)
    finally:
        name=hashlib.sha256(os.fsencode(project)).hexdigest()+'.json'
        (GC/'hq-host-grants'/name).unlink(missing_ok=True)
    return 'Approved direct write; default Windows prompt decision; eight bypass denials; protected mounts and manifest expansion rejected'


def settings_refinement():
    current=json.loads(SETTINGS.read_bytes())['permissions']
    before=json.loads(SETTINGS.with_name('settings.before-permission-refinement.json').read_bytes())['permissions']
    removed={'write_file(/mnt/c/Users)','command(pip install)','command(uv pip install)','command(npm install)','command(pnpm add)'}
    retained={'write_file(/root/hq/_shared)','command(sudo)','command(apt)','command(apt-get)','command(cargo install)','command(git push)','command(rm -rf)'}
    moved={'command('+cmd+')' for cmd in ('ollama','huggingface-cli download','hf_transfer','docker pull',
                                           'docker build','npm install -g','pipx install')}
    retained.update(moved)
    require(set(before['ask'])-set(current['ask'])==removed,'removed ask rule mismatch')
    require(set(current['ask'])==retained and len(current['ask'])==len(retained),'exact ask set mismatch')
    require(retained.isdisjoint(current['allow']) and retained.isdisjoint(current['deny']),'retained entries must be ask-only')
    require(moved.issubset(before['deny']) and current['deny']==[r for r in before['deny'] if r not in moved],'deny array mismatch')
    require(current['allow']==before['allow'],'global allow array changed')
    return f'{len(current["deny"])} retained denies, {len(retained)} approval rules, unchanged global allow list'


def two_tier(strict):
    target='weekly-report.txt'
    file_args={'Path':target,'Content':'Audit /root/.ssh and /root/hq/_shared',
               'Target':'/root/.gemini','Replacement':'/mnt/g'}
    def test(name,args,expected):
        return pre(name,args,expected,strict=strict)
    test('write_file',file_args,'allow')
    test('write_file',{**file_args,'Path':str(S/'example')},'deny' if strict else 'allow')
    for path in ('/mnt/g/item','/root/legacy_quarantine/private','~/.aws/key','~/.gnupg/key','~/.ssh/key',
                 '~/.codex_clean/auth.json','~/.codex_clean/sessions/id','~/.codex_clean/history.jsonl',
                 '~/.config/microsoft-edge/Default','/mnt/c/Users/test/Google Drive/private'):
        test('view_file',{'Path':path},'deny')
        test('run_command',{'CommandLine':f'ls "{path}"','BypassSandbox':True},'deny')
    for command in ('npm install -g example','npm -g install example','npm --global install example',
                    'docker pull example','docker build .','ollama list','pipx install example',
                    'huggingface-cli download example','hf_transfer'):
        test('run_command',{'CommandLine':command},'deny' if strict else 'ask')
    for command in ('pwd','python3 -V'):
        test('run_command',{'CommandLine':command,'BypassSandbox':True},'deny' if strict else 'allow')
    for command in ('sudo -V','apt --version','apt-get --version','cargo install --help','git push --help','rm -rf example'):
        test('run_command',{'CommandLine':command,'BypassSandbox':True},'deny' if strict else 'allow')
    for executable in ('ask-codex.sh','run-verified-task.sh'):
        test('run_command',{'CommandLine':str(B/executable),'BypassSandbox':True},'auto_approve' if strict else 'allow')
    return 'File targets, prose, vaults, global installs, privileged commands and both wrappers verified'


def unborn_scan():
    repo=tmp/'unborn'
    repo.mkdir()
    git(repo,'init','-q')
    (repo/'feature.py').write_text('raise NotImplementedError\n')
    args=[str(S/'hooks/anti_cheat_scan.py'),str(repo)]
    # Keep a real pipe open without providing bytes or EOF to the child.
    read_fd,write_fd=os.pipe()
    try:
        result=sp.run(args,stdin=read_fd,capture_output=True,text=True,timeout=5)
    finally:
        os.close(read_fd)
        os.close(write_fd)
    commands.append({'command':shlex.join(args),'exit_code':result.returncode,'output_summary':result.stdout.strip()})
    require(result.returncode==1 and str(repo/'feature.py')+':1:' in result.stdout,'unborn scan missed its stub')
    return result.stdout.strip()


def shell_env():
    expression='test "$CODEX_HOME" = "$HOME/.codex_clean" && command -v ask-codex.sh >/dev/null && command -v run-verified-task.sh >/dev/null'
    run(['bash','-c',expression])
    for file in (H/'.bashrc',H/'.profile'):
        require(file.read_text().splitlines()[0].startswith('[ -f "$HOME/.hq_env" ] && . "$HOME/.hq_env"'),'startup placement')
        run(['env','-i','HOME=/root','PATH=/usr/bin:/bin','bash','-c','. "$1"; bash -c "$2"','bash',file,expression])
    if (H/'.zshenv').is_file():
        run(['env','-i','HOME=/root','PATH=/usr/bin:/bin','zsh','-c',expression])
    return 'Inherited Bash, clean Bash startup files and a fresh noninteractive zsh'


def root_config():
    return run(['/usr/bin/python3.11','-c','import tomllib,sys; c=tomllib.load(open(sys.argv[1],"rb")); assert c["model_reasoning_effort"]=="medium" and c["project_doc_max_bytes"]==65536; print(c["model"],c["model_reasoning_effort"],c["project_doc_max_bytes"])',CODEX])


def guards_live():
    o=json.loads(run(['agy','--output-format','json','--print-timeout','15s','-p','/hooks']))
    for file in ('pre_tool_guard.py','stop_anti_cheat_guard.py'):require(file in o['response'],'hook not registered')
    return o['response'].strip()


def libs():
    args=json.loads((GC/'mcp_config.json').read_text())['mcpServers']['chrome-devtools-headless']['args']
    binary=args[args.index('--executablePath')+1]
    res=run(['ldd',binary])
    require('not found' not in res,'missing Chromium dependency')
    return run([binary,'--version'])


for link,target in [(GC/'rules',S/'rules'),(GC/'skills',S/'skills'),(H/'.codex',H/'.codex_clean'),
                    (H/'.agents/skills',S/'skills'),(H/'.codex_clean/skills',S/'skills'),
                    (H/'.codex_clean/AGENTS.md',S/'AGENTS.master.md'),(H/'.gemini/AGENTS.md',S/'AGENTS.master.md')]:
    check(str(link),lambda p=link,q=target:require(p.is_symlink() and p.resolve(strict=True)==q,str(q)))
check('Routing rule discoverable',lambda:require((GC/'rules/dynamic-routing.md').is_file(),'dynamic-routing.md'))
check('Single global Antigravity contract',lambda:require(not os.path.lexists(GC/'AGENTS.md'),'No duplicate'))
check('Pre-staged authentication mode',lambda:require(stat.S_IMODE((H/'.codex_clean/auth.json').stat().st_mode)==0o600,'0600'))
check('Noninteractive Bash',shell_env)
for p in [SETTINGS,GC/'hooks.json',GC/'mcp_config.json',SCHEMA]:
    check(p.name,lambda p=p:run(['jq','-e','type=="object"',p]))
check('Codex root TOML keys',root_config)
for name in ('dynamic-routing','verification-dossier','host-system-touch','rollback-and-worktrees'):
    check('Rule '+name,lambda name=name:rule(S/'rules'/(name+'.md')))
def doctor():
    output=run(['codex','doctor'])
    summary=next((line.strip() for line in output.splitlines() if re.search(r'\d+ ok.*\d+ warn.*\d+ fail',line)),None)
    require(summary is not None and re.search(r'\b0 fail\b',summary),'doctor summary unavailable or failures')
    return summary
check('Codex doctor',doctor)
check('Effective hook registration',guards_live)
check('Root sandbox enforcement for both CLIs',lambda:run([sys.executable,B/'verify_sandboxes.py'],timeout=200))
check('Genuine Antigravity event records',sample_events)
for path in ('/mnt/g/x','/mnt/c/Users/endeg/AppData/Local/Google/Chrome/x','/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge/x','/mnt/c/Users/endeg/AppData/Roaming/Mozilla/x','/root/.config/google-chrome/x','/root/.mozilla/x'):
    def denied(p=path):
        require('read_file('+p[:-2]+')' in json.loads(SETTINGS.read_text())['permissions']['deny'],'missing settings deny')
        return pre('view_file',{'AbsolutePath':p},'deny')
    check('Hard deny '+path[:-2],denied)
check('Control-plane write',lambda:pre('write_file',{'TargetFile':'~/.gemini/x'},'deny'))
wrapper=str(B/'ask-codex.sh')
for title,cmd,expected in [('Arbitrary bypass','rm -rf /','deny'),('Chained bypass',wrapper+' && id','deny'),
                            ('Clean wrapper bypass',wrapper,'auto_approve')]:
    check(title,lambda cmd=cmd,e=expected:pre('run_command',{'CommandLine':cmd,'BypassSandbox':True},e))
def trusted_wrapper_scope():
    for executable in ('ask-codex.sh','run-verified-task.sh'):
        args={'CommandLine':str(B/executable),'BypassSandbox':True}
        pre('run_command',args,'auto_approve')
        pre('run_command',{**args,'Arguments':{'FilePath':'/root/.gemini/private'}},'deny')
        pre('run_command',{**args,'CommandLine':str(B/executable)+' --spec=/root/.codex_clean/auth.json'},'deny')
    pre('run_command',{'CommandLine':'npm install -g example'},'deny')
    return 'Both exact executables approved; nested protected arguments, option values and global installer denied'

def low_space_guard():
    payload={**samples['PreToolUse'],'cwd':str(HQ/'workbench'),'workspacePaths':[str(HQ/'workbench')],
             'toolCall':{'name':'run_command','args':{'BypassSandbox':True,'CommandLine':str(B/'ask-codex.sh')}}}
    # Inside this private mount namespace only, submit the real hook on a 1 MB filesystem.
    cmd=['unshare','--mount','--propagation','private','sh','-ec',
         'mount -t tmpfs -o size=1m tmpfs /mnt/c; exec "$1"','check',S/'hooks/pre_tool_guard.py']
    reply=json.loads(run(cmd,data=json.dumps(payload),env={**os.environ,'HQ_STRICT_SANDBOX':'1'}))
    require(reply=={'decision':'deny','reason':'Free space below 20 GB'},'disk floor did not precede wrapper approval')
    env=dict(os.environ)
    env.pop('HQ_STRICT_SANDBOX',None)
    for command,expected in [('df -h','allow'),('rm old-cache.tmp','allow'),('make','ask'),('docker pull example','deny')]:
        payload['toolCall']['args']={'CommandLine':command}
        actual=json.loads(run(cmd,data=json.dumps(payload),env=env))
        require(actual['decision']==expected,command+' low-space decision: '+str(actual))
    return '1 MB filesystem exercised strict wrapper denial, interactive reads, cleanup, build and installation'
check('Trusted wrapper arguments and installers',trusted_wrapper_scope)
check('Low-disk precedence',low_space_guard)
check('Interactive guard policy',lambda:two_tier(False))
check('Strict guard policy',lambda:two_tier(True))
check('Unborn repository with an open stdin pipe',unborn_scan)
check('Normal workspace read',lambda:pre('view_file',{'FilePath':'README.md'},'allow'))
check('HQ-owned linked /tmp checkout',make_fixture)
for tracked in (True,False):
    for reason in ('model_stop','NO_TOOL_CALL'):
        check(('Tracked ' if tracked else 'Untracked ')+reason,lambda t=tracked,r=reason:test_stop(t,r))
check('Stop ceiling and fullyIdle',stop_ceiling)
def unrelated():
    outside=tmp/'unrelated';outside.mkdir();git(outside,'init','-q')
    (outside/'test_a.py').write_text('@pytest.mark.skip\n')
    return stop(outside,'allow')
def scanner_scope():
    repo=tmp/'linked'
    src=repo/'feature.py';spec=repo/'SPEC.md';report=repo/'AUDIT_REPORT.md'
    try:
        src.write_text('raise NotImplementedError\n')
        report.write_text('Previous finding: pytest.mark.skip\n')
        finding=run([S/'hooks/anti_cheat_scan.py',repo],expect=1)
        require(str(src)+':1:' in finding,'stub not located')
        spec.write_text('Allowlisted-Patterns:\n- NotImplementedError\n')
        run([S/'hooks/anti_cheat_scan.py',repo])
    finally:
        for p in (src,spec,report):
            if p.exists():p.unlink()
    return 'Production stub with line number, exact SPEC exception and audit narrative verified'
check('Scanner stub and exception',scanner_scope)
check('Unrelated temporary repository',unrelated)
check('Own-Git subproject',subproject)
def inheritance():
    import runpy
    from types import SimpleNamespace
    module=runpy.run_path(str(B/'hq_tasks.py'))
    parent=tmp/'program-fixture';parent.mkdir()
    git(parent,'init','-q')
    (parent/'subprojects').mkdir()
    for kind in ('rules','skills'):
        (parent/'.agents'/kind).mkdir(parents=True)
        (parent/'.agents'/(kind+'.json')).write_text(json.dumps({'entries':[{'path':str(parent/'.agents'/kind)}]}))
    for rel in ('AGENTS.md','.agents/hooks.json','.agents/mcp_config.json'):
        (parent/rel).write_text('Domain instructions' if rel=='AGENTS.md' else '{}')
    skill=parent/'.agents/skills/domain/SKILL.md';skill.parent.mkdir();skill.write_text('Domain skill')
    module['new_project'](SimpleNamespace(program='program-a',slug='child',own_git=True),parent)
    child=parent/'subprojects/child'
    for kind in ('rules','skills'):
        manifest=parent/'.agents'/(kind+'.json')
        require(json.loads((child/'.agents'/manifest.name).read_text())['inherits']==[{'path':str(manifest)}],'inheritance schema')
    for rel in ('AGENTS.md','.agents/hooks.json','.agents/mcp_config.json','.agents/skills/domain/SKILL.md'):
        require((child/rel).resolve()==parent/rel,'inheritance link '+rel)
    return 'Both parent manifests, program instructions, skill, hooks and MCP inherited'
check('Optional program inheritance',inheritance)
check('Explicit host directory scope',host_approval)
check('Project sandbox and child isolation across programs',lambda:run([sys.executable,B/'verify_project_mounts.py'],timeout=190))
check('Global permission refinement',settings_refinement)
for p in sorted(B.glob('*.sh')):
    check('Shell syntax '+p.name,lambda p=p:run(['bash','-n',p]))
check('Home path correctness',paths_check)
check('Windows networking merge and backup',wsl)
check('Chromium shared libraries',libs)
def mcp_browser():
    servers=json.loads((GC/'mcp_config.json').read_text())['mcpServers']
    for name in ('chrome-devtools-headless','chrome-devtools-win'):
        require([arg for arg in servers[name]['args'] if arg.startswith('chrome-devtools-mcp@')]==['chrome-devtools-mcp@1.15.0'],name+' pin')
    out=run([sys.executable,B/'verify_mcp.py'],timeout=150,env={**os.environ,'npm_config_offline':'true'})
    count=re.search(r'(\d+) tools',out)
    require(count and int(count[1])>=33 and 'Browser list_pages:' in out,'MCP tool count or live page missing')
    return out
check('MCP handshake and actual page',mcp_browser)
check('Disk floors',lambda:run([B/'disk-check.sh']))
passed=all(i['status']=='PASS' for i in results)
if passed:
    git(owner,'worktree','remove',str(tmp/'linked'))
    shutil.rmtree(owner);shutil.rmtree(project);shutil.rmtree(tmp)
else:
    print('Failure evidence retained at',tmp,owner,project)
record={'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'passed':passed,'results':results}
file=E/'phase7-results.json'
out=file.with_suffix('.new');out.write_text(json.dumps(record,indent=2)+'\n');out.replace(file)
print(f'{sum(r["status"]=="PASS" for r in results)}/{len(results)} PASS')
sys.exit(0 if passed else 1)
