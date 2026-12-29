"""Bohr shell analyzer and migration planner."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .models import AuditReport, McpRecord, PlanAction, PluginSummary, RuleRecord, SkillRecord
from .scanner import format_path, real_path, scan_home
from .workspace import scan_workspace

SHARED_REF_RE = re.compile(r"(?:\.\./)+([a-zA-Z0-9._-]+-shared/[A-Za-z0-9_.\-/]+)")


def _norm_key(name: str) -> str:
    """Unicode NFC + casefold normalization (from Bohrium review feedback)."""
    return unicodedata.normalize("NFC", name.strip()).casefold()


def _check_broken_library_refs(home: Path, relative_paths: bool = False) -> list[dict[str, str]]:
    resolved_home = real_path(home)
    lib_root = resolved_home / ".agents" / "skill-library"
    if not lib_root.is_dir():
        return []
    broken: list[dict[str, str]] = []
    visited: set[str] = set()
    exts = {".md", ".yaml", ".yml", ".py", ".mjs", ".js", ".json", ".toml", ".sh"}
    for f in sorted(lib_root.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in exts:
            continue
        rf = str(real_path(f))
        if rf in visited:
            continue
        visited.add(rf)
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for m in SHARED_REF_RE.finditer(text):
            rel = m.group(0)
            target = real_path(f.parent / rel)
            if not target.exists():
                broken.append({"file": format_path(f, resolved_home, relative_paths), "ref": rel})
    return broken


def _check_mcp_issues(mcps: list[McpRecord]) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    ag_by_name: dict[str, list[str]] = defaultdict(list)
    broken: list[dict[str, str]] = []
    for m in mcps:
        if m.disabled:
            continue
        if m.host == "antigravity":
            ag_by_name[_norm_key(m.name)].append(m.source)
        if m.command and ("\\" in m.command or "/" in m.command):
            if not Path(m.command).exists():
                broken.append({"host": m.host, "server": m.name, "source": m.source, "path": m.command})
        for arg in m.args:
            if (arg.endswith(".js") or arg.endswith(".mjs") or arg.endswith(".py")) and (":" in arg or arg.startswith("/")):
                if not Path(arg).exists():
                    broken.append({"host": m.host, "server": m.name, "source": m.source, "path": arg})
    dups = {k: v for k, v in sorted(ag_by_name.items()) if len(v) > 1}
    return dups, broken


def analyze(
    home: Path,
    k_cap: int = 50,
    relative_paths: bool = False,
    workspace: Path | None = None,
    handoff_line_cap: int = 300,
    handoff_token_cap: int = 8000,
    rule_line_cap: int = 250,
) -> dict[str, Any]:
    """Run read-only scan and classify findings into Bohr shells (Nucleus / K / L / M)."""
    raw = scan_home(home, relative_paths=relative_paths)
    skills: list[SkillRecord] = raw["skills"]
    library_skills: list[SkillRecord] = raw["library_skills"]
    plugins: list[PluginSummary] = raw["plugins"]
    mcps: list[McpRecord] = raw["mcps"]
    rules: list[RuleRecord] = raw["rules"]
    lockfile_entries: list[str] = raw["lockfile_entries"]

    active_skills = [s for s in skills if not s.plugin_disabled]
    routers = [s for s in active_skills if s.is_router]

    # Duplicate & divergent skill detection with Unicode NFC + casefold normalization
    by_name: dict[str, list[SkillRecord]] = defaultdict(list)
    for s in active_skills:
        by_name[_norm_key(s.name)].append(s)

    duplicates: list[dict[str, Any]] = []
    divergent: list[dict[str, Any]] = []
    for norm_name, items in sorted(by_name.items()):
        if len(items) > 1:
            hashes = {i.sha256 for i in items}
            entry = {
                "name": items[0].name,
                "normalized_name": norm_name,
                "count": len(items),
                "identical": len(hashes) == 1,
                "locations": [{"source": i.source, "path": i.path, "sha256": i.sha256[:12]} for i in items],
            }
            duplicates.append(entry)
            if len(hashes) > 1:
                divergent.append(entry)

    frontmatter_issues = [
        {"source": s.source, "name": s.name, "path": s.path, "error": s.frontmatter_error or "missing name/description"}
        for s in active_skills
        if not s.frontmatter_ok or not s.has_name or not s.has_description
    ]

    dup_mcps, broken_mcp_paths = _check_mcp_issues(mcps)
    broken_lib_refs = _check_broken_library_refs(home, relative_paths=relative_paths)

    lib_names = {_norm_key(ls.dir_name) for ls in library_skills}
    lock_keys = {_norm_key(e) for e in lockfile_entries}
    lock_drift = [
        {"source": s.source, "name": s.dir_name, "path": s.path}
        for s in active_skills
        if s.source in ("agents", "codex", "claude", "gemini-cli") and _norm_key(s.dir_name) in lib_names and _norm_key(s.dir_name) in lock_keys
    ]

    always_on_rules = [r for r in rules if r.always_on]
    nucleus_chars = sum(r.chars for r in always_on_rules)
    k_overflow = len(active_skills) > k_cap

    m_disabled = [p.name for p in plugins if p.shell == "M"]
    m_candidates = [p.name for p in plugins if p.shell == "M-candidate"]

    shells = {
        "nucleus": {
            "always_on_rules_count": len(always_on_rules),
            "always_on_rules_chars": nucleus_chars,
        },
        "k_shell": {
            "active_skills_count": len(active_skills),
            "routers_count": len(routers),
            "k_cap": k_cap,
            "overflow": k_overflow,
            "overflow_by": max(0, len(active_skills) - k_cap),
        },
        "l_shell": {
            "library_skills_count": len(library_skills),
            "enabled_normal_plugins": [p.name for p in plugins if p.shell == "L"],
        },
        "m_shell": {
            "disabled_plugins": m_disabled,
            "heavy_enabled_candidates": m_candidates,
        },
    }

    issues = {
        "duplicate_skills": duplicates,
        "divergent_skills": divergent,
        "frontmatter_issues": frontmatter_issues,
        "syntax_errors": raw["syntax_errors"],
        "duplicate_mcps": dup_mcps,
        "broken_mcp_paths": broken_mcp_paths,
        "broken_library_refs": broken_lib_refs,
        "lockfile_drift": lock_drift,
    }

    if workspace is not None:
        ws_scan = scan_workspace(
            workspace,
            handoff_line_cap=handoff_line_cap,
            handoff_token_cap=handoff_token_cap,
            rule_line_cap=rule_line_cap,
            relative_paths=relative_paths,
        )
        issues["workspace_doc_bloat"] = ws_scan["workspace_doc_bloat"]
        issues["entry_rule_drift"] = ws_scan["entry_rule_drift"]
        issues["cloud_sync_worktree_risk"] = ws_scan["cloud_sync_worktree_risk"]

    report = AuditReport(
        version=__version__,
        home=raw["home"],
        k_cap=k_cap,
        shells=shells,
        skills=[s.to_dict() for s in active_skills],
        library_skills=[s.to_dict() for s in library_skills],
        plugins=[p.to_dict() for p in plugins],
        mcps=[m.to_dict() for m in mcps],
        rules=[r.to_dict() for r in rules],
        issues=issues,
    )
    return report.to_dict()


def build_plan(report: dict[str, Any], k_cap: int = 50) -> dict[str, Any]:
    """Generate non-destructive Bohr shell optimization recommendations."""
    actions: list[PlanAction] = []
    skills = report["skills"]
    issues = report["issues"]

    prefix_counts: Counter[str] = Counter()
    prefix_members: dict[str, list[str]] = defaultdict(list)
    for s in skills:
        if s["source"] == "agents" and not s["is_router"] and "-" in s["dir_name"]:
            prefix = s["dir_name"].split("-", 1)[0]
            prefix_counts[prefix] += 1
            prefix_members[prefix].append(s["dir_name"])
    for prefix, count in sorted(prefix_counts.items()):
        if count >= 4:
            router_name = f"{prefix}-suite"
            actions.append(
                PlanAction(
                    action="pack",
                    shell_transition="K -> L (with 1 router in K)",
                    target=f"{prefix}-* ({count} skills)",
                    reason=f"Saves {count - 1} K-shell slots while keeping all {count} workflows accessible on demand.",
                    command_hint=f"skillorbit pack --prefix {prefix} --router {router_name} --apply",
                    details={"prefix": prefix, "router": router_name, "members": sorted(prefix_members[prefix])},
                )
            )

    identical_cross = [
        d
        for d in issues["duplicate_skills"]
        if d["identical"]
        and any(loc["source"] == "agents" for loc in d["locations"])
        and any(loc["source"] in ("codex", "claude", "gemini-cli") for loc in d["locations"])
    ]
    if identical_cross:
        actions.append(
            PlanAction(
                action="dedupe",
                shell_transition="K (duplicate) -> SSOT (~/.agents/skills)",
                target=", ".join(d["name"] for d in identical_cross),
                reason="Identical copies exist in both shared ~/.agents/skills and host-specific directory.",
                command_hint="skillorbit dedupe --apply",
                details={"names": [d["name"] for d in identical_cross]},
            )
        )

    for d in issues["divergent_skills"]:
        actions.append(
            PlanAction(
                action="manual-merge",
                shell_transition="Review required",
                target=d["name"],
                reason="Same skill name has differing SKILL.md SHA-256 across roots; auto-deletion skipped.",
                details=d,
            )
        )

    if report["shells"]["k_shell"]["active_skills_count"] > k_cap:
        for p in report["plugins"]:
            if p["shell"] == "M-candidate" and not p["disabled"]:
                actions.append(
                    PlanAction(
                        action="disable-to-m-shell",
                        shell_transition="K/L -> M (toggle on demand)",
                        target=f"plugin:{p['name']}",
                        reason=(
                            f"Heavy plugin ({p['skills_count']} skills, "
                            f"{p['always_on_rules_chars']} always-on chars, "
                            f"{len(p['mcp_servers'])} MCPs) contributes to K-shell overflow."
                        ),
                        command_hint=f"Disable '{p['name']}' in Plugins Manager when idle (re-enable anytime).",
                    )
                )

    for item in issues.get("workspace_doc_bloat") or []:
        if item.get("kind") == "handoff":
            actions.append(
                PlanAction(
                    action="handoff-split",
                    shell_transition="Workspace -> Dashboard + Per-Project + Archive",
                    target=item["path"],
                    reason=(
                        f"HANDOFF file has {item['lines']} lines (~{item['estimated_tokens']} est. tokens), "
                        f"exceeding cap ({item['line_cap']} lines / {item['token_cap']} est. tokens)."
                    ),
                    command_hint="skillorbit handoff split --workspace <workspace> --apply",
                    details=item,
                )
            )
    for item in issues.get("entry_rule_drift") or []:
        actions.append(
            PlanAction(
                action="reconcile-entry-rules",
                shell_transition="AGENTS.md <-> CLAUDE.md",
                target="AGENTS.md / CLAUDE.md",
                reason=item.get("reason", "Entry rule files diverge without a shared reference shim."),
                details=item,
            )
        )
    for item in issues.get("cloud_sync_worktree_risk") or []:
        actions.append(
            PlanAction(
                action="relocate-cloud-worktree",
                shell_transition="Cloud Sync -> Local Non-Synced Path",
                target=item.get("provider", "Cloud Sync"),
                reason=item.get("reason", "Workspace sits inside a cloud-synced folder."),
                details=item,
            )
        )

    return {
        "k_cap": k_cap,
        "k_active_skills": report["shells"]["k_shell"]["active_skills_count"],
        "k_overflow": report["shells"]["k_shell"]["overflow"],
        "action_count": len(actions),
        "actions": [a.to_dict() for a in actions],
    }
