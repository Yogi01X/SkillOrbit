"""Atomic timestamped backup and SHA-256 verified rollback."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .scanner import real_path, sha256_file


def _backup_root(home: Path) -> Path:
    return real_path(home) / ".agents" / "backups"


def create_backup(home: Path, paths: list[Path], reason: str) -> Path:
    """Copy existing files/directories into a timestamped backup with SHA-256 manifest."""
    resolved_home = real_path(home)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = _backup_root(resolved_home) / f"skillorbit-{ts}"
    suffix = 1
    while backup_dir.exists():
        backup_dir = _backup_root(resolved_home) / f"skillorbit-{ts}-{suffix}"
        suffix += 1
    backup_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for p in paths:
        if not p.exists():
            continue
        try:
            rel = real_path(p).relative_to(resolved_home)
        except ValueError:
            rel = Path(p.name)
        dst = backup_dir / "files" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if p.is_dir():
            shutil.copytree(p, dst, dirs_exist_ok=True)
            file_hashes = {}
            for child in sorted(p.rglob("*")):
                if child.is_file():
                    crel = child.relative_to(p).as_posix()
                    file_hashes[crel] = sha256_file(child)
            entries.append(
                {
                    "type": "dir",
                    "original_path": str(p),
                    "backup_path": str(dst),
                    "files": file_hashes,
                }
            )
        else:
            shutil.copy2(p, dst)
            entries.append(
                {
                    "type": "file",
                    "original_path": str(p),
                    "backup_path": str(dst),
                    "sha256": sha256_file(p),
                }
            )

    manifest = {
        "created_at": datetime.now().isoformat(),
        "reason": reason,
        "home": str(resolved_home),
        "entries": entries,
    }
    (backup_dir / "backup_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return backup_dir


def rollback_backup(backup_dir: Path, dry_run: bool = True) -> dict[str, Any]:
    """Restore backed-up files/directories after verifying backup SHA-256 hashes."""
    manifest_path = backup_dir / "backup_manifest.json"
    if not manifest_path.is_file():
        return {"ok": False, "error": f"backup_manifest.json not found in {backup_dir}"}

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "error": f"Failed to parse backup_manifest.json: {exc}"}

    restored: list[str] = []
    errors: list[str] = []

    for entry in manifest.get("entries", []):
        bp = Path(entry["backup_path"])
        if not bp.exists():
            errors.append(f"Missing backup item: {bp}")
            continue
        if entry["type"] == "file":
            actual = sha256_file(bp)
            if actual != entry["sha256"]:
                errors.append(f"SHA-256 mismatch for {bp}")
        elif entry["type"] == "dir":
            for rel, expected in entry.get("files", {}).items():
                cf = bp / rel
                if not cf.is_file() or sha256_file(cf) != expected:
                    errors.append(f"SHA-256 mismatch for {cf}")

    if errors:
        return {"ok": False, "dry_run": dry_run, "errors": errors, "restored": []}

    removed_created: list[str] = []
    if not dry_run:
        for created in manifest.get("created_paths", []):
            cp = Path(created)
            if cp.is_dir():
                shutil.rmtree(cp)
                removed_created.append(str(cp))
            elif cp.is_file():
                cp.unlink()
                removed_created.append(str(cp))

        for moved in manifest.get("moved_to", []):
            mp = Path(moved)
            if mp.is_dir():
                shutil.rmtree(mp)
            elif mp.is_file():
                mp.unlink()

        for entry in manifest.get("entries", []):
            src = Path(entry["backup_path"])
            dst = Path(entry["original_path"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            if entry["type"] == "dir":
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            restored.append(str(dst))
    else:
        restored = [entry["original_path"] for entry in manifest.get("entries", [])]

    return {
        "ok": True,
        "dry_run": dry_run,
        "backup_dir": str(backup_dir),
        "restored": restored,
        "removed_created": removed_created,
    }
