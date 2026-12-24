"""Standalone boundary-case tests run outside the A/B model evaluation harness."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from skill_manager.analyzer import analyze  # noqa: E402
from skill_manager.backup import rollback_backup  # noqa: E402
from skill_manager.router_gen import dedupe_skills, pack_group  # noqa: E402


def run_all() -> dict[str, object]:
    cases: list[dict[str, object]] = []

    # 1. Missing home directory -> graceful empty report
    with tempfile.TemporaryDirectory() as td:
        missing = Path(td) / "does-not-exist"
        r = analyze(missing)
        cases.append({"case": "missing_home_dir", "passed": r["shells"]["k_shell"]["active_skills_count"] == 0})

    # 2. Corrupted JSON & TOML configs -> explicit syntax_errors
    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        (home / ".gemini" / "config").mkdir(parents=True)
        (home / ".gemini" / "config" / "mcp_config.json").write_text("{bad json", encoding="utf-8")
        (home / ".codex").mkdir(parents=True)
        (home / ".codex" / "config.toml").write_text("[broken", encoding="utf-8")
        r = analyze(home)
        fmts = {e["format"] for e in r["issues"]["syntax_errors"]}
        cases.append({"case": "corrupted_json_and_toml", "passed": fmts == {"json", "toml"}})

    # 3. Invalid UTF-8 bytes in SKILL.md -> explicit frontmatter issue, no crash
    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        d = home / ".agents" / "skills" / "bad-utf8"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_bytes(b"\xff\xfe\x00invalid")
        r = analyze(home)
        passed = any("UTF-8" in i["error"] for i in r["issues"]["frontmatter_issues"])
        cases.append({"case": "invalid_utf8_skill_md", "passed": passed})

    # 4. Pack non-existent prefix -> ok=False with explicit error
    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        (home / ".agents" / "skills").mkdir(parents=True)
        res = pack_group(home, prefix="nope", dry_run=False)
        cases.append({"case": "pack_missing_prefix", "passed": res["ok"] is False and "No skills" in res["error"]})

    # 5. Dedupe refuses divergent copies
    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        for root, body in ((home / ".agents" / "skills" / "x", "A"), (home / ".codex" / "skills" / "x", "B")):
            root.mkdir(parents=True)
            (root / "SKILL.md").write_text(f"---\nname: x\ndescription: d\n---\n{body}\n", encoding="utf-8")
        res = dedupe_skills(home, dry_run=False)
        cases.append(
            {
                "case": "dedupe_protects_divergent",
                "passed": len(res["archived"]) == 0 and len(res["skipped_divergent"]) == 1,
            }
        )

    # 6. Rollback detects tampered backup SHA-256
    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        d = home / ".agents" / "skills" / "demo-1"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: demo-1\ndescription: d\n---\norig\n", encoding="utf-8")
        res = pack_group(home, prefix="demo", router_name="demo-suite", dry_run=False)
        bdir = Path(res["backup_dir"])
        tampered = next((bdir / "files").rglob("SKILL.md"))
        tampered.write_text("tampered", encoding="utf-8")
        rb = rollback_backup(bdir, dry_run=False)
        cases.append({"case": "rollback_rejects_tampered_sha256", "passed": rb["ok"] is False and bool(rb.get("errors"))})

    passed_count = sum(1 for c in cases if c["passed"])
    summary = {"passed": passed_count, "total": len(cases), "cases": cases}
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    out = run_all()
    sys.exit(0 if out["passed"] == out["total"] else 1)
