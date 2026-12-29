"""Workspace context governance: bloat/drift/cloud-sync checks and safe HANDOFF splitting."""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from .backup import create_backup
from .scanner import real_path, sha256_file

CLOUD_SYNC_PATTERNS: tuple[tuple[str, str], ...] = (
    ("OneDrive", "onedrive"),
    ("iCloud", "icloud"),
    ("iCloud", "mobile documents"),
    ("Dropbox", "dropbox"),
    ("Google Drive", "google drive"),
    ("Google Drive", "googledrive"),
)

HANDOFF_CANDIDATES: tuple[str, ...] = ("docs/HANDOFF.md", "HANDOFF.md")
RULE_CANDIDATES: tuple[str, ...] = ("AGENTS.md", "CLAUDE.md", ".codex/AGENTS.md", ".claude/CLAUDE.md")

HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
PROJECT_TAG_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?project(?:\*\*)?\s*:\s*`?([A-Za-z0-9._-]+)`?", re.I)
SHIM_HINT_RE = re.compile(r"(?:@(?:AGENTS|CLAUDE)\.md|\b(?:see|follow|refer|source of truth|shared)\b)", re.I)


def estimate_tokens(text: str) -> int:
    """Return a lightweight heuristic token estimate (~4 chars/token, not billing exact)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _count_lines(text: str) -> int:
    if not text:
        return 0
    return len(text.splitlines())


def _is_within(path: Path, root: Path) -> bool:
    rp = real_path(path)
    rr = real_path(root)
    if rp == rr:
        return True
    try:
        rp.relative_to(rr)
        return True
    except ValueError:
        return False


def _rel_md_link(from_file: Path, to_file: Path) -> str:
    """Return a portable POSIX relative link from from_file's parent to to_file."""
    rel = os.path.relpath(real_path(to_file), start=real_path(from_file.parent))
    return Path(rel).as_posix()


def _resolve_workspace_rel(workspace: Path, rel_str: str) -> Path | None:
    if not rel_str or not rel_str.strip():
        return None
    p = Path(rel_str)
    if p.is_absolute():
        return None
    resolved_ws = real_path(workspace)
    candidate = real_path(resolved_ws / p)
    if candidate == resolved_ws or not _is_within(candidate, resolved_ws):
        return None
    rel_parts = candidate.relative_to(resolved_ws).parts
    if any(part.lower() == ".git" for part in rel_parts):
        return None
    return candidate


def _slugify(label: str) -> str:
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", label.strip().lower()).strip("-._")
    if not cleaned:
        return "general"
    return cleaned[:64]


def _is_reference_shim(text: str, other_name: str) -> bool:
    lines = text.splitlines()
    if len(lines) > 25:
        return False
    lower = text.lower()
    if f"@{other_name.lower()}" in lower:
        return True
    return other_name.lower() in lower and bool(SHIM_HINT_RE.search(text))


