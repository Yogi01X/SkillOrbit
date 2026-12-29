"""Atomic timestamped backup and SHA-256 verified rollback."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .scanner import real_path, sha256_file


def _backup_root(home: Path) -> Path:
    return real_path(home) / ".agents" / "backups"


def directory_snapshot(root: Path) -> dict[str, Any]:
    """Capture a complete content snapshot (files + symlinks + subdirs) of a directory."""
    files: dict[str, str] = {}
    symlinks: dict[str, str] = {}
    dirs: list[str] = []
    for child in sorted(root.rglob("*")):
        rel = child.relative_to(root).as_posix()
        if child.is_symlink():
            symlinks[rel] = os.readlink(child)
        elif child.is_dir():
            dirs.append(rel)
        elif child.is_file():
            files[rel] = sha256_file(child)
    return {"files": files, "symlinks": symlinks, "dirs": dirs}


def _resolve_no_escape(path: Path) -> Path:
    """Resolve symlinks and '..' segments on existing ancestors to prevent path escapes."""
    return Path(os.path.realpath(path))


def _is_strict_subpath(path: Path, root: Path) -> bool:
    """Return True iff resolved path lies strictly inside resolved root."""
    rp = _resolve_no_escape(path)
    rr = _resolve_no_escape(root)
    if rp == rr:
        return False
    try:
        rp.relative_to(rr)
        return True
    except ValueError:
        return False


def _allowed_target_roots(resolved_home: Path) -> list[Path]:
    return [
        resolved_home / ".agents" / "skills",
        resolved_home / ".agents" / "skill-library",
        resolved_home / ".codex" / "skills",
        resolved_home / ".claude" / "skills",
        resolved_home / ".gemini" / "skills",
        resolved_home / ".gemini" / "config" / "skills",
    ]


def _is_allowed_workspace_target(path: Path, resolved_ws: Path) -> bool:
    rp = _resolve_no_escape(path)
    if not _is_strict_subpath(rp, resolved_ws):
        return False
    rel_parts = rp.relative_to(_resolve_no_escape(resolved_ws)).parts
    if any(part.lower() == ".git" for part in rel_parts):
        return False
    return True


def _is_allowed_workspace_parent_dir(path: Path, resolved_ws: Path) -> bool:
    return _is_allowed_workspace_target(path, resolved_ws)


def _is_allowed_target(path: Path, resolved_home: Path) -> bool:
    return any(_is_strict_subpath(path, root) for root in _allowed_target_roots(resolved_home))


def _is_allowed_parent_dir(path: Path, resolved_home: Path) -> bool:
    lib_root = _resolve_no_escape(resolved_home / ".agents" / "skill-library")
    rp = _resolve_no_escape(path)
    return rp == lib_root or _is_strict_subpath(rp, lib_root)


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
            snap = directory_snapshot(p)
            entries.append(
                {
                    "type": "dir",
                    "original_path": str(p),
                    "backup_path": str(dst),
                    "files": snap["files"],
                    "snapshot": snap,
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
        "schema_version": 2,
        "created_at": datetime.now().isoformat(),
        "reason": reason,
        "home": str(resolved_home),
        "entries": entries,
    }
    (backup_dir / "backup_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return backup_dir


def rollback_backup(backup_dir: Path, dry_run: bool = True) -> dict[str, Any]:
    """Restore backed-up files/directories after validating paths, hashes, and post-op edits."""
    resolved_backup_dir = real_path(backup_dir)
    manifest_path = resolved_backup_dir / "backup_manifest.json"
    if not manifest_path.is_file():
        return {"ok": False, "error": f"backup_manifest.json not found in {backup_dir}"}

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "error": f"Failed to parse backup_manifest.json: {exc}"}

    errors: list[str] = []
    conflicts: list[dict[str, Any]] = []
    would_delete: list[str] = []
    would_restore: list[str] = []
    would_overwrite: list[str] = []

    raw_home = manifest.get("home")
    if not raw_home or not isinstance(raw_home, str):
        return {
            "ok": False,
            "dry_run": dry_run,
            "backup_dir": str(backup_dir),
            "errors": ["Manifest missing valid 'home' path."],
            "conflicts": [],
            "would_delete": [],
            "would_restore": [],
            "would_overwrite": [],
            "restored": [],
            "removed_created": [],
        }

    resolved_home = _resolve_no_escape(Path(raw_home))
    backup_files_root = resolved_backup_dir / "files"
    scope = manifest.get("scope", "home")
    resolved_ws: Path | None = None
    if scope == "workspace":
        raw_ws = manifest.get("workspace")
        if not raw_ws or not isinstance(raw_ws, str):
            return {
                "ok": False,
                "dry_run": dry_run,
                "backup_dir": str(backup_dir),
                "errors": ["Workspace manifest missing valid 'workspace' path."],
                "conflicts": [],
                "would_delete": [],
                "would_restore": [],
                "would_overwrite": [],
                "restored": [],
                "removed_created": [],
            }
        resolved_ws = _resolve_no_escape(Path(raw_ws))

    def _target_ok(p: Path) -> bool:
        if scope == "workspace" and resolved_ws is not None:
            return _is_allowed_workspace_target(p, resolved_ws)
        return _is_allowed_target(p, resolved_home)

    def _parent_ok(p: Path) -> bool:
        if scope == "workspace" and resolved_ws is not None:
            return _is_allowed_workspace_parent_dir(p, resolved_ws)
        return _is_allowed_parent_dir(p, resolved_home)

    entries = manifest.get("entries", [])
    created_paths = manifest.get("created_paths", [])
    created_files: dict[str, str] = manifest.get("created_files") or {}
    created_parent_dirs = manifest.get("created_parent_dirs", [])
    modified_files: dict[str, str] = manifest.get("modified_files") or {}
    moved_items = manifest.get("moved_items")
    moved_to = manifest.get("moved_to", [])

    # 1. Strict path-boundary validation for every manifest path
    for entry in entries:
        orig_p = Path(entry.get("original_path", ""))
        bp = Path(entry.get("backup_path", ""))
        if not entry.get("original_path") or not _target_ok(orig_p):
            errors.append(f"Out-of-bounds original_path in manifest: {orig_p}")
        if not entry.get("backup_path") or not _is_strict_subpath(bp, backup_files_root):
            errors.append(f"Out-of-bounds backup_path in manifest: {bp}")

    for cp_str in created_paths:
        if not _target_ok(Path(cp_str)):
            errors.append(f"Out-of-bounds created_path in manifest: {cp_str}")

    for cf_str in created_files:
        if not _target_ok(Path(cf_str)):
            errors.append(f"Out-of-bounds created_file in manifest: {cf_str}")

    for mf_str in modified_files:
        if not _target_ok(Path(mf_str)):
            errors.append(f"Out-of-bounds modified_file in manifest: {mf_str}")

    for pd_str in created_parent_dirs:
        if not _parent_ok(Path(pd_str)):
            errors.append(f"Out-of-bounds created_parent_dir in manifest: {pd_str}")

    if moved_items is not None:
        for item in moved_items:
            mp_str = item.get("moved_to", "")
            if not mp_str or not _target_ok(Path(mp_str)):
                errors.append(f"Out-of-bounds moved_items.moved_to in manifest: {mp_str}")
    else:
        for mp_str in moved_to:
            if not _target_ok(Path(mp_str)):
                errors.append(f"Out-of-bounds moved_to in manifest: {mp_str}")

    if errors:
        return {
            "ok": False,
            "dry_run": dry_run,
            "backup_dir": str(backup_dir),
            "errors": errors,
            "conflicts": conflicts,
            "would_delete": would_delete,
            "would_restore": would_restore,
            "would_overwrite": would_overwrite,
            "restored": [],
            "removed_created": [],
        }

    # 2. Verify backup SHA-256 integrity
    for entry in entries:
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
        return {
            "ok": False,
            "dry_run": dry_run,
            "backup_dir": str(backup_dir),
            "errors": errors,
            "conflicts": conflicts,
            "would_delete": would_delete,
            "would_restore": would_restore,
            "would_overwrite": would_overwrite,
            "restored": [],
            "removed_created": [],
        }

    # 3. Pre-flight check for post-operation user modifications & conflicts
    created_files_resolved = {str(_resolve_no_escape(Path(k))) for k in created_files}

    for cf_str, expected_hash in created_files.items():
        cf = Path(cf_str)
        if cf.exists():
            if not cf.is_file() or sha256_file(cf) != expected_hash:
                conflicts.append(
                    {
                        "kind": "created_file_modified",
                        "path": str(cf),
                        "reason": "Generated file was modified after operation; refusing to delete.",
                    }
                )
            else:
                would_delete.append(str(cf))

    for cp_str in created_paths:
        cp = Path(cp_str)
        if cp.exists() and cp.is_dir():
            extra_files: list[str] = []
            for child in sorted(cp.rglob("*")):
                if child.is_file() or child.is_symlink():
                    if str(_resolve_no_escape(child)) not in created_files_resolved:
                        extra_files.append(child.relative_to(cp).as_posix())
            if extra_files:
                conflicts.append(
                    {
                        "kind": "unexpected_files_in_created_dir",
                        "path": str(cp),
                        "extra_files": extra_files[:20],
                        "reason": "Created directory contains unexpected or user-added files; refusing to delete.",
                    }
                )
            elif str(cp) not in would_delete:
                would_delete.append(str(cp))
        elif cp.exists() and cp.is_file():
            if str(_resolve_no_escape(cp)) not in created_files_resolved:
                conflicts.append(
                    {
                        "kind": "created_file_unverified",
                        "path": str(cp),
                        "reason": "Created file has no recorded hash; refusing to delete.",
                    }
                )

    verified_moved_to_delete: list[Path] = []
    if moved_items is not None:
        for item in moved_items:
            mp = Path(item["moved_to"])
            if mp.exists():
                if not mp.is_dir() or directory_snapshot(mp) != item["snapshot"]:
                    conflicts.append(
                        {
                            "kind": "moved_target_modified",
                            "path": str(mp),
                            "reason": "Moved skill directory was modified after operation; refusing to delete.",
                        }
                    )
                else:
                    would_delete.append(str(mp))
                    verified_moved_to_delete.append(mp)
    else:
        entry_files_by_name = {
            Path(e["original_path"]).name: e.get("files", {})
            for e in entries
            if e.get("type") == "dir"
        }
        for mp_str in moved_to:
            mp = Path(mp_str)
            if mp.exists():
                expected_files = entry_files_by_name.get(mp.name)
                if expected_files is None or not mp.is_dir() or directory_snapshot(mp)["files"] != expected_files:
                    conflicts.append(
                        {
                            "kind": "moved_target_modified",
                            "path": str(mp),
                            "reason": "Moved directory was modified or unverified; refusing to delete.",
                        }
                    )
                else:
                    would_delete.append(str(mp))
                    verified_moved_to_delete.append(mp)

    modified_files_resolved = {str(_resolve_no_escape(Path(k))): v for k, v in modified_files.items()}

    for entry in entries:
        dst = Path(entry["original_path"])
        would_restore.append(str(dst))
        if dst.exists():
            if entry["type"] == "dir":
                if dst.is_dir() and directory_snapshot(dst)["files"] == entry.get("files", {}):
                    would_overwrite.append(str(dst))
                else:
                    conflicts.append(
                        {
                            "kind": "original_path_occupied",
                            "path": str(dst),
                            "reason": "Original path exists with different/modified content; refusing to overwrite.",
                        }
                    )
            else:
                expected_mod = modified_files_resolved.get(str(_resolve_no_escape(dst)))
                cur_hash = sha256_file(dst) if dst.is_file() else ""
                if dst.is_file() and (cur_hash == entry["sha256"] or (expected_mod is not None and cur_hash == expected_mod)):
                    would_overwrite.append(str(dst))
                else:
                    conflicts.append(
                        {
                            "kind": "original_path_occupied",
                            "path": str(dst),
                            "reason": "Original file exists with different/modified content; refusing to overwrite.",
                        }
                    )

    if conflicts:
        return {
            "ok": False,
            "dry_run": dry_run,
            "backup_dir": str(backup_dir),
            "errors": errors,
            "conflicts": conflicts,
            "would_delete": would_delete,
            "would_restore": would_restore,
            "would_overwrite": would_overwrite,
            "restored": [],
            "removed_created": [],
        }

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "backup_dir": str(backup_dir),
            "errors": [],
            "conflicts": [],
            "would_delete": would_delete,
            "would_restore": would_restore,
            "would_overwrite": would_overwrite,
            "restored": list(would_restore),
            "removed_created": [],
        }

    # 4. Execute verified rollback
    removed_created: list[str] = []
    for cf_str in created_files:
        cf = Path(cf_str)
        if cf.is_file():
            cf.unlink()
            removed_created.append(str(cf))

    # Remove only empty created directories (bottom-up); never rmtree non-empty dirs
    for cp_str in sorted(created_paths, key=lambda s: len(Path(s).parts), reverse=True):
        cp = Path(cp_str)
        if cp.is_dir():
            for sub in sorted((d for d in cp.rglob("*") if d.is_dir()), key=lambda p: len(p.parts), reverse=True):
                try:
                    sub.rmdir()
                except OSError:
                    pass
            try:
                cp.rmdir()
                removed_created.append(str(cp))
            except OSError:
                pass

    for mp in verified_moved_to_delete:
        if mp.is_dir():
            shutil.rmtree(mp)
            removed_created.append(str(mp))

    # Remove created parent dirs only if now completely empty
    for pd_str in sorted(created_parent_dirs, key=lambda s: len(Path(s).parts), reverse=True):
        pd = Path(pd_str)
        if pd.is_dir():
            try:
                pd.rmdir()
            except OSError:
                pass

    restored: list[str] = []
    for entry in entries:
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

    return {
        "ok": True,
        "dry_run": False,
        "backup_dir": str(backup_dir),
        "errors": [],
        "conflicts": [],
        "would_delete": would_delete,
        "would_restore": would_restore,
        "would_overwrite": would_overwrite,
        "restored": restored,
        "removed_created": removed_created,
    }
