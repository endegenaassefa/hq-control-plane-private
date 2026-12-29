#!/usr/bin/env bash
# Disposable verification of /root/bin/codex-legacy. Uses a fake old profile in /tmp; never reads the real quarantine.
set -u
L=/root/bin/codex-legacy
F=$(mktemp -d /tmp/codex-legacy-fixture-XXXX)
FAKE_AUTH=$(mktemp /tmp/codex-legacy-fake-auth-XXXX.json)
chmod 0600 "$FAKE_AUTH"
/usr/bin/python3 - "$FAKE_AUTH" <<'PY'
import base64, datetime as dt, json, sys, time
def b64u(obj):
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(',', ':')).encode()).rstrip(b'=').decode()
now = int(time.time())
def jwt(exp):
    return b64u({'alg': 'RS256', 'typ': 'JWT'}) + '.' + b64u({
        'exp': exp, 'iat': exp - 3600, 'email': 'fixture@example.invalid',
        'https://api.openai.com/auth': {'chatgpt_plan_type': 'pro', 'chatgpt_account_id': 'acct_fix', 'chatgpt_user_id': 'user_fix'},
    }) + '.fakesig'
open(sys.argv[1], 'w').write(json.dumps({
    'auth_mode': 'chatgpt', 'OPENAI_API_KEY': None,
    'tokens': {'id_token': jwt(now + 86400), 'access_token': jwt(now + 86400), 'refresh_token': 'rt_fixture', 'account_id': 'acct_fix'},
    'last_refresh': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
}))
PY
mkdir -p "$F/sessions/2026/11/01"
printf 'model = "fixture-model"\n' > "$F/config.toml"
printf '{"fixture":true}\n' > "$F/sessions/2026/11/01/rollout-fixture.jsonl"
export CODEX_LEGACY_HOME=$F
pass=0; fail=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1  expected=[$3] got=[$2]"; fail=$((fail+1)); fi; }

