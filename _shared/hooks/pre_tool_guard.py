#!/usr/bin/python3
"""Hardened global PreToolUse guard enforcing HQ vault, control-plane, lane, and vital-prompt policy."""
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import sys
import time

HOME = '/root'
HQ_ROOT = '/root/hq'
SHARED = HOME + '/hq/_shared'
LANES_STATE = Path('/root/hq/_state/lanes')
LEASE_PATH = Path('/run/hq-admin-build/lease.json')
ACTIVE_LANE_MARKER = Path('/run/hq-lane/active')

WRAPPERS = {SHARED + '/bin/ask-codex.sh', SHARED + '/bin/run-verified-task.sh'}
GDRIVE_DENY_PATHS = ('/mnt/g',)

HARD = (
    *GDRIVE_DENY_PATHS,
    '/root/legacy_quarantine',
    '/root/.ssh',
    '/root/.aws',
    '/root/.gnupg',
    '/root/.secrets',
    '/root/.codex_clean/auth.json',
    '/root/.codex_clean/sessions',
    '/root/.codex_clean/history.jsonl',
    '/root/.gemini/antigravity-cli/antigravity-oauth-token',
    '/root/.config/antigravity',
    '/root/.config/gh',
    '/root/.config/google-chrome',
    '/root/.config/google-chrome-for-testing',
    '/root/.config/google-chrome-*',
    '/root/.config/chromium',
    '/root/.config/microsoft-edge*',
    '/root/.config/mozilla',
    '/root/.mozilla',
    '/mnt/c/Users/endeg/AppData/Local/Google/Chrome',
    '/mnt/c/Users/endeg/AppData/Local/Chromium',
    '/mnt/c/Users/endeg/AppData/Local/Microsoft/Edge',
    '/mnt/c/Users/endeg/AppData/Roaming/Mozilla',
    '/mnt/c/users/*/appdata/local/google/chrome',
    '/mnt/c/users/*/appdata/local/chromium*',
    '/mnt/c/users/*/appdata/local/microsoft/edge',
    '/mnt/c/users/*/appdata/roaming/mozilla',
    '/mnt/c/users/*/appdata/local/mozilla',
    '/home/*/.config/google-chrome*',
    '/home/*/.config/chromium',
    '/home/*/.mozilla',
    '/home/*/.config/microsoft-edge*',
    '/home/*/.config/mozilla',
    '/mnt/c/users/*/appdata/local/google/chrome *',
    '/mnt/c/users/*/appdata/local/microsoft/edge *',
)

GEMINI_WRITABLE_SUBS = (
    '/root/.gemini/antigravity-cli/brain',
    '/root/.gemini/antigravity-cli/scratch',
)

DOTFILES = (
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
    '/root/.config/git',
)

CONTROL = (
    '/root/.gemini',
    '/root/.agents',
    '/root/.codex_clean',
    '/root/.hq_env',
    SHARED,
    '/root/bin',
    '/root/cli-separation',
    '/root/research-os/.bin',
    *DOTFILES,
)

SYSTEM_WRITE_ROOTS = (
    '/etc',
    '/usr',
    '/bin',
    '/sbin',
    '/lib',
    '/lib64',
    '/boot',
    '/root/.nvm',
)

CRON_PATHS = ('/var/spool/cron', '/etc/cron', '/etc/cron.d', '/etc/cron.daily', '/etc/cron.hourly', '/etc/cron.weekly', '/etc/cron.monthly', '/etc/crontab')

LANE_ROOTS = {
    'program-a': '/root/hq/programs/program-a',
    'program-b': '/root/hq/programs/program-b',
    'workbench': '/root/hq/workbench',
    'admin': '/root/hq',
}

PATH_KEYS = {
    'path', 'paths', 'file', 'targetfile', 'directorypath', 'filepath', 'filename',
    'directory', 'cwd', 'source', 'destination', 'workingdirectory', 'absolutepath',
    'absolutepaths', 'searchdirectory',
}
COMMAND_KEYS = {'command', 'commandline', 'cmd', 'script'}

READ_FILE_TOOLS = {'read_file', 'view_file', 'list_dir', 'list_directory', 'view_file_outline', 'view_code_item', 'grep_search', 'find_by_name'}
WRITE_FILE_TOOLS = {'write_file', 'write_to_file', 'edit_file', 'replace_file_content', 'multi_replace_file_content', 'delete_file'}
FILE_TOOLS = READ_FILE_TOOLS | WRITE_FILE_TOOLS
META_SAFE_TOOLS = {'finish', 'update_steps', 'ask_question'}

GLOBAL_VITAL_RE = re.compile(
    r'(?:^|[\s/;&|(])(?:'
    r'sudo\b|apt\b|apt-get\b|cargo\s+install\b|'
    r'ollama\b|hf_transfer\b|huggingface-cli\s+download\b|'
    r'docker\s+(?:pull|build)\b|'
    r'npm\s+(?=[^;&|\n]*(?<!\S)(?:-g|--global)\b)(?=[^;&|\n]*(?<!\S)(?:install|i|add)\b)|'
    r'pipx\s+install\b'
    r')',
    re.I,
)
WIN_INTEROP_RE = re.compile(r'(?:[A-Za-z0-9_./-]+\.exe(?:\b|$)|\\\\wsl(?:\.localhost|\$))', re.I)
CRON_CMD_RE = re.compile(r'(?:^|[\s/;&|])crontab\b', re.I)
BUILD = re.compile(r'(?:^|[\s/;&|])(?:make|ninja|cmake|cargo\s+build|go\s+build|npm\s+run\s+build)\b', re.I)
CHAIN = re.compile(r'''[&;|$\x60<>\n\r\\*?{}\[\]()!#]''')
PATH_TOKEN = re.compile(r'''(?<![A-Za-z0-9_])(?:[A-Za-z]:[\\/]|/|~/|\.\.?/|\$HOME/)[^\s"'<>;&|,)]*''')
PROC_ENVIRON_RE = re.compile(r'^/proc/(?:self|\d+)/environ$', re.I)

_QUOTED_STR_RE = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*" """)
_BENIGN_REDIR_RE = re.compile(r'(?:(?<![\w/])\d*>&\d+|\d*>>?\s*/dev/null(?:\b|$))')
_UNQUOTED_REDIR_RE = re.compile(r'(?:>>?|1>|2>|&>)')

MUTATING_CMD_RE = re.compile(
    r'(?:\|\s*tee\b|'
    r'(?:^|[\s/;&|])(?:tee|cp|mv|rm|chmod|chown|chgrp|ln|touch|mkdir|rmdir|install|dd|rsync|patch|truncate|unlink|shred)\b|'
    r'(?:^|[\s/;&|])sed\s+[^;&|\n]*(?<!\S)-i|'
    r'(?:^|[\s/;&|])tar\s+[^;&|\n]*(?<!\S)(?:-[A-Za-z]*x|--extract)|'
    r'(?:^|[\s/;&|])git(?:\s+(?:-C|-c|--git-dir|--work-tree)\s+\S+|\s+--(?:no-optional-locks|no-pager))*\s+(?:add|commit|checkout|switch|reset|clean|apply|merge|rebase|cherry-pick|push|rm|mv|config|init)\b)',
    re.I,
)
SHELL_INTERP_WRITE_RE = re.compile(
    r'(?:^|[\s/;&|])(?:bash|sh|zsh)\s+[^;&|\n]*-[A-Za-z]*c\b.*'
    r'(?:>>?|1>|2>|&>|\|\s*tee\b|\b(?:tee|cp|mv|rm|chmod|chown|chgrp|ln|touch|mkdir|rmdir|install|dd|rsync|patch|truncate|unlink|shred)\b|\bsed\s+[^\n]*-i)',
    re.I | re.S,
)
INTERPRETER_WRITE_RE = re.compile(
    r'''(?:^|[\s/;&|'"])(?:python3?(?:\.\d+)?|node|perl|ruby)\s+[^;&|\n]*(?:-[A-Za-z]*(?:c|e))\b.*'''
    r'(?:'
    r'''open\s*\([^)\n]*,\s*(?:mode\s*=\s*)?['"][^'"]*[wax+][^'"]*['"]|'''
    r'''open\s*\([^)\n]*['"]\s*>{1,2}|'''
    r'os\.open\s*\([^)\n]*(?:O_WRONLY|O_RDWR|O_CREAT|O_TRUNC|O_APPEND)|'
    r'(?:\.|->)\s*(?:write|writelines|write_text|write_bytes|truncate|unlink|rmdir|mkdir|chmod|chown|symlink_to|hardlink_to|touch|rename)\s*\(|'
    r'\.replace\s*\([^,)\n]+\)|'
    r'\b(?:os\.(?:replace|remove|unlink|rename|renames|mkdir|makedirs|rmdir|removedirs|chmod|chown|symlink|link|truncate|system|popen)|'
    r'shutil\.(?:copy|copy2|copyfile|copytree|move|rmtree|chown)|'
    r'fs\.(?:writeFile|writeFileSync|appendFile|appendFileSync|unlink|unlinkSync|rm|rmSync|rename|renameSync|mkdir|mkdirSync|chmod|chmodSync|copyFile|copyFileSync|truncate|truncateSync|symlink|symlinkSync|openSync)|'
    r'File\.(?:write|delete|unlink|rename|chmod)|'
    r'subprocess\.(?:run|Popen|call|check_call|check_output))\s*\('
    r')',
    re.I | re.S,
)

