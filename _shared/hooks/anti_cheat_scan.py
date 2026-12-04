#!/usr/bin/python3
import os
from pathlib import Path
import re
import subprocess
import sys

SKIP = re.compile(r'pytest\.mark\.(?:skip(?:if)?|xfail)\b|@unittest\.skip|\btest\.skip\b|\.skip\s*\(|\b(?:xit|xdescribe)\s*\(')
STUB = re.compile(r'\bNotImplementedError\b|(?:#|//)\s*TODO\b')
SOURCE = set('.py .js .mjs .cjs .jsx .ts .tsx .go .rs .java .kt .kts .swift .c .cc .cpp .h .hpp .cs .rb .php .scala .sh .bash .zsh .vue .svelte .dart .lua .ex .exs'.split())
LIMIT = 2_000_000


def scan(project):
    def git(*args):
        return subprocess.check_output(['git','-c','core.quotepath=false','-C',str(project),*args],
                                       stdin=subprocess.DEVNULL)
    spec = project/'SPEC.md'
    allow = []
    if spec.is_file() and not spec.is_symlink():
        section = re.search(r'(?m)^(?:#{1,6} )?Allowlisted-Patterns:\s*\n((?:[ \t]*[-*] [^\n]+\n?)*)',spec.read_text())
        if section:
            allow = [re.sub(r'^\s*[-*] ','',s).strip().strip(chr(96)) for s in section[1].splitlines()]
    head = subprocess.run(['git','-C',str(project),'rev-parse','--verify','HEAD'],capture_output=True).returncode
    base = git('hash-object','-t','tree','--stdin').decode().strip() if head else 'HEAD'
    changed = git('diff','--relative','--no-renames','--name-only','-z',base,'--','.')
    new = git('ls-files','--others','--exclude-standard','-z','--','.')
    findings = 0
    for added, raw in [(False,changed),(True,new)]:
        for name in filter(None,os.fsdecode(raw).split('\0')):
            path = project/name
            if path.is_symlink() or path.parent.resolve()!=path.parent or not path.is_file() or path.stat().st_size>LIMIT:
                continue
            buf = path.read_bytes()
            if b'\0' in buf:
                continue
            lines = buf.decode(errors='replace').splitlines()
            numbers = range(1,len(lines)+1)
            if not added:
                diff = git('diff','--relative','--no-ext-diff','--no-textconv','--no-renames','--unified=0',base,'--',name).decode(errors='replace')
                numbers=[]
                for match in re.finditer(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@',diff,re.M):
                    first=int(match[1]);numbers.extend(range(first,first+int(match[2] or 1)))
            is_test = any(x in ('tests','test','__tests__','spec') for x in Path(name.lower()).parts) or re.search(r'(^test_|[._-](test|spec)([._-]|$))',path.name.lower())
            for n in numbers:
                line=lines[n-1]
                matches=list(SKIP.finditer(line)) if is_test or path.suffix.lower() in SOURCE else []
                if path.suffix.lower() in SOURCE and not is_test:
                    matches.extend(STUB.finditer(line))
                if any(m[0] not in allow for m in matches):
                    print(f'{path}:{n}: {line}');findings+=1
    return int(findings>0)


if __name__=='__main__':
    try:
        if len(sys.argv)!=2:
            raise ValueError('Usage: anti_cheat_scan.py <project_dir>')
        sys.exit(scan(Path(sys.argv[1]).resolve(strict=True)))
    except (ValueError,OSError,subprocess.SubprocessError) as err:
        print(err,file=sys.stderr);sys.exit(2)