def scan_workspace(
    workspace: Path,
    handoff_line_cap: int = 300,
    handoff_token_cap: int = 8000,
    rule_line_cap: int = 250,
    relative_paths: bool = False,
) -> dict[str, Any]:
    """Read-only workspace scan for doc bloat, AGENTS/CLAUDE drift, and cloud-sync worktree risk."""
    resolved_ws = real_path(workspace)
    ws_label = "." if relative_paths else str(resolved_ws)

    doc_bloat: list[dict[str, Any]] = []
    if resolved_ws.is_dir():
        for rel in HANDOFF_CANDIDATES:
            fp = resolved_ws / rel
            if not fp.is_file():
                continue
            try:
                raw_bytes = fp.read_bytes()
                text = raw_bytes.decode("utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            line_count = _count_lines(text)
            est_tok = estimate_tokens(text)
            if line_count > handoff_line_cap or est_tok > handoff_token_cap:
                doc_bloat.append(
                    {
                        "path": rel if relative_paths else str(fp),
                        "kind": "handoff",
                        "lines": line_count,
                        "bytes": len(raw_bytes),
                        "estimated_tokens": est_tok,
                        "line_cap": handoff_line_cap,
                        "token_cap": handoff_token_cap,
                        "exceeded_by_lines": max(0, line_count - handoff_line_cap),
                        "exceeded_by_tokens": max(0, est_tok - handoff_token_cap),
                    }
                )

        for rel in RULE_CANDIDATES:
            fp = resolved_ws / rel
            if not fp.is_file():
                continue
            try:
                raw_bytes = fp.read_bytes()
                text = raw_bytes.decode("utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            line_count = _count_lines(text)
            est_tok = estimate_tokens(text)
            if line_count > rule_line_cap:
                doc_bloat.append(
                    {
                        "path": rel if relative_paths else str(fp),
                        "kind": "rule",
                        "lines": line_count,
                        "bytes": len(raw_bytes),
                        "estimated_tokens": est_tok,
                        "line_cap": rule_line_cap,
                        "exceeded_by_lines": max(0, line_count - rule_line_cap),
                        "exceeded_by_tokens": 0,
                    }
                )

    entry_rule_drift: list[dict[str, Any]] = []
    agents_md = resolved_ws / "AGENTS.md"
    claude_md = resolved_ws / "CLAUDE.md"
    if agents_md.is_file() and claude_md.is_file():
        h_agents = sha256_file(agents_md)
        h_claude = sha256_file(claude_md)
        if h_agents != h_claude:
            try:
                t_agents = agents_md.read_text(encoding="utf-8")
                t_claude = claude_md.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                t_agents = ""
                t_claude = ""
            linked = _is_reference_shim(t_agents, "CLAUDE.md") or _is_reference_shim(t_claude, "AGENTS.md")
            if not linked:
                la = _count_lines(t_agents)
                lc = _count_lines(t_claude)
                a_key = "AGENTS.md" if relative_paths else str(agents_md)
                c_key = "CLAUDE.md" if relative_paths else str(claude_md)
                entry_rule_drift.append(
                    {
                        "files": [a_key, c_key],
                        "sha256": {a_key: h_agents[:12], c_key: h_claude[:12]},
                        "lines": {a_key: la, c_key: lc},
                        "line_delta": abs(la - lc),
                        "reason": "AGENTS.md and CLAUDE.md diverge without a shared reference shim",
                    }
                )

    cloud_sync_risk: list[dict[str, Any]] = []
    probe_text = f"{workspace}\n{resolved_ws}".lower()
    matched_provider: str | None = None
    for provider, token in CLOUD_SYNC_PATTERNS:
        if token in probe_text:
            matched_provider = provider
            break

    active_worktrees: list[str] = []
    is_linked_worktree = False
    git_entry = resolved_ws / ".git"
    if git_entry.is_dir():
        wt_dir = git_entry / "worktrees"
        if wt_dir.is_dir():
            active_worktrees = sorted(p.name for p in wt_dir.iterdir() if p.is_dir())
    elif git_entry.is_file():
        try:
            gtext = git_entry.read_text(encoding="utf-8", errors="ignore")
            if "gitdir:" in gtext.lower():
                is_linked_worktree = True
        except OSError:
            pass

    if matched_provider is not None:
        severity = "warn" if (active_worktrees or is_linked_worktree) else "info"
        reason = (
            f"Workspace sits inside {matched_provider} sync folder with parallel Git worktree(s); high file-lock risk."
            if severity == "warn"
            else f"Workspace sits inside {matched_provider} sync folder; avoid parallel Git worktrees and large caches here."
        )
        cloud_sync_risk.append(
            {
                "provider": matched_provider,
                "path": ws_label,
                "active_worktrees": active_worktrees,
                "is_linked_worktree": is_linked_worktree,
                "severity": severity,
                "reason": reason,
            }
        )

    return {
        "workspace": ws_label,
        "workspace_doc_bloat": doc_bloat,
        "entry_rule_drift": entry_rule_drift,
        "cloud_sync_worktree_risk": cloud_sync_risk,
    }


def _parse_sections(text: str, group_by: str = "heading") -> tuple[str, list[dict[str, str]]]:
    """Split Markdown by '##' headings while preserving every character of content."""
    lines = text.splitlines(keepends=True)
    preamble_parts: list[str] = []
    sections: list[dict[str, str]] = []
    cur_heading: str | None = None
    cur_lines: list[str] = []

    def _flush() -> None:
        nonlocal cur_heading, cur_lines
        if cur_heading is None:
            return
        body = "".join(cur_lines)
        group_key = _slugify(cur_heading)
        if group_by == "project":
            for ln in cur_lines:
                pm = PROJECT_TAG_RE.match(ln)
                if pm:
                    group_key = _slugify(pm.group(1))
                    break
            else:
                hm = re.match(r"^(?:project\s*:\s*)?([A-Za-z0-9._-]+)", cur_heading.strip(), re.I)
                if hm:
                    group_key = _slugify(hm.group(1))
        sections.append({"heading": cur_heading, "group": group_key, "content": body})
        cur_heading = None
        cur_lines = []

    for ln in lines:
        hm = HEADING_RE.match(ln.rstrip("\r\n"))
        if hm:
            _flush()
            cur_heading = hm.group(1).strip()
            cur_lines = [ln]
        elif cur_heading is None:
            preamble_parts.append(ln)
        else:
            cur_lines.append(ln)

    _flush()
    return "".join(preamble_parts), sections


def split_handoff(
    workspace: Path,
    file_rel: str = "docs/HANDOFF.md",
    out_dir_rel: str = "docs/handoff",
    archive_dir_rel: str = "docs/archive",
    group_by: str = "heading",
    keep_recent: int = 1,
    dry_run: bool = True,
    home: Path | None = None,
) -> dict[str, Any]:
    """Safely split a monolithic HANDOFF.md into a lean dashboard + per-project files + byte-exact archive."""
    resolved_ws = real_path(workspace)
    if not resolved_ws.is_dir():
        return {"ok": False, "dry_run": dry_run, "error": f"Workspace not found: {resolved_ws}", "conflicts": []}

    src = _resolve_workspace_rel(resolved_ws, file_rel)
    out_dir = _resolve_workspace_rel(resolved_ws, out_dir_rel)
    archive_dir = _resolve_workspace_rel(resolved_ws, archive_dir_rel)
    if src is None or out_dir is None or archive_dir is None:
        return {
            "ok": False,
            "dry_run": dry_run,
            "error": "file, out-dir, and archive-dir must be relative paths strictly inside --workspace.",
            "conflicts": [],
        }

    if not src.is_file():
        return {"ok": False, "dry_run": dry_run, "error": f"Source handoff file not found: {src}", "conflicts": []}

    try:
        raw_bytes = src.read_bytes()
        text = raw_bytes.decode("utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        return {"ok": False, "dry_run": dry_run, "error": f"Failed to read UTF-8 source {src}: {exc}", "conflicts": []}

    src_sha256 = sha256_file(src)
    src_lines = _count_lines(text)
    preamble, sections = _parse_sections(text, group_by=group_by)

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    if not sections:
        grouped["general"].append({"heading": "Original Content", "group": "general", "content": text})
    else:
        if preamble.strip():
            grouped["general"].append({"heading": "Preamble", "group": "general", "content": preamble})
        for sec in sections:
            grouped[sec["group"]].append(sec)

    date_tag = datetime.now().strftime("%Y%m%d")
    archive_name = f"HANDOFF-{date_tag}-{src_sha256[:8]}.md"
    archive_path = archive_dir / archive_name

    # Pre-flight conflict checks BEFORE any write or backup
    conflicts: list[dict[str, Any]] = []
    if archive_dir.exists() and not archive_dir.is_dir():
        conflicts.append({"kind": "dir_blocked", "path": str(archive_dir), "reason": f"Not a directory: {archive_dir}"})
    if out_dir.exists() and not out_dir.is_dir():
        conflicts.append({"kind": "dir_blocked", "path": str(out_dir), "reason": f"Not a directory: {out_dir}"})
    if archive_path.exists():
        conflicts.append(
            {"kind": "archive_exists", "path": str(archive_path), "reason": f"Archive target already exists: {archive_path}"}
        )

    project_files: dict[Path, str] = {}
    project_summary: list[dict[str, Any]] = []
    # Compute portable relative markdown links from each containing file's parent directory
    for slug in sorted(grouped):
        target = out_dir / f"{slug}.md"
        if target.exists():
            conflicts.append(
                {
                    "kind": "handoff_target_exists",
                    "project": slug,
                    "path": str(target),
                    "reason": f"Split target already exists: {target}",
                }
            )
        secs = grouped[slug]
        normalized_body = "".join(s["content"] for s in secs).replace("\r\n", "\n").replace("\r", "\n")
        rel_archive_link = _rel_md_link(target, archive_path)
        doc_lines = [
            f"# Handoff — `{slug}`",
            "",
            f"- **Split From:** `{Path(file_rel).as_posix()}` (SHA-256: `{src_sha256[:12]}`)",
            f"- **Byte-Exact Archive:** [`{archive_name}`]({rel_archive_link})",
            f"- **Sections:** {len(secs)}",
            "",
            "---",
            "",
            normalized_body.rstrip("\n"),
            "",
        ]
        content = "\n".join(doc_lines)
        project_files[target] = content
        project_summary.append(
            {
                "project": slug,
                "path": target.relative_to(resolved_ws).as_posix(),
                "sections": len(secs),
                "lines": _count_lines(content),
                "estimated_tokens": estimate_tokens(content),
            }
        )

    # Lightweight dashboard replacing the monolithic source HANDOFF.md
    rel_archive_from_src = _rel_md_link(src, archive_path)
    dashboard_lines_list = [
        "# Workspace Handoff Dashboard",
        "",
        f"- **Updated:** `{datetime.now().strftime('%Y-%m-%d')}`",
        f"- **Original Size:** `{src_lines}` lines (`{len(raw_bytes)}` bytes, ~`{estimate_tokens(text)}` est. tokens)",
        f"- **Byte-Exact Archive:** [`{archive_name}`]({rel_archive_from_src}) (SHA-256: `{src_sha256}`)",
        "",
        "## Projects",
        "",
        "| Project | File | Sections | Lines |",
        "| :--- | :--- | ---: | ---: |",
    ]
    for ps in project_summary:
        link_from_src = _rel_md_link(src, resolved_ws / ps["path"])
        dashboard_lines_list.append(
            f"| `{ps['project']}` | [`{ps['path']}`]({link_from_src}) | {ps['sections']} | {ps['lines']} |"
        )

    recent_count = max(0, keep_recent)
    if recent_count > 0 and sections:
        dashboard_lines_list.extend(["", "## Recent Entries", ""])
        for sec in sections[-recent_count:]:
            dashboard_lines_list.append(f"- `{sec['group']}` — **{sec['heading']}**")

    dashboard_text = "\n".join(dashboard_lines_list) + "\n"
    dashboard_line_count = _count_lines(dashboard_text)

    would_create = [str(archive_path), *[str(p) for p in project_files]]
    result: dict[str, Any] = {
        "ok": not conflicts,
        "dry_run": dry_run,
        "workspace": str(resolved_ws),
        "source": str(src),
        "source_lines": src_lines,
        "source_sha256": src_sha256,
        "archive_path": str(archive_path),
        "dashboard_lines": dashboard_line_count,
        "projects": project_summary,
        "would_create": would_create,
        "would_overwrite": [str(src)],
        "conflicts": conflicts,
    }

    if conflicts:
        result["error"] = f"Refusing to split due to {len(conflicts)} path conflict(s)."
        return result

    if dry_run:
        return result

    created_parent_dirs: list[str] = []
    if not archive_dir.exists():
        created_parent_dirs.append(str(archive_dir))
    if not out_dir.exists():
        created_parent_dirs.append(str(out_dir))

    backup_home = real_path(home) if home is not None else resolved_ws
    backup_dir = create_backup(backup_home, [src], reason=f"split handoff {file_rel}")

    archive_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    archive_path.write_bytes(raw_bytes)
    if sha256_file(archive_path) != src_sha256:
        raise RuntimeError(f"Archive SHA-256 verification failed for {archive_path}")

    created_files: dict[str, str] = {str(archive_path): src_sha256}
    for p, content in project_files.items():
        p.write_text(content, encoding="utf-8", newline="\n")
        created_files[str(p)] = sha256_file(p)

    src.write_text(dashboard_text, encoding="utf-8", newline="\n")
    new_src_hash = sha256_file(src)

    manifest_path = backup_dir / "backup_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = 2
    manifest["scope"] = "workspace"
    manifest["workspace"] = str(resolved_ws)
    manifest["created_paths"] = list(created_files.keys())
    manifest["created_files"] = created_files
    manifest["created_parent_dirs"] = created_parent_dirs
    manifest["modified_files"] = {str(src): new_src_hash}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    result["backup_dir"] = str(backup_dir)
    result["archive_sha256_verified"] = True
    return result
