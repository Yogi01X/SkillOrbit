"""Human-readable, Markdown, and JSON reporters."""

from __future__ import annotations

import json
from typing import Any


def render_audit(report: dict[str, Any], fmt: str = "text") -> str:
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=False)

    sh = report["shells"]
    iss = report["issues"]
    nuc = sh["nucleus"]
    ks = sh["k_shell"]
    ls = sh["l_shell"]
    ms = sh["m_shell"]

    if fmt == "md":
        lines = [
            "# skill-manager Audit Report",
            "",
            "| Shell | Layer | Count / Size | Status |",
            "| :--- | :--- | :--- | :--- |",
            f"| Nucleus | Always-On Rules | {nuc['always_on_rules_count']} rules ({nuc['always_on_rules_chars']} chars) | Core |",
            f"| K-Shell (n=1) | Active Skills | {ks['active_skills_count']} / {ks['k_cap']} (routers: {ks['routers_count']}) | {'OVERFLOW (+' + str(ks['overflow_by']) + ')' if ks['overflow'] else 'OK'} |",
            f"| L-Shell (n=2) | Library Sub-Skills | {ls['library_skills_count']} archived | On-demand |",
            f"| M-Shell (n=3) | Cold / Heavy Plugins | {len(ms['disabled_plugins'])} disabled, {len(ms['heavy_enabled_candidates'])} heavy enabled | Cold |",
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
        return "\n".join(lines)

    status = f"OVERFLOW (+{ks['overflow_by']})" if ks["overflow"] else "OK"
    lines = [
        f"=== skill-manager Audit (v{report['version']}) ===",
        f"  Nucleus (Core)  : {nuc['always_on_rules_count']} always-on rules, {nuc['always_on_rules_chars']} chars",
        f"  K-Shell (Hot)   : {ks['active_skills_count']} / {ks['k_cap']} active skills ({ks['routers_count']} routers) [{status}]",
        f"  L-Shell (Warm)  : {ls['library_skills_count']} library sub-skills, {len(ls['enabled_normal_plugins'])} normal plugins",
        f"  M-Shell (Cold)  : {len(ms['disabled_plugins'])} disabled, {len(ms['heavy_enabled_candidates'])} heavy enabled candidates",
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
    if iss["divergent_skills"]:
        lines.append("\n[Divergent same-name skills]")
        for d in iss["divergent_skills"]:
            lines.append(f"  - {d['name']}: {[loc['source'] for loc in d['locations']]}")
    if ms["heavy_enabled_candidates"]:
        lines.append("\n[M-Shell candidates (heavy enabled plugins)]")
        lines.append("  - " + ", ".join(ms["heavy_enabled_candidates"]))
    return "\n".join(lines)


def render_plan(plan: dict[str, Any], fmt: str = "text") -> str:
    if fmt == "json":
        return json.dumps(plan, indent=2, ensure_ascii=False)
    if fmt == "md":
        lines = [
            "# skill-manager Optimization Plan",
            "",
            f"- K-Shell active skills: **{plan['k_active_skills']} / {plan['k_cap']}**",
            f"- Recommended actions: **{plan['action_count']}**",
            "",
            "| Action | Transition | Target | Reason |",
            "| :--- | :--- | :--- | :--- |",
        ]
        for a in plan["actions"]:
            lines.append(f"| `{a['action']}` | {a['shell_transition']} | `{a['target']}` | {a['reason']} |")
        return "\n".join(lines)

    lines = [
        f"=== skill-manager Plan ({plan['k_active_skills']} / {plan['k_cap']} K-shell skills) ===",
        f"Recommended actions: {plan['action_count']}",
    ]
    if not plan["actions"]:
        lines.append("  No actions needed — shells are within budget and clean.")
    for idx, a in enumerate(plan["actions"], 1):
        lines.append(f"  {idx}. [{a['action']}] {a['target']} ({a['shell_transition']})")
        lines.append(f"     Reason: {a['reason']}")
        if a.get("command_hint"):
            lines.append(f"     Hint  : {a['command_hint']}")
    return "\n".join(lines)