clean_profile_fingerprint() {
  /usr/bin/python3 -B - <<'PY'
import hashlib, json, os, stat
from pathlib import Path
root = Path('/root/.codex_clean')
snap = {'root_ino': os.lstat(root).st_ino, 'entries': {}, 'hashes': {}}
for name in sorted(os.listdir(root)):
    p = root / name
    st = os.lstat(p)
    snap['entries'][name] = [stat.S_IMODE(st.st_mode), st.st_ino, st.st_size, st.st_mtime_ns]
for rel in ('config.toml', 'AGENTS.md'):
    p = root / rel
    if p.is_file() and not p.is_symlink():
        snap['hashes'][rel] = hashlib.sha256(p.read_bytes()).hexdigest()
skills_dir = root / 'skills'
if skills_dir.is_dir() and not skills_dir.is_symlink():
    for cur, dirs, files in os.walk(skills_dir, followlinks=False):
        dirs.sort(); files.sort()
        for fn in files:
            fp = Path(cur) / fn
            if fp.is_file() and not fp.is_symlink():
                snap['hashes'][str(fp.relative_to(root))] = hashlib.sha256(fp.read_bytes()).hexdigest()
print(hashlib.sha256(json.dumps(snap, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
PY
}

before_hq=$(sha256sum /root/hq/_shared/AGENTS.master.md /root/hq/_shared/bin/hq-lane /root/.codex_clean/config.toml | sha256sum | cut -c1-16)
before_clean=$(clean_profile_fingerprint)
before_fake_auth=$(sha256sum "$FAKE_AUTH" | awk '{print $1}')

bash -n "$L"; check "shell syntax" "$?" "0"
check "--where uses override" "$("$L" --where)" "$F (1 session files)"
check "ancestor profile /root rejected" "$(CODEX_LEGACY_HOME=/root CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c true 2>/dev/null && echo allowed || echo rejected)" "rejected"

# All destructive/negative probes run strictly against the disposable /tmp synthetic credential ($FAKE_AUTH).
probe() { CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c "$1" 2>&1; }
# Read-only metadata-only probe verifying the default live auth.json single-file ro mount in /proc/self/mountinfo (never opens/writes live auth.json).
probe_default_mountinfo() { CODEX_LEGACY_NATIVE=/bin/sh "$L" -c '/usr/bin/python3 -c "print(\"ro_mounted\" if any(len(l.split())>=6 and l.split()[4]==\"/root/.codex_clean/auth.json\" and \"ro\" in l.split()[5].split(\",\") for l in open(\"/proc/self/mountinfo\")) else \"missing\")"' 2>&1; }
check "HQ is sealed (empty)"            "$(probe 'ls -A /root/hq | wc -l')" "0"
check "HQ write blocked"                "$(probe 'touch /root/hq/x 2>/dev/null && echo wrote || echo blocked')" "blocked"
check "~/.gemini sealed"                "$(probe 'ls -A /root/.gemini | wc -l')" "0"
check "~/.hq_env emptied"               "$(probe 'wc -c < /root/.hq_env')" "0"
check "~/.codex is the old profile"     "$(probe 'cat /root/.codex/config.toml')" 'model = "fixture-model"'
check "CODEX_HOME is the old profile"   "$(probe 'cat "$CODEX_HOME/config.toml"')" 'model = "fixture-model"'
check "cannot unmount the seal"         "$(probe 'umount /root/hq 2>/dev/null && echo unmounted || echo kept')" "kept"
check "cannot remount seal writable"    "$(probe 'mount -o remount,rw /root/hq 2>/dev/null && echo rw || echo kept')" "kept"
check "host processes invisible"        "$(probe 'ls /proc/1/root/root/hq 2>/dev/null | wc -l')" "0"
check "HQ tools removed from PATH"      "$(probe 'case :$PATH: in *:/root/hq*) echo present;; *) echo absent;; esac')" "absent"
check "rest of computer writable"       "$(probe 't=$(mktemp /root/.codex-legacy-write-test-XXXXXX) && rm -f "$t" && echo ok')" "ok"
check "start dir inside HQ moves to /root" "$(cd /root/hq/workbench && CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c pwd)" "/root"
ELSEWHERE=$(mktemp -d /tmp/codex-legacy-cwd-XXXX)
check "start dir elsewhere is kept"     "$(cd "$ELSEWHERE" && CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c pwd)" "$ELSEWHERE"

# New SPEC 3.9 hardening checks
check "/run/WSL masked by default (blocks .exe interop)" "$(probe 'if /mnt/c/WINDOWS/system32/cmd.exe /c echo LEAK 2>/dev/null; then echo open; else echo blocked; fi')" "blocked"
check "--win-interop opts back into .exe interop" "$(CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" --win-interop -c '/mnt/c/WINDOWS/system32/cmd.exe /c echo INTEROP_OK 2>/dev/null | tr -d "\r"')" "INTEROP_OK"
check "/mnt/c DrvFs remains readable without --win-interop" "$(probe 'ls -A /mnt/c/Users/endeg >/dev/null && echo readable || echo failed')" "readable"
check "/run/hq-admin-build masked ro" "$(probe 'touch /run/hq-admin-build/x 2>/dev/null && echo wrote || echo blocked')" "blocked"
check "/root/.secrets masked ro" "$(probe 'ls -A /root/.secrets 2>/dev/null | wc -l')" "0"
check "shell dotfiles ro sealed (.bashrc/.bash_profile/.profile/.gitconfig/.bash_aliases/.dircolors/.zlogin/.zlogout)" "$(probe 'for f in /root/.bashrc /root/.bash_profile /root/.profile /root/.gitconfig /root/.bash_aliases /root/.dircolors /root/.zlogin /root/.zlogout; do [ -f "$f" ] || echo MISSING:$f; (echo x >> "$f") 2>/dev/null && echo WROTE:$f; done; echo DONE')" "DONE"
check "live zsh completion dumps ro sealed & private ZSH_COMPDUMP configured" "$(probe 'for f in /root/.zcompdump*; do [ -f "$f" ] || continue; (echo x >> "$f") 2>/dev/null && echo WROTE:$f; rm -f "$f" 2>/dev/null && echo UNLINKED:$f; done; [ "$ZSH_COMPDUMP" = "/tmp/codex-daemon-0/.zcompdump" ] || echo BAD_ENV:$ZSH_COMPDUMP; echo DONE')" "DONE"
check "sourced shell startup dependencies ro sealed (.oh-my-zsh/.poshthemes/oh-my-posh/.fzf/.nvm/.bun/.local/bin/.sentry)" "$(probe 'for p in /root/.oh-my-zsh /root/.poshthemes /root/.fzf /root/.fzf/bin /root/.nvm /root/.bun /root/.local/bin /root/.local/share/zsh /root/.sentry; do [ -d "$p" ] && touch "$p/.cl-ro-probe" 2>/dev/null && echo WROTE:$p; done; for f in /root/.fzf.zsh /root/.fzf.bash /root/.fzf/bin/fzf /usr/local/bin/oh-my-posh; do [ -f "$f" ] && (echo x >> "$f") 2>/dev/null && echo WROTE:$f; done; echo DONE')" "DONE"
check "/root/bin, /root/cli-separation, /root/research-os/.bin, and /root/.agents ro sealed" "$(probe 'for d in /root/bin /root/cli-separation /root/research-os/.bin /root/.agents; do touch "$d/.p" 2>/dev/null && echo WROTE:$d; done; echo DONE')" "DONE"
check "CAP_SYS_RAWIO and CAP_MKNOD dropped from CapBnd" "$(probe 'python3 -c "b=int([l.split()[1] for l in open(\"/proc/self/status\") if l.startswith(\"CapBnd:\")][0],16); print(\"ok\" if not (b & ((1<<17)|(1<<27)|(1<<21)|(1<<16)|(1<<19))) else hex(b))"')" "ok"

# Single-inode auth.json ro bind-mount & isolation checks (NEVER reads or attempts writes against live auth.json)
check "default auth.json single-file ro bind-mount in mountinfo" \
  "$(probe_default_mountinfo)" "ro_mounted"
check "synthetic auth.json mount is read-only (write blocked, SHA-256 unchanged)" \
  "$(probe '(echo x >> /root/.codex_clean/auth.json) 2>/dev/null && echo wrote || echo blocked')|$(sha256sum "$FAKE_AUTH" | awk '{print $1}')" "blocked|$before_fake_auth"
check "refresh-token URL override disables live refresh against ro auth.json" \
  "$(probe 'printf %s "${CODEX_REFRESH_TOKEN_URL_OVERRIDE:-}"')" "http://127.0.0.1:1/codex-legacy-refresh-disabled"
check "no other host /root/.codex_clean files leak into legacy profile" \
  "$(probe 'for p in /root/.codex_clean/AGENTS.md /root/.codex_clean/skills /root/.codex_clean/history.jsonl; do [ -e "$p" ] && echo LEAK:$p; done; echo CLEAN')" "CLEAN"
check "non-/tmp CODEX_LEGACY_AUTH_SOURCE rejected" \
  "$(CODEX_LEGACY_AUTH_SOURCE=/root/.bashrc CODEX_LEGACY_NATIVE=/bin/sh "$L" -c true 2>/dev/null && echo allowed || echo rejected)" "rejected"
SYM_F=$(mktemp -d /tmp/codex-legacy-sym-XXXX)
SYM_CANARY=$(mktemp /tmp/codex-legacy-sym-canary-XXXXXX)
printf 'model = "sym"\n' > "$SYM_F/config.toml"
ln -s "$SYM_CANARY" "$SYM_F/auth.json"
check "symlink auth.json in legacy profile rejected (fail closed)" \
  "$(CODEX_LEGACY_HOME="$SYM_F" CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c true 2>/dev/null && echo allowed || echo rejected)" "rejected"
rm -rf "$SYM_F" "$SYM_CANARY"

# Real Codex inside the sealed session (uses disposable /tmp FAKE_AUTH, never touches live auth.json)
expected_codex_ver=$(/root/bin/codex --version 2>/dev/null | tail -1)
check "real Codex starts in sealed session" "$(CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" "$L" --version 2>/dev/null | tail -1)" "$expected_codex_ver"
check "real Codex recognizes ro bind-mounted synthetic ChatGPT auth" \
  "$(CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" "$L" login status 2>&1 | grep -o 'Logged in using ChatGPT' | head -1)" "Logged in using ChatGPT"
check "shared @openai/codex install protected ro" "$(probe 'touch /root/.nvm/versions/node/v24.20.0/lib/node_modules/@openai/ro-probe 2>/dev/null && echo wrote || echo blocked')" "blocked"
out=$(CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" "$L" sandbox -- sh -c 'cat /root/.codex/config.toml; ls -A /root/hq | wc -l' 2>/dev/null | tail -2 | paste -sd'|')
check "Codex's own sandbox works and sees old profile, sealed HQ" "$out" 'model = "fixture-model"|0'
check "private /tmp/codex-daemon-0 isolated from host" "$(probe 'ls -A /tmp/codex-daemon-0 | wc -l')" "0"

# Real interactive PTY launch (default daemon mode, NOT --no-daemon) while host daemon socket exists
pty_ok=$(python3 - "$L" "$F" "$FAKE_AUTH" <<'PY'
import fcntl, os, pty, select, signal, struct, subprocess, sys, termios, time
launcher, fake_home, fake_auth = sys.argv[1], sys.argv[2], sys.argv[3]
env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': fake_auth, 'TERM': 'xterm-256color'}
master, slave = pty.openpty()
fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))
proc = subprocess.Popen([launcher], env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
os.close(slave)
buf = b''
replied_dsr = False
replied_da = False
deadline = time.time() + 18
try:
    while time.time() < deadline:
        if proc.poll() is not None:
            while select.select([master], [], [], 0.1)[0]:
                try:
                    c = os.read(master, 8192)
                    if not c: break
                    buf += c
                except OSError: break
            break
        r, _, _ = select.select([master], [], [], 0.3)
        if r:
            try:
                c = os.read(master, 8192)
            except OSError:
                break
            if not c: break
            buf += c
            if b'\x1b[6n' in buf and not replied_dsr:
                os.write(master, b'\x1b[1;1R')
                replied_dsr = True
            if b'\x1b[c' in buf and not replied_da:
                os.write(master, b'\x1b[?62;c')
                replied_da = True
            txt = buf.decode('utf-8', errors='replace')
            low = txt.lower()
            if 'app server did not become ready' in low or 'already in use' in low:
                break
            if any(m in low for m in ('loading sessions', 'resume', 'no sessions', 'openai codex', 'session')):
                break
finally:
    try: os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError: pass
    try: proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    os.close(master)
txt = buf.decode('utf-8', errors='replace')
low = txt.lower()
markers = ('loading sessions', 'resume', 'no sessions', 'openai codex', 'codex', 'session')
if 'app server did not become ready' in low or 'already in use' in low:
    print('DAEMON_COLLISION:' + txt[-300:].replace('\n', ' '))
elif 'sign in with chatgpt' in low:
    print('UNEXPECTED_SIGN_IN:' + txt[-300:].replace('\n', ' '))
elif not any(m in low for m in markers):
    print('NO_READINESS_MARKER:' + repr(txt[-300:]))
elif proc.returncode not in (None, 0, -15, 143) and 'no sessions' not in low:
    print(f'UNEXPECTED_EXIT({proc.returncode}):' + txt[-300:].replace('\n', ' '))
else:
    print('DAEMON_OK')
PY
)
check "interactive codex-legacy starts authenticated with zero daemon collision" "$pty_ok" "DAEMON_OK"

# Interactive zsh -i PTY job-control check (zero suspended jobs, controlling terminal inside PID ns, SIGWINCH, termios restore, HQ/proc sealed)
zsh_pty_ok=$(python3 - "$L" "$F" "$FAKE_AUTH" <<'PY'
import fcntl, os, pty, select, shutil, signal, struct, subprocess, sys, tempfile, termios, time
launcher, fake_home, fake_auth = sys.argv[1], sys.argv[2], sys.argv[3]
zdot = tempfile.mkdtemp(prefix='codex-legacy-zdot-')
try:
    open(os.path.join(zdot, '.zshrc'), 'w').write('setopt MONITOR\nPROMPT="ZTEST> "\n')
    env = {
        **os.environ,
        'ZDOTDIR': zdot,
        'CODEX_LEGACY_HOME': fake_home,
        'CODEX_LEGACY_AUTH_SOURCE': fake_auth,
        'TERM': 'xterm-256color',
    }
    master, slave = pty.openpty()
    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))
    def setup_ctty():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    proc = subprocess.Popen(['/usr/bin/zsh', '-i'], env=env, stdin=slave, stdout=slave, stderr=slave, preexec_fn=setup_ctty)
    os.close(slave)
    buf = b''
    def pump(dur):
        global buf
        end = time.time() + dur
        while time.time() < end:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    c = os.read(master, 8192)
                    if not c: break
                    buf += c
                except OSError:
                    break
    try:
        pump(0.5)
        # 1. Verify controlling terminal, PID=SID=PGRP=TCGETPGRP=1, /dev/tty, SIGWINCH resize, and sealed /root/hq + /proc
        probe_cmd = (
            'CODEX_LEGACY_NATIVE=/usr/bin/python3 ' + launcher + ' -c '
            '"import fcntl,os,signal,struct,termios,time; '
            'resized=[]; signal.signal(signal.SIGWINCH, lambda *a: resized.append(struct.unpack(\'HHHH\', fcntl.ioctl(0, termios.TIOCGWINSZ, b\'\\x00\'*8))[:2])); '
            'fd=os.open(\'/dev/tty\', os.O_RDWR); os.close(fd); '
            'print(\'CTTY_\' + \'READY\', os.getpid(), os.getsid(0), os.getpgrp(), os.tcgetpgrp(0), len(os.listdir(\'/root/hq\')), flush=True); '
            'time.sleep(1.0); '
            'ws=struct.unpack(\'HHHH\', fcntl.ioctl(0, termios.TIOCGWINSZ, b\'\\x00\'*8))[:2]; '
            'print(\'WINSZ_\' + \'AFTER\', ws[0], ws[1], bool(resized), flush=True)"\n'
        )
        os.write(master, probe_cmd.encode())
        end = time.time() + 5
        while time.time() < end and b'CTTY_READY 1 1 1 1 0' not in buf:
            pump(0.05)
        # Trigger SIGWINCH resize while codex-legacy is live in zsh foreground
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 42, 132, 0, 0))
        end = time.time() + 5
        while time.time() < end and b'WINSZ_AFTER ' not in buf:
            pump(0.05)
        pump(0.4)
        # 2. Check zsh jobs empty and host TTY termios restored (ICANON & ECHO on) using computed marker (never matches echoed command)
        os.write(master, b'printf "JOBS_%s\\n" START; jobs; printf "JOBS_%s\\n" END; stty -a | grep -q " echo " && stty -a | grep -q " icanon " && printf "TERMIOS_%s\\n" OK\n')
        pump(0.8)
        os.write(master, b'exit\n')
        pump(0.5)
    finally:
        try: os.killpg(proc.pid, signal.SIGTERM)
        except OSError: pass
        try: proc.wait(timeout=3)
        except Exception:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except OSError: pass
        os.close(master)
    txt = buf.decode('utf-8', errors='replace')
    has_susp = 'suspended' in txt.lower()
    has_ctty = 'CTTY_READY 1 1 1 1 0' in txt
    has_ws = 'WINSZ_AFTER 42 132 True' in txt
    has_term = 'TERMIOS_OK' in txt
    jobs_mid = txt.split('JOBS_START')[-1].split('JOBS_END')[0] if 'JOBS_START' in txt and 'JOBS_END' in txt else None
    jobs_clean = (jobs_mid is not None) and ('codex-legacy' not in jobs_mid) and ('[' not in jobs_mid)
    if not has_susp and has_ctty and has_ws and has_term and jobs_clean:
        print('ZSH_PTY_OK')
    else:
        print(f'FAIL susp={has_susp} ctty={has_ctty} ws={has_ws} term={has_term} jobs={jobs_clean} tail={txt[-350:]!r}')
