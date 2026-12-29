"""Isolated unit and regression tests for v0.5.1 workspace context & HANDOFF governance."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from benchmarks.fixtures import SYNTHETIC_WORKSPACE_SECRET, build_task7_workspace_handoff_audit
from skillorbit.analyzer import analyze, build_plan
from skillorbit.backup import rollback_backup
from skillorbit.cli import main as cli_main
from skillorbit.reporters import render_audit
from skillorbit.scanner import sha256_file
from skillorbit.workspace import scan_workspace, split_handoff


class TestWorkspaceGovernance(unittest.TestCase):
    def test_audit_without_workspace_has_zero_regression(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            report = analyze(home, k_cap=50, relative_paths=True)
            self.assertNotIn("workspace_doc_bloat", report["issues"])
            self.assertNotIn("entry_rule_drift", report["issues"])
            self.assertNotIn("cloud_sync_worktree_risk", report["issues"])
            compact = json.loads(render_audit(report, fmt="json", compact=True))
            self.assertEqual(compact["issues"], {})

    def test_bloated_handoff_crlf_utf8_and_zero_secret_leak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "workspace"
            docs = ws / "docs"
            docs.mkdir(parents=True)
            lines = ["# Multi-Project Handoff", "", "## proj-alpha", "中文状态记录"]
            lines.extend([f"- item {i}: ok" for i in range(1650)])
            lines.append(f"- leaked_ref: {SYNTHETIC_WORKSPACE_SECRET}")
            (docs / "HANDOFF.md").write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))

            report = analyze(Path(td) / "empty-home", workspace=ws, relative_paths=True)
            for fmt in ("text", "md", "json"):
                rendered = render_audit(report, fmt=fmt, compact=(fmt == "json"))
                self.assertNotIn(SYNTHETIC_WORKSPACE_SECRET, rendered)
            bloat = report["issues"]["workspace_doc_bloat"]
            self.assertEqual(len(bloat), 1)
            self.assertEqual(bloat[0]["kind"], "handoff")
            self.assertGreater(bloat[0]["lines"], 1600)
            self.assertGreater(bloat[0]["estimated_tokens"], 0)

    def test_agents_claude_three_state_drift_detection(self) -> None:
        # 1. Identical -> no drift
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            content = "# Shared Rules\n\n- Keep diffs minimal.\n"
            (ws / "AGENTS.md").write_text(content, encoding="utf-8")
            (ws / "CLAUDE.md").write_text(content, encoding="utf-8")
            self.assertEqual(scan_workspace(ws)["entry_rule_drift"], [])

        # 2. Thin reference shim -> no drift
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "AGENTS.md").write_text("# Shared Rules\n\n" + "\n".join(f"- rule {i}" for i in range(40)), encoding="utf-8")
            (ws / "CLAUDE.md").write_text("# Claude Entry\n\nSee @AGENTS.md for all shared rules.\n", encoding="utf-8")
            self.assertEqual(scan_workspace(ws)["entry_rule_drift"], [])

        # 3. Diverged without shim -> drift reported, zero body leaked
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "AGENTS.md").write_text(f"# Codex Rules\n{SYNTHETIC_WORKSPACE_SECRET}\n", encoding="utf-8")
            (ws / "CLAUDE.md").write_text("# Claude Rules\nDifferent rule set.\nExtra line.\n", encoding="utf-8")
            res = scan_workspace(ws, relative_paths=True)
            self.assertEqual(len(res["entry_rule_drift"]), 1)
            serialized = json.dumps(res)
            self.assertNotIn(SYNTHETIC_WORKSPACE_SECRET, serialized)
            self.assertNotIn("Different rule set", serialized)

    def test_cloud_sync_worktree_risk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            plain = Path(td) / "local-proj"
            plain.mkdir()
            self.assertEqual(scan_workspace(plain)["cloud_sync_worktree_risk"], [])

            synced = Path(td) / "OneDrive" / "synced-proj"
            (synced / ".git" / "worktrees" / "feature-a").mkdir(parents=True)
            risks = scan_workspace(synced, relative_paths=True)["cloud_sync_worktree_risk"]
            self.assertEqual(len(risks), 1)
            self.assertEqual(risks[0]["provider"], "OneDrive")
            self.assertEqual(risks[0]["severity"], "warn")
            self.assertEqual(risks[0]["active_worktrees"], ["feature-a"])

    def test_split_handoff_dry_run_apply_archive_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            ws = Path(td) / "ws"
            docs = ws / "docs"
            docs.mkdir(parents=True)
            src = docs / "HANDOFF.md"
            raw = (
                "# Workspace Handoff\r\n\r\n"
                "## proj-alpha\r\nAlpha notes.\r\n\r\n"
                "## proj-beta\r\nBeta notes.\r\n"
            ).encode("utf-8")
            src.write_bytes(raw)
            orig_hash = sha256_file(src)

            dry = split_handoff(ws, dry_run=True, home=home)
            self.assertTrue(dry["ok"])
            self.assertTrue(dry["dry_run"])
            self.assertEqual({p["project"] for p in dry["projects"]}, {"general", "proj-alpha", "proj-beta"})
            self.assertFalse((docs / "archive").exists())
            self.assertEqual(sha256_file(src), orig_hash)

            applied = split_handoff(ws, dry_run=False, home=home)
            self.assertTrue(applied["ok"])
            self.assertTrue(applied["archive_sha256_verified"])
            archive_path = Path(applied["archive_path"])
            self.assertEqual(sha256_file(archive_path), orig_hash)
            self.assertEqual(archive_path.read_bytes(), raw)
            self.assertTrue((docs / "handoff" / "proj-alpha.md").is_file())
            self.assertTrue((docs / "handoff" / "proj-beta.md").is_file())
            self.assertIn("Workspace Handoff Dashboard", src.read_text(encoding="utf-8"))

            bdir = Path(applied["backup_dir"])
            rb_dry = rollback_backup(bdir, dry_run=True)
            self.assertTrue(rb_dry["ok"])
            self.assertEqual(rb_dry["conflicts"], [])
            self.assertTrue(archive_path.is_file())

            rb = rollback_backup(bdir, dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertEqual(sha256_file(src), orig_hash)
            self.assertEqual(src.read_bytes(), raw)
            self.assertFalse(archive_path.exists())
            self.assertFalse((docs / "handoff").exists())

    def test_split_handoff_freeform_goes_to_general_without_loss(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            docs = ws / "docs"
            docs.mkdir(parents=True)
            src = docs / "HANDOFF.md"
            text = "Plain notes without any level-2 heading.\nLine 2.\n"
            src.write_text(text, encoding="utf-8")

            applied = split_handoff(ws, dry_run=False, home=Path(td) / "home")
            self.assertTrue(applied["ok"])
            gen = (docs / "handoff" / "general.md").read_text(encoding="utf-8")
            self.assertIn("Plain notes without any level-2 heading.", gen)
            self.assertIn("Line 2.", gen)
            self.assertEqual(Path(applied["archive_path"]).read_text(encoding="utf-8"), text)

    def test_split_handoff_blocks_existing_target_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            ws = Path(td) / "ws"
            (ws / "docs" / "handoff").mkdir(parents=True)
            src = ws / "docs" / "HANDOFF.md"
            src.write_text("## proj-alpha\nA\n## proj-beta\nB\n", encoding="utf-8")
            existing = ws / "docs" / "handoff" / "proj-beta.md"
            existing.write_text("user precious notes", encoding="utf-8")
            existing_hash = sha256_file(existing)

            dry = split_handoff(ws, dry_run=True, home=home)
            self.assertFalse(dry["ok"])
            self.assertTrue(any(c["kind"] == "handoff_target_exists" for c in dry["conflicts"]))
            applied = split_handoff(ws, dry_run=False, home=home)
            self.assertFalse(applied["ok"])
            self.assertEqual(sha256_file(existing), existing_hash)
            self.assertFalse((ws / "docs" / "archive").exists())
            self.assertFalse((home / ".agents" / "backups").exists())

    def test_rollback_refuses_when_split_file_or_dashboard_modified(self) -> None:
        # 1. User modifies split project file
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            (ws / "docs").mkdir(parents=True)
            (ws / "docs" / "HANDOFF.md").write_text("## proj-a\nalpha\n", encoding="utf-8")
            applied = split_handoff(ws, dry_run=False, home=Path(td) / "home")
            proj_a = ws / "docs" / "handoff" / "proj-a.md"
            proj_a.write_text("edited by user", encoding="utf-8")

            rb = rollback_backup(Path(applied["backup_dir"]), dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertTrue(any(c["kind"] == "created_file_modified" for c in rb["conflicts"]))
            self.assertEqual(proj_a.read_text(encoding="utf-8"), "edited by user")

        # 2. User modifies rewritten dashboard HANDOFF.md
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            (ws / "docs").mkdir(parents=True)
            dash = ws / "docs" / "HANDOFF.md"
            dash.write_text("## proj-a\nalpha\n", encoding="utf-8")
            applied = split_handoff(ws, dry_run=False, home=Path(td) / "home")
            dash.write_text("# Edited dashboard\n", encoding="utf-8")

            rb = rollback_backup(Path(applied["backup_dir"]), dry_run=False)
            self.assertFalse(rb["ok"])
            self.assertTrue(any(c["kind"] == "original_path_occupied" for c in rb["conflicts"]))
            self.assertEqual(dash.read_text(encoding="utf-8"), "# Edited dashboard\n")

    def test_t7_fixture_audit_and_cli_handoff_split_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            meta = build_task7_workspace_handoff_audit(Path(td) / "fixture")
            ws = Path(meta["workspace_path"])

            report = analyze(home, workspace=ws, relative_paths=True)
            compact = json.loads(render_audit(report, fmt="json", compact=True))
            self.assertIn("workspace_doc_bloat", compact["issues"])
            self.assertIn("entry_rule_drift", compact["issues"])
            self.assertIn("cloud_sync_worktree_risk", compact["issues"])
            self.assertNotIn(SYNTHETIC_WORKSPACE_SECRET, json.dumps(compact))

            rc = cli_main(["--home", str(home), "handoff", "split", "--workspace", str(ws), "--apply"])
            self.assertEqual(rc, 0)
            src = ws / "docs" / "HANDOFF.md"
            self.assertLess(len(src.read_text(encoding="utf-8").splitlines()), 50)
            self.assertTrue((ws / "docs" / "handoff" / "proj-alpha.md").is_file())
            self.assertTrue((ws / "docs" / "handoff" / "proj-delta.md").is_file())

            backups = sorted((home / ".agents" / "backups").iterdir())
            self.assertEqual(len(backups), 1)
            rb = rollback_backup(backups[0], dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertEqual(sha256_file(src), meta["source_sha256"])

    def test_split_handoff_no_doubled_cr_across_lf_crlf_and_mixed(self) -> None:
        base_lines = [
            "## project-a",
            "First body line.",
            "",
            "```python",
            "x = 1",
            "print(x)",
            "```",
            "",
            "Second body line.",
            "",
        ]
        cases = {
            "lf": "\n".join(base_lines),
            "crlf": "\r\n".join(base_lines),
            "mixed": (
                "## project-a\r\n"
                "First body line.\n"
                "\r\n"
                "```python\n"
                "x = 1\r\n"
                "print(x)\n"
                "```\r\n"
                "\n"
                "Second body line.\r\n"
            ),
        }
        for label, text in cases.items():
            with self.subTest(line_endings=label):
                with tempfile.TemporaryDirectory() as td:
                    home = Path(td) / "home"
                    home.mkdir()
                    ws = Path(td) / "ws"
                    docs = ws / "docs"
                    docs.mkdir(parents=True)
                    src = docs / "HANDOFF.md"
                    raw = text.encode("utf-8")
                    src.write_bytes(raw)
                    orig_hash = sha256_file(src)

                    res = split_handoff(ws, dry_run=False, home=home)
                    self.assertTrue(res["ok"])

                    proj_path = docs / "handoff" / "project-a.md"
                    proj_bytes = proj_path.read_bytes()
                    dash_bytes = src.read_bytes()
                    self.assertNotIn(b"\r\r\n", proj_bytes)
                    self.assertNotIn(b"\r", proj_bytes)
                    self.assertNotIn(b"\r\r\n", dash_bytes)
                    self.assertNotIn(b"\r", dash_bytes)

                    proj_lines = proj_bytes.decode("utf-8").splitlines()
                    for expected_line in ("## project-a", "First body line.", "```python", "x = 1", "print(x)", "```", "Second body line."):
                        self.assertIn(expected_line, proj_lines)

                    archive_path = Path(res["archive_path"])
                    self.assertEqual(archive_path.read_bytes(), raw)
                    self.assertEqual(sha256_file(archive_path), orig_hash)

                    rb = rollback_backup(Path(res["backup_dir"]), dry_run=False)
                    self.assertTrue(rb["ok"])
                    self.assertEqual(src.read_bytes(), raw)

    def test_split_handoff_non_sibling_dirs_emit_portable_relative_links(self) -> None:
        link_re = re.compile(r"\]\(([^)]+)\)")
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            ws = Path(td) / "ws"
            docs = ws / "docs"
            docs.mkdir(parents=True)
            src = docs / "HANDOFF.md"
            raw = "## proj-alpha\nAlpha content.\n\n## proj-beta\nBeta content.\n".encode("utf-8")
            src.write_bytes(raw)

            res = split_handoff(
                ws,
                file_rel="docs/HANDOFF.md",
                out_dir_rel="reports/projects",
                archive_dir_rel="history/archive",
                dry_run=False,
                home=home,
            )
            self.assertTrue(res["ok"])
            archive_path = Path(res["archive_path"]).resolve()

            md_files = [src, ws / "reports" / "projects" / "proj-alpha.md", ws / "reports" / "projects" / "proj-beta.md"]
            for mf in md_files:
                text = mf.read_text(encoding="utf-8")
                links = link_re.findall(text)
                self.assertTrue(links, f"Expected markdown links in {mf}")
                for link in links:
                    self.assertFalse(Path(link).is_absolute(), f"Absolute link found in {mf}: {link}")
                    self.assertNotIn("\\", link, f"Backslash found in link in {mf}: {link}")
                    self.assertIsNone(re.match(r"^[A-Za-z]:", link), f"Drive prefix found in link in {mf}: {link}")
                    resolved_target = (mf.parent / link).resolve()
                    self.assertTrue(resolved_target.is_file(), f"Broken link in {mf}: {link} -> {resolved_target}")

            # Confirm exact intended targets
            dash_links = link_re.findall(src.read_text(encoding="utf-8"))
            resolved_dash = {(src.parent / lnk).resolve() for lnk in dash_links}
            self.assertIn(archive_path, resolved_dash)
            self.assertIn((ws / "reports" / "projects" / "proj-alpha.md").resolve(), resolved_dash)
            self.assertIn((ws / "reports" / "projects" / "proj-beta.md").resolve(), resolved_dash)

            proj_links = link_re.findall((ws / "reports" / "projects" / "proj-alpha.md").read_text(encoding="utf-8"))
            self.assertEqual([(ws / "reports" / "projects" / lnk).resolve() for lnk in proj_links], [archive_path])

            rb = rollback_backup(Path(res["backup_dir"]), dry_run=False)
            self.assertTrue(rb["ok"])
            self.assertEqual(src.read_bytes(), raw)

    def test_split_and_rollback_reject_git_metadata_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            ws = Path(td) / "ws"
            docs = ws / "docs"
            docs.mkdir(parents=True)
            src = docs / "HANDOFF.md"
            src.write_text("## proj-a\nalpha\n", encoding="utf-8")

            # Reject .git/*, sub/.git/*, and ../outside in split_handoff
            for bad_archive in (".git/archive", "sub/.git/archive", "../outside"):
                with self.subTest(split_archive=bad_archive):
                    dry = split_handoff(ws, archive_dir_rel=bad_archive, dry_run=True, home=home)
                    self.assertFalse(dry["ok"])
                    applied = split_handoff(ws, archive_dir_rel=bad_archive, dry_run=False, home=home)
                    self.assertFalse(applied["ok"])

            # Verify no backup or .git directory was created by rejected calls
            self.assertFalse((ws / ".git").exists())
            self.assertFalse((home / ".agents" / "backups").exists())

            # Create a valid split backup, then tamper manifest with .git and sub/.git targets
            ok_res = split_handoff(ws, dry_run=False, home=home)
            self.assertTrue(ok_res["ok"])
            bdir = Path(ok_res["backup_dir"])
            mpath = bdir / "backup_manifest.json"
            orig_manifest = json.loads(mpath.read_text(encoding="utf-8"))

            for bad_rel in (".git/archive/x.md", "sub/.git/archive/x.md", "../outside.md"):
                with self.subTest(rollback_target=bad_rel):
                    tampered = json.loads(json.dumps(orig_manifest))
                    tampered["created_paths"].append(str(ws / bad_rel))
                    mpath.write_text(json.dumps(tampered, indent=2), encoding="utf-8")
                    rb = rollback_backup(bdir, dry_run=False)
                    self.assertFalse(rb["ok"])
                    self.assertTrue(any("Out-of-bounds" in e for e in rb["errors"]))

            # Restore valid manifest and confirm clean rollback succeeds
            mpath.write_text(json.dumps(orig_manifest, indent=2), encoding="utf-8")
            rb_ok = rollback_backup(bdir, dry_run=False)
            self.assertTrue(rb_ok["ok"])

    def test_plan_with_workspace_emits_workspace_actions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            meta = build_task7_workspace_handoff_audit(Path(td) / "fixture")
            ws = Path(meta["workspace_path"])

            report = analyze(home, workspace=ws, relative_paths=True)
            plan = build_plan(report, k_cap=50)
            actions = {a["action"] for a in plan["actions"]}
            self.assertIn("handoff-split", actions)
            self.assertIn("reconcile-entry-rules", actions)
            self.assertIn("relocate-cloud-worktree", actions)
            self.assertEqual(
                cli_main(["--home", str(home), "plan", "--workspace", str(ws), "--format", "json", "--compact"]),
                0,
            )

    def test_plan_without_workspace_has_zero_workspace_actions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            report = analyze(home, relative_paths=True)
            plan = build_plan(report, k_cap=50)
            actions = {a["action"] for a in plan["actions"]}
            self.assertFalse(actions & {"handoff-split", "reconcile-entry-rules", "relocate-cloud-worktree"})


if __name__ == "__main__":
    unittest.main()