PROJECTS = tuple(Path('/root/hq') / part for part in ('programs/program-a', 'programs/program-b', 'workbench'))
RECEIPTS = Path('/root/.gemini/config/hq-host-grants')


def safe_split(cmd: str) -> list[str]:
    try:
        return shlex.split(cmd)
    except ValueError:
        raw = re.findall(r'''"[^"]*"|'[^']*'|\S+''', cmd)
        return [tok.strip('"\'') for tok in raw if tok]


def within_exact(path: str, roots) -> bool:
    """Case-sensitive path containment on Linux ext4; case-insensitive only on Windows DrvFs (/mnt/<drive>)."""
    p = path.rstrip('/')
    is_win = bool(re.match(r'^/mnt/[a-z](?:/|$)', p, re.I))
    if is_win:
        pl = p.lower()
        return any(fnmatch.fnmatchcase(pl, r.rstrip('/').lower()) or fnmatch.fnmatchcase(pl, r.rstrip('/').lower() + '/*') for r in roots)
    return any(fnmatch.fnmatchcase(p, r.rstrip('/')) or fnmatch.fnmatchcase(p, r.rstrip('/') + '/*') for r in roots)


def within(path: str, roots) -> bool:
    p = path.rstrip('/').lower()
    return any(fnmatch.fnmatchcase(p, r.lower()) or fnmatch.fnmatchcase(p, r.lower() + '/*') for r in roots)


def is_gemini_writable(path: str) -> bool:
    return within_exact(path, GEMINI_WRITABLE_SUBS)


def protected(path: str) -> bool:
    p = path.rstrip('/')
    if PROC_ENVIRON_RE.match(p):
        return True
    return within(p, HARD) or any(
        part.casefold() in {'google drive', 'my drive', 'googledrive'}
        for part in Path(p).parts
    )


def canonical(raw: str, cwd: str, *, fold: bool = True) -> str:
    raw = raw.replace('\\', '/').replace('$HOME', HOME).replace('\u0024{HOME}', HOME)
    if re.match(r'^[A-Za-z]:/', raw):
        raw = '/mnt/' + raw[0].lower() + raw[2:]
    if raw.startswith('file://'):
        raw = raw[7:]
    raw = os.path.expanduser(raw)
    joined = os.path.join(cwd, raw)
    # Reject literal forbidden paths before filesystem resolution.
    lexical = '/' + os.path.normpath(joined).lstrip('/')
    if protected(lexical):
        return lexical.lower() if fold else lexical
    # Resolve symlinks in kernel/filesystem traversal order BEFORE collapsing '..'
    # so <symlink>/../<name> resolves relative to the symlink target, not its lexical parent.
    resolved = '/' + os.path.realpath(joined).lstrip('/')
    return resolved.lower() if fold else resolved


def project_root(raw):
    p = Path(raw)
    if not p.is_absolute() or not any(p.is_relative_to(root) for root in PROJECTS):
        raise ValueError('Select an HQ program, subproject or workbench directory')
    if '..' in p.parts or any(entry.is_symlink() for entry in (*reversed(p.parents), p)) or not p.is_dir():
        raise ValueError('Project path must be an existing canonical directory')
    return p


def receipt(project):
    return RECEIPTS / (hashlib.sha256(os.fsencode(project)).hexdigest() + '.json')


def mount_directory(value: str) -> dict:
    """Validate canonical existing absolute host folder for hq-grant / hq-agy."""
    if (
        not isinstance(value, str)
        or value.startswith('//')
        or not re.fullmatch(r'/[\w ./+-]+', value)
        or str(Path(value)) != value
        or '..' in Path(value).parts
    ):
        raise ValueError('Expected a canonical absolute folder without permission-rule metacharacters')
    path = Path(value)
    lowered = value.lower()
    forbidden = (
        *HARD,
        *CONTROL,
        '/root/hq',
        '/root/.cache/ai-shared',
        '/root/.fzf',
        '/root/.oh-my-zsh',
        '/root/.poshthemes',
        '/root/.nvm',
        '/root/.bun',
        '/root/.local/bin',
        '/root/.local/share/zsh',
        '/root/.sentry',
        '/proc', '/sys', '/dev', '/etc', '/usr', '/bin', '/sbin', '/lib', '/lib64', '/boot', '/run',
        '/mnt/c/windows', '/mnt/c/program files', '/mnt/c/program files (x86)',
    )
    for rule in forbidden:
        components = Path(rule.lower()).parts
        candidate = Path(lowered).parts
        ancestor = len(candidate) <= len(components) and all(
            fnmatch.fnmatchcase(a, b) for a, b in zip(candidate, components)
        )
        if within(lowered, (rule,)) or ancestor:
            raise ValueError('Requested grant overlaps a protected location')
    if any(v.casefold() in ('google drive', 'my drive', 'googledrive') for v in path.parts):
        raise ValueError('Google Drive folders are protected')
    for entry in (*reversed(path.parents), path):
        if entry.is_symlink():
            raise ValueError('Symbolic links cannot be approved mount directories')
    if not path.is_dir():
        raise ValueError('Approved host folder must already exist')
    info = path.stat()
    return {'path': value, 'device': info.st_dev, 'inode': info.st_ino}


def manifest_paths(project):
    directory = project / '.agents'
    manifest = directory / 'allowed_host_paths.json'
    if directory.is_symlink() or manifest.is_symlink():
        raise ValueError('Linked permission manifests are unsupported')
    if not manifest.exists():
        return []
    data = json.loads(manifest.read_bytes())
    values = data.get('paths') if isinstance(data, dict) else data
    if not isinstance(values, list):
        raise ValueError('Expected a paths array')
    return values


def proposed_grant(project):
    return {'project': str(project), 'folders': [mount_directory(v) for v in manifest_paths(project)]}


def approved_folders(project):
    requested = manifest_paths(project)
    if not requested:
        return []
    approval = receipt(project)
    if approval.is_symlink() or not approval.is_file():
        raise ValueError('Missing owner approval for this project')
    record = json.loads(approval.read_bytes())
    if record['project'] != str(project) or [f['path'] for f in record['folders']] != requested:
        raise ValueError('Project grants changed; review and approve them again')
    if [mount_directory(v) for v in requested] != record['folders']:
        raise ValueError('Host directory identity changed; review and approve it again')
    return requested


def live_lane_grants(lane: str) -> list[str]:
    if lane not in ('program-a', 'program-b', 'workbench', 'general'):
        return []
    gp = LANES_STATE / lane / 'grants.json'
    if not gp.is_file() or gp.is_symlink():
        return []
    try:
        data = json.loads(gp.read_text(encoding='utf-8'))
    except Exception:
        return []
    out: list[str] = []
    for item in data.get('grants', []) if isinstance(data, dict) else []:
        raw = item.get('path')
        if not isinstance(raw, str):
            continue
        try:
            cur = mount_directory(raw)
        except (OSError, ValueError):
            continue
        if cur['device'] == item.get('device') and cur['inode'] == item.get('inode'):
            out.append(cur['path'])
    return out


