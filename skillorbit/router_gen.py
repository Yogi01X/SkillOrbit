"""Router packing (K -> L shell) and safe skill deduplication (SSOT)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .backup import create_backup, directory_snapshot
from .scanner import parse_frontmatter, real_path, sha256_file


def _is_valid_segment(name: str) -> bool:
    if not name or not name.strip() or name != name.strip():
        return False
    if "/" in name or "\\" in name or ".." in name or name in (".", ".."):
        return False
    return True


def _snapshot_diff(snap_a: dict[str, Any], snap_b: dict[str, Any]) -> list[str]:
    diffs: set[str] = set()
    files_a = snap_a.get("files", {})
    files_b = snap_b.get("files", {})
    for k in set(files_a) | set(files_b):
        if files_a.get(k) != files_b.get(k):
            diffs.add(k)
    links_a = snap_a.get("symlinks", {})
    links_b = snap_b.get("symlinks", {})
    for k in set(links_a) | set(links_b):
        if links_a.get(k) != links_b.get(k):
            diffs.add(f"symlink:{k}")
    dirs_a = set(snap_a.get("dirs", []))
    dirs_b = set(snap_b.get("dirs", []))
    for d in dirs_a ^ dirs_b:
        diffs.add(f"dir:{d}/")
    return sorted(diffs)


def _build_router_markdown(prefix: str, router_name: str, items: list[dict[str, str]]) -> str:
    summary_names = ", ".join(it["name"] for it in items[:12])
    if len(items) > 12:
        summary_names += f", and {len(items) - 12} more"
    desc = f"Unified on-demand router for {len(items)} {prefix}-* skills ({summary_names})."
    lines = [
        "---",
        f"name: {router_name}",
        "description: >-",
        f"  {desc}",
        "---",
        "",
        f"# {router_name} (On-Demand Skill Router)",
        "",
        f"All {len(items)} `{prefix}-*` skills are stored intact in `../../skill-library/{prefix}/` (resolved relative to this router's directory) to keep active catalog budget lean.",
        "",
        "## How to Use",
        "",
        "1. Match the user's request to the best-fitting sub-skill in the table below.",
        "2. Read **only** the matched sub-skill's `SKILL.md` using the host agent's file-reading tool before proceeding. Never batch-read the entire library.",
        f"3. Resolve any `scripts/`, `references/`, or `assets/` paths relative to that sub-skill's own root directory (`../../skill-library/{prefix}/<skill>/`).",
        f"4. Sibling references such as `../{prefix}-shared/` remain intact inside `../../skill-library/{prefix}/`.",
        "",
        "## Routing Table",
        "",
        "| Skill | Summary | Relative SKILL.md Path |",
        "| :--- | :--- | :--- |",
    ]
    for it in items:
        short_desc = it["description"].replace("|", "/").strip()
        if len(short_desc) > 120:
            short_desc = short_desc[:117] + "..."
        lines.append(f"| `{it['name']}` | {short_desc} | `../../skill-library/{prefix}/{it['dir_name']}/SKILL.md` |")
    lines.append("")
    return "\n".join(lines)


def pack_group(home: Path, prefix: str, router_name: str | None = None, dry_run: bool = True) -> dict[str, Any]:
    """Move <home>/.agents/skills/<prefix>-* into skill-library/<prefix>/ and emit 1 router."""
    router_name = router_name or f"{prefix}-suite"
    if not _is_valid_segment(prefix):
        return {"ok": False, "dry_run": dry_run, "error": f"Invalid prefix name: {prefix!r}", "conflicts": []}
    if not _is_valid_segment(router_name):
        return {"ok": False, "dry_run": dry_run, "error": f"Invalid router name: {router_name!r}", "conflicts": []}

    resolved_home = real_path(home)
    skills_dir = resolved_home / ".agents" / "skills"
    lib_root = resolved_home / ".agents" / "skill-library"
    lib_dir = lib_root / prefix
    router_dir = skills_dir / router_name
    router_md = router_dir / "SKILL.md"

    if not skills_dir.is_dir():
        return {"ok": False, "dry_run": dry_run, "error": f"Skills directory not found: {skills_dir}", "conflicts": []}

    matched = sorted(
        d
        for d in skills_dir.iterdir()
        if d.is_dir() and d.name.startswith(f"{prefix}-") and d.name != router_name and (d / "SKILL.md").is_file()
    )
    if not matched:
        return {
            "ok": False,
            "dry_run": dry_run,
            "error": f"No skills matching '{prefix}-*' found in {skills_dir}",
            "conflicts": [],
        }

    # Pre-flight conflict detection BEFORE any write or backup
    conflicts: list[dict[str, Any]] = []
    if router_dir.exists():
        conflicts.append(
            {
                "kind": "router_exists",
                "path": str(router_dir),
                "reason": f"Router target already exists: {router_dir}",
            }
        )
    if lib_dir.exists() and not lib_dir.is_dir():
        conflicts.append(
            {
                "kind": "library_dir_blocked",
                "path": str(lib_dir),
                "reason": f"Warm library path exists and is not a directory: {lib_dir}",
            }
        )
    for d in matched:
        dst = lib_dir / d.name
        if dst.exists():
            conflicts.append(
                {
                    "kind": "library_target_exists",
                    "skill": d.name,
                    "path": str(dst),
                    "reason": f"Warm library target already exists: {dst}",
                }
            )

    items: list[dict[str, str]] = []
    for d in matched:
        md = d / "SKILL.md"
        try:
            text = md.read_text(encoding="utf-8")
            _, fm, _ = parse_frontmatter(text)
        except (UnicodeDecodeError, OSError):
            fm = {}
        items.append(
            {
                "name": fm.get("name") or d.name,
                "dir_name": d.name,
                "description": fm.get("description") or f"{d.name} workflow",
            }
        )

    plan: dict[str, Any] = {
        "ok": not conflicts,
        "dry_run": dry_run,
        "prefix": prefix,
        "router_name": router_name,
        "router_path": str(router_md),
        "library_dir": str(lib_dir),
        "packed_count": len(matched),
        "slots_saved": max(0, len(matched) - 1),
        "skills": [d.name for d in matched],
        "conflicts": conflicts,
        "would_create": [str(router_md)],
        "would_move": [{"from": str(d), "to": str(lib_dir / d.name)} for d in matched],
    }

    if conflicts:
        plan["error"] = f"Refusing to pack due to {len(conflicts)} path conflict(s)."
        return plan

    if dry_run:
        return plan

    created_parent_dirs: list[str] = []
    if not lib_dir.exists():
        created_parent_dirs.append(str(lib_dir))
    if not lib_root.exists():
        created_parent_dirs.append(str(lib_root))

    backup_dir = create_backup(resolved_home, matched, reason=f"pack {prefix}-* into {router_name}")
    lib_dir.mkdir(parents=True, exist_ok=True)
    moved_to: list[str] = []
    moved_items: list[dict[str, Any]] = []
    for d in matched:
        dst = lib_dir / d.name
        if dst.exists():
            raise RuntimeError(f"Refusing to overwrite existing Warm library target: {dst}")
        shutil.move(str(d), str(dst))
        moved_to.append(str(dst))
        moved_items.append(
            {
                "original_path": str(d),
                "moved_to": str(dst),
                "snapshot": directory_snapshot(dst),
            }
        )

    router_dir.mkdir(parents=True, exist_ok=False)
    router_md.write_text(_build_router_markdown(prefix, router_name, items), encoding="utf-8")

    manifest_path = backup_dir / "backup_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = 2
    manifest["created_paths"] = [str(router_dir)]
    manifest["created_files"] = {str(router_md): sha256_file(router_md)}
    manifest["created_parent_dirs"] = created_parent_dirs
    manifest["moved_to"] = moved_to
    manifest["moved_items"] = moved_items
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    plan["backup_dir"] = str(backup_dir)
    return plan


def dedupe_skills(home: Path, dry_run: bool = True) -> dict[str, Any]:
    """Archive identical host-local duplicates when ~/.agents/skills/<name> exists.

    Compares full directory contents (files, symlinks, subdirectories).
    Divergent copies are NEVER auto-deleted.
    """
    resolved_home = real_path(home)
    shared_root = resolved_home / ".agents" / "skills"
    secondary_roots = [
        ("codex", resolved_home / ".codex" / "skills"),
        ("claude", resolved_home / ".claude" / "skills"),
        ("gemini-cli", resolved_home / ".gemini" / "skills"),
    ]
    if not shared_root.is_dir():
        return {"ok": True, "dry_run": dry_run, "archived": [], "skipped_divergent": []}

    shared_snapshots: dict[str, dict[str, Any]] = {}
    for d in sorted(shared_root.iterdir()):
        md = d / "SKILL.md"
        if d.is_dir() and md.is_file():
            shared_snapshots[d.name] = directory_snapshot(d)

    to_archive: list[tuple[str, Path]] = []
    skipped_divergent: list[dict[str, Any]] = []
    for source, root in secondary_roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if not d.is_dir() or d.name == ".system":
                continue
            md = d / "SKILL.md"
            if not md.is_file() or d.name not in shared_snapshots:
                continue
            sec_snap = directory_snapshot(d)
            canon_snap = shared_snapshots[d.name]
            if sec_snap == canon_snap:
                to_archive.append((source, d))
            else:
                skipped_divergent.append(
                    {
                        "name": d.name,
                        "source": source,
                        "path": str(d),
                        "reason": "Directory contents differ from ~/.agents/skills canonical copy",
                        "diff_files": _snapshot_diff(canon_snap, sec_snap)[:20],
                    }
                )

    result: dict[str, Any] = {
        "ok": True,
        "dry_run": dry_run,
        "archived": [{"source": s, "name": p.name, "path": str(p)} for s, p in to_archive],
        "skipped_divergent": skipped_divergent,
    }

    if dry_run or not to_archive:
        return result

    backup_dir = create_backup(resolved_home, [p for _, p in to_archive], reason="dedupe identical secondary skills")
    for _, p in to_archive:
        shutil.rmtree(p)
    result["backup_dir"] = str(backup_dir)
    return result
