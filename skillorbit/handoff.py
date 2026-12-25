"""Cross-agent independent review handoff generator (zero secrets, read-only)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .analyzer import analyze
from .scanner import format_path, real_path


def find_latest_backup(home: Path) -> Path | None:
    """Return the most recent SkillOrbit backup directory containing backup_manifest.json."""
    broot = real_path(home) / ".agents" / "backups"
    if not broot.is_dir():
        return None
    candidates = [
        d
        for d in broot.iterdir()
        if d.is_dir()
        and (d.name.startswith("skillorbit-") or d.name.startswith("skillmgr-"))
        and (d / "backup_manifest.json").is_file()
    ]
    if not candidates:
        return None
    return sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True)[0]


def generate_handoff(
    home: Path,
    backup_dir: Path | None = None,
    k_cap: int = 50,
    relative_paths: bool = True,
) -> str:
    """Generate a READY_FOR_REVIEW Markdown handoff for a second Agent (e.g. Codex / Claude Code)."""
    resolved_home = real_path(home)
    report = analyze(resolved_home, k_cap=k_cap, relative_paths=relative_paths)
    sh = report["shells"]
    iss = report["issues"]
    target_backup = backup_dir if backup_dir is not None else find_latest_backup(resolved_home)

    manifest: dict[str, Any] | None = None
    if target_backup is not None:
        mpath = target_backup / "backup_manifest.json"
        if mpath.is_file():
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
            except Exception:
                manifest = None

    lines = [
        "# SkillOrbit — Cross-Agent Review Handoff",
        "",
        "## Current Status",
        "- **State:** `READY_FOR_REVIEW`",
        "- **Current Owner:** `Reviewer` (Independent Agent)",
        f"- **Generated At:** `{datetime.now().isoformat(timespec='seconds')}`",
        f"- **SkillOrbit Version:** `{report['version']}`",
        "",
        "## Layer Summary",
        "| Layer | Count / Size | Status |",
        "| :--- | :--- | :--- |",
        f"| Core Rules (Nucleus) | {sh['nucleus']['always_on_rules_count']} rules ({sh['nucleus']['always_on_rules_chars']} chars) | Active |",
        f"| Hot Skills (K-Shell) | {sh['k_shell']['active_skills_count']} / {sh['k_shell']['k_cap']} (routers: {sh['k_shell']['routers_count']}) | {'OVERFLOW (+' + str(sh['k_shell']['overflow_by']) + ')' if sh['k_shell']['overflow'] else 'OK'} |",
        f"| Warm Library (L-Shell) | {sh['l_shell']['library_skills_count']} sub-skills | On-demand |",
        f"| Cold Plugins (M-Shell) | {len(sh['m_shell']['disabled_plugins'])} disabled | Cold |",
        "",
        "## Health Checks",
        f"- Duplicate skills: **{len(iss['duplicate_skills'])}** (divergent: **{len(iss['divergent_skills'])}**)",
        f"- Frontmatter issues: **{len(iss['frontmatter_issues'])}**",
        f"- Syntax errors: **{len(iss['syntax_errors'])}**",
        f"- Duplicate MCPs: **{len(iss['duplicate_mcps'])}**",
        f"- Broken MCP local paths: **{len(iss['broken_mcp_paths'])}**",
        f"- Broken library `../*-shared` refs: **{len(iss['broken_library_refs'])}**",
        f"- Lockfile drift: **{len(iss['lockfile_drift'])}**",
        "",
    ]

    if manifest is not None and target_backup is not None:
        b_label = format_path(target_backup, resolved_home, relative_paths=relative_paths)
        lines.extend(
            [
                "## Latest Backup & Changed Items",
                f"- **Backup Dir:** `{b_label}`",
                f"- **Reason:** `{manifest.get('reason', 'n/a')}`",
                "",
                "| Type | Path | SHA-256 (prefix) |",
                "| :--- | :--- | :--- |",
            ]
        )
        for entry in manifest.get("entries", []):
            orig = format_path(Path(entry["original_path"]), resolved_home, relative_paths=relative_paths)
            if entry.get("type") == "file":
                digest = str(entry.get("sha256", ""))[:12]
            else:
                file_map = entry.get("files") or {}
                first_digest = next(iter(file_map.values()), "")
                digest = f"{len(file_map)} files ({str(first_digest)[:8]}...)"
            lines.append(f"| `{entry.get('type', 'unknown')}` | `{orig}` | `{digest}` |")
        lines.extend(
            [
                "",
                "## Rollback Command",
                "```bash",
                f"skillorbit rollback \"{b_label}\" --apply",
                "```",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Latest Backup",
                "- No SkillOrbit backup snapshot found (read-only audit handoff).",
                "",
            ]
        )

    lines.extend(
        [
            "## Reviewer Verification Checklist (Read-Only)",
            "1. Run `skillorbit audit --format text --relative-paths` and confirm counts match this handoff.",
            "2. Confirm zero secrets or unintended files were modified or removed.",
            "3. Record findings (`Blocker` / `Major` / `Minor`) and update State to `APPROVED` or `CHANGES_REQUESTED`.",
        ]
    )
    return "\n".join(lines) + "\n"
