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
from skillorbit.scanner import real_path, sha256_file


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

    def test_pack_blocks_existing_warm_library_target_without_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            lib = home / ".agents" / "skill-library" / "demo"
            _write_skill(agents, "demo-alpha", "Alpha", body="new source")
            _write_skill(agents, "demo-beta", "Beta", body="new beta")
            existing_md = _write_skill(lib, "demo-alpha", "Alpha", body="existing warm copy")
            existing_hash = sha256_file(existing_md)

            dry = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=True)
            self.assertFalse(dry["ok"])
            self.assertTrue(any(c["kind"] == "library_target_exists" for c in dry["conflicts"]))
            self.assertEqual(sha256_file(existing_md), existing_hash)
            self.assertTrue((agents / "demo-alpha" / "SKILL.md").is_file())
            self.assertFalse((agents / "demo-suite").exists())

            applied = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            self.assertFalse(applied["ok"])
            self.assertTrue(any(c["kind"] == "library_target_exists" for c in applied["conflicts"]))
            self.assertEqual(sha256_file(existing_md), existing_hash)
            self.assertTrue((agents / "demo-alpha" / "SKILL.md").is_file())
            self.assertTrue((agents / "demo-beta" / "SKILL.md").is_file())
            self.assertFalse((home / ".agents" / "backups").exists())

    def test_pack_blocks_existing_router_and_repeated_pack(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-a", "A")
            _write_skill(agents, "demo-b", "B")
            router_md = _write_skill(agents, "demo-suite", "Existing custom router", body="do not overwrite")
            router_hash = sha256_file(router_md)

            dry = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=True)
            self.assertFalse(dry["ok"])
            self.assertTrue(any(c["kind"] == "router_exists" for c in dry["conflicts"]))
            self.assertEqual(sha256_file(router_md), router_hash)

            applied = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            self.assertFalse(applied["ok"])
            self.assertEqual(sha256_file(router_md), router_hash)
            self.assertTrue((agents / "demo-a" / "SKILL.md").is_file())

            # Pack under a fresh router name, then add demo-c and repeat pack -> must block router overwrite
            first = pack_group(home, prefix="demo", router_name="demo-router", dry_run=False)
            self.assertTrue(first["ok"])
            _write_skill(agents, "demo-c", "C")
            repeat = pack_group(home, prefix="demo", router_name="demo-router", dry_run=False)
            self.assertFalse(repeat["ok"])
            self.assertTrue(any(c["kind"] == "router_exists" for c in repeat["conflicts"]))
            self.assertTrue((agents / "demo-c" / "SKILL.md").is_file())

    def test_dedupe_skips_when_companion_files_differ(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            codex = home / ".codex" / "skills"

            # Same SKILL.md, but differing scripts/references/assets/examples files -> must skip
            for skill_name, sub_dir, fname, a_txt, c_txt in [
                ("diff-script", "scripts", "run.py", "print(1)", "print(2)"),
                ("diff-ref", "references", "guide.md", "v1", "v2"),
                ("extra-asset", "assets", "icon.svg", None, "<svg/>"),
                ("extra-example", "examples", "demo.txt", "a", "b"),
            ]:
                _write_skill(agents, skill_name, "Desc", body="same body")
                _write_skill(codex, skill_name, "Desc", body="same body")
                if a_txt is not None:
                    (agents / skill_name / sub_dir).mkdir(parents=True, exist_ok=True)
                    (agents / skill_name / sub_dir / fname).write_text(a_txt, encoding="utf-8")
                (codex / skill_name / sub_dir).mkdir(parents=True, exist_ok=True)
                (codex / skill_name / sub_dir / fname).write_text(c_txt, encoding="utf-8")

            # Truly identical multi-file skill -> must be archived
            for root in (agents, codex):
                _write_skill(root, "same-multi", "Desc", body="same body")
                (root / "same-multi" / "scripts").mkdir(parents=True, exist_ok=True)
                (root / "same-multi" / "scripts" / "helper.py").write_text("x = 1", encoding="utf-8")

            res = dedupe_skills(home, dry_run=False)
            self.assertTrue(res["ok"])
            self.assertEqual([a["name"] for a in res["archived"]], ["same-multi"])
            self.assertFalse((codex / "same-multi").exists())
            skipped_names = {s["name"] for s in res["skipped_divergent"]}
            self.assertEqual(skipped_names, {"diff-script", "diff-ref", "extra-asset", "extra-example"})
            for name in skipped_names:
                self.assertTrue((codex / name / "SKILL.md").is_file())
                self.assertTrue((agents / name / "SKILL.md").is_file())
            for entry in res["skipped_divergent"]:
                self.assertTrue(entry.get("diff_files"))

    def test_rollback_rejects_post_op_modifications_and_extra_files(self) -> None:
        # 1. Modified moved Warm library skill
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])
            moved_md = home / ".agents" / "skill-library" / "demo" / "demo-1" / "SKILL.md"
            moved_md.write_text("user edited warm copy", encoding="utf-8")

            rb_dry = rollback_backup(bdir, dry_run=True)
            self.assertFalse(rb_dry["ok"])
            self.assertTrue(any(c["kind"] == "moved_target_modified" for c in rb_dry["conflicts"]))
            rb = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertEqual(moved_md.read_text(encoding="utf-8"), "user edited warm copy")

        # 2. Modified generated router SKILL.md
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])
            router_md = agents / "demo-suite" / "SKILL.md"
            router_md.write_text("user customized router", encoding="utf-8")

            rb = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertTrue(any(c["kind"] == "created_file_modified" for c in rb["conflicts"]))
            self.assertEqual(router_md.read_text(encoding="utf-8"), "user customized router")

        # 3. Extra user file added inside generated router dir
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])
            extra = agents / "demo-suite" / "notes.md"
            extra.write_text("keep me", encoding="utf-8")

            rb = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertTrue(any(c["kind"] == "unexpected_files_in_created_dir" for c in rb["conflicts"]))
            self.assertTrue(extra.is_file())

        # 4. Recreated / modified original skill directory
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One", body="original")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])
            recreated = _write_skill(agents, "demo-1", "One", body="new user work")

            rb = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertTrue(any(c["kind"] == "original_path_occupied" for c in rb["conflicts"]))
            self.assertIn("new user work", recreated.read_text(encoding="utf-8"))

    def test_rollback_preserves_preexisting_library_dir_and_unrelated_skills(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            lib = home / ".agents" / "skill-library" / "demo"
            unrelated_md = _write_skill(lib, "unrelated-skill", "Keep me", body="untouched")
            unrelated_hash = sha256_file(unrelated_md)

            _write_skill(agents, "demo-1", "One")
            _write_skill(agents, "demo-2", "Two")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            self.assertTrue(res["ok"])

            rb = rollback_backup(Path(res["backup_dir"]), dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertTrue(unrelated_md.is_file())
            self.assertEqual(sha256_file(unrelated_md), unrelated_hash)
            self.assertTrue((agents / "demo-1" / "SKILL.md").is_file())
            self.assertFalse((agents / "demo-suite").exists())

    def test_rollback_rejects_out_of_bounds_manifest_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            _write_skill(agents, "demo-1", "One")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])
            mpath = bdir / "backup_manifest.json"
            manifest = json.loads(mpath.read_text(encoding="utf-8"))

            outside = home / "important.txt"
            outside.write_text("precious", encoding="utf-8")
            manifest["created_paths"].append(str(outside))
            mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            rb_dry = rollback_backup(bdir, dry_run=True)
            self.assertFalse(rb_dry["ok"])
            self.assertTrue(any("Out-of-bounds" in e for e in rb_dry["errors"]))
            rb = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertEqual(outside.read_text(encoding="utf-8"), "precious")

            # Also reject targeting the root .agents/skills directory itself
            manifest["created_paths"] = [str(agents)]
            mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            rb_root = rollback_backup(bdir, dry_run=False)
            self.assertFalse(rb_root["ok"])
            self.assertTrue(any("Out-of-bounds" in e for e in rb_root["errors"]))

    def test_rollback_dry_run_reports_delete_restore_and_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            orig_md = _write_skill(agents, "demo-1", "One")
            res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
            bdir = Path(res["backup_dir"])

            rb_dry = rollback_backup(bdir, dry_run=True)
            self.assertTrue(rb_dry["ok"])
            self.assertEqual(rb_dry["conflicts"], [])
            self.assertTrue(any("demo-suite" in p for p in rb_dry["would_delete"]))
            self.assertTrue(any("demo-1" in p for p in rb_dry["would_delete"]))
            self.assertEqual(
                [real_path(Path(p)) for p in rb_dry["would_restore"]],
                [real_path(agents / "demo-1")],
            )
            self.assertEqual(rb_dry["would_overwrite"], [])
            self.assertFalse(orig_md.exists())

    def test_gemini_cli_skills_scanned_deduped_and_rolled_back(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agents = home / ".agents" / "skills"
            gemini_cli = home / ".gemini" / "skills"
            _write_skill(agents, "shared-tool", "Shared", body="same content")
            sec_md = _write_skill(gemini_cli, "shared-tool", "Shared", body="same content")
            orig_hash = sha256_file(sec_md)

            report = analyze(home, relative_paths=True)
            sources = {s["source"] for s in report["skills"]}
            self.assertIn("gemini-cli", sources)
            self.assertEqual(len(report["issues"]["duplicate_skills"]), 1)

            res = dedupe_skills(home, dry_run=False)
            self.assertTrue(res["ok"])
            self.assertEqual([a["source"] for a in res["archived"]], ["gemini-cli"])
            self.assertFalse(sec_md.exists())

            rb = rollback_backup(Path(res["backup_dir"]), dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertTrue(sec_md.is_file())
            self.assertEqual(sha256_file(sec_md), orig_hash)

    def test_audit_strict_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            _write_skill(home / ".agents" / "skills", "clean-a", "Clean A")
            self.assertEqual(cli_main(["--home", str(home), "audit", "--strict", "--format", "json", "--compact"]), 0)

            _write_skill(home / ".agents" / "skills", "clean-b", "Clean B")
            # Overflow without --strict returns 0
            self.assertEqual(cli_main(["--home", str(home), "audit", "--k-cap", "1", "--format", "json", "--compact"]), 0)
            # Overflow with --strict returns 2
            self.assertEqual(cli_main(["--home", str(home), "audit", "--k-cap", "1", "--strict", "--format", "json", "--compact"]), 2)
            # Non-overflow issue alone with --strict also returns 2
            _write_skill(home / ".codex" / "skills", "clean-a", "Clean A duplicate")
            self.assertEqual(cli_main(["--home", str(home), "audit", "--k-cap", "50", "--strict", "--format", "json", "--compact"]), 2)


if __name__ == "__main__":
    unittest.main()
