"""Human-readable, Markdown, and JSON (full or compact) reporters."""

from __future__ import annotations

import json
from typing import Any


def compact_audit_payload(report: dict[str, Any]) -> dict[str, Any]:
    """Strip empty issue lists and verbose item arrays for lean LLM consumption."""
    non_empty_issues = {k: v for k, v in (report.get("issues") or {}).items() if v}
    sh = report["shells"]
    if sh["k_shell"].get("overflow"):
        non_empty_issues["k_shell_overflow"] = {
            "hot_skills": sh["k_shell"]["active_skills_count"],
            "k_cap": sh["k_shell"]["k_cap"],
            "overflow_by": sh["k_shell"]["overflow_by"],
        }
    return {
        "v": report["version"],
        "core_rules": sh["nucleus"]["always_on_rules_count"],
        "core_chars": sh["nucleus"]["always_on_rules_chars"],
        "hot_skills": sh["k_shell"]["active_skills_count"],
        "k_cap": sh["k_shell"]["k_cap"],
        "overflow": sh["k_shell"]["overflow_by"],
        "warm_lib": sh["l_shell"]["library_skills_count"],
        "cold_disabled": len(sh["m_shell"]["disabled_plugins"]),
        "issues": non_empty_issues,
    }


def render_audit(report: dict[str, Any], fmt: str = "text", compact: bool = False) -> str:
    if fmt == "json":
        payload = compact_audit_payload(report) if compact else report
        return json.dumps(payload, separators=(",", ":") if compact else None, indent=None if compact else 2, ensure_ascii=False)

    sh = report["shells"]
    iss = report["issues"]
    nuc = sh["nucleus"]
    ks = sh["k_shell"]
    ls = sh["l_shell"]
    ms = sh["m_shell"]

    if fmt == "md":
        lines = [
            "# SkillOrbit Audit Report",
            "",
            "| Layer | Shell | Count / Size | Status |",
            "| :--- | :--- | :--- | :--- |",
            f"| Core Rules | Nucleus | {nuc['always_on_rules_count']} rules ({nuc['always_on_rules_chars']} chars) | Active |",
            f"| Hot Active Skills | K-Shell (n=1) | {ks['active_skills_count']} / {ks['k_cap']} (routers: {ks['routers_count']}) | {'OVERFLOW (+' + str(ks['overflow_by']) + ')' if ks['overflow'] else 'OK'} |",
            f"| Warm Library | L-Shell (n=2) | {ls['library_skills_count']} archived | On-demand |",
            f"| Cold Plugins | M-Shell (n=3) | {len(ms['disabled_plugins'])} disabled, {len(ms['heavy_enabled_candidates'])} heavy enabled | Cold |",
            "",
            "## Findings",
            f"- Duplicate skills: **{len(iss['duplicate_skills'])}** (divergent content: **{len(iss['divergent_skills'])}**)",
            f"- Frontmatter issues: **{len(iss['frontmatter_issues'])}**",
            f"- Syntax errors: **{len(iss['syntax_errors'])}**",
            f"- Duplicate Antigravity MCPs: **{len(iss['duplicate_mcps'])}**",
            f"- Broken MCP local paths: **{len(iss['broken_mcp_paths'])}**",
            f"- Broken library `../*-shared` refs: **{len(iss['broken_library_refs'])}**",
            f"- Lockfile drift (standalone re-appeared): **{len(iss['lockfile_drift'])}**",
        ]
        if "workspace_doc_bloat" in iss:
            lines.extend(
                [
                    f"- Workspace doc bloat: **{len(iss['workspace_doc_bloat'])}**",
                    f"- Entry rule drift (`AGENTS.md` ↔ `CLAUDE.md`): **{len(iss['entry_rule_drift'])}**",
                    f"- Cloud-sync worktree risk: **{len(iss['cloud_sync_worktree_risk'])}**",
                ]
            )
        return "\n".join(lines)

    status = f"OVERFLOW (+{ks['overflow_by']})" if ks["overflow"] else "OK"
    lines = [
        f"=== SkillOrbit Audit (v{report['version']}) ===",
        f"  Core Rules (Nucleus) : {nuc['always_on_rules_count']} always-on rules, {nuc['always_on_rules_chars']} chars",
        f"  Hot Skills (K-Shell) : {ks['active_skills_count']} / {ks['k_cap']} active skills ({ks['routers_count']} routers) [{status}]",
        f"  Warm Lib   (L-Shell) : {ls['library_skills_count']} library sub-skills, {len(ls['enabled_normal_plugins'])} normal plugins",
        f"  Cold Plug  (M-Shell) : {len(ms['disabled_plugins'])} disabled, {len(ms['heavy_enabled_candidates'])} heavy enabled candidates",
        "",
        "--- Health Checks ---",
        f"  Duplicate skills        : {len(iss['duplicate_skills'])} (divergent: {len(iss['divergent_skills'])})",
        f"  Frontmatter issues      : {len(iss['frontmatter_issues'])}",
        f"  Syntax errors           : {len(iss['syntax_errors'])}",
        f"  Duplicate MCPs          : {len(iss['duplicate_mcps'])}",
        f"  Broken MCP local paths  : {len(iss['broken_mcp_paths'])}",
        f"  Broken library refs     : {len(iss['broken_library_refs'])}",
        f"  Lockfile drift          : {len(iss['lockfile_drift'])}",
    ]
    if "workspace_doc_bloat" in iss:
        lines.extend(
            [
                f"  Workspace doc bloat     : {len(iss['workspace_doc_bloat'])}",
                f"  Entry rule drift        : {len(iss['entry_rule_drift'])}",
                f"  Cloud-sync worktree risk: {len(iss['cloud_sync_worktree_risk'])}",
            ]
        )
    if iss["divergent_skills"]:
        lines.append("\n[Divergent same-name skills]")
        for d in iss["divergent_skills"]:
            lines.append(f"  - {d['name']}: {[loc['source'] for loc in d['locations']]}")
    if ms["heavy_enabled_candidates"]:
        lines.append("\n[Cold-layer candidates (heavy enabled plugins)]")
        lines.append("  - " + ", ".join(ms["heavy_enabled_candidates"]))
    return "\n".join(lines)


