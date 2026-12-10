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
check "start dir elsewhere is kept"     "$(cd /root/semester-assistant && CODEX_LEGACY_AUTH_SOURCE="$FAKE_AUTH" CODEX_LEGACY_NATIVE=/bin/sh "$L" -c pwd)" "/root/semester-assistant"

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

after_hq=$(sha256sum /root/hq/_shared/AGENTS.master.md /root/hq/_shared/bin/hq-lane /root/.codex_clean/config.toml | sha256sum | cut -c1-16)
after_clean=$(clean_profile_fingerprint)
check "host HQ and clean Codex config content unchanged" "$after_hq" "$before_hq"
check "host clean profile entries, modes, inodes, mtimes & non-secret hashes untouched" "$after_clean" "$before_clean"
check "host ~/.codex still -> clean"    "$(readlink /root/.codex)" "/root/.codex_clean"
check "no mounts leaked to host"        "$(grep -c hq-sealed /proc/self/mounts)" "0"

rm -rf "$F" "$FAKE_AUTH"
echo "RESULT: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
