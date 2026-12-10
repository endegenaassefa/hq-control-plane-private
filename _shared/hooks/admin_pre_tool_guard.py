#!/usr/bin/python3
"""Admin Seat PreToolUse hook (/root/hq only): allow ONLY parse-verified pure read-only operations."""
import json
import os
import re
import shlex
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, '/root/hq/_shared/hooks')
from admin_common import is_admin_seat_event, valid_active_admin_lease
from pre_tool_guard import (
    COMMAND_KEYS,
    PATH_KEYS,
    PATH_TOKEN,
    READ_FILE_TOOLS,
    WRITE_FILE_TOOLS,
    canonical,
    deny,
    force_ask,
    protected,
    safe_split,
    walk,
)

META_SAFE_TOOLS = {'finish', 'update_steps', 'ask_question'}

INTERPRETERS = {
    'python', 'python2', 'python3', 'bash', 'sh', 'zsh', 'dash', 'ksh', 'fish',
    'node', 'nodejs', 'deno', 'bun', 'perl', 'ruby', 'php', 'lua', 'awk', 'gawk', 'mawk',
    'sed', 'env', 'sudo', 'su', 'xargs', 'eval', 'exec', 'nohup', 'timeout', 'setsid', 'strace',
}

PURE_RO_BINARIES = {'rg', 'jq', 'stat', 'sha256sum', 'ls', 'cat', 'head', 'tail'}
PURE_RO_HQ_SCRIPTS = {
    '/root/hq/_shared/bin/verify-hq-setup.sh',
    '/root/hq/_shared/bin/disk-check.sh',
    'verify-hq-setup.sh',
    'disk-check.sh',
}

FIND_FORBIDDEN_FLAGS = {
    '-exec', '-execdir', '-ok', '-okdir', '-delete',
    '-fls', '-fprint', '-fprint0', '-fprintf',
}

GIT_SAFE_CONFIG_KV = {
    'core.fsmonitor=false',
    'core.hookspath=/dev/null',
    'diff.external=',
    'core.pager=cat',
    'credential.helper=',
}

GIT_RO_SUBCOMMANDS = {'status', 'diff', 'log', 'rev-parse', 'show'}


def has_shell_operator(cmd: str) -> bool:
    """Return True if cmd contains any unquoted shell chain/redirect/subshell or double-quoted command substitution."""
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if ch == '\\':
                escaped = True
            elif ch == '"':
                in_double = False
            elif ch == '`' or (ch == '$' and i + 1 < n and cmd[i + 1] == '('):
                return True
            i += 1
            continue
        if ch == '\\':
            escaped = True
        elif ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch in ';&|<>\n\r`(){}':
            return True
        elif ch == '$' and i + 1 < n and cmd[i + 1] in '({':
            return True
        i += 1
    return in_single or in_double or escaped


def is_pure_readonly_git(tokens: list[str]) -> bool:
    i = 1
    no_opt_locks = False
    disabled_fsmonitor = False
    disabled_hooks = False
    disabled_ext_diff = False
    while i < len(tokens) and tokens[i].startswith('-'):
        tok = tokens[i]
        if tok in ('-C', '--git-dir', '--work-tree'):
            i += 2
            continue
        if tok.startswith(('--git-dir=', '--work-tree=')):
            i += 1
            continue
        if tok in ('--no-optional-locks', '--no-pager', '-P', '--bare', '--version'):
            if tok == '--no-optional-locks':
                no_opt_locks = True
            if tok == '--version' and i + 1 == len(tokens):
                return True
            i += 1
            continue
        if tok == '-c' and i + 1 < len(tokens):
            kv = tokens[i + 1].lower()
            if kv not in GIT_SAFE_CONFIG_KV:
                return False
            if kv == 'core.fsmonitor=false':
                disabled_fsmonitor = True
            elif kv == 'core.hookspath=/dev/null':
                disabled_hooks = True
            elif kv == 'diff.external=':
                disabled_ext_diff = True
            i += 2
            continue
        return False

    if i >= len(tokens):
        return False
    # Require repo-configured fsmonitor and hook helpers to be explicitly disabled on approved Admin Git reads.
    if not (disabled_fsmonitor and disabled_hooks):
        return False
    sub = tokens[i]
    rest = tokens[i + 1:]

    if sub in GIT_RO_SUBCOMMANDS:
        # git status/diff can refresh .git/index unless --no-optional-locks is explicitly passed.
        if sub in ('status', 'diff') and not no_opt_locks:
            return False
        if sub in ('diff', 'show') and not (disabled_ext_diff or '--no-ext-diff' in rest):
            return False
        # Require the real CLI --no-textconv flag on diff-producing commands (diff/show/log) so per-driver
        # diff.<driver>.textconv helpers cannot execute; non-diff commands (status/rev-parse/tag) need no flag.
        if sub in ('diff', 'show', 'log') and '--no-textconv' not in rest:
            return False
        for arg in rest:
            if arg in ('--ext-diff', '--textconv', '-o', '--output') or arg.startswith('--output='):
                return False
        return True

    if sub == 'tag':
        # Only pure read-only tag listing (-l / --list), never creating/deleting/verifying with side effects.
        has_list = any(a in ('-l', '--list') for a in rest)
        if not has_list:
            return False
        for arg in rest:
            if arg.startswith('-') and arg not in ('-l', '--list', '-n', '--sort', '--merged', '--no-merged', '--contains') and not arg.startswith(('--sort=', '-n')):
                return False
        return True

    return False