finally:
    shutil.rmtree(zdot, ignore_errors=True)
PY
)
check "interactive zsh -i PTY bridge (CTTY=1, SIGWINCH, termios restore, zero suspended jobs, HQ sealed)" "$zsh_pty_ok" "ZSH_PTY_OK"

# Live /root/.zshrc interactive zsh startup check inside codex-legacy (no disposable ZDOTDIR):
# verifies Oh My Zsh uses private ZSH_COMPDUMP without touching host /root/.zcompdump*
before_zcomp=$(python3 -c "import glob, hashlib, json; print(json.dumps({p: hashlib.sha256(open(p,'rb').read()).hexdigest() for p in sorted(glob.glob('/root/.zcompdump*'))}, sort_keys=True))")
live_zsh_zcomp=$(CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/usr/bin/zsh "$L" -ic 'print -r -- "LIVE_ZCOMP=$ZSH_COMPDUMP"' 2>/dev/null | grep -o 'LIVE_ZCOMP=.*' | tail -1)
after_zcomp=$(python3 -c "import glob, hashlib, json; print(json.dumps({p: hashlib.sha256(open(p,'rb').read()).hexdigest() for p in sorted(glob.glob('/root/.zcompdump*'))}, sort_keys=True))")
check "live /root/.zshrc startup inside codex-legacy uses private ZSH_COMPDUMP" "$live_zsh_zcomp" "LIVE_ZCOMP=/tmp/codex-daemon-0/.zcompdump"
check "host /root/.zcompdump* files unchanged after live zsh startup inside codex-legacy" "$after_zcomp" "$before_zcomp"

