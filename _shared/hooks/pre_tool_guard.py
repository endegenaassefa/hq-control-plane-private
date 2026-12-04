#!/usr/bin/python3
import hashlib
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
      '/mnt/c/users/*/appdata/roaming/mozilla','/mnt/c/users/*/appdata/local/mozilla',
      '/root/.config/microsoft-edge*','/root/.config/google-chrome-*','/root/.config/chromium',
      '/home/*/.config/google-chrome*','/home/*/.config/chromium','/home/*/.mozilla',
      '/home/*/.config/microsoft-edge*','/root/.config/mozilla','/home/*/.config/mozilla',
      '/mnt/c/users/*/appdata/local/google/chrome *','/mnt/c/users/*/appdata/local/microsoft/edge *')
CONTROL=('/root/.gemini','/root/.codex_clean','/root/.hq_env',SHARED)
PATH_KEYS={'path','paths','file','targetfile','directorypath','filepath','filename','directory','cwd','source','destination','workingdirectory','absolutepath','absolutepaths','searchdirectory'}
COMMAND_KEYS={'command','commandline','cmd','script'}
GLOBAL=re.compile(r'(?:^|[\s/;&|])(?:ollama\b|hf_transfer\b|huggingface-cli\s+download\b|docker\s+(?:pull|build)\b|npm\s+(?=[^;&|\n]*(?<!\S)(?:-g|--global)\b)(?=[^;&|\n]*(?<!\S)(?:install|i|add)\b)|pipx\s+install\b)',re.I)
BUILD=re.compile(r'(?:^|[\s/;&|])(?:make|ninja|cmake|cargo\s+build|go\s+build|npm\s+run\s+build)\b', re.I)
FILE_TOOLS={'read_file','view_file','write_file','write_to_file','edit_file','list_dir','list_directory'}
# These commands have bounded, read-only behavior even outside the terminal sandbox.
# Delegate commands with executable arguments, scripts, or unknown effects to owner review.
HOST_READ_ONLY={('pwd',),('id',),('whoami',),('uname',),('uname','-a'),('uname','-r'),
                ('df','-h'),('df','-h','.'),('date','-u'),('uptime',)}
CHAIN=re.compile(r'''[&;|$\x60<>\n\r\\*?{}\[\]()!#]''')
PATH_TOKEN=re.compile(r'''(?<![A-Za-z0-9_])(?:[A-Za-z]:[\\/]|/|~/|\.\.?/|\$HOME/)[^\s"'<>;&|,)]*''')
def within(path, roots):
    p=path.rstrip('/').lower()
    return any(fnmatch.fnmatchcase(p,r.lower()) or fnmatch.fnmatchcase(p,r.lower()+'/*') for r in roots)


def protected(path):
    return within(path,HARD) or any(part.casefold() in {'google drive','my drive','googledrive'}
                                    for part in Path(path).parts)


def canonical(raw,cwd, *, fold=True):
    raw=raw.replace('\\','/').replace('$HOME',HOME).replace('\u0024{HOME}',HOME)
    if re.match(r'^[A-Za-z]:/',raw):
        raw='/mnt/'+raw[0].lower()+raw[2:]
    if raw.startswith('file://'):
        raw=raw[7:]
    raw=os.path.expanduser(raw)
    path='/'+os.path.normpath(os.path.join(cwd,raw)).lstrip('/')
    # Reject literal forbidden paths before performing filesystem resolution.
    if not protected(path):
        path=os.path.realpath(path)
    return path.lower() if fold else path


PROJECTS=tuple(Path('/root/hq')/part for part in ('programs/program-a','programs/program-b','workbench'))
RECEIPTS=Path('/root/.gemini/config/hq-host-grants')


def project_root(raw):
    p=Path(raw)
    if not p.is_absolute() or not any(p.is_relative_to(root) for root in PROJECTS):
        raise ValueError('Select an HQ program, subproject or workbench directory')
    if '..' in p.parts or any(entry.is_symlink() for entry in (*reversed(p.parents),p)) or not p.is_dir():
        raise ValueError('Project path must be an existing canonical directory')
    return p


def receipt(project):
    return RECEIPTS/(hashlib.sha256(os.fsencode(project)).hexdigest()+'.json')


def mount_directory(value):
    # Keep each rule a literal absolute directory. Check each component before probing it.
    if not isinstance(value,str) or value.startswith('//') or not re.fullmatch(r'/[\w ./+-]+',value) or str(Path(value))!=value or '..' in Path(value).parts:
        raise ValueError('Expected a canonical absolute folder without permission-rule metacharacters')
    path=Path(value)
    lowered=value.lower()
    forbidden=(*HARD,*CONTROL,'/root/hq','/root/.cache/ai-shared','/proc','/sys','/dev','/etc','/usr','/bin','/sbin','/boot','/run','/mnt/c/windows','/mnt/c/program files','/mnt/c/program files (x86)')
    # Reject ancestors as well as descendants, including wildcard Windows profile patterns.
    for rule in forbidden:
        components=Path(rule.lower()).parts
        candidate=Path(lowered).parts
        ancestor=len(candidate)<=len(components) and all(fnmatch.fnmatchcase(a,b) for a,b in zip(candidate,components))
        if within(lowered,(rule,)) or ancestor:
            raise ValueError('Requested grant overlaps a protected location')
    if any(v.casefold() in ('google drive','my drive','googledrive') for v in path.parts):
        raise ValueError('Google Drive folders are protected')
    for entry in (*reversed(path.parents),path):
        if entry.is_symlink():
            raise ValueError('Symbolic links cannot be approved mount directories')
    if not path.is_dir():
        raise ValueError('Approved host folder must already exist')
    info=path.stat()
    return {'path':value,'device':info.st_dev,'inode':info.st_ino}


