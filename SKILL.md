---
name: skill-manager
description: >-
  Audit, deduplicate, pack (1->N router), and safely roll back AI agent Skills, Rules, and MCP
  configs across Antigravity, Codex CLI, Claude Code, and DSH. Zero-dependency Python 3.11+ CLI,
  dry-run by default. 跨端 Skill/Rule/MCP 冲突体检、去重、1→N 路由收纳与一键回滚工具。
---

# skill-manager

Use `skill-manager` when an agent environment has too many skills (catalog budget overflow / truncation), conflicting or duplicate skills across `.agents/`, `.codex/`, and `.claude/`, duplicate MCP servers, broken `../*-shared` references, or lockfile drift.

## Safety Contract

- **Read-only by default:** `audit` and `plan` never modify files.
- **Dry-run by default:** `pack`, `dedupe`, and `rollback` require explicit `--apply` to write.
- **Atomic backups:** Every `--apply` saves a timestamped snapshot with SHA-256 checksums under `<home>/.agents/backups/skillmgr-YYYYMMDD-HHMMSS/`.
- **Divergent copies are protected:** Same-name skills with differing `SKILL.md` SHA-256 are never auto-deleted.
- **Secret redaction:** MCP scanning uses a field allowlist and redacts `api_key`, `token`, `secret`, `cookie`, `auth`, `password`, and sensitive URL query strings.

## Quick Commands

Run without installing (requires Python 3.11+, zero third-party dependencies):

```bash
# 1. Read-only health check & layered shell report (Nucleus / K / L / M)
python -m skill_manager.cli audit --format text
python -m skill_manager.cli audit --format json --relative-paths

# 2. Non-destructive optimization plan
python -m skill_manager.cli plan --format text

# 3. Pack N prefix-* skills into skill-library/<prefix>/ with 1 router (dry-run first!)
python -m skill_manager.cli pack --prefix demo --router demo-suite
python -m skill_manager.cli pack --prefix demo --router demo-suite --apply

# 4. Archive identical host-local duplicates (dry-run first!)
python -m skill_manager.cli dedupe
python -m skill_manager.cli dedupe --apply

# 5. Roll back a snapshot after SHA-256 verification (dry-run first!)
python -m skill_manager.cli rollback <backup-dir>
python -m skill_manager.cli rollback <backup-dir> --apply
```

## Optional Flags

- `--home <dir>`: Inspect or operate on an isolated target directory instead of the current user home.
- `--k-cap <N>`: Set the K-shell active-skill budget threshold (default: `50`).
- `--relative-paths`: Emit POSIX paths relative to `--home` in reports for portable cross-platform sharing.