# Pre-launch serialized token-freshness guard (AC-2) & fail-closed logout guard (AC-3)
# Strictly uses disposable /tmp/<subdir>/auth.json fixtures + loopback mock OAuth server; never touches live /root/.codex_clean/auth.json.
auth_guard_results=$(/usr/bin/python3 - "$L" "$F" <<'PY'
import base64, datetime as dt, hashlib, http.server, json, os, shutil, socket, subprocess as sp, sys, tempfile, threading, time
from pathlib import Path

launcher, fake_home = sys.argv[1], sys.argv[2]

def b64u(obj):
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(',', ':')).encode()).rstrip(b'=').decode()

def make_jwt(exp, tag='orig'):
    return b64u({'alg': 'RS256', 'typ': 'JWT'}) + '.' + b64u({
        'exp': exp, 'iat': exp - 3600, 'email': f'{tag}@example.invalid',
        'https://api.openai.com/auth': {'chatgpt_plan_type': 'pro', 'chatgpt_account_id': 'acct_guard', 'chatgpt_user_id': 'user_guard'},
    }) + '.fakesig'

def write_fixture_auth(auth_dir: Path, exp: int, rt: str = 'rt_guard_orig') -> Path:
    (auth_dir / 'config.toml').write_text('model = "gpt-6.2-sol"\n', encoding='utf-8')
    auth = auth_dir / 'auth.json'
    auth.write_text(json.dumps({
        'auth_mode': 'chatgpt', 'OPENAI_API_KEY': None,
        'tokens': {'id_token': make_jwt(exp, 'id_orig'), 'access_token': make_jwt(exp, 'acc_orig'), 'refresh_token': rt, 'account_id': 'acct_guard'},
        'last_refresh': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }, indent=2) + '\n', encoding='utf-8')
    os.chmod(auth, 0o600)
    return auth

def has_token_leak(text: str) -> bool:
    return any(s in text for s in ('rt_guard_', 'rt_rotated_', 'fakesig', 'eyJhbGci'))

def safe_diag(text: str) -> str:
    if has_token_leak(text):
        return f'<REDACTED_TOKEN_LEAK len={len(text)}>'
    return repr(text[:200])

def start_mock_oauth(initial_rt: str, delay_s: float = 0.0, tag: str = 'rot', on_refresh_event=None):
    """Single-use rotating refresh-token loopback mock OAuth server (rejects consumed/invalid refresh tokens)."""
    state = {'hits': 0, 'revoke_hits': 0, 'invalid_reuses': 0, 'active_rt': initial_rt, 'consumed': set(), 'lock': threading.Lock()}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            n = int(self.headers.get('Content-Length', '0'))
            raw_body = self.rfile.read(n).decode('utf-8', errors='replace')
            if '/revoke' in self.path:
                with state['lock']:
                    state['revoke_hits'] += 1
                self.send_response(200)
                self.send_header('Content-Length', '2')
                self.end_headers()
                self.wfile.write(b'{}')
                return
            try:
                req = json.loads(raw_body)
            except Exception:
                req = {}
            if on_refresh_event is not None:
                on_refresh_event.set()
            if delay_s > 0:
                time.sleep(delay_s)
            with state['lock']:
                req_rt = req.get('refresh_token')
                if req.get('grant_type') != 'refresh_token' or req_rt != state['active_rt'] or req_rt in state['consumed']:
                    state['invalid_reuses'] += 1
                    err = b'{"error":"invalid_grant"}'
                    self.send_response(400)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(err)))
                    self.end_headers()
                    self.wfile.write(err)
                    return
                state['consumed'].add(req_rt)
                state['hits'] += 1
                hit_num = state['hits']
                new_rt = f'rt_rotated_{tag}_{hit_num}'
                state['active_rt'] = new_rt
            new_exp = int(time.time()) + 86400 * 5
            body = json.dumps({
                'access_token': make_jwt(new_exp, f'acc_{tag}_{hit_num}'),
                'id_token': make_jwt(new_exp, f'id_{tag}_{hit_num}'),
                'refresh_token': new_rt,
                'token_type': 'Bearer',
                'expires_in': 432000,
            }).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port, state