def _is_authenticated_lane_marker() -> bool:
    if not ACTIVE_LANE_MARKER.is_file() or ACTIVE_LANE_MARKER.is_symlink():
        return False
    try:
        if os.lstat(ACTIVE_LANE_MARKER).st_uid != 0:
            return False
        mounted_ro = False
        for line in Path('/proc/self/mountinfo').read_text(encoding='utf-8').splitlines():
            left, _, right = line.partition(' - ')
            lparts = left.split()
            rparts = right.split()
            if len(lparts) >= 6 and rparts and lparts[4] == '/run/hq-lane':
                opts = lparts[5].split(',')
                if rparts[0] == 'tmpfs' and 'ro' in opts:
                    mounted_ro = True
                    break
        return mounted_ro
    except OSError:
        return False


def detect_lane(cwd: str) -> tuple[str, str]:
    real = os.path.realpath(cwd)
    if _is_authenticated_lane_marker():
        try:
            kv = dict(line.split('=', 1) for line in ACTIVE_LANE_MARKER.read_text().splitlines() if '=' in line)
            if kv.get('lane') in ('program-a', 'program-b', 'workbench', 'general', 'admin'):
                ln = kv['lane']
                return ln, kv.get('root', LANE_ROOTS.get(ln, real))
        except Exception:
            pass
    if real == '/root/hq':
        return 'admin', '/root/hq'
    for ln in ('program-a', 'program-b', 'workbench'):
        root = LANE_ROOTS[ln]
        if real == root or real.startswith(root + '/'):
            return ln, root
    return 'general', real


def is_immutable_milestone_evidence(path: str, spec_path: str) -> bool:
    """Host-owned milestone evidence that no admin builder lease may ever mutate."""
    norm = os.path.realpath(path)
    spec_real = os.path.realpath(spec_path)
    spec_dir = os.path.dirname(spec_real)
    if norm == spec_real:
        return True
    backups_dir = os.path.join(spec_dir, 'backups')
    if norm == backups_dir or norm.startswith(backups_dir + '/'):
        return True
    if os.path.dirname(norm) == spec_dir:
        bn = os.path.basename(norm)
        if (
            bn in ('SPEC.md', 'STAGE4_SIGNOFF.md', '.supervisor-budget.json')
            or re.fullmatch(r'host-verification-cycle-\d+\.json', bn)
            or re.fullmatch(r'audit-stage.*\.json', bn)
        ):
            return True
    return False


def valid_admin_lease(target_paths: list[str]) -> bool:
    """Verify host-issued /run/hq-admin-build/lease.json against HQ_ADMIN_BUILD_TOKEN."""
    token = os.environ.get('HQ_ADMIN_BUILD_TOKEN', '')
    if not token or not LEASE_PATH.is_file() or LEASE_PATH.is_symlink():
        return False
    try:
        st = LEASE_PATH.stat()
        if st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o600:
            return False
        data = json.loads(LEASE_PATH.read_text(encoding='utf-8'))
        if float(data.get('expires_at', 0)) <= time.time():
            return False
        if hashlib.sha256(token.encode('utf-8')).hexdigest() != data.get('token_sha256'):
            return False
        spec_path = data.get('spec_path')
        spec_sha = data.get('spec_sha256')
        if not isinstance(spec_path, str) or not spec_path or not isinstance(spec_sha, str) or not spec_sha:
            return False
        sp_file = Path(spec_path)
        if not sp_file.is_file() or sp_file.is_symlink():
            return False
        if hashlib.sha256(sp_file.read_bytes()).hexdigest() != spec_sha:
            return False
        allowed = data.get('allowed_paths', [])
        denied = data.get('denied_paths', [])
        if not isinstance(allowed, list) or not allowed:
            return False
        if not target_paths:
            return True
        for p in target_paths:
            if protected(p) or is_immutable_milestone_evidence(p, spec_path):
                return False
            if isinstance(denied, list) and denied and within_exact(p, denied):
                return False
            if not within_exact(p, allowed):
                return False
        return True
    except Exception:
        return False


def enough_space() -> bool:
    # Inside agy's sandboxed child namespace, '/' is a synthetic ~6GB ro tmpfs while /root/hq
    # is bind-mounted from the real ext4 volume and /mnt/c is unmounted.
    root_dev = os.stat('/').st_dev
    home_target = (
        HQ_ROOT
        if (os.path.isdir(HQ_ROOT) and os.stat(HOME).st_dev == root_dev and os.stat(HQ_ROOT).st_dev != root_dev)
        else HOME
    )
    targets = [home_target]
    if os.path.ismount('/mnt/c'):
        targets.append('/mnt/c')
    return min(shutil.disk_usage(d).free for d in targets) >= 20_000_000_000


def walk(obj, key=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, k.lower().replace('_', ''))
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v, key)
    else:
        yield key, obj


def deny(reason: str) -> dict:
    return {'decision': 'deny', 'reason': reason}


def force_ask(reason: str) -> dict:
    return {'decision': 'force_ask', 'reason': reason}


def is_control_path(path: str, lane: str, lane_root: str) -> bool:
    if is_gemini_writable(path):
        return False
    if within(path, CONTROL):
        return True
    # /root/hq outside own lane root and own lane tmp is CONTROL
    if within(path, (HQ_ROOT,)):
        if lane == 'admin':
            return True
        if lane in ('program-a', 'program-b', 'workbench'):
            own_tmp = f'/root/hq/_state/lanes/{lane}/tmp'
            if within(path, (lane_root, own_tmp)):
                return False
            return True
        # general lane: all of /root/hq except general/tmp is CONTROL
        if within(path, ('/root/hq/_state/lanes/general/tmp',)):
            return False
        return True
    return False


_GIT_OPT_TAKES_ARG = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--super-prefix', '--config-env', '--exec-path'}


def is_git_push(cmd: str) -> bool:
    """Return True if any segment invokes `git ... push` regardless of short/long/boolean global flags."""
    for seg in _split_shell_segments_with_groups(cmd):
        if seg in ('(', ')', '{', '}'):
            continue
        tokens = safe_split(seg)
        i = 0
        while i < len(tokens) and (tokens[i] in ('sudo', 'env', 'command', 'builtin') or '=' in tokens[i]):
            i += 1
        if i >= len(tokens) or os.path.basename(tokens[i]) != 'git':
            continue
        i += 1
        while i < len(tokens) and tokens[i].startswith('-'):
            tok = tokens[i]
            if tok in _GIT_OPT_TAKES_ARG:
                i += 2
            else:
                i += 1
        if i < len(tokens) and tokens[i] == 'push':
            return True
    return False


def is_mutating_git_tag(cmd: str) -> bool:
    """Return True if cmd invokes `git tag` in a mutating form (creating/deleting/signing), False for read-only `git tag -l/--list`."""
    for seg in re.split(r'[;&|\n]+', cmd):
        tokens = safe_split(seg)
        i = 0
        while i < len(tokens) and (tokens[i] in ('sudo', 'env') or '=' in tokens[i]):
            i += 1
        if i >= len(tokens) or os.path.basename(tokens[i]) != 'git':
            continue
        i += 1
        while i < len(tokens) and tokens[i].startswith('-'):
            if tokens[i] in ('-C', '-c', '--git-dir', '--work-tree'):
                i += 2
            else:
                i += 1
        if i >= len(tokens) or tokens[i] != 'tag':
            continue
        rest = tokens[i + 1:]
        if not rest:
            return False  # bare `git tag` lists tags
        has_list = any(t in ('-l', '--list') for t in rest)
        has_mut = any(t in ('-a', '-s', '-u', '-d', '-f', '-m', '-F', '--annotate', '--sign', '--delete', '--force', '--message', '--file') for t in rest)
        if has_mut or not has_list:
            return True
    return False


def is_mutating_shell(cmd: str) -> bool:
    unquoted = _QUOTED_STR_RE.sub(' ', cmd)
    unquoted_no_benign = _BENIGN_REDIR_RE.sub(' ', unquoted)
    if _UNQUOTED_REDIR_RE.search(unquoted_no_benign):
        return True
    if MUTATING_CMD_RE.search(unquoted):
        return True
    if is_mutating_git_tag(cmd):
        return True
    if SHELL_INTERP_WRITE_RE.search(_BENIGN_REDIR_RE.sub(' ', cmd)):
        return True
    return bool(INTERPRETER_WRITE_RE.search(cmd))


