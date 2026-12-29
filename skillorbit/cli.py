"""Command-line interface for SkillOrbit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .analyzer import analyze, build_plan
from .backup import rollback_backup
from .handoff import generate_handoff
from .reporters import render_audit, render_plan
from .router_gen import dedupe_skills, pack_group
from .workspace import split_handoff


def _cmd_audit(args: argparse.Namespace) -> int:
    ws = Path(args.workspace) if args.workspace else None
    report = analyze(
        Path(args.home),
        k_cap=args.k_cap,
        relative_paths=args.relative_paths,
        workspace=ws,
        handoff_line_cap=args.handoff_line_cap,
        handoff_token_cap=args.handoff_token_cap,
        rule_line_cap=args.rule_line_cap,
    )
    print(render_audit(report, fmt=args.format, compact=args.compact))
    if args.strict:
        has_issues = any(bool(v) for v in report["issues"].values())
        if has_issues or report["shells"]["k_shell"]["overflow"]:
            return 2
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    ws = Path(args.workspace) if args.workspace else None
    report = analyze(
        Path(args.home),
        k_cap=args.k_cap,
        relative_paths=args.relative_paths,
        workspace=ws,
        handoff_line_cap=args.handoff_line_cap,
        handoff_token_cap=args.handoff_token_cap,
        rule_line_cap=args.rule_line_cap,
    )
    plan = build_plan(report, k_cap=args.k_cap)
    print(render_plan(plan, fmt=args.format, compact=args.compact))
    return 0


def _cmd_pack(args: argparse.Namespace) -> int:
    result = pack_group(Path(args.home), prefix=args.prefix, router_name=args.router, dry_run=not args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def _cmd_dedupe(args: argparse.Namespace) -> int:
    result = dedupe_skills(Path(args.home), dry_run=not args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def _cmd_handoff(args: argparse.Namespace) -> int:
    bdir = Path(args.backup) if args.backup else None
    md = generate_handoff(Path(args.home), backup_dir=bdir, k_cap=args.k_cap, relative_paths=args.relative_paths)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"Wrote handoff report to {out_path}")
    else:
        print(md, end="")
    return 0


def _cmd_handoff_split(args: argparse.Namespace) -> int:
    result = split_handoff(
        workspace=Path(args.workspace),
        file_rel=args.file,
        out_dir_rel=args.out_dir,
        archive_dir_rel=args.archive_dir,
        group_by=args.group_by,
        keep_recent=args.keep_recent,
        dry_run=not args.apply,
        home=Path(args.home),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def _cmd_rollback(args: argparse.Namespace) -> int:
    result = rollback_backup(Path(args.backup_dir), dry_run=not args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillorbit",
        description="Cross-agent Skill, Rule & MCP governance: Audit, Plan, Pack (1->N routers), Dedupe, Handoff, and Rollback.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--home", default=str(Path.home()), help="User home directory to inspect (default: current home)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Read-only health check and layered report")
    p_audit.add_argument("--format", choices=["text", "md", "json"], default="text")
    p_audit.add_argument("--k-cap", type=int, default=50, help="Target Hot (K-shell) active skill cap (default: 50)")
    p_audit.add_argument("--relative-paths", action="store_true", help="Emit POSIX paths relative to --home")
    p_audit.add_argument("--compact", action="store_true", help="Emit minimal JSON omitting empty issue arrays")
    p_audit.add_argument("--workspace", default=None, help="Optional workspace path to audit for HANDOFF bloat, rule drift, and cloud-sync risk")
    p_audit.add_argument("--handoff-line-cap", type=int, default=300, help="Max lines for HANDOFF.md before flagging bloat (default: 300)")
    p_audit.add_argument("--handoff-token-cap", type=int, default=8000, help="Max estimated tokens for HANDOFF.md (default: 8000)")
    p_audit.add_argument("--rule-line-cap", type=int, default=250, help="Max lines for workspace rule files (default: 250)")
    p_audit.add_argument("--strict", action="store_true", help="Exit with code 2 if any issue or K-shell overflow is detected (CI/pre-commit gate)")
    p_audit.set_defaults(func=_cmd_audit)

    p_plan = sub.add_parser("plan", help="Generate non-destructive optimization plan")
    p_plan.add_argument("--format", choices=["text", "md", "json"], default="text")
    p_plan.add_argument("--k-cap", type=int, default=50, help="Target Hot (K-shell) active skill cap (default: 50)")
    p_plan.add_argument("--relative-paths", action="store_true", help="Emit POSIX paths relative to --home")
    p_plan.add_argument("--compact", action="store_true", help="Emit minimal JSON output")
    p_plan.add_argument("--workspace", default=None, help="Optional workspace path to include HANDOFF/rule/cloud-sync recommendations")
    p_plan.add_argument("--handoff-line-cap", type=int, default=300, help="Max lines for HANDOFF.md before recommending split (default: 300)")
    p_plan.add_argument("--handoff-token-cap", type=int, default=8000, help="Max estimated tokens for HANDOFF.md (default: 8000)")
    p_plan.add_argument("--rule-line-cap", type=int, default=250, help="Max lines for workspace rule files (default: 250)")
    p_plan.set_defaults(func=_cmd_plan)

    p_pack = sub.add_parser("pack", help="Pack <prefix>-* skills into Warm library with 1 router (dry-run unless --apply)")
    p_pack.add_argument("--prefix", required=True, help="Skill prefix group to pack (e.g. demo)")
    p_pack.add_argument("--router", default=None, help="Router skill name (default: <prefix>-suite)")
    p_pack.add_argument("--apply", action="store_true", help="Move files and write router (creates backup first)")
    p_pack.set_defaults(func=_cmd_pack)

    p_dedupe = sub.add_parser("dedupe", help="Archive identical host-local duplicate skills (dry-run unless --apply)")
    p_dedupe.add_argument("--apply", action="store_true", help="Archive identical duplicates (creates backup first)")
    p_dedupe.set_defaults(func=_cmd_dedupe)

    p_ho = sub.add_parser("handoff", help="Generate READY_FOR_REVIEW cross-agent handoff Markdown (stdout by default)")
    p_ho.add_argument("--backup", default=None, help="Specific backup directory (defaults to latest SkillOrbit backup)")
    p_ho.add_argument("--k-cap", type=int, default=50, help="Target Hot (K-shell) active skill cap (default: 50)")
    p_ho.add_argument("--relative-paths", action="store_true", default=True, help="Emit POSIX paths relative to --home")
    p_ho.add_argument("--out", default=None, help="Optional file path to save the handoff Markdown")
    p_ho.set_defaults(func=_cmd_handoff)

    p_rb = sub.add_parser("rollback", help="Restore a backup snapshot after SHA-256 verification (dry-run unless --apply)")
    p_rb.add_argument("backup_dir", help="Path to skillorbit-YYYYMMDD-HHMMSS backup directory")
    p_rb.add_argument("--apply", action="store_true", help="Restore backed-up files")
    p_rb.set_defaults(func=_cmd_rollback)

    return parser


def _build_handoff_split_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillorbit handoff split",
        description="Safely split a monolithic HANDOFF.md into a lean dashboard, per-project files, and a byte-exact archive (dry-run unless --apply).",
    )
    parser.add_argument("--home", default=str(Path.home()), help="User home directory for backup storage (default: current home)")
    parser.add_argument("--workspace", required=True, help="Workspace directory containing HANDOFF.md")
    parser.add_argument("--file", default="docs/HANDOFF.md", help="Relative path to source HANDOFF file (default: docs/HANDOFF.md)")
    parser.add_argument("--out-dir", default="docs/handoff", help="Relative output directory for split project files (default: docs/handoff)")
    parser.add_argument("--archive-dir", default="docs/archive", help="Relative directory for byte-exact archive (default: docs/archive)")
    parser.add_argument("--group-by", choices=["heading", "project"], default="heading", help="Grouping strategy for sections (default: heading)")
    parser.add_argument("--keep-recent", type=int, default=1, help="Number of recent section headings to summarize on dashboard (default: 1)")
    parser.add_argument("--apply", action="store_true", help="Write split files and archive (creates SHA-256 backup first)")
    parser.set_defaults(func=_cmd_handoff_split)
    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    # Backward-compatible dispatch: support `skillorbit handoff split ...` without breaking `skillorbit handoff --relative-paths`
    for i, tok in enumerate(raw):
        if tok == "handoff" and i + 1 < len(raw) and raw[i + 1] == "split":
            prefix_args = raw[:i]
            split_args = raw[i + 2 :]
            parser = _build_handoff_split_parser()
            args = parser.parse_args(prefix_args + split_args)
            return args.func(args)
    parser = build_parser()
    args = parser.parse_args(raw)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