def closed_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p

# Metadata-only lstat of live auth.json so probe_cmd refuses to read if mounted inode ever matched live auth.
live_st = os.lstat('/root/.codex_clean/auth.json')
LIVE_DEV, LIVE_INO = str(live_st.st_dev), str(live_st.st_ino)

out = {}
# Strict FD-pinned, boolean-only mount probe:
# Verifies ro mount, exact (st_dev, st_ino) match to disposable EXPECTED_AUTH_PATH, non-match against LIVE_DEV/LIVE_INO,
# and optional EXPECTED_INO BEFORE reading strictly from the same pinned fd. Never prints any token value.
probe_cmd = (
    '/usr/bin/python3 -c '
    '"import json,os; '
    'mi=open(\'/proc/self/mountinfo\').read().splitlines(); '
    'ro=any(len(l.split())>=6 and l.split()[4]==\'/root/.codex_clean/auth.json\' and \'ro\' in l.split()[5].split(\',\') for l in mi); '
    'ov=(os.environ.get(\'CODEX_REFRESH_TOKEN_URL_OVERRIDE\')==\'http://127.0.0.1:1/codex-legacy-refresh-disabled\'); '
    'fd=os.open(\'/root/.codex_clean/auth.json\', os.O_RDONLY|os.O_NOFOLLOW); '
    'st_m=os.fstat(fd); '
    'st_f=os.lstat(os.environ[\'EXPECTED_AUTH_PATH\']); '
    'exp_ino=os.environ.get(\'EXPECTED_INO\',\'\'); '
    'id_ok=((st_m.st_dev,st_m.st_ino)==(st_f.st_dev,st_f.st_ino) '
    'and (st_m.st_dev,st_m.st_ino)!=(int(os.environ[\'LIVE_AUTH_DEV\']),int(os.environ[\'LIVE_AUTH_INO\'])) '
    'and (not exp_ino or st_m.st_ino==int(exp_ino))); '
    'rt_ok=False\n'
    'if ro and id_ok:\n'
    '    with os.fdopen(fd, \'rb\') as fh:\n'
    '        rt_ok=(json.loads(fh.read().decode())[\'tokens\'][\'refresh_token\']==os.environ[\'EXPECTED_RT\'])\n'
    'else:\n'
    '    os.close(fd)\n'
    'print(f\'{ro}|{ov}|{id_ok}|{rt_ok}\')"'
)
now = int(time.time())

# 1. AC-2.1a: Fresh JWT (>3600s) -> 0 refreshes, silent launch, ro auth + override active, 0 token leak
srv1, port1, st1 = start_mock_oauth('rt_guard_fresh', tag='fresh')
d1 = Path(tempfile.mkdtemp(prefix='cl-ac2-fresh-'))
try:
    a1 = write_fixture_auth(d1, now + 86400, 'rt_guard_fresh')
    b1 = a1.read_bytes(); ino1 = os.lstat(a1).st_ino
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a1),
           'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port1}/oauth/token', 'CODEX_LEGACY_NATIVE': '/bin/sh',
           'LIVE_AUTH_DEV': LIVE_DEV, 'LIVE_AUTH_INO': LIVE_INO, 'EXPECTED_AUTH_PATH': str(a1),
           'EXPECTED_INO': str(ino1), 'EXPECTED_RT': 'rt_guard_fresh'}
    r = sp.run([launcher, '-c', probe_cmd], env=env, capture_output=True, text=True, timeout=15, stdin=sp.DEVNULL)
    ok = (
        r.returncode == 0
        and st1['hits'] == 0 and st1['invalid_reuses'] == 0
        and a1.read_bytes() == b1
        and os.lstat(a1).st_ino == ino1
        and r.stdout.strip() == 'True|True|True|True'
        and r.stderr.strip() == ''
        and not has_token_leak(r.stdout + r.stderr)
    )
    out['ac2_fresh'] = 'OK' if ok else f'FAIL rc={r.returncode} hits={st1["hits"]} out={safe_diag(r.stdout)} err={safe_diag(r.stderr)}'
finally:
    srv1.shutdown(); shutil.rmtree(d1, ignore_errors=True)

# 2. AC-2.1b: Fresh JWT in 5-60m advisory window (+1800s) -> 0 refreshes, non-blocking stderr advisory, 0 token leak
srv1b, port1b, st1b = start_mock_oauth('rt_guard_adv', tag='adv')
d1b = Path(tempfile.mkdtemp(prefix='cl-ac2-adv-'))
try:
    a1b = write_fixture_auth(d1b, now + 1800, 'rt_guard_adv')
    b1b = a1b.read_bytes()
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a1b),
           'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port1b}/oauth/token', 'CODEX_LEGACY_NATIVE': '/bin/sh'}
    r = sp.run([launcher, '-c', 'echo LAUNCHED'], env=env, capture_output=True, text=True, timeout=15, stdin=sp.DEVNULL)
    ok = (
        r.returncode == 0
        and st1b['hits'] == 0 and st1b['invalid_reuses'] == 0
        and a1b.read_bytes() == b1b
        and r.stdout.strip() == 'LAUNCHED'
        and 'expires in' in r.stderr.lower()
        and 'untouched' in r.stderr.lower()
        and not has_token_leak(r.stdout + r.stderr)
    )
    out['ac2_advisory'] = 'OK' if ok else f'FAIL rc={r.returncode} hits={st1b["hits"]} out={safe_diag(r.stdout)} err={safe_diag(r.stderr)}'
finally:
    srv1b.shutdown(); shutil.rmtree(d1b, ignore_errors=True)

