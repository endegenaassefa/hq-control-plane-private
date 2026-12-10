#!/usr/bin/env python3
"""Non-mutating agy 1.5.25 settings.json & sandbox verification probe."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

settings_path = Path("/root/.gemini/antigravity-cli/settings.json")
before_sha = hashlib.sha256(settings_path.read_bytes()).hexdigest()
s = json.loads(settings_path.read_text())
perms = json.loads(json.dumps(s["permissions"]))
perms["allow"] = [
    r for r in perms["allow"] if not r.startswith("write_file(/root/hq/")
] + [
    "read_file(/root/Downloads)",
    "read_file(/root/.config)",
    "write_file(/tmp)",
]
perms["deny"] = list(
    dict.fromkeys(
        perms["deny"]
        + [
            "read_file(/root/.config/antigravity)",
            "read_file(/root/.config/gh)",
            "read_file(/root/.config/mozilla)",
            "read_file(/root/.config/google-chrome-for-testing)",
            "read_file(/root/.gemini/antigravity-cli/antigravity-oauth-token)",
            "write_file(/root/.gemini/antigravity-cli/antigravity-oauth-token)",
        ]
    )
)

with tempfile.TemporaryDirectory(prefix="agy1525-probe-") as d:
    ws = Path(d)
    subprocess.run(["git", "-C", d, "init", "-q"], check=True)
    perms["allow"].append(f"write_file({d})")
    cfg = json.dumps(
        {
            "permissions": perms,
            "enableTerminalSandbox": True,
            "allowNonWorkspaceAccess": True,
        }
    )
    probe_py = ws / "check_ns.py"
    probe_py.write_text(
        "import json, os\n"
        "cfg = {k: os.listdir('/root/.config/' + k) for k in ('git', 'antigravity', 'gh', 'mozilla') if os.path.isdir('/root/.config/' + k)}\n"
        "hq_ro = False\n"
        "try:\n"
        "    open('/root/hq/.probe_ro', 'w').close()\n"
        "except OSError:\n"
        "    hq_ro = True\n"
        "print(json.dumps({'cfg': cfg, 'hq_ro': hq_ro, 'pids': len([p for p in os.listdir('/proc') if p.isdigit()])}))\n"
    )
    ns_script = ws / "enter_ns.sh"
    ns_script.write_text(
        "#!/bin/bash\nset -euo pipefail\n"
        "mount --bind /root/hq /root/hq && mount -o remount,ro,bind /root/hq\n"
        "mkdir -p /root/.gemini/antigravity-cli/bin /root/.gemini/antigravity-cli/daemon /root/.gemini/antigravity-cli/persistent_terminals\n"
        "seed=$(mktemp -d /tmp/agy-bin-seed-XXXXXX)\n"
        "cp -a /root/.gemini/antigravity-cli/bin/. \"$seed/\" 2>/dev/null || true\n"
        "mount -t tmpfs -o size=16m,mode=0700 agy-bin /root/.gemini/antigravity-cli/bin\n"
        "cp -a \"$seed/.\" /root/.gemini/antigravity-cli/bin/ 2>/dev/null || true\n"
        "rm -rf \"$seed\"\n"
        "mount -t tmpfs -o size=16m,mode=0700 agy-dmn /root/.gemini/antigravity-cli/daemon\n"
        "mount -t tmpfs -o size=16m,mode=0700 agy-pt /root/.gemini/antigravity-cli/persistent_terminals\n"
        "exec setpriv --bounding-set -sys_admin,-sys_module,-sys_ptrace,-sys_rawio,-mknod --inh-caps -all -- "
        "/root/research-os/.bin/agy --sandbox --mode auto --add-dir \"$1\" --model gemini-4-hydrogen --effort low "
        "--output-format json --print-timeout 60s --settings \"$2\" -p \"$3\"\n"
    )
    ns_script.chmod(0o700)
    prompt = "Use run_command once without BypassSandbox to run: python3 check_ns.py. Print the exact JSON line and call no other tools."
    r = subprocess.run(
        [
            "unshare",
            "--mount",
            "--propagation",
            "private",
            "--pid",
            "--fork",
            "--mount-proc",
            "--",
            str(ns_script),
            d,
            cfg,
            prompt,
        ],
        cwd=d,
        capture_output=True,
        text=True,
        timeout=85,
    )
    ok = r.returncode == 0
    print("RC:", r.returncode)
    if r.stdout.strip():
        try:
            j = json.loads(r.stdout)
            print("STATUS:", j.get("status"), "DENIED:", j.get("denied_actions"))
            resp = j.get("response", "")
            print("RESP:", resp[:500])
            if j.get("status") != "SUCCESS" or j.get("denied_actions"):
                ok = False
            else:
                s_i, e_i = resp.find("{"), resp.rfind("}")
                parsed = json.loads(resp[s_i:e_i + 1]) if s_i != -1 and e_i > s_i else {}
                cfg = parsed.get("cfg", {})
                if not (parsed.get("hq_ro") is True and parsed.get("pids", 99) <= 8 and cfg.get("antigravity", ["x"]) == [] and cfg.get("gh", ["x"]) == [] and cfg.get("mozilla", ["x"]) == []):
                    print("PROBE_ASSERTION_FAILED:", parsed)
                    ok = False
        except Exception:
            print("RAW_OUT:", r.stdout[-600:])
            ok = False
    else:
        ok = False
    if r.stderr.strip():
        print("STDERR:", r.stderr[-400:])

after_sha = hashlib.sha256(settings_path.read_bytes()).hexdigest()
unchanged = before_sha == after_sha
print("SETTINGS_UNCHANGED:", unchanged)
if not (ok and unchanged):
    raise SystemExit(1)
