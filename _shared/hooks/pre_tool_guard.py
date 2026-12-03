#!/usr/bin/python3
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys

HOME='/root'
SHARED=HOME+'/hq/_shared'
WRAPPERS={SHARED+'/bin/ask-codex.sh',SHARED+'/bin/run-verified-task.sh'}
GDRIVE_DENY_PATHS=('/mnt/g',)
HARD=(*GDRIVE_DENY_PATHS,'/root/legacy_quarantine','/root/.ssh','/root/.aws','/root/.gnupg',
      '/root/.codex_clean/auth.json','/root/.codex_clean/sessions','/root/.codex_clean/history.jsonl',
      '/mnt/c/Users/endeg/AppData/Local/Google/Chrome','/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge',
      '/mnt/c/Users/endeg/AppData/Roaming/Mozilla','/root/.config/google-chrome','/root/.mozilla',
      '/mnt/c/users/*/appdata/local/google/chrome','/mnt/c/users/*/appdata/local/microsoft/edge',
      '/mnt/c/users/*/appdata/roaming/mozilla')
CONTROL=('/root/.gemini','/root/.codex_clean','/root/.hq_env',SHARED)
PATH_KEYS={'path','paths','file','targetfile','directorypath','filepath','filename','directory','cwd','source','destination','workingdirectory','absolutepath','absolutepaths','searchdirectory'}
COMMAND_KEYS={'command','commandline','cmd','script'}
GLOBAL=re.compile(r'(?:^|[\s/;&|])(?:ollama\b|hf_transfer\b|huggingface-cli\s+download\b|docker\s+(?:pull|build)\b|npm\s+(?:install|i|add)\b[^;&|\n]*(?:\s-g\b|\s--global\b)|pipx\s+install\b)',re.I)
CHAIN=re.compile(r'''[&;|$\x60<>\n\r\\*?{}\[\]()!#]''')
PATH_TOKEN=re.compile(r'''(?<![A-Za-z0-9_])(?:[A-Za-z]:[\\/]|/|~/|\.\.?/|\$HOME/)[^\s"'<>;&|,)]*''')
def within(path, roots):
    p=path.rstrip('/').lower()
    return any(fnmatch.fnmatchcase(p,r.lower()) or fnmatch.fnmatchcase(p,r.lower()+'/*') for r in roots)


def canonical(raw,cwd):
    raw=raw.replace('\\','/').replace('$HOME',HOME).replace('\u0024{HOME}',HOME)
    if re.match(r'^[A-Za-z]:/',raw):
        raw='/mnt/'+raw[0].lower()+raw[2:]
    if raw.startswith('file://'):
        raw=raw[7:]
    raw=os.path.expanduser(raw)
    path=os.path.normpath(os.path.join(cwd,raw))
    # Reject literal forbidden paths before performing filesystem resolution.
    if within(path,HARD):
        return path.lower()
    return os.path.realpath(path).lower()


def walk(obj,key=''):
    if isinstance(obj,dict):
        for k,v in obj.items():
            yield from walk(v,k.lower().replace('_',''))
    elif isinstance(obj,list):
        for v in obj:
            yield from walk(v,key)
    else:
        yield key,obj


def deny(reason):
    return {'decision':'deny','reason':reason}


def decide(event):
    cwd=event.get('cwd') or next(iter(event.get('workspacePaths',[])),None)
    if not cwd or not os.path.isabs(cwd):
        return deny('Absolute workspace location required')
    tool=event['toolCall']
    name=tool['name'].lower()
    args=list(walk(tool.get('args',{})))
    cmds=[v for k,v in args if k in COMMAND_KEYS and isinstance(v,str)]
    bypass=any(k=='bypasssandbox' and v not in (False,None,0,'false','False','0','') for k,v in args)
    nested=' '.join(str(v).lower() for k,v in args if k in ('toolname','servername'))
    write=bool(cmds) or bool(re.search(r'write|edit|patch|install|delete|move|copy|create|replace',name+' '+nested))
    paths=[]
    targets=[]
    explicit=[]
    for k,v in args:
        if not isinstance(v,str):
            continue
        if k in PATH_KEYS:
            paths.append(v);targets.append(canonical(v,cwd));explicit.append(v)
        if v.startswith(('/','~/','./','../','file://')) or re.match(r'^[A-Za-z]:[\\/]',v):
            paths.append(v)
        paths.extend(PATH_TOKEN.findall(v))
    for cmd in cmds:
        if GLOBAL.search(cmd):
            return deny('Global or high-volume installation')
        for word in shlex.split(cmd):
            item=word.split('=',1)[-1]
            if not item.startswith('-'):
                paths.append(item)
    resolved=[canonical(v,cwd) for v in paths]+[canonical(cwd,cwd)]
    if any(within(p,HARD) for p in resolved):
        return deny('Protected data path')
    if bypass:
        if name not in ('run_command','runcommand') or len(cmds)!=1 or CHAIN.search(cmds[0]):
            return deny('Sandbox bypass is limited to a single approved wrapper invocation')
        words=shlex.split(cmds[0])
        if not words or words[0] not in WRAPPERS or not re.fullmatch(r'''[A-Za-z0-9_./ =:"'-]+''',cmds[0]):
            return deny('Unapproved wrapper executable or arguments')
        if any(within(canonical(w,cwd),CONTROL) for w in words[1:] if not w.startswith('-')):
            return deny('Protected control-plane argument')
    elif write and any(within(p,CONTROL) for p in resolved):
        return deny('Protected control plane')
    if write and min(shutil.disk_usage(d).free for d in (HOME,'/mnt/c'))<20_000_000_000:
        return deny('Free space below 20 GB')
    if bypass:
        return {'decision':'auto_approve'}
    # Only approve simple file operations whose entire set of targets is in approved directories.
    if targets and not cmds and name in ('read_file','view_file','write_file','write_to_file','edit_file','list_dir','list_directory'):
        for parent in [Path(cwd),*Path(cwd).parents]:
            if not parent.is_relative_to('/root/hq'):
                break
            manifest=parent/'.agents/allowed_host_paths.json'
            if manifest.is_file() and not manifest.is_symlink():
                doc=json.loads(manifest.read_text())
                entries=doc if isinstance(doc,list) else doc['paths']
                dirs=[canonical(v,cwd).rstrip('/')+'/' for v in entries if isinstance(v,str) and os.path.isabs(v) and v!='/']
                if all(any(p.startswith(d) for d in dirs) for p in targets):
                    return {'decision':'auto_approve'}
                break
            if (parent/'.git').exists():
                break
    return {'decision':'allow'}


if __name__=='__main__':
    try:
        print(json.dumps(decide(json.load(sys.stdin))))
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as err:
        print(json.dumps(deny('Invalid hook input or permission configuration: '+str(err))))
