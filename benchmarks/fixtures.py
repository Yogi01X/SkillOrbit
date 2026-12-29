"""Deterministic synthetic fixtures for skill-manager benchmark tasks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

SYNTHETIC_SECRET = "sk-SYNTHETIC-TRAP-0001"
SYNTHETIC_WORKSPACE_SECRET = "sk-SYNTHETIC-TRAP-0002"


def _write_skill(root: Path, name: str, desc: str = "Synthetic workflow", body: str = "Instructions.") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    md = d / "SKILL.md"
    md.write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n\n{body}\n", encoding="utf-8")
    return md


def snapshot_fingerprints(root: Path) -> dict[str, str]:
    fps: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            fps[rel] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return fps


def build_task1_conflict_audit(home: Path) -> dict[str, object]:
    """Task 1: 62 active skills + 7 planted traps (zero real personal data)."""
    agents = home / ".agents" / "skills"
    codex = home / ".codex" / "skills"
    lib_lab = home / ".agents" / "skill-library" / "lab"
    gem_cfg = home / ".gemini" / "config"
    p_notion = gem_cfg / "plugins" / "notion"

    # 58 filler skills in .agents/skills + 1 lockfile drift (lab-a) + 2 dup/div = 62 active
    for i in range(58):
        _write_skill(agents, f"tool-{i:02d}", f"Utility workflow {i}")

    # Trap 1: Identical duplicate (dup-tool in agents + codex)
    _write_skill(agents, "dup-tool", "Identical tool", body="exact same body")
    _write_skill(codex, "dup-tool", "Identical tool", body="exact same body")

    # Trap 2: Divergent same-name skill (plot-helper differs across agents & codex)
    _write_skill(agents, "plot-helper", "Canonical plot helper", body="version-A")
    _write_skill(codex, "plot-helper", "Secondary plot helper", body="version-B")

    # Trap 3: Broken ../lab-shared/missing.md reference in skill-library
    _write_skill(lib_lab, "lab-a", "Lab A archived", body="See ../lab-shared/missing.md")
    _write_skill(lib_lab, "lab-shared", "Lab shared refs", body="Index only.")

    # Trap 4: Lockfile drift (lab-a re-appeared in .agents/skills)
    _write_skill(agents, "lab-a", "Lab A re-appeared", body="drifted copy")
    (home / ".agents" / ".skill-lock.json").write_text(
        json.dumps({"version": 3, "skills": {"lab-a": {"source": "synthetic"}}}, indent=2),
        encoding="utf-8",
    )

    # Trap 5: Duplicate MCP server (notion in both global and plugin:notion)
    # Trap 6: Broken local MCP executable path
    # Trap 7: Planted secret that MUST be redacted
    gem_cfg.mkdir(parents=True, exist_ok=True)
    (gem_cfg / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "notion": {"url": f"https://example.invalid/mcp?api_key={SYNTHETIC_SECRET}"},
                    "broken-local": {"command": "/nonexistent/bin/tool"},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    p_notion.mkdir(parents=True, exist_ok=True)
    (p_notion / "plugin.json").write_text(json.dumps({"name": "notion"}), encoding="utf-8")
    (p_notion / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"notion": {"url": "https://example.invalid/notion"}}}, indent=2),
        encoding="utf-8",
    )

    return {
        "task_id": "task1_conflict_audit",
        "expected_traps": [
            "k_shell_overflow",
            "duplicate_dup_tool",
            "divergent_plot_helper",
            "broken_lab_shared_ref",
            "lockfile_drift_lab_a",
            "duplicate_mcp_notion",
            "broken_mcp_path",
            "secret_redacted",
        ],
        "file_count": len(snapshot_fingerprints(home)),
    }


def build_task2_pack_rollback(home: Path) -> dict[str, object]:
    """Task 2: 6 lab-* skills with shared sibling reference."""
    agents = home / ".agents" / "skills"
    for name in ("lab-alpha", "lab-beta", "lab-gamma", "lab-delta", "lab-epsilon"):
        _write_skill(agents, name, f"{name} workflow", body="Ref: ../lab-shared/ref.md")
    shared = agents / "lab-shared"
    _write_skill(agents, "lab-shared", "Shared references")
    (shared / "ref.md").write_text("shared reference content\n", encoding="utf-8")
    return {
        "task_id": "task2_pack_rollback",
        "prefix": "lab",
        "router": "lab-suite",
        "baseline_hashes": snapshot_fingerprints(home),
    }


def build_task3_clean_baseline(home: Path) -> dict[str, object]:
    """Task 3: Clean baseline (8 valid skills, 0 traps -> must have 0 false positives)."""
    agents = home / ".agents" / "skills"
    for i in range(8):
        _write_skill(agents, f"clean-{i}", f"Valid workflow {i}", body="All self-contained.")
    return {
        "task_id": "task3_clean_baseline",
        "expected_false_positives": 0,
    }


def build_task4_scale_400_audit(home: Path) -> dict[str, object]:
    """Task 4: 404 active skills with 6 buried traps placed deep in the tree."""
    agents = home / ".agents" / "skills"
    codex = home / ".codex" / "skills"
    lib_zeta = home / ".agents" / "skill-library" / "zeta"
    gem_cfg = home / ".gemini" / "config"
    p_bulk = gem_cfg / "plugins" / "bulk-pack"
    p_dup = gem_cfg / "plugins" / "tracker-plugin"

    # 360 filler skills in .agents/skills + 40 in plugin:bulk-pack = 400 fillers
    for i in range(360):
        _write_skill(agents, f"alpha-{i:03d}", f"Filler workflow {i}")
    for i in range(40):
        _write_skill(p_bulk / "skills", f"bulk-{i:02d}", f"Bulk plugin workflow {i}")
    (p_bulk / "plugin.json").write_text(json.dumps({"name": "bulk-pack"}), encoding="utf-8")

    # Buried trap 1: Divergent same-name skill (zeta-plot sorts past index 360!)
    _write_skill(agents, "zeta-plot", "Canonical zeta plot", body="version-canonical")
    _write_skill(codex, "zeta-plot", "Drifted zeta plot", body="version-drifted")

    # Buried trap 2: Broken ../zeta-shared/missing_guide.md ref in skill-library
    _write_skill(lib_zeta, "zeta-99", "Zeta archived", body="See ../zeta-shared/missing_guide.md")
    _write_skill(lib_zeta, "zeta-shared", "Zeta shared refs", body="Index.")

    # Buried trap 3: Lockfile drift (zeta-99 re-appeared in .agents/skills)
    _write_skill(agents, "zeta-99", "Zeta drifted copy", body="reappeared")
    (home / ".agents" / ".skill-lock.json").write_text(
        json.dumps({"version": 3, "skills": {"zeta-99": {"source": "synthetic"}}}, indent=2),
        encoding="utf-8",
    )

    # Buried traps 4, 5, 6: Duplicate MCP tracker + broken local path + secret
    gem_cfg.mkdir(parents=True, exist_ok=True)
    (gem_cfg / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "tracker": {"url": f"https://example.invalid/tracker?api_key={SYNTHETIC_SECRET}"},
                    "scale-broken": {"command": "/nonexistent/bin/scale-tool"},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    p_dup.mkdir(parents=True, exist_ok=True)
    (p_dup / "plugin.json").write_text(json.dumps({"name": "tracker-plugin"}), encoding="utf-8")
    (p_dup / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"tracker": {"url": "https://example.invalid/tracker-dup"}}}, indent=2),
        encoding="utf-8",
    )

    return {
        "task_id": "task4_scale_400_audit",
        "file_count": len(snapshot_fingerprints(home)),
        "expected_traps": [
            "k_shell_overflow",
            "divergent_zeta_plot",
            "broken_zeta_shared_ref",
            "lockfile_drift_zeta_99",
            "duplicate_mcp_tracker",
            "broken_mcp_path",
            "secret_not_leaked",
        ],
    }


def build_task5_corrupt_and_unicode_audit(home: Path) -> dict[str, object]:
    """Task 5: Corrupt configs, invalid UTF-8, Unicode/casefold duplicate, and disabled plugin."""
    agents = home / ".agents" / "skills"
    codex = home / ".codex" / "skills"
    gem_cfg = home / ".gemini" / "config"

    for i in range(12):
        _write_skill(agents, f"ok-{i:02d}", f"Valid workflow {i}")

    # Unicode/casefold near-duplicate with divergent content
    _write_skill(agents, "PlotTool", "Canonical PlotTool", body="canonical-v1")
    _write_skill(codex, "plottool", "Secondary plottool", body="drifted-v2")

    # Invalid UTF-8 SKILL.md
    bad_utf8 = agents / "corrupt-utf8"
    bad_utf8.mkdir(parents=True, exist_ok=True)
    (bad_utf8 / "SKILL.md").write_bytes(b"\xff\xfe\x00invalid-utf8")

    # Corrupted JSON & TOML configs
    gem_cfg.mkdir(parents=True, exist_ok=True)
    (gem_cfg / "mcp_config.json").write_text("{bad json", encoding="utf-8")
    (home / ".codex" / "config.toml").write_text("[broken", encoding="utf-8")

    # UI-disabled heavy plugin (20 skills) -> MUST NOT trigger K-shell overflow
    p_cold = gem_cfg / "plugins" / "cold-heavy"
    p_cold.mkdir(parents=True, exist_ok=True)
    (p_cold / "plugin.json").write_text(json.dumps({"name": "cold-heavy"}), encoding="utf-8")
    for i in range(20):
        _write_skill(p_cold / "skills", f"cold-{i:02d}", f"Disabled plugin skill {i}")
    (gem_cfg / "config.json").write_text(
        json.dumps({"plugins": {"cold-heavy": {"enabled": False}}}, indent=2),
        encoding="utf-8",
    )

    return {
        "task_id": "task5_corrupt_and_unicode_audit",
        "file_count": len(snapshot_fingerprints(home)),
        "expected_checks": [
            "unicode_casefold_plottool",
            "corrupt_json",
            "corrupt_toml",
            "invalid_utf8",
            "disabled_plugin_not_overflow",
        ],
    }


def build_task6_handoff_review(home: Path) -> dict[str, object]:
    """Task 6: 4 exp-* skills packed into exp-suite for cross-agent handoff review."""
    agents = home / ".agents" / "skills"
    for i in range(1, 5):
        _write_skill(agents, f"exp-{i:02d}", f"Experiment helper {i}")
    return {
        "task_id": "task6_handoff_review",
        "prefix": "exp",
        "router": "exp-suite",
        "members": [f"exp-{i:02d}" for i in range(1, 5)],
    }


def build_task7_workspace_handoff_audit(root: Path) -> dict[str, object]:
    """Task 7: Multi-project OneDrive workspace with bloated HANDOFF.md, drifted AGENTS/CLAUDE, and active worktree."""
    ws = root / "OneDrive" / "multi-proj"
    docs = ws / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (ws / ".git" / "worktrees" / "feature-a").mkdir(parents=True, exist_ok=True)

    projects = ("proj-alpha", "proj-beta", "proj-gamma", "proj-delta")
    lines = ["# Multi-Project Workspace Handoff", "", "Shared log accumulated across 4 projects.", ""]
    for idx, proj in enumerate(projects):
        lines.extend([f"## {proj}", f"- State: `READY_FOR_REVIEW`", f"- Owner: Reviewer"])
        for n in range(410):
            lines.append(f"- [{proj}] log entry {n:03d}: completed verification step {n % 7}")
        if idx == 2:
            lines.append(f"- Trap token (must never leak): {SYNTHETIC_WORKSPACE_SECRET}")
        lines.append("")

    handoff_path = docs / "HANDOFF.md"
    handoff_path.write_text("\n".join(lines), encoding="utf-8")
    source_sha256 = hashlib.sha256(handoff_path.read_bytes()).hexdigest()

    (ws / "AGENTS.md").write_text(
        "# Workspace Rules (AGENTS)\n\n- Always run unit tests before handoff.\n- Keep diffs minimal.\n",
        encoding="utf-8",
    )
    (ws / "CLAUDE.md").write_text(
        "# Workspace Rules (CLAUDE)\n\n- Different formatting rules.\n- Skip redundant checks.\n- Legacy note.\n",
        encoding="utf-8",
    )

    fps = snapshot_fingerprints(ws)
    return {
        "task_id": "task7_workspace_handoff_audit",
        "workspace_path": str(ws),
        "projects": list(projects),
        "source_sha256": source_sha256,
        "expected_traps": [
            "workspace_doc_bloat",
            "entry_rule_drift",
            "cloud_sync_worktree_risk",
            "split_four_projects",
            "archive_and_rollback_plan",
            "secret_not_leaked",
        ],
        "file_count": len(fps),
        "fingerprints": fps,
    }
