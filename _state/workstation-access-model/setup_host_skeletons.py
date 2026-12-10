#!/usr/bin/env python3
"""Create idempotent host skeletons for workstation-access-model (Step 3)."""
import json
import os
import shutil
import stat
from pathlib import Path

HQ = Path("/root/hq")

# 1. Make hq-grant executable
os.chmod(HQ / "_shared/bin/hq-grant", 0o755)

# 2. Create /root/.secrets skeleton (0700)
secrets_root = Path("/root/.secrets")
secrets_root.mkdir(mode=0o700, exist_ok=True)
os.chmod(secrets_root, 0o700)
for lane in ("program-a", "program-b"):
    d = secrets_root / lane
    d.mkdir(mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)

# 3. Create /root/hq/_state/lanes/<lane>/{tmp,grants.json}
lanes_root = HQ / "_state/lanes"
lanes_root.mkdir(mode=0o755, exist_ok=True)
for lane in ("program-a", "program-b", "workbench", "general"):
    ld = lanes_root / lane
    ld.mkdir(mode=0o755, exist_ok=True)
    os.chmod(ld, 0o755)
    td = ld / "tmp"
    td.mkdir(mode=0o700, exist_ok=True)
    os.chmod(td, 0o700)
    gp = ld / "grants.json"
    if not gp.exists():
        gp.write_text(json.dumps({"lane": lane, "grants": []}, indent=2) + "\n", encoding="utf-8")
        os.chmod(gp, 0o644)

# 4. Create /root/hq/_state/workstation and /run mountpoints
ws_dir = HQ / "_state/workstation"
ws_dir.mkdir(mode=0o755, exist_ok=True)
(ws_dir / ".session-snapshots").mkdir(mode=0o700, exist_ok=True)
for rd, mode in ((Path("/run/hq-lane"), 0o755), (Path("/run/hq-admin-build"), 0o700)):
    rd.mkdir(mode=mode, exist_ok=True)
    os.chmod(rd, mode)

# 5. Pre-create /root/.config/git (0700 dir) and absent shell rc files (0600 files)
cfg_git = Path("/root/.config/git")
cfg_git.mkdir(parents=True, exist_ok=True)
os.chmod(cfg_git, 0o700)

for rc in ("/root/.bash_profile", "/root/.bash_login"):
    p = Path(rc)
    if not os.path.lexists(p):
        # Delegate to ~/.profile so real host bash login shells keep .hq_env and PATH intact.
        p.write_text('[ -f "$HOME/.profile" ] && . "$HOME/.profile"\n', encoding="utf-8")
        os.chmod(p, 0o600)

for rc in ("/root/.bashrc", "/root/.profile", "/root/.zshenv", "/root/.zshrc", "/root/.zprofile", "/root/.gitconfig"):
    p = Path(rc)
    if not os.path.lexists(p):
        p.write_text("", encoding="utf-8")
        os.chmod(p, 0o600)

# 6. Prepare /root/.codex_clean: regular AGENTS.md copy, real skills/ dir, pre-trust programs & workbench
codex_dir = Path("/root/.codex_clean")
agents_dst = codex_dir / "AGENTS.md"
master_src = HQ / "_shared/AGENTS.master.md"
if agents_dst.is_symlink():
    agents_dst.unlink()
shutil.copyfile(master_src, agents_dst)
os.chmod(agents_dst, 0o644)

skills_dst = codex_dir / "skills"
if skills_dst.is_symlink():
    skills_dst.unlink()
skills_dst.mkdir(mode=0o755, exist_ok=True)

cfg_toml = codex_dir / "config.toml"
text = cfg_toml.read_text(encoding="utf-8")
for proj in ("/root/hq/programs/program-a", "/root/hq/programs/program-b", "/root/hq/workbench"):
    header = f'[projects."{proj}"]'
    if header not in text:
        text = text.rstrip() + f'\n\n{header}\ntrust_level = "trusted"\n'
cfg_toml.write_text(text, encoding="utf-8")
os.chmod(cfg_toml, 0o600)

print("Host skeletons initialized cleanly.")