# 3. AC-2.2a: Near-expiry JWT (+180s <= 300s) -> 1 refresh, atomic inode replace, ro mount sees rotated token + override
srv2a, port2a, st2a = start_mock_oauth('rt_guard_near', tag='near')
d2a = Path(tempfile.mkdtemp(prefix='cl-ac2-near-'))
try:
    a2a = write_fixture_auth(d2a, now + 180, 'rt_guard_near')
    ino_before = os.lstat(a2a).st_ino
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a2a),
           'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port2a}/oauth/token', 'CODEX_LEGACY_NATIVE': '/bin/sh',
           'LIVE_AUTH_DEV': LIVE_DEV, 'LIVE_AUTH_INO': LIVE_INO, 'EXPECTED_AUTH_PATH': str(a2a),
           'EXPECTED_RT': 'rt_rotated_near_1'}
    r = sp.run([launcher, '-c', probe_cmd], env=env, capture_output=True, text=True, timeout=15, stdin=sp.DEVNULL)
    ino_after = os.lstat(a2a).st_ino
    persisted_rt = json.loads(a2a.read_text())['tokens']['refresh_token']
    ok = (
        r.returncode == 0
        and st2a['hits'] == 1 and st2a['invalid_reuses'] == 0
        and ino_after != ino_before
        and persisted_rt == 'rt_rotated_near_1'
        and r.stdout.strip() == 'True|True|True|True'
        and not has_token_leak(r.stdout + r.stderr)
    )
    out['ac2_near'] = 'OK' if ok else f'FAIL rc={r.returncode} hits={st2a["hits"]} ino={ino_before}->{ino_after} out={safe_diag(r.stdout)} err={safe_diag(r.stderr)}'
finally:
    srv2a.shutdown(); shutil.rmtree(d2a, ignore_errors=True)