def _split_shell_segments_with_groups(cmd: str) -> list[str]:
    """Split shell command on operators while isolating subshell/group delimiters ( ) { } outside quotes."""
    out: list[str] = []
    cur: list[str] = []
    in_s = False
    in_d = False
    esc = False
    i = 0
    n = len(cmd)

    def flush() -> None:
        s = ''.join(cur).strip()
        cur.clear()
        if s:
            out.append(s)

    while i < n:
        ch = cmd[i]
        if esc:
            cur.append(ch)
            esc = False
            i += 1
            continue
        if in_s:
            cur.append(ch)
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            cur.append(ch)
            if ch == '\\':
                esc = True
            elif ch == '"':
                in_d = False
            i += 1
            continue
        if ch == '\\':
            cur.append(ch)
            esc = True
            i += 1
            continue
        if ch == "'":
            in_s = True
            cur.append(ch)
            i += 1
            continue
        if ch == '"':
            in_d = True
            cur.append(ch)
            i += 1
            continue
        if ch in (';', '\n'):
            flush()
            i += 1
            continue
        if ch in ('&', '|'):
            flush()
            if i + 1 < n and cmd[i + 1] == ch:
                i += 2
            else:
                i += 1
            continue
        if ch in ('(', ')'):
            flush()
            out.append(ch)
            i += 1
            continue
        if ch in ('{', '}') and (not cur or cur[-1].isspace()):
            flush()
            out.append(ch)
            i += 1
            continue
        cur.append(ch)
        i += 1
    flush()
    return out


def rm_rf_outside_lane(cmd: str, cwd: str, lane_root: str, lane: str = 'general') -> bool:
    """Return True if command runs recursive+force rm targeting outside own lane, own lane tmp, or /tmp (propagating cd, pushd/popd, and subshells)."""
    unquoted = _QUOTED_STR_RE.sub(' ', cmd)
    if re.search(r'(?:\$\(|`)', unquoted) and re.search(r'(?:^|[\s/;&|(])rm\b', cmd):
        return True
    segments = _split_shell_segments_with_groups(cmd)
    own_tmp = Path(f'/root/hq/_state/lanes/{lane}/tmp') if lane != 'admin' else None
    seg_cwd = cwd
    dynamic_cd = False
    subshell_stack: list[tuple[str, list[str], bool]] = []
    dir_stack: list[str] = []
    for seg in segments:
        if seg == '(':
            subshell_stack.append((seg_cwd, list(dir_stack), dynamic_cd))
            continue
        if seg == ')':
            if subshell_stack:
                seg_cwd, dir_stack, dynamic_cd = subshell_stack.pop()
            continue
        if seg in ('{', '}'):
            continue
        tokens = safe_split(seg)
        if not tokens:
            continue
        idx = 0
        while idx < len(tokens) and (tokens[idx] in ('sudo', 'env', 'command', 'builtin') or '=' in tokens[idx]):
            idx += 1
        if idx >= len(tokens):
            continue
        verb = tokens[idx]
        if verb == 'cd':
            args_cd = [t for t in tokens[idx + 1:] if t != '--' and not t.startswith('-')]
            if not args_cd:
                seg_cwd = HOME
            else:
                dest = args_cd[0]
                if any(ch in dest for ch in ('$', '`', '*')) or dest == '-':
                    dynamic_cd = True
                else:
                    seg_cwd = canonical(dest, seg_cwd, fold=False)
            continue
        if verb == 'pushd':
            args_pd = [t for t in tokens[idx + 1:] if t != '--' and not t.startswith('-')]
            if not args_pd:
                if dir_stack:
                    prev = dir_stack.pop()
                    dir_stack.append(seg_cwd)
                    seg_cwd = prev
                else:
                    dynamic_cd = True
            else:
                dest = args_pd[0]
                if any(ch in dest for ch in ('$', '`', '*')) or dest == '-' or re.fullmatch(r'[+-]\d+', dest):
                    dynamic_cd = True
                else:
                    dir_stack.append(seg_cwd)
                    seg_cwd = canonical(dest, seg_cwd, fold=False)
            continue
        if verb == 'popd':
            args_pop = [t for t in tokens[idx + 1:] if t != '--' and not t.startswith('-')]
            if args_pop or not dir_stack:
                dynamic_cd = True
            else:
                seg_cwd = dir_stack.pop()
            continue
        if os.path.basename(verb) != 'rm':
            continue
        flags = []
        targets = []
        after_dd = False
        for t in tokens[idx + 1:]:
            if not after_dd and t == '--':
                after_dd = True
                continue
            if not after_dd and t.startswith('-'):
                flags.append(t)
            else:
                targets.append(t)
        has_r = any(f in ('--recursive',) or (f.startswith('-') and not f.startswith('--') and ('r' in f or 'R' in f)) for f in flags)
        has_f = any(f in ('--force',) or (f.startswith('-') and not f.startswith('--') and 'f' in f) for f in flags)
        if not (has_r and has_f):
            continue
        if not targets or dynamic_cd:
            return True
        for t in targets:
            if any(ch in t for ch in ('$', '`', '*')):
                return True
            resolved = canonical(t, seg_cwd, fold=False)
            p = Path(resolved)
            lr = Path(os.path.realpath(lane_root))
            in_own_child = p != lr and p.is_relative_to(lr)
            in_own_tmp_child = own_tmp is not None and p != own_tmp and p.is_relative_to(own_tmp)
            in_tmp_child = p != Path('/tmp') and p.is_relative_to(Path('/tmp'))
            if not (in_own_child or in_own_tmp_child or in_tmp_child):
                return True
    return False


_INTERACTIVE_RO_BINS = {
    'pwd', 'whoami', 'id', 'date', 'uname', 'df', 'du', 'free', 'ls', 'cat',
    'head', 'tail', 'stat', 'wc', 'sha256sum', 'rg', 'grep', 'jq', 'which',
    'readlink', 'realpath', 'find', 'true',
}
_INTERACTIVE_FIND_FORBIDDEN = {'-exec', '-execdir', '-ok', '-okdir', '-delete', '-fls', '-fprint', '-fprint0', '-fprintf'}
_INTERACTIVE_GIT_SAFE_CFG = {'core.fsmonitor=false', 'core.hookspath=/dev/null', 'diff.external=', 'core.pager=cat', 'credential.helper='}


def _has_forbidden_unsandboxed_syntax(cmd: str) -> bool:
    """Reject unquoted pipes, redirects, subshells, substitutions, backgrounding, or malformed quotes."""
    in_s = False
    in_d = False
    esc = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            esc = False
            i += 1
            continue
        if in_s:
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            if ch == '\\':
                esc = True
            elif ch == '"':
                in_d = False
            elif ch == '`' or (ch == '$' and i + 1 < n and cmd[i + 1] == '('):
                return True
            i += 1
            continue
        if ch == '\\':
            esc = True
        elif ch == "'":
            in_s = True
        elif ch == '"':
            in_d = True
        elif ch in '<>`(){}':
            return True
        elif ch == '$' and i + 1 < n and cmd[i + 1] in '({':
            return True
        elif ch == '|' and (i + 1 >= n or cmd[i + 1] != '|'):
            return True
        elif ch == '&' and (i + 1 >= n or cmd[i + 1] != '&'):
            return True
        elif ch == '|' and i + 1 < n and cmd[i + 1] == '|':
            i += 1
        elif ch == '&' and i + 1 < n and cmd[i + 1] == '&':
            i += 1
        i += 1
    return in_s or in_d or esc


def _split_top_level_chains(cmd: str) -> list[str]:
    """Split a syntax-checked command on top-level &&, ||, ;, or newline."""
    out: list[str] = []
    cur: list[str] = []
    in_s = False
    in_d = False
    esc = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            cur.append(ch)
            esc = False
            i += 1
            continue
        if in_s:
            cur.append(ch)
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            cur.append(ch)
            if ch == '\\':
                esc = True
            elif ch == '"':
                in_d = False
            i += 1
            continue
        if ch == '\\':
            cur.append(ch)
            esc = True
            i += 1
            continue
        if ch == "'":
            in_s = True
            cur.append(ch)
            i += 1
            continue
        if ch == '"':
            in_d = True
            cur.append(ch)
            i += 1
            continue
        if ch in (';', '\n'):
            s = ''.join(cur).strip()
            cur.clear()
            if s:
                out.append(s)
            i += 1
            continue
        if ch in ('&', '|') and i + 1 < n and cmd[i + 1] == ch:
            s = ''.join(cur).strip()
            cur.clear()
            if s:
                out.append(s)
            i += 2
            continue
        cur.append(ch)
        i += 1
    s = ''.join(cur).strip()
    if s:
        out.append(s)
    return out


