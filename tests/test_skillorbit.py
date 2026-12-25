"""Unit tests for skill-manager using isolated temporary directories."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from skillorbit.analyzer import analyze, build_plan
from skillorbit.backup import rollback_backup
from skillorbit.cli import main as cli_main
from skillorbit.handoff import generate_handoff
from skillorbit.reporters import render_audit
from skillorbit.router_gen import dedupe_skills, pack_group
from skillorbit.scanner import sha256_file


def _write_skill(root: Path, name: str, desc: str = "Sample workflow", body: str = "Body") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    md = d / "SKILL.md"
    md.write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n\n{body}\n", encoding="utf-8")
    return md


class TestSkillManager(unittest.TestCase):
    def test_audit_detects_unicode_casefold_duplicates_and_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            codex = home / ".codex" / "skills"
            _write_skill(agents, "shared-a", "Shared skill A")
            _write_skill(codex, "shared-a", "Shared skill A")
            _write_skill(agents, "PlotTool", "Canonical Plot", body="v1")
            _write_skill(codex, "plottool", "Secondary Plot", body="v2")
            _write_skill(agents, "extra-c", "Extra C")

            report = analyze(home, k_cap=3, relative_paths=True)
            self.assertEqual(report["home"], ".")
            self.assertTrue(report["shells"]["k_shell"]["overflow"])
            self.assertEqual(report["shells"]["k_shell"]["active_skills_count"], 5)
            self.assertEqual(len(report["issues"]["duplicate_skills"]), 2)
            self.assertEqual(len(report["issues"]["divergent_skills"]), 1)

    def test_secret_redaction_in_mcp_scan(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cfg_dir = home / ".gemini" / "config"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            secret_val = "sk-SYNTHETIC-TRAP-0001"
            (cfg_dir / "mcp_config.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "demo": {
                                "url": f"https://example.invalid/mcp?api_key={secret_val}",
                                "env": {"API_KEY": secret_val, "SAFE_FLAG": "1"},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            report = analyze(home)
            serialized = json.dumps(report)
            self.assertNotIn(secret_val, serialized)
            self.assertIn("env.API_KEY", report["mcps"][0]["redacted_keys"])
            self.assertTrue(report["mcps"][0]["url"].endswith("?<redacted>"))

    def test_pack_dry_run_and_apply_with_router_generation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            for name in ("demo-alpha", "demo-beta", "demo-gamma"):
                _write_skill(agents, name, f"{name} tool", body="See ../demo-shared/ref.md")
            shared_dir = agents / "demo-shared"
            _write_skill(agents, "demo-shared", "Shared refs")
            (shared_dir / "ref.md").write_text("shared ref", encoding="utf-8")

            dry = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=True)
            self.assertTrue(dry["ok"])
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["packed_count"], 4)
            self.assertTrue((agents / "demo-alpha" / "SKILL.md").is_file())

            applied = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            self.assertTrue(applied["ok"])
            self.assertFalse((agents / "demo-alpha").exists())
            router_md = agents / "demo-suite" / "SKILL.md"
            router_text = router_md.read_text(encoding="utf-8")
            self.assertIn("../../skill-library/demo/demo-alpha/SKILL.md", router_text)
            self.assertNotIn(str(home), router_text)

            report = analyze(home)
            self.assertEqual(report["shells"]["l_shell"]["library_skills_count"], 4)
            self.assertEqual(len(report["issues"]["broken_library_refs"]), 0)

    def test_dedupe_identical_and_skips_divergent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            codex = home / ".codex" / "skills"
            _write_skill(agents, "same-skill", "Same", body="identical")
            _write_skill(codex, "same-skill", "Same", body="identical")
            _write_skill(agents, "diff-skill", "Canon", body="one")
            _write_skill(codex, "diff-skill", "Other", body="two")

            res = dedupe_skills(home, dry_run=False)
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["archived"]), 1)
            self.assertFalse((codex / "same-skill").exists())
            self.assertEqual(len(res["skipped_divergent"]), 1)
            self.assertTrue((codex / "diff-skill" / "SKILL.md").is_file())

    def test_backup_and_rollback_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            orig_md = _write_skill(agents, "demo-one", "One")
            orig_hash = sha256_file(orig_md)
            _write_skill(agents, "demo-two", "Two")

            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            backup_dir = Path(res["backup_dir"])
            self.assertFalse(orig_md.exists())

            rb_dry = rollback_backup(backup_dir, dry_run=True)
            self.assertTrue(rb_dry["ok"])
            self.assertFalse(orig_md.exists())

            rb = rollback_backup(backup_dir, dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertEqual(sha256_file(orig_md), orig_hash)
            self.assertFalse((agents / "demo-suite").exists())

    def test_plan_generates_shell_recommendations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            for i in range(4):
                _write_skill(agents, f"grp-s{i}", f"Group skill {i}")
            p_dir = home / ".gemini" / "config" / "plugins" / "heavy"
            p_dir.mkdir(parents=True, exist_ok=True)
            (p_dir / "plugin.json").write_text(json.dumps({"name": "heavy"}), encoding="utf-8")
            for i in range(10):
                _write_skill(p_dir / "skills", f"h-{i}", f"Heavy {i}")

            report = analyze(home, k_cap=5)
            plan = build_plan(report, k_cap=5)
            actions = {a["action"] for a in plan["actions"]}
            self.assertIn("pack", actions)
            self.assertIn("disable-to-m-shell", actions)
            self.assertEqual(cli_main(["--home", str(home), "audit", "--format", "md", "--relative-paths"]), 0)

    def test_config_json_plugin_disabled_respected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cfg_dir = home / ".gemini" / "config"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "config.json").write_text(
                json.dumps({"plugins": {"cold-plug": {"enabled": False}}, "userSettings": {"theme": "dark"}}),
                encoding="utf-8",
            )
            p_dir = cfg_dir / "plugins" / "cold-plug"
            p_dir.mkdir(parents=True, exist_ok=True)
            (p_dir / "plugin.json").write_text(json.dumps({"name": "cold-plug"}), encoding="utf-8")
            _write_skill(p_dir / "skills", "hidden-1", "Hidden")
            (p_dir / "rules").mkdir(parents=True, exist_ok=True)
            (p_dir / "rules" / "AGENTS.md").write_text("Ignored rule", encoding="utf-8")

            report = analyze(home)
            self.assertEqual(report["shells"]["k_shell"]["active_skills_count"], 0)
            self.assertEqual(report["shells"]["nucleus"]["always_on_rules_count"], 0)
            self.assertIn("cold-plug", report["shells"]["m_shell"]["disabled_plugins"])

    def test_compact_json_output_is_smaller_and_clean(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            _write_skill(home / ".agents" / "skills", "clean-1", "Clean")
            report = analyze(home)
            full_json = render_audit(report, fmt="json", compact=False)
            compact_json = render_audit(report, fmt="json", compact=True)
            parsed = json.loads(compact_json)
            self.assertLess(len(compact_json), len(full_json))
            self.assertEqual(parsed["issues"], {})
            self.assertEqual(parsed["hot_skills"], 1)

            # Verify k_shell_overflow is surfaced inside issues when active > k_cap
            _write_skill(home / ".agents" / "skills", "clean-2", "Clean 2")
            overflow_report = analyze(home, k_cap=1)
            overflow_compact = json.loads(render_audit(overflow_report, fmt="json", compact=True))
            self.assertIn("k_shell_overflow", overflow_compact["issues"])
            self.assertEqual(overflow_compact["issues"]["k_shell_overflow"]["overflow_by"], 1)

    def test_handoff_generates_ready_for_review_report(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One")
            _write_skill(agents, "demo-2", "Two")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            self.assertTrue(res["ok"])

            md = generate_handoff(home, backup_dir=Path(res["backup_dir"]), k_cap=50, relative_paths=True)
            self.assertIn("READY_FOR_REVIEW", md)
            self.assertIn("skillorbit rollback", md)
            self.assertIn("demo-1", md)
            self.assertNotIn(str(home), md)
            self.assertEqual(cli_main(["--home", str(home), "handoff"]), 0)


if __name__ == "__main__":
    unittest.main()