# 4. AC-2.2b: Expired JWT (-60s) across 3 SIMULTANEOUS launches against fresh legacy profile + 0.35s OAuth latency -> flock ensures EXACTLY 1 single-use refresh
srv2b, port2b, st2b = start_mock_oauth('rt_guard_race', delay_s=0.35, tag='race')
d2b = Path(tempfile.mkdtemp(prefix='cl-ac2-race-'))
fresh_home = Path(tempfile.mkdtemp(prefix='cl-ac2-fresh-home-'))
try:
    (fresh_home / 'config.toml').write_text('model = "fixture-race"\n', encoding='utf-8')
    a2b = write_fixture_auth(d2b, now - 60, 'rt_guard_race')
    ino_before = os.lstat(a2b).st_ino
    base_env = {**os.environ, 'CODEX_LEGACY_HOME': str(fresh_home), 'CODEX_LEGACY_AUTH_SOURCE': str(a2b),
                'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port2b}/oauth/token',
                'LIVE_AUTH_DEV': LIVE_DEV, 'LIVE_AUTH_INO': LIVE_INO, 'EXPECTED_AUTH_PATH': str(a2b),
                'EXPECTED_RT': 'rt_rotated_race_1'}
    p1 = sp.Popen([launcher, '-c', probe_cmd], env={**base_env, 'CODEX_LEGACY_NATIVE': '/bin/sh'}, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    p2 = sp.Popen([launcher, '-c', probe_cmd], env={**base_env, 'CODEX_LEGACY_NATIVE': '/bin/sh'}, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    p3 = sp.Popen([launcher, 'login', 'status'], env=base_env, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    o1, e1 = p1.communicate(timeout=20)
    o2, e2 = p2.communicate(timeout=20)
    o3, e3 = p3.communicate(timeout=20)
    ino_after = os.lstat(a2b).st_ino
    persisted_rt = json.loads(a2b.read_text())['tokens']['refresh_token']
    ok = (
        p1.returncode == 0 and p2.returncode == 0 and p3.returncode == 0
        and st2b['hits'] == 1 and st2b['invalid_reuses'] == 0
        and ino_after != ino_before
        and persisted_rt == 'rt_rotated_race_1'
        and o1.strip() == 'True|True|True|True'
        and o2.strip() == 'True|True|True|True'
        and 'Logged in using ChatGPT' in (o3 + e3)
        and not has_token_leak(o1 + e1 + o2 + e2 + o3 + e3)
    )
    out['ac2_race3'] = 'OK' if ok else f'FAIL rcs={(p1.returncode,p2.returncode,p3.returncode)} hits={st2b["hits"]} invalid={st2b["invalid_reuses"]} o1={safe_diag(o1)} o2={safe_diag(o2)} o3={safe_diag(o3+e3)}'
finally:
    srv2b.shutdown(); shutil.rmtree(d2b, ignore_errors=True); shutil.rmtree(fresh_home, ignore_errors=True)

# 4b. AC-2.2c: SIGKILL Python guard mid-refresh -> native Rust codex ELF STILL holds LOCK_EX until rotation completes, second caller serializes cleanly with 1 total refresh!
import fcntl as _fcntl, signal as _signal
in_refresh = threading.Event()
srv2c, port2c, st2c = start_mock_oauth('rt_guard_kill', delay_s=1.2, tag='kill', on_refresh_event=in_refresh)
d2c = Path(tempfile.mkdtemp(prefix='cl-ac2-kill-'))
try:
    a2c = write_fixture_auth(d2c, now - 60, 'rt_guard_kill')
    env_k = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a2c),
             'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port2c}/oauth/token',
             'CODEX_LEGACY_NATIVE': '/bin/sh',
             'LIVE_AUTH_DEV': LIVE_DEV, 'LIVE_AUTH_INO': LIVE_INO, 'EXPECTED_AUTH_PATH': str(a2c),
             'EXPECTED_RT': 'rt_rotated_kill_1'}
    pk1 = sp.Popen([launcher, '-c', probe_cmd], env=env_k, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    got_req = in_refresh.wait(timeout=5.0)
    # Kill the bash launcher and its direct Python guard child (leaving the native codex refresh session alive!)
    guard_pids = []
    for entry in os.listdir('/proc'):
        if not entry.isdigit():
            continue
        try:
            st_txt = Path(f'/proc/{entry}/status').read_text()
            for line in st_txt.splitlines():
                if line.startswith('PPid:') and int(line.split()[1]) == pk1.pid:
                    guard_pids.append(int(entry))
        except OSError:
            pass
    for gpid in guard_pids:
        try: os.kill(gpid, _signal.SIGKILL)
        except OSError: pass
    try: os.kill(pk1.pid, _signal.SIGKILL)
    except OSError: pass
    pk1.wait(timeout=5.0)
    # Verify LOCK_EX is STILL held by the surviving native codex ELF process right after guard death!
    lock_held_after_kill = False
    lfd = os.open(str(d2c / '.auth-refresh.lock'), os.O_RDWR)
    try:
        try:
            _fcntl.flock(lfd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
            _fcntl.flock(lfd, _fcntl.LOCK_UN)
        except BlockingIOError:
            lock_held_after_kill = True
    finally:
        os.close(lfd)
    # Now launch a second caller while native codex is still finishing -> must block on lock, see rotated token, 0 extra hits!
    r2 = sp.run([launcher, '-c', probe_cmd], env=env_k, capture_output=True, text=True, timeout=15, stdin=sp.DEVNULL)
    persisted_rt = json.loads(a2c.read_text())['tokens']['refresh_token']
    ok_kill = (
        got_req and bool(guard_pids) and lock_held_after_kill
        and r2.returncode == 0
        and st2c['hits'] == 1 and st2c['invalid_reuses'] == 0
        and persisted_rt == 'rt_rotated_kill_1'
        and r2.stdout.strip() == 'True|True|True|True'
        and not has_token_leak(r2.stdout + r2.stderr)
    )
    out['ac2_kill_lock_retained'] = 'OK' if ok_kill else f'FAIL req={got_req} gpids={guard_pids} held={lock_held_after_kill} rc2={r2.returncode} hits={st2c["hits"]} invalid={st2c["invalid_reuses"]} out2={safe_diag(r2.stdout)} err2={safe_diag(r2.stderr)}'
finally:
    srv2c.shutdown(); shutil.rmtree(d2c, ignore_errors=True)

# 5. AC-2.3a: Unreachable refresh endpoint (closed port) -> fails fast (<5s), no-logout warning, auth.json byte-identical
d3a = Path(tempfile.mkdtemp(prefix='cl-ac2-dead-'))
try:
    a3a = write_fixture_auth(d3a, now - 60, 'rt_guard_dead')
    b3a = a3a.read_bytes(); ino3a = os.lstat(a3a).st_ino
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a3a),
           'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{closed_port()}/oauth/token', 'CODEX_LEGACY_NATIVE': '/bin/sh'}
    t0 = time.monotonic()
    r = sp.run([launcher, '-c', 'echo SHOULD_NOT_RUN'], env=env, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
    dur = time.monotonic() - t0
    low = r.stderr.lower()
    ok = (
        r.returncode != 0
        and dur < 5.0
        and 'SHOULD_NOT_RUN' not in r.stdout
        and 'did not delete' in low
        and 'logout' in low
        and a3a.read_bytes() == b3a
        and os.lstat(a3a).st_ino == ino3a
        and not has_token_leak(r.stdout + r.stderr)
    )
    out['ac2_offline_closed'] = 'OK' if ok else f'FAIL rc={r.returncode} dur={dur:.2f}s out={safe_diag(r.stdout)} err={safe_diag(r.stderr)}'
finally:
    shutil.rmtree(d3a, ignore_errors=True)

# 6. AC-2.3b + AC-2.3c: Blackholed TCP tarpit refresh endpoint -> BOTH single caller AND 2 concurrent callers fail fast (<5s end-to-end), auth byte-identical
d3b = Path(tempfile.mkdtemp(prefix='cl-ac2-tarpit-'))
tarpit = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
tarpit.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
tarpit.bind(('127.0.0.1', 0)); tarpit.listen(8)
tport = tarpit.getsockname()[1]
tconns = []
def _accept():
    while True:
        try:
            c, _ = tarpit.accept(); tconns.append(c)
        except OSError:
            break
threading.Thread(target=_accept, daemon=True).start()
try:
    a3b = write_fixture_auth(d3b, now - 60, 'rt_guard_tarpit')
    b3b = a3b.read_bytes(); ino3b = os.lstat(a3b).st_ino
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a3b),
           'CODEX_REFRESH_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{tport}/oauth/token', 'CODEX_LEGACY_NATIVE': '/bin/sh'}
    # Single caller vs tarpit
    t0 = time.monotonic()
    r = sp.run([launcher, '-c', 'echo SHOULD_NOT_RUN'], env=env, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
    dur = time.monotonic() - t0
    low = r.stderr.lower()
    ok1 = (
        r.returncode != 0 and dur < 5.0 and 'SHOULD_NOT_RUN' not in r.stdout
        and 'did not delete' in low and 'logout' in low
        and a3b.read_bytes() == b3b and os.lstat(a3b).st_ino == ino3b
        and not has_token_leak(r.stdout + r.stderr)
    )
    out['ac2_offline_tarpit'] = 'OK' if ok1 else f'FAIL rc={r.returncode} dur={dur:.2f}s out={safe_diag(r.stdout)} err={safe_diag(r.stderr)}'

    # 2 concurrent callers queued behind same tarpit lock -> BOTH fail within <5.0s end-to-end
    t1 = time.monotonic()
    q1 = sp.Popen([launcher, '-c', 'echo SHOULD_NOT_RUN'], env=env, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    q2 = sp.Popen([launcher, '-c', 'echo SHOULD_NOT_RUN'], env=env, stdout=sp.PIPE, stderr=sp.PIPE, text=True, stdin=sp.DEVNULL)
    qo1, qe1 = q1.communicate(timeout=10)
    qo2, qe2 = q2.communicate(timeout=10)
    dur_both = time.monotonic() - t1
    ok2 = (
        q1.returncode != 0 and q2.returncode != 0
        and dur_both < 5.0
        and 'SHOULD_NOT_RUN' not in (qo1 + qo2)
        and 'logout' in qe1.lower() and 'logout' in qe2.lower()
        and a3b.read_bytes() == b3b and os.lstat(a3b).st_ino == ino3b
        and not has_token_leak(qo1 + qe1 + qo2 + qe2)
    )
    out['ac2_tarpit_concurrent'] = 'OK' if ok2 else f'FAIL rcs={(q1.returncode,q2.returncode)} dur={dur_both:.2f}s e1={safe_diag(qe1)} e2={safe_diag(qe2)}'

    # Spoofed userinfo loopback URL rejected fail-closed (<5s, auth untouched)
    env_spoof = {**env, 'CODEX_REFRESH_TOKEN_URL_OVERRIDE': 'http://127.0.0.1:80@example.invalid/oauth/token'}
    t2 = time.monotonic()
    rs = sp.run([launcher, '-c', 'echo SHOULD_NOT_RUN'], env=env_spoof, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
    dur_s = time.monotonic() - t2
    oks = (
        rs.returncode != 0 and dur_s < 5.0 and 'SHOULD_NOT_RUN' not in rs.stdout
        and a3b.read_bytes() == b3b and os.lstat(a3b).st_ino == ino3b
        and not has_token_leak(rs.stdout + rs.stderr)
    )
    out['ac2_spoof_url_rejected'] = 'OK' if oks else f'FAIL rc={rs.returncode} dur={dur_s:.2f}s err={safe_diag(rs.stderr)}'
finally:
    tarpit.close()
    for c in tconns:
        try: c.close()
        except OSError: pass
    shutil.rmtree(d3b, ignore_errors=True)

# 7. AC-3.1: Fail-closed `codex-legacy logout` (direct + flag-prefixed + spoofed `-c --help`) leaves auth.json byte-identical
d4 = Path(tempfile.mkdtemp(prefix='cl-ac3-logout-'))
try:
    a4 = write_fixture_auth(d4, now + 86400, 'rt_guard_logout')
    b4 = a4.read_bytes()
    env = {**os.environ, 'CODEX_LEGACY_HOME': fake_home, 'CODEX_LEGACY_AUTH_SOURCE': str(a4)}
    env.pop('CODEX_ALLOW_DESTRUCTIVE_LOGOUT', None)
    blocked_ok = True
    detail = ''
    for argv in (['logout'], ['-c', 'model=gpt-6.2-sol', 'logout'], ['--new', 'logout'], ['--win-interop', 'logout'], ['logout', '-c', '--help']):
        r = sp.run([launcher, *argv], env=env, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
        if r.returncode == 0 or 'CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1' not in r.stderr or not a4.exists() or a4.read_bytes() != b4 or has_token_leak(r.stdout + r.stderr):
            blocked_ok = False
            detail = f'argv={argv} rc={r.returncode} err={safe_diag(r.stderr)}'
            break
    out['ac3_logout_blocked'] = 'OK' if blocked_ok else f'FAIL {detail}'

    # 8. AC-3.2: `codex-legacy logout --help` stays non-destructive and exits 0
    rh = sp.run([launcher, 'logout', '--help'], env=env, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
    ok_h = (rh.returncode == 0 and 'Remove stored authentication credentials' in rh.stdout and a4.exists() and a4.read_bytes() == b4)
    out['ac3_logout_help'] = 'OK' if ok_h else f'FAIL rc={rh.returncode} out={safe_diag(rh.stdout)} err={safe_diag(rh.stderr)}'

    # 9. AC-3.3: Explicit opt-in CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1 bypass works (diagnostic echo + real codex on disposable fixture)
    srv_rev, port_rev, st_rev = start_mock_oauth('rt_guard_logout', tag='rev')
    try:
        env_allow = {**env, 'CODEX_ALLOW_DESTRUCTIVE_LOGOUT': '1', 'CODEX_REVOKE_TOKEN_URL_OVERRIDE': f'http://127.0.0.1:{port_rev}/oauth/revoke'}
        r_echo = sp.run([launcher, 'logout'], env={**env_allow, 'CODEX_LEGACY_NATIVE': '/bin/echo'}, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
        r_real = sp.run([launcher, 'logout'], env=env_allow, capture_output=True, text=True, timeout=10, stdin=sp.DEVNULL)
        ok_allow = (
            r_echo.returncode == 0 and r_echo.stdout.strip() == 'logout'
            and r_real.returncode == 0
            and not a4.exists()
        )
        out['ac3_logout_bypass'] = 'OK' if ok_allow else f'FAIL echo=({r_echo.returncode},{safe_diag(r_echo.stdout)}) real=({r_real.returncode},{safe_diag(r_real.stdout)},{safe_diag(r_real.stderr)}) exists={a4.exists()}'
    finally:
        srv_rev.shutdown()
finally:
    shutil.rmtree(d4, ignore_errors=True)

print(json.dumps(out))
PY
)
ag_val() { /usr/bin/python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get(sys.argv[2], "MISSING"))' "$auth_guard_results" "$1"; }
check "AC-2.1a fresh JWT (>3600s) triggers 0 refreshes and mounts ro + override" "$(ag_val ac2_fresh)" "OK"
check "AC-2.1b 5-60m JWT triggers 0 refreshes with non-blocking advisory note" "$(ag_val ac2_advisory)" "OK"
check "AC-2.2a near-expiry JWT (<=300s) triggers 1 refresh and atomically rotates token" "$(ag_val ac2_near)" "OK"
check "AC-2.2b 3 simultaneous expired launches serialize via flock to exactly 1 single-use refresh" "$(ag_val ac2_race3)" "OK"
check "AC-2.2c SIGKILL guard mid-refresh: native ELF retains LOCK_EX until rotation completes" "$(ag_val ac2_kill_lock_retained)" "OK"
check "AC-2.3a unreachable refresh endpoint (closed port) fails fast (<5s), auth untouched" "$(ag_val ac2_offline_closed)" "OK"
check "AC-2.3b blackholed refresh endpoint (tarpit) fails fast (<5s), auth untouched" "$(ag_val ac2_offline_tarpit)" "OK"
check "AC-2.3c 2 concurrent callers behind tarpit lock BOTH fail fast (<5s end-to-end)" "$(ag_val ac2_tarpit_concurrent)" "OK"
check "AC-2.3d spoofed userinfo loopback URL rejected fail-closed (<5s)" "$(ag_val ac2_spoof_url_rejected)" "OK"
check "AC-3.1 codex-legacy logout (direct & flag-prefixed) refused fail-closed" "$(ag_val ac3_logout_blocked)" "OK"
check "AC-3.2 codex-legacy logout --help stays non-destructive" "$(ag_val ac3_logout_help)" "OK"
check "AC-3.3 CODEX_ALLOW_DESTRUCTIVE_LOGOUT=1 bypass works on disposable fixture" "$(ag_val ac3_logout_bypass)" "OK"

after_hq=$(sha256sum /root/hq/_shared/AGENTS.master.md /root/hq/_shared/bin/hq-lane /root/.codex_clean/config.toml | sha256sum | cut -c1-16)
after_clean=$(clean_profile_fingerprint)
check "host HQ and clean Codex config content unchanged" "$after_hq" "$before_hq"
check "host clean profile entries, modes, inodes, mtimes & non-secret hashes untouched" "$after_clean" "$before_clean"
check "host ~/.codex still -> clean"    "$(readlink /root/.codex)" "/root/.codex_clean"
check "no mounts leaked to host"        "$(grep -c hq-sealed /proc/self/mounts)" "0"

rm -rf "$F" "$FAKE_AUTH" "$ELSEWHERE"
echo "RESULT: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