_CURL_RO_NOARG_FLAGS = {
    '-s', '--silent', '-S', '--show-error', '-L', '--location',
    '-i', '--include', '-I', '--head', '-v', '--verbose',
    '-k', '--insecure', '-f', '--fail', '--fail-with-body',
    '-4', '--ipv4', '-6', '--ipv6', '-G', '--get',
    '-N', '--no-buffer', '-g', '--globoff', '--compressed',
    '--http1.1', '--http2', '--no-progress-meter',
    '-V', '--version', '-h', '--help',
}
_CURL_RO_SHORT_CHARS = set('sSLiIvkf46GNgVh')
_CURL_RO_VALUE_FLAGS = {
    '-X', '--request', '-H', '--header', '-A', '--user-agent',
    '-e', '--referer', '-m', '--max-time', '--connect-timeout',
    '--retry', '--retry-delay', '--retry-max-time', '-w', '--write-out',
    '--resolve', '--max-redirs', '--limit-rate', '-r', '--range',
    '-b', '--cookie', '-u', '--user', '--url', '--oauth2-bearer',
    '--json', '-d', '--data', '--data-ascii', '--data-binary',
    '--data-raw', '--data-urlencode', '-F', '--form',
}
_CURL_OUT_PATH_FLAGS = {
    '-o', '--output', '-D', '--dump-header', '-c', '--cookie-jar',
    '--trace', '--trace-ascii', '--output-dir', '--stderr', '--etag-save',
}
_TRUSTED_PYTHON_ROOTS = (
    '/usr/bin',
    '/bin',
    '/usr/local/bin',
    '/root/.local/share/uv/python',
    '/root/.pyenv/versions',
    '/opt',
)
_PIP_FORBIDDEN_GLOBAL_FLAGS = {'--user', '--system', '--break-system-packages'}
_PIP_PATH_FLAGS = {'-t', '--target', '--prefix', '--root', '--src', '--log', '--report', '--cache-dir', '-b', '--build', '--build-dir', '-w', '--wheel-dir', '-d', '--dest'}


def _looks_like_path_value(val: str) -> bool:
    if not val or re.match(r'^https?://', val, re.I):
        return False
    return ('/' in val) or val.startswith(('.', '~'))


def _validate_option_destinations(rest: list[str], safe_dest, *, allow_urls: bool = False) -> tuple[bool, str | None]:
    """Validate EVERY path-like argument in both positional and --flag=val / --flag val forms against safe_dest."""
    j = 0
    while j < len(rest):
        tok = rest[j]
        if tok.startswith('-') and '=' in tok:
            val = tok.split('=', 1)[1]
            # Handle colon-prefixed report destinations such as --cov-report=html:/var/tmp/cov
            candidates = [val]
            if ':' in val and not re.match(r'^https?://', val, re.I):
                candidates.append(val.split(':', 1)[1])
            for cand in candidates:
                if _looks_like_path_value(cand):
                    ok, bad = safe_dest(cand)
                    if not ok:
                        return False, bad
            j += 1
            continue
        if tok.startswith('-') and j + 1 < len(rest) and not rest[j + 1].startswith('-'):
            nxt = rest[j + 1]
            if not (allow_urls and re.match(r'^https?://', nxt, re.I)):
                candidates = [nxt]
                if ':' in nxt and not re.match(r'^https?://', nxt, re.I):
                    candidates.append(nxt.split(':', 1)[1])
                for cand in candidates:
                    if _looks_like_path_value(cand):
                        ok, bad = safe_dest(cand)
                        if not ok:
                            return False, bad
            j += 2
            continue
        if not tok.startswith('-'):
            if not (allow_urls and re.match(r'^https?://', tok, re.I)):
                if _looks_like_path_value(tok):
                    ok, bad = safe_dest(tok)
                    if not ok:
                        return False, bad
        j += 1
    return True, None


def _is_safe_in_lane_venv_exe(exe: str, base: str, seg_cwd: str, safe_write_roots: tuple[str, ...]) -> bool:
    """Allow canonical in-lane virtualenv executables (.venv/bin/{pytest,pip,pip3,python,python3*}) inside safe_write_roots.

    Supports uv/system symlinked .venv/bin/python* executables by validating the parent directory resolves
    strictly inside an in-lane .venv/bin (or venv/bin) and the symlink target resolves to a trusted Python binary.
    """
    is_py = bool(re.fullmatch(r'python3?(?:\.\d+)?', base))
    if not (is_py or base in ('pytest', 'pip', 'pip3')):
        return False
    raw = os.path.expanduser(exe.replace('\\', '/'))
    joined = os.path.join(seg_cwd, raw)
    parent_dir, leaf = os.path.split(joined)
    if not leaf or leaf != base:
        return False
    parent_real = '/' + os.path.realpath(parent_dir).lstrip('/')
    if protected(parent_real) or within(parent_real, SYSTEM_WRITE_ROOTS) or not within_exact(parent_real, safe_write_roots):
        return False
    parts = Path(parent_real).parts
    if len(parts) < 2 or parts[-1] != 'bin' or parts[-2] not in ('.venv', 'venv'):
        return False
    link_path = os.path.join(parent_real, leaf)
    if os.path.islink(link_path):
        target = '/' + os.path.realpath(link_path).lstrip('/')
        if protected(target):
            return False
        if within_exact(target, safe_write_roots):
            return True
        if is_py and re.fullmatch(r'python3?(?:\.\d+)?', os.path.basename(target)) and within_exact(target, _TRUSTED_PYTHON_ROOTS):
            return True
        return False
    return True