def manifest_paths(project):
    directory=project/'.agents'
    manifest=directory/'allowed_host_paths.json'
    if directory.is_symlink() or manifest.is_symlink():
        raise ValueError('Linked permission manifests are unsupported')
    if not manifest.exists():
        return []
    data=json.loads(manifest.read_bytes())
    values=data.get('paths') if isinstance(data,dict) else data
    if not isinstance(values,list):
        raise ValueError('Expected a paths array')
    return values


def proposed_grant(project):
    return {'project':str(project),'folders':[mount_directory(v) for v in manifest_paths(project)]}


def approved_folders(project):
    requested=manifest_paths(project)
    if not requested:
        return []
    approval=receipt(project)
    if approval.is_symlink() or not approval.is_file():
        raise ValueError('Missing owner approval for this project')
    record=json.loads(approval.read_bytes())
    if record['project']!=str(project) or [f['path'] for f in record['folders']]!=requested:
        raise ValueError('Project grants changed; review and approve them again')
    if [mount_directory(v) for v in requested]!=record['folders']:
        raise ValueError('Host directory identity changed; review and approve it again')
    return requested


def enough_space():
    return min(shutil.disk_usage(d).free for d in (HOME,'/mnt/c'))>=20_000_000_000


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
    strict=os.environ.get('HQ_STRICT_SANDBOX')=='1'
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
    file_call=name in FILE_TOOLS and not cmds
    words=shlex.split(cmds[0]) if len(cmds)==1 else []
    wrapper=bool(name in ('run_command','runcommand') and words and words[0] in WRAPPERS
                 and not CHAIN.search(cmds[0]) and re.fullmatch(r"""[A-Za-z0-9_./ =:"'-]+""",cmds[0]))
    paths=[] if file_call else [cwd]
    targets=[]
    for k,v in args:
        if not isinstance(v,str):
            continue
        if k in COMMAND_KEYS:
            # Only the executable of the two specific wrappers is exempt from the control-plane target check.
            tokens=shlex.split(v)
            for word in (tokens[1:] if wrapper else tokens):
                item=word.split('=',1)[-1]
                if not item.startswith('-'):
                    paths.append(item)
                paths.extend(PATH_TOKEN.findall(item))
            continue
        if k in PATH_KEYS:
            paths.append(v)
            targets.append(v)
        if file_call:
            continue
        if v.startswith(('/','~/','./','../','file://')) or re.match(r'^[A-Za-z]:[\\/]',v):
            paths.append(v)
        paths.extend(PATH_TOKEN.findall(v))
    resolved=[canonical(v,cwd) for v in paths]
    if any(protected(p) for p in resolved):
        return deny('Protected data path')
    if file_call and not targets:
        return deny('File tool requires an explicit target path')
    low_space=write and not enough_space()
    if strict and low_space:
        return deny('Free space below 20 GB')
    if any(GLOBAL.search(v) or GLOBAL.search(shlex.join(shlex.split(v))) for v in cmds):
        if strict or low_space:
            return deny('Global or high-volume installation')
        return {'decision':'ask','reason':'Owner approval required for a global or high-volume installation'}
    if write and any(within(p,CONTROL) for p in resolved):
        if strict:
            return deny('Protected control plane')
        return {'decision':'allow' if file_call and not bypass else 'ask'}
    if low_space and any(BUILD.search(v) for v in cmds):
        return {'decision':'ask','reason':'Build requested with less than 20 GB free'}
    if bypass:
        if wrapper:
            return {'decision':'auto_approve'}
        if strict:
            return deny('Only the two trusted HQ wrappers may bypass the sandbox')
        if name in ('run_command','runcommand') and tuple(words) in HOST_READ_ONLY and not CHAIN.search(cmds[0]):
            return {'decision':'auto_approve'}
        return {'decision':'ask','reason':'Review host command effects outside the terminal sandbox'}
    if targets and file_call:
        roots=event.get('workspacePaths') or [cwd]
        if len(roots)==1 and any(Path(roots[0]).is_relative_to(p) for p in PROJECTS):
            root=project_root(roots[0])
            if Path(cwd).resolve().is_relative_to(root):
                folders=approved_folders(root)
                # Case-sensitive grant comparisons avoid conflating distinct Linux directories.
                def approved_target(raw):
                    target=Path(canonical(raw,cwd,fold=False))
                    return any(target!=Path(f) and target.is_relative_to(f) for f in folders)
                if all(approved_target(v) for v in targets):
                    return {'decision':'auto_approve'}
    return {'decision':'allow'}


if __name__=='__main__':
    try:
        print(json.dumps(decide(json.load(sys.stdin))))
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as err:
        print(json.dumps(deny('Invalid hook input or permission configuration: '+str(err))))
