"""Router packing (K -> L shell) and safe skill deduplication (SSOT)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .backup import create_backup
from .scanner import parse_frontmatter, real_path, sha256_file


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
    resolved_home = real_path(home)
    router_name = router_name or f"{prefix}-suite"
    skills_dir = resolved_home / ".agents" / "skills"
    lib_dir = resolved_home / ".agents" / "skill-library" / prefix
    router_dir = skills_dir / router_name

    if not skills_dir.is_dir():
        return {"ok": False, "error": f"Skills directory not found: {skills_dir}"}

    matched = sorted(
        d
        for d in skills_dir.iterdir()
        if d.is_dir() and d.name.startswith(f"{prefix}-") and d.name != router_name and (d / "SKILL.md").is_file()
    )
    if not matched:
        return {"ok": False, "error": f"No skills matching '{prefix}-*' found in {skills_dir}"}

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

    plan = {
        "ok": True,
        "dry_run": dry_run,
        "prefix": prefix,
        "router_name": router_name,
        "router_path": str(router_dir / "SKILL.md"),
        "library_dir": str(lib_dir),
        "packed_count": len(matched),
        "slots_saved": max(0, len(matched) - 1),
        "skills": [d.name for d in matched],
    }

    if dry_run:
        return plan

    backup_dir = create_backup(resolved_home, matched, reason=f"pack {prefix}-* into {router_name}")
    lib_dir.mkdir(parents=True, exist_ok=True)
    moved_to: list[str] = []
    for d in matched:
        dst = lib_dir / d.name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.move(str(d), str(dst))
        moved_to.append(str(dst))

    router_dir.mkdir(parents=True, exist_ok=True)
    router_md = router_dir / "SKILL.md"
    router_md.write_text(_build_router_markdown(prefix, router_name, items), encoding="utf-8")

    manifest_path = backup_dir / "backup_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["created_paths"] = [str(router_dir)]
    manifest["moved_to"] = moved_to
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    plan["backup_dir"] = str(backup_dir)
    return plan


def dedupe_skills(home: Path, dry_run: bool = True) -> dict[str, Any]:
    """Archive identical host-local duplicates when ~/.agents/skills/<name> exists.

    Divergent copies (different SKILL.md SHA-256) are NEVER auto-deleted.
    """
    resolved_home = real_path(home)
    shared_root = resolved_home / ".agents" / "skills"
    secondary_roots = [
        ("codex", resolved_home / ".codex" / "skills"),
        ("claude", resolved_home / ".claude" / "skills"),
    ]
    if not shared_root.is_dir():
        return {"ok": True, "dry_run": dry_run, "archived": [], "skipped_divergent": []}

    shared_hashes: dict[str, str] = {}
    for d in sorted(shared_root.iterdir()):
        md = d / "SKILL.md"
        if d.is_dir() and md.is_file():
            shared_hashes[d.name] = sha256_file(md)

    to_archive: list[tuple[str, Path]] = []
    skipped_divergent: list[dict[str, str]] = []
    for source, root in secondary_roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if not d.is_dir() or d.name == ".system":
                continue
            md = d / "SKILL.md"
            if not md.is_file() or d.name not in shared_hashes:
                continue
            sec_hash = sha256_file(md)
            if sec_hash == shared_hashes[d.name]:
                to_archive.append((source, d))
            else:
                skipped_divergent.append(
                    {
                        "name": d.name,
                        "source": source,
                        "path": str(d),
                        "reason": "SKILL.md SHA-256 differs from ~/.agents/skills canonical copy",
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
