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


def _cmd_audit(args: argparse.Namespace) -> int:
    report = analyze(Path(args.home), k_cap=args.k_cap, relative_paths=args.relative_paths)
    print(render_audit(report, fmt=args.format, compact=args.compact))
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    report = analyze(Path(args.home), k_cap=args.k_cap, relative_paths=args.relative_paths)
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
    p_audit.set_defaults(func=_cmd_audit)

    p_plan = sub.add_parser("plan", help="Generate non-destructive optimization plan")
    p_plan.add_argument("--format", choices=["text", "md", "json"], default="text")
    p_plan.add_argument("--k-cap", type=int, default=50, help="Target Hot (K-shell) active skill cap (default: 50)")
    p_plan.add_argument("--relative-paths", action="store_true", help="Emit POSIX paths relative to --home")
    p_plan.add_argument("--compact", action="store_true", help="Emit minimal JSON output")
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


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