def _validate_unsandboxed_interactive_cmd(cmd: str, cwd: str, safe_write_roots: tuple[str, ...]) -> tuple[bool, str | None]:
    """Strictly validate EVERY segment, flag, and destination of an interactive BypassSandbox:true command.

    Returns (allowed, first_outside_target_path_or_None). Never treats safe command binaries like /usr/bin/git
    as write targets; fails closed on arbitrary interpreters/scripts (python3 script.py, bash script.sh, python3 -c ...),
    unrecognized tools, pipes, redirects, subshells, or writes targeting outside safe_write_roots (including option-form
    destinations like --junitxml=/var/tmp/... and pip --user / uv pip --system).
    """
    s = cmd.strip()
    if not s or _has_forbidden_unsandboxed_syntax(s):
        return False, None
    segments = _split_top_level_chains(s)
    if not segments:
        return False, None

    seg_cwd = canonical(cwd, cwd, fold=False)

    def _safe_dest(raw: str) -> tuple[bool, str]:
        p = canonical(raw, seg_cwd, fold=False)
        if protected(p) or within(p, SYSTEM_WRITE_ROOTS) or not within_exact(p, safe_write_roots):
            return False, p
        return True, p

    for seg in segments:
        try:
            tokens = shlex.split(seg, posix=True)
        except ValueError:
            return False, None
        if not tokens:
            continue
        exe = tokens[0]
        base = os.path.basename(exe)

        if base == 'cd' and exe == 'cd':
            args_cd = [t for t in tokens[1:] if t != '--' and not t.startswith('-')]
            if not args_cd:
                seg_cwd = HOME
            else:
                dest = args_cd[0]
                if any(ch in dest for ch in ('$', '`', '*')) or dest == '-':
                    return False, None
                seg_cwd = canonical(dest, seg_cwd, fold=False)
            continue

        # Executable in command position must be a plain name, standard system binary, or canonical in-lane .venv/bin tool.
        std_exe = exe == base or exe in (f'/usr/bin/{base}', f'/bin/{base}', f'/usr/local/bin/{base}')
        in_lane_venv_exe = (not std_exe) and _is_safe_in_lane_venv_exe(exe, base, seg_cwd, safe_write_roots)
        if not (std_exe or in_lane_venv_exe):
            return False, None

        # 1. Pure read-only inspection binaries
        if base in _INTERACTIVE_RO_BINS and std_exe:
            if base == 'rg' and any(t == '--pre' or t.startswith('--pre=') for t in tokens[1:]):
                return False, None
            if base == 'find' and any(t.lower() in _INTERACTIVE_FIND_FORBIDDEN for t in tokens[1:]):
                return False, None
            continue

        # 1b. Clean curl (SPEC §3.5(7)): strict flag allowlist + validated file destinations; ANY unknown flag fails closed!
        if base == 'curl' and std_exe:
            rest = tokens[1:]
            j = 0
            after_ddash = False

            def _check_curl_val_ref(flag_name: str, val: str) -> tuple[bool, str | None]:
                if flag_name == '--url':
                    if not re.match(r'^https?://', val, re.I):
                        return False, None
                    return True, None
                if flag_name in ('-b', '--cookie') and '=' not in val:
                    return _safe_dest(val)
                if val.startswith('@') and len(val) > 1:
                    return _safe_dest(val[1:])
                if flag_name in ('-F', '--form'):
                    for part in val.split(';'):
                        if '=' in part:
                            rhs = part.split('=', 1)[1]
                            if rhs.startswith(('@', '<')) and len(rhs) > 1:
                                ok_f, bad_f = _safe_dest(rhs[1:])
                                if not ok_f:
                                    return False, bad_f
                return True, None

            while j < len(rest):
                a = rest[j]
                if after_ddash:
                    if not re.match(r'^https?://', a, re.I):
                        return False, None
                    j += 1
                    continue
                if a == '--':
                    after_ddash = True
                    j += 1
                    continue
                if not a.startswith('-'):
                    if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', a) and not re.match(r'^https?://', a, re.I):
                        return False, None
                    j += 1
                    continue
                if a in _CURL_RO_NOARG_FLAGS:
                    j += 1
                    continue
                if not a.startswith('--') and len(a) > 2 and all(ch in _CURL_RO_SHORT_CHARS for ch in a[1:]):
                    j += 1
                    continue
                if a in ('-O', '--remote-name', '--remote-name-all'):
                    ok_c, bad_c = _safe_dest(seg_cwd)
                    if not ok_c:
                        return False, bad_c
                    j += 1
                    continue
                if a in ('-T', '--upload-file'):
                    if j + 1 >= len(rest):
                        return False, None
                    ok_u, bad_u = _safe_dest(rest[j + 1])
                    if not ok_u:
                        return False, bad_u
                    j += 2
                    continue
                if a.startswith('--upload-file='):
                    ok_u, bad_u = _safe_dest(a.split('=', 1)[1])
                    if not ok_u:
                        return False, bad_u
                    j += 1
                    continue
                if a in _CURL_OUT_PATH_FLAGS:
                    if j + 1 >= len(rest):
                        return False, None
                    out_target = rest[j + 1]
                    if out_target != '-':
                        ok_o, bad_o = _safe_dest(out_target)
                        if not ok_o:
                            return False, bad_o
                    j += 2
                    continue
                if '=' in a and a.split('=', 1)[0] in _CURL_OUT_PATH_FLAGS:
                    out_target = a.split('=', 1)[1]
                    if out_target != '-':
                        ok_o, bad_o = _safe_dest(out_target)
                        if not ok_o:
                            return False, bad_o
                    j += 1
                    continue
                if a.startswith('-o') and len(a) > 2:
                    out_target = a[2:]
                    if out_target != '-':
                        ok_o, bad_o = _safe_dest(out_target)
                        if not ok_o:
                            return False, bad_o
                    j += 1
                    continue
                if a in _CURL_RO_VALUE_FLAGS:
                    if j + 1 >= len(rest):
                        return False, None
                    ok_v, bad_v = _check_curl_val_ref(a, rest[j + 1])
                    if not ok_v:
                        return False, bad_v
                    j += 2
                    continue
                if '=' in a and a.split('=', 1)[0] in _CURL_RO_VALUE_FLAGS:
                    fl_name, fl_val = a.split('=', 1)
                    ok_v, bad_v = _check_curl_val_ref(fl_name, fl_val)
                    if not ok_v:
                        return False, bad_v
                    j += 1
                    continue
                # Fail closed on ANY unrecognized curl option (e.g., --hsts, --alt-svc, --libcurl, -K, --ssl-keylog, etc.)
                return False, None
            continue

        # 2. Git (supporting both `git` and `/usr/bin/git`, validating repo dir, config flags, and operands)
        if base == 'git' and std_exe:
            i = 1
            repo_dir = seg_cwd
            while i < len(tokens) and tokens[i].startswith('-'):
                tok = tokens[i]
                if tok in ('-C', '--git-dir', '--work-tree') and i + 1 < len(tokens):
                    target = canonical(tokens[i + 1], seg_cwd, fold=False)
                    if tok == '-C':
                        repo_dir = target
                    ok, bad = _safe_dest(target)
                    if not ok:
                        return False, bad
                    i += 2
                    continue
                if tok.startswith(('--git-dir=', '--work-tree=')):
                    val = tok.split('=', 1)[1]
                    ok, bad = _safe_dest(val)
                    if not ok:
                        return False, bad
                    i += 1
                    continue
                if tok in ('--no-optional-locks', '--no-pager', '-P', '--version'):
                    if tok == '--version' and i + 1 == len(tokens):
                        break
                    i += 1
                    continue
                if tok == '-c' and i + 1 < len(tokens):
                    kv = tokens[i + 1].lower()
                    if kv not in _INTERACTIVE_GIT_SAFE_CFG and not kv.startswith(('user.name=', 'user.email=')):
                        return False, None
                    i += 2
                    continue
                return False, None
            if i < len(tokens) and tokens[i] == '--version' and i + 1 == len(tokens):
                continue
            if i >= len(tokens):
                return False, None
            sub = tokens[i]
            rest = tokens[i + 1:]
            ok_repo, bad_repo = _safe_dest(repo_dir)
            if not ok_repo:
                return False, bad_repo
            if sub in ('status', 'diff', 'log', 'show', 'rev-parse', 'ls-files', 'branch'):
                if any(a in ('--ext-diff', '--textconv', '-o', '--output') or a.startswith('--output=') for a in rest):
                    return False, None
                continue
            if sub == 'tag':
                if any(a in ('-d', '--delete', '-f', '--force') for a in rest):
                    return False, None
                continue
            if sub in ('add', 'commit', 'fetch', 'pull'):
                if any(a in ('--upload-pack', '--exec') or a.startswith(('--upload-pack=', '--exec=')) for a in rest):
                    return False, None
                if sub == 'add':
                    j = 0
                    while j < len(rest):
                        a = rest[j]
                        if a == '--':
                            for path_arg in rest[j + 1:]:
                                ok_p, bad_p = _safe_dest(os.path.join(repo_dir, path_arg))
                                if not ok_p:
                                    return False, bad_p
                            break
                        if not a.startswith('-'):
                            ok_p, bad_p = _safe_dest(os.path.join(repo_dir, a))
                            if not ok_p:
                                return False, bad_p
                        j += 1
                elif sub == 'commit':
                    j = 0
                    while j < len(rest):
                        a = rest[j]
                        if a in ('-m', '-am', '-ma', '-F', '--message', '--file', '--author', '--date', '-C', '-c', '--fixup', '--squash') and j + 1 < len(rest):
                            if a in ('-F', '--file'):
                                ok_p, bad_p = _safe_dest(os.path.join(repo_dir, rest[j + 1]))
                                if not ok_p:
                                    return False, bad_p
                            j += 2
                            continue
                        if a.startswith('-'):
                            j += 1
                            continue
                        ok_p, bad_p = _safe_dest(os.path.join(repo_dir, a))
                        if not ok_p:
                            return False, bad_p
                        j += 1
                continue
            return False, None

        # 3. Python version or scoped stdlib/test runners ONLY (NEVER python3 script.py or python3 -c ...)
        if re.fullmatch(r'python3?(?:\.\d+)?', base):
            rest = tokens[1:]
            if rest in (['-V'], ['--version']):
                continue
            if len(rest) >= 2 and rest[0] == '-m' and rest[1] in ('pytest', 'unittest', 'py_compile'):
                ok_c, bad_c = _safe_dest(seg_cwd)
                if not ok_c:
                    return False, bad_c
                ok_args, bad_a = _validate_option_destinations(rest[2:], _safe_dest)
                if not ok_args:
                    return False, bad_a
                continue
            return False, None

        # 4. Scoped in-lane test runners & local package installs (validating positional AND option-form destinations!)
        if base in ('pytest', 'npm', 'npx', 'pnpm', 'pip', 'pip3', 'uv', 'cargo', 'go'):
            ok_c, bad_c = _safe_dest(seg_cwd)
            if not ok_c:
                return False, bad_c
            rest = tokens[1:]
            if base == 'pytest':
                ok_args, bad_a = _validate_option_destinations(rest, _safe_dest)
                if not ok_args:
                    return False, bad_a
                continue
            if base in ('pip', 'pip3') or (base == 'uv' and rest[:1] == ['pip']):
                sub_rest = rest[1:] if base == 'uv' else rest
                if not sub_rest:
                    return False, None
                if sub_rest[0] in ('list', 'show', 'freeze', '--version', '-V'):
                    continue
                if sub_rest[0] == 'install':
                    for a in sub_rest[1:]:
                        if a == '--user':
                            return False, '/root/.local'
                        if a in ('--system', '--break-system-packages'):
                            return False, '/usr/local'
                    j = 1
                    while j < len(sub_rest):
                        a = sub_rest[j]
                        if a in _PIP_PATH_FLAGS and j + 1 < len(sub_rest):
                            ok_a, bad_a = _safe_dest(sub_rest[j + 1])
                            if not ok_a:
                                return False, bad_a
                            j += 2
                            continue
                        if any(a.startswith(f'{fl}=') for fl in _PIP_PATH_FLAGS if fl.startswith('--')):
                            ok_a, bad_a = _safe_dest(a.split('=', 1)[1])
                            if not ok_a:
                                return False, bad_a
                        j += 1
                    ok_args, bad_a = _validate_option_destinations(sub_rest[1:], _safe_dest, allow_urls=True)
                    if not ok_args:
                        return False, bad_a
                    continue
                return False, None
            if base == 'npm' and (rest[:1] in (['test'], ['install'], ['ci']) or rest[:2] == ['run', 'test']):
                ok_args, bad_a = _validate_option_destinations(rest, _safe_dest, allow_urls=True)
                if not ok_args:
                    return False, bad_a
                continue
            if base == 'npx' and rest[:2] == ['vitest', 'run']:
                ok_args, bad_a = _validate_option_destinations(rest[2:], _safe_dest)
                if not ok_args:
                    return False, bad_a
                continue
            if base == 'pnpm' and rest[:1] in (['add'], ['install'], ['test']):
                ok_args, bad_a = _validate_option_destinations(rest, _safe_dest, allow_urls=True)
                if not ok_args:
                    return False, bad_a
                continue
            if base in ('cargo', 'go') and rest[:1] == ['test']:
                ok_args, bad_a = _validate_option_destinations(rest[1:], _safe_dest)
                if not ok_args:
                    return False, bad_a
                continue
            return False, None

        # Everything else (bash script.sh, touch, custom-unknown-tool, wget, etc.) fails closed!
        return False, None

    return True, None