def is_pure_readonly_command(cmd: str) -> bool:
    if not cmd or not cmd.strip():
        return False
    if has_shell_operator(cmd):
        return False
    try:
        tokens = shlex.split(cmd, posix=True)
    except ValueError:
        return False
    if not tokens:
        return False

    exe = tokens[0]
    base = os.path.basename(exe)
    if base in INTERPRETERS or re.fullmatch(r'python\d(?:\.\d+)?', base):
        return False

    if exe in PURE_RO_HQ_SCRIPTS:
        base_script = os.path.basename(exe)
        if base_script == 'disk-check.sh':
            return len(tokens) == 1
        if base_script == 'verify-hq-setup.sh':
            # Only --sandbox-safe is pure read-only; full mutating suite requires explicit approval.
            return tokens[1:] == ['--sandbox-safe']
        return False

    if base == 'git' and exe in ('git', '/usr/bin/git'):
        return is_pure_readonly_git(tokens)

    if base in PURE_RO_BINARIES and exe in (base, f'/usr/bin/{base}', f'/bin/{base}'):
        if base == 'rg':
            for t in tokens[1:]:
                if t == '--pre' or t.startswith('--pre='):
                    return False
        return True

    if base == 'find' and exe in ('find', '/usr/bin/find', '/bin/find'):
        for t in tokens[1:]:
            if t.lower() in FIND_FORBIDDEN_FLAGS:
                return False
        return True

    return False


_STD_EXEC_PREFIXES = ('/usr/bin/', '/bin/', '/usr/local/bin/')


def extract_paths(args: list, cwd: str, is_file_call: bool) -> tuple[list[str], list[str], list[str], bool]:
    """Return (vault_check_paths, explicit_file_targets, command_operand_paths, has_unscoped_segment).

    command_operand_paths omits bare Admin cwd (/root/hq) and standard system executables in command
    position so a narrowed SPEC-derived builder lease auto-approves in-scope commands without widening
    the lease to all of /root/hq. Any command segment with zero resolved path operands, inline code
    execution (-c/-e/--eval), redirection, or command substitution sets has_unscoped_segment=True so
    active leases fail closed rather than approving unknown scope.
    """
    paths: list[str] = [] if is_file_call else [cwd]
    targets: list[str] = []
    cmd_operands: list[str] = []
    has_unscoped_segment = False
    for k, v in args:
        if not isinstance(v, str):
            continue
        if k in COMMAND_KEYS:
            if re.search(r'(?:>>?|<<?|`|\$\()', v):
                has_unscoped_segment = True
            for seg in re.split(r'(?:&&|\|\||[;\n|])+', v):
                if not seg.strip():
                    continue
                stoks = safe_split(seg)
                if not stoks:
                    has_unscoped_segment = True
                    continue
                seg_ops: list[str] = []
                for idx, word in enumerate(stoks):
                    if idx > 0 and word in ('-c', '-e', '--eval'):
                        has_unscoped_segment = True
                    item = word.split('=', 1)[-1]
                    if item and not item.startswith('-'):
                        paths.append(item)
                        if idx == 0 and any(item.startswith(pref) for pref in _STD_EXEC_PREFIXES):
                            pass
                        elif idx > 0 and (('/' in item) or item.startswith(('.', '~')) or os.path.lexists(os.path.join(cwd, item))):
                            seg_ops.append(item)
                    for tok in PATH_TOKEN.findall(item):
                        paths.append(tok)
                        if not (idx == 0 and any(tok.startswith(pref) for pref in _STD_EXEC_PREFIXES)):
                            seg_ops.append(tok)
                if not seg_ops:
                    has_unscoped_segment = True
                cmd_operands.extend(seg_ops)
            continue
        if k in PATH_KEYS:
            paths.append(v)
            targets.append(v)
        if not is_file_call:
            if v.startswith(('/', '~/', './', '../', 'file://')) or re.match(r'^[A-Za-z]:[\\/]', v):
                paths.append(v)
                cmd_operands.append(v)
            for tok in PATH_TOKEN.findall(v):
                paths.append(tok)
                cmd_operands.append(tok)
    return (
        [canonical(p, cwd, fold=False) for p in paths],
        [canonical(t, cwd, fold=False) for t in targets],
        [canonical(c, cwd, fold=False) for c in cmd_operands],
        has_unscoped_segment,
    )


