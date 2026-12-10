#!/usr/bin/env python3
"""Create verified SHA-256 host backups before modifying external workstation touchpoints."""
import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--force', action='store_true', help='Explicitly overwrite existing pre-task backup files and manifest (off by default to protect rollback checkpoints)')
args = parser.parse_args()

BACKUP_DIR = Path("/root/hq/_state/workstation-access-model/backups")
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
os.chmod(BACKUP_DIR, 0o700)

MANIFEST_PATH = BACKUP_DIR / "manifest.json"
if MANIFEST_PATH.exists() and not args.force:
    print(f"Refusing to overwrite existing pre-task backup manifest: {MANIFEST_PATH} (pass --force only if intentionally replacing rollback evidence)", file=sys.stderr)
    sys.exit(2)

TARGETS = [
    "/root/.gemini/antigravity-cli/settings.json",
    "/root/.gemini/config/hooks.json",
    "/root/.gemini/config/mcp_config.json",
    "/root/.codex_clean/config.toml",
    "/root/.hq_env",
    "/root/bin/codex-legacy",
]

existing_baks = [BACKUP_DIR / (raw.lstrip("/").replace("/", "__") + ".bak") for raw in TARGETS if (BACKUP_DIR / (raw.lstrip("/").replace("/", "__") + ".bak")).exists()]
if existing_baks and not args.force:
    print(f"Refusing to overwrite existing pre-task backup file(s): {[str(p) for p in existing_baks]} (pass --force to override)", file=sys.stderr)
    sys.exit(2)

prior_symlinks = {}
if MANIFEST_PATH.is_file():
    try:
        prev = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if isinstance(prev.get("prior_codex_symlinks"), dict):
            prior_symlinks = dict(prev["prior_codex_symlinks"])
    except Exception:
        pass
for sym_p in ("/root/.codex_clean/AGENTS.md", "/root/.codex_clean/skills"):
    if sym_p not in prior_symlinks and os.path.islink(sym_p):
        prior_symlinks[sym_p] = os.readlink(sym_p)

manifest = {}
for raw in TARGETS:
    src = Path(raw)
    if not src.exists():
        manifest[raw] = {"exists": False}
        continue
    name = raw.lstrip("/").replace("/", "__") + ".bak"
    dst = BACKUP_DIR / name
    shutil.copy2(src, dst)
    os.chmod(dst, 0o600)
    data = dst.read_bytes()
    st = src.stat()
    manifest[raw] = {
        "exists": True,
        "backup": str(dst),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "mode": oct(stat.S_IMODE(st.st_mode)),
    }

DOTFILES = [
    "/root/.bashrc",
    "/root/.bash_profile",
    "/root/.bash_login",
    "/root/.profile",
    "/root/.zshenv",
    "/root/.zshrc",
    "/root/.zprofile",
    "/root/.gitconfig",
    "/root/.config/git",
]
dotfile_state = {}
for raw in DOTFILES:
    p = Path(raw)
    dotfile_state[raw] = {
        "exists": os.path.lexists(p),
        "is_dir": p.is_dir(),
        "is_symlink": p.is_symlink(),
    }

out = {"backups": manifest, "dotfiles_before": dotfile_state}
if prior_symlinks:
    out["prior_codex_symlinks"] = prior_symlinks
MANIFEST_PATH.write_text(json.dumps(out, indent=2) + "\n")
os.chmod(MANIFEST_PATH, 0o600)
print(json.dumps(out, indent=2))