def decide(event: dict) -> dict:
    strict = os.environ.get('HQ_STRICT_SANDBOX') == '1'
    cwd = event.get('cwd') or next(iter(event.get('workspacePaths', [])), None)
    if not cwd or not os.path.isabs(cwd):
        return deny('Absolute workspace location required')

    lane, lane_root = detect_lane(cwd)
    is_admin = lane == 'admin' and os.path.realpath(cwd) == '/root/hq'

    tool = event['toolCall']
    name = tool['name'].lower()
    # Exempt pure structured-output/UI metadata tools so audit verdicts citing vault paths in prose are never falsely denied.
    if name in META_SAFE_TOOLS:
        return {'decision': 'allow'}
    args = list(walk(tool.get('args', {})))
    cmds = [v for k, v in args if k in COMMAND_KEYS and isinstance(v, str)]
    bypass = any(k == 'bypasssandbox' and v not in (False, None, 0, 'false', 'False', '0', '') for k, v in args)
    nested = ' '.join(str(v).lower() for k, v in args if k in ('toolname', 'servername'))
    is_write_file = name in WRITE_FILE_TOOLS and not cmds
    is_read_file = name in READ_FILE_TOOLS and not cmds
    file_call = name in FILE_TOOLS and not cmds
    is_mutating_mcp = (not cmds) and (not file_call) and bool(
        re.search(r'write|edit|patch|install|delete|move|copy|create|replace', name + ' ' + nested)
    )

    words = safe_split(cmds[0]) if len(cmds) == 1 else []
    wrapper = bool(
        name in ('run_command', 'runcommand')
        and words
        and words[0] in WRAPPERS
        and not CHAIN.search(cmds[0])
        and re.fullmatch(r"""[A-Za-z0-9_./ =:"'-]+""", cmds[0])
    )

    paths: list[str] = [] if file_call else [cwd]
    cmd_paths: list[str] = []
    targets: list[str] = []
    for k, v in args:
        if not isinstance(v, str):
            continue
        if k in COMMAND_KEYS:
            tokens = safe_split(v)
            for word in (tokens[1:] if wrapper else tokens):
                item = word.split('=', 1)[-1]
                if item and not item.startswith('-'):
                    paths.append(item)
                    cmd_paths.append(item)
                for tok in PATH_TOKEN.findall(item):
                    paths.append(tok)
                    cmd_paths.append(tok)
            continue
        if k in PATH_KEYS:
            paths.append(v)
            targets.append(v)
        if file_call:
            continue
        if v.startswith(('/', '~/', './', '../', 'file://')) or re.match(r'^[A-Za-z]:[\\/]', v):
            paths.append(v)
            cmd_paths.append(v)
        for tok in PATH_TOKEN.findall(v):
            paths.append(tok)
            cmd_paths.append(tok)

    resolved = [canonical(v, cwd) for v in paths]
    resolved_targets = [canonical(v, cwd) for v in targets]
    resolved_cmd_paths = [canonical(v, cwd) for v in cmd_paths]
    resolved_cs = [canonical(v, cwd, fold=False) for v in paths]
    resolved_targets_cs = [canonical(v, cwd, fold=False) for v in targets]
    resolved_cmd_paths_cs = [canonical(v, cwd, fold=False) for v in cmd_paths]

    # Step 2: HARD vault paths -> DENY in ALL modes (including Admin & leases)
    if any(protected(p) for p in resolved):
        return deny('Protected data path')

    if file_call and not targets:
        return deny('File tool requires an explicit target path')

    # Step 3: Cron persistence -> DENY in lanes/strict; force_ask in Admin Seat
    cron_hit = any(within(p, CRON_PATHS) for p in resolved) or any(CRON_CMD_RE.search(c) for c in cmds)
    if cron_hit:
        if is_admin and not strict:
            return force_ask('Cron persistence requires explicit Admin approval')
        return deny('Cron persistence blocked in non-admin lanes')

    # Step 4: CONTROL enforcement (mutating tools, non-wrapper BypassSandbox, or mutating sandboxed cmds)
    cmd_mutates = any(is_mutating_shell(c) for c in cmds)
    control_mutation = False
    control_targets: list[str] = []
    if is_write_file or is_mutating_mcp:
        control_targets = [p for p in resolved_targets_cs if is_control_path(p, lane, lane_root)]
        control_mutation = bool(control_targets)
    elif cmds:
        if bypass:
            ctrl_hits = [p for p in (resolved_cmd_paths_cs or resolved_cs) if is_control_path(p, lane, lane_root)]
            if ctrl_hits:
                control_targets = ctrl_hits
                control_mutation = True
            elif any(is_control_path(p, lane, lane_root) for p in resolved_cs):
                control_targets = [p for p in resolved_cs if is_control_path(p, lane, lane_root)]
                control_mutation = True
        elif cmd_mutates:
            # Sandboxed (BypassSandbox: false): check per shell segment while propagating `cd` so a read-only
            # `ls /root/.config/git` chained with an in-lane `git commit` is not misclassified as a CONTROL write.
            seg_hits: list[str] = []
            for c in cmds:
                seg_cwd = cwd
                for seg in re.split(r'(?:&&|\|\||[;\n|])+', c):
                    stoks = safe_split(seg)
                    if not stoks:
                        continue
                    if stoks[0] == 'cd' and len(stoks) >= 2 and not stoks[1].startswith('-'):
                        seg_cwd = canonical(stoks[1], seg_cwd, fold=False)
                        continue
                    if not is_mutating_shell(seg):
                        continue
                    spaths: list[str] = [seg_cwd]
                    for word in stoks:
                        item = word.split('=', 1)[-1]
                        if item and not item.startswith('-'):
                            spaths.append(item)
                        for tok in PATH_TOKEN.findall(item):
                            spaths.append(tok)
                    for sp_raw in spaths:
                        cp = canonical(sp_raw, seg_cwd, fold=False)
                        if is_control_path(cp, lane, lane_root):
                            seg_hits.append(cp)
            if seg_hits:
                control_targets = seg_hits
                control_mutation = True

    if control_mutation:
        if valid_admin_lease(control_targets):
            return {'decision': 'auto_approve'}
        if is_admin and not strict:
            return force_ask('HQ control plane modification requires Admin Seat approval')
        return deny('Protected control plane')

    # Disk space check
    disk_heavy = is_write_file or is_mutating_mcp or (
        bool(cmds) and (cmd_mutates or bypass or any(BUILD.search(c) or GLOBAL_VITAL_RE.search(c) or is_git_push(c) for c in cmds))
    )
    low_space = disk_heavy and not enough_space()
    if strict and low_space:
        return deny('Free space below 20 GB')

    # Step 5: Owner-confirmed vital prompts (in BOTH sandboxed & BypassSandbox calls)
    for c in cmds:
        rejoined = ' '.join(safe_split(c))
        if GLOBAL_VITAL_RE.search(c) or GLOBAL_VITAL_RE.search(rejoined) or is_git_push(c):
            if strict or low_space:
                return deny('Privileged, push, or global installation command blocked in strict mode')
            return force_ask('Owner approval required for privileged, push, or global installation command')
        if WIN_INTEROP_RE.search(c):
            if strict:
                return deny('Windows .exe / WSL interop blocked in strict mode')
            return force_ask('Owner approval required for Windows .exe / WSL interop')
        if rm_rf_outside_lane(c, cwd, lane_root, lane):
            if strict:
                return deny('Recursive rm -rf targeting outside own lane blocked in strict mode')
            return force_ask('Owner approval required for rm -rf targeting outside own lane')

    if low_space and any(BUILD.search(c) for c in cmds):
        return force_ask('Build requested with less than 20 GB free')

    # Step 6: File tools
    if file_call:
        grants = live_lane_grants(lane)
        legacy_approved: list[str] = []
        roots = event.get('workspacePaths') or [cwd]
        if len(roots) == 1 and any(Path(roots[0]).is_relative_to(p) for p in PROJECTS):
            try:
                root = project_root(roots[0])
                if Path(cwd).resolve().is_relative_to(root):
                    legacy_approved = approved_folders(root)
            except (ValueError, OSError):
                if strict:
                    return deny('Invalid project grant receipt')

        all_grants = list(dict.fromkeys(grants + legacy_approved))

        def in_approved_grant(raw: str) -> bool:
            target_cs = Path(canonical(raw, cwd, fold=False))
            return any(target_cs == Path(f) or target_cs.is_relative_to(Path(f)) for f in all_grants)

        if is_read_file:
            if all_grants and all(in_approved_grant(v) for v in targets):
                return {'decision': 'auto_approve'}
            return {'decision': 'allow'}

        # Write/edit file tools
        if valid_admin_lease(resolved_targets_cs):
            return {'decision': 'auto_approve'}

        if all_grants and all(in_approved_grant(v) for v in targets):
            return {'decision': 'auto_approve'}

        own_tmp = f'/root/hq/_state/lanes/{lane}/tmp' if lane != 'admin' else '/root/hq/_state'
        in_lane_allowed = (
            lane_root,
            own_tmp,
            '/tmp',
            '/root/.cache/ai-shared',
            *GEMINI_WRITABLE_SUBS,
        )
        if all(within_exact(p, in_lane_allowed) for p in resolved_targets_cs):
            if is_admin and not strict:
                return force_ask('Admin Seat requires explicit approval for file writes')
            return {'decision': 'allow'}

        if strict:
            return deny('Outside-lane file write blocked in strict mode')
        first_target = canonical(targets[0], cwd, fold=False)
        grant_dir = str(Path(first_target).parent)
        return force_ask(
            f'Outside-lane write to {first_target}. Approve once, or grant permanently via: hq-grant add {lane} {grant_dir}'
        )

    # Step 6b: Mutating MCP calls outside CONTROL (must stay inside own lane or approved grants — case-sensitive on Linux!)
    if is_mutating_mcp:
        if valid_admin_lease(resolved_targets_cs or resolved_cs):
            return {'decision': 'auto_approve'}
        if is_admin and not strict:
            return force_ask('Admin Seat requires explicit approval for mutating MCP calls')
        grants = live_lane_grants(lane)
        own_tmp = f'/root/hq/_state/lanes/{lane}/tmp' if lane != 'admin' else '/root/hq/_state'
        safe_mcp_roots = (lane_root, own_tmp, '/tmp', '/root/.cache/ai-shared', *GEMINI_WRITABLE_SUBS, *grants)
        check_paths = resolved_targets_cs or resolved_cs
        outside_mcp = [p for p in check_paths if not within_exact(p, safe_mcp_roots)]
        if outside_mcp:
            if strict:
                return deny('Outside-lane mutating MCP call blocked in strict mode')
            first = outside_mcp[0]
            return force_ask(
                f'Outside-lane mutating MCP call targeting {first}. Approve once or grant via: hq-grant add {lane} {Path(first).parent}'
            )
        return {'decision': 'allow'}

    # Step 7: BypassSandbox: true commands
    if bypass:
        if strict:
            if wrapper or valid_admin_lease(resolved_cs):
                return {'decision': 'auto_approve'}
            return deny('Only the two trusted HQ wrappers may bypass the sandbox')
        if valid_admin_lease(resolved_cs):
            return {'decision': 'auto_approve'}
        if is_admin:
            return force_ask('Admin Seat requires explicit approval for unsandboxed commands')
        if wrapper:
            return {'decision': 'allow'}
        grants = live_lane_grants(lane)
        own_tmp = f'/root/hq/_state/lanes/{lane}/tmp'
        safe_write_roots = (lane_root, own_tmp, '/tmp', '/root/.cache/ai-shared', *grants)
        # Fail-closed structural validation: EVERY segment, flag, and destination must be explicitly validated
        # (never short-circuiting mutating commands/scripts/interpreters before allowlist validation).
        all_valid = True
        first_outside: str | None = None
        for c in cmds:
            ok_cmd, bad_target = _validate_unsandboxed_interactive_cmd(c, cwd, safe_write_roots)
            if not ok_cmd:
                all_valid = False
                if bad_target and first_outside is None:
                    first_outside = bad_target
        if all_valid and cmds:
            return {'decision': 'allow'}
        if first_outside:
            if within(first_outside, SYSTEM_WRITE_ROOTS):
                return force_ask(
                    f'Unsandboxed command targeting protected system path ({first_outside}) requires explicit approval'
                )
            return force_ask(
                f'Unsandboxed command targeting outside {lane} lane ({first_outside}). Approve once or grant via: hq-grant add {lane} {Path(first_outside).parent}'
            )
        # Check non-executable argument paths for helpful hq-grant recommendation when outside lane (never recommending /usr/bin)
        arg_outside: list[str] = []
        for c in cmds:
            for seg in _split_top_level_chains(c):
                stoks = safe_split(seg)
                for tok in stoks[1:]:
                    item = tok.split('=', 1)[-1]
                    if item and not item.startswith('-') and (item.startswith(('/', '~/', './', '../')) or '/' in item):
                        cp = canonical(item, cwd, fold=False)
                        if not within(cp, SYSTEM_WRITE_ROOTS) and not within_exact(cp, safe_write_roots):
                            arg_outside.append(cp)
        if arg_outside:
            first = arg_outside[0]
            return force_ask(
                f'Unsandboxed command targeting outside {lane} lane ({first}). Approve once or grant via: hq-grant add {lane} {Path(first).parent}'
            )
        return force_ask(
            f'Unsandboxed command in {lane} lane requires explicit approval'
        )

    return {'decision': 'allow'}


if __name__ == '__main__':
    try:
        print(json.dumps(decide(json.load(sys.stdin))))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as err:
        print(json.dumps(deny('Invalid hook input or permission configuration: ' + str(err))))