def decide(event: dict) -> dict:
    if not is_admin_seat_event(event):
        return {'decision': 'allow'}

    strict = os.environ.get('HQ_STRICT_SANDBOX') == '1'
    cwd = event.get('cwd') or next(iter(event.get('workspacePaths', [])), '/root/hq')
    tool = event.get('toolCall', {})
    name = str(tool.get('name', '')).lower()
    if name in META_SAFE_TOOLS:
        return {'decision': 'allow'}
    args = list(walk(tool.get('args', {})))
    cmds = [v for k, v in args if k in COMMAND_KEYS and isinstance(v, str)]
    bypass = any(k == 'bypasssandbox' and v not in (False, None, 0, 'false', 'False', '0', '') for k, v in args)

    is_read_file = name in READ_FILE_TOOLS and not cmds
    is_write_file = name in WRITE_FILE_TOOLS and not cmds
    is_file_call = is_read_file or is_write_file
    resolved, resolved_targets, resolved_cmd_operands, has_unscoped_segment = extract_paths(args, cwd, is_file_call)

    # Hard vault paths remain permanently blocked even in Admin Seat or active lease.
    if any(protected(p) for p in resolved):
        return deny('Protected data path')

    if is_read_file or name in META_SAFE_TOOLS:
        return {'decision': 'allow'}

    if is_write_file:
        if resolved_targets and valid_active_admin_lease(resolved_targets):
            return {'decision': 'auto_approve'}
        if strict:
            return deny('Admin Seat file write blocked in strict mode without lease')
        return force_ask('Admin Seat is read-only by default: approve this file write')

    if name in ('run_command', 'runcommand') and len(cmds) == 1:
        # Under a valid builder lease, require verified in-scope targets for EVERY command segment
        # (never auto-approving empty/unparsed/dynamic-eval scope) while SPEC.md, backups/, receipts,
        # and audits remain strictly blocked from mutations.
        if resolved_cmd_operands and not has_unscoped_segment and valid_active_admin_lease(resolved_cmd_operands):
            return {'decision': 'auto_approve'}
        if not bypass and is_pure_readonly_command(cmds[0]):
            return {'decision': 'allow'}
        if strict:
            return deny('Admin Seat command blocked in strict mode without lease')
        return force_ask('Admin Seat requires explicit approval for mutating, unsandboxed, chained, or interpreter commands')

    lease_other = resolved_targets or resolved_cmd_operands
    if lease_other and valid_active_admin_lease(lease_other):
        return {'decision': 'auto_approve'}
    if strict:
        return deny('Admin Seat tool blocked in strict mode without lease')
    return force_ask(f'Admin Seat requires explicit approval for tool {name}')


if __name__ == '__main__':
    try:
        print(json.dumps(decide(json.load(sys.stdin))))
    except Exception as err:
        print(json.dumps(deny(f'Admin Seat PreToolUse error: {err}')))