def render_plan(plan: dict[str, Any], fmt: str = "text", compact: bool = False) -> str:
    if fmt == "json":
        payload = plan if not compact else {"k_cap": plan["k_cap"], "hot_skills": plan["k_active_skills"], "actions": plan["actions"]}
        return json.dumps(payload, separators=(",", ":") if compact else None, indent=None if compact else 2, ensure_ascii=False)
    if fmt == "md":
        lines = [
            "# SkillOrbit Optimization Plan",
            "",
            f"- Hot active skills: **{plan['k_active_skills']} / {plan['k_cap']}**",
            f"- Recommended actions: **{plan['action_count']}**",
            "",
            "| Action | Transition | Target | Reason |",
            "| :--- | :--- | :--- | :--- |",
        ]
        for a in plan["actions"]:
            lines.append(f"| `{a['action']}` | {a['shell_transition']} | `{a['target']}` | {a['reason']} |")
        return "\n".join(lines)

    lines = [
        f"=== SkillOrbit Plan ({plan['k_active_skills']} / {plan['k_cap']} hot active skills) ===",
        f"Recommended actions: {plan['action_count']}",
    ]
    if not plan["actions"]:
        lines.append("  No actions needed — active layers are within budget and clean.")
    for idx, a in enumerate(plan["actions"], 1):
        lines.append(f"  {idx}. [{a['action']}] {a['target']} ({a['shell_transition']})")
        lines.append(f"     Reason: {a['reason']}")
        if a.get("command_hint"):
            lines.append(f"     Hint  : {a['command_hint']}")
    return "\n".join(lines)
