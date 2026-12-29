---
name: skillorbit
description: >-
  Universal cross-agent Skill, Rule & MCP governance CLI: Audit, Plan, Pack (1->N routers),
  Dedupe, Cross-Agent Handoff (READY_FOR_REVIEW), and SHA-256 verified Rollback. Works across
  Antigravity, Codex CLI, Claude Code, and DSH with zero dependencies.
  跨端 Skill/Rule/MCP 冲突体检、分层收纳、去重、双 Agent 验收交接与一键回滚工具。
---

# SkillOrbit

Use `SkillOrbit` whenever an agent environment grows slow, hits catalog truncation, has duplicate/divergent skills across `.agents/` / `.codex/` / `.claude/`, duplicates MCP servers, breaks `../*-shared` references, or needs an auditable cross-agent handoff after config cleanup.

## Workflow Loop

```text
Audit (read-only) -> Plan (read-only) -> Pack / Dedupe (--apply) -> Handoff (READY_FOR_REVIEW) -> Rollback (if needed)
```

## Quick Commands (Python 3.11+, Zero External Dependencies)

```bash
# 1. Read-only health check (Core / Hot / Warm / Cold + optional workspace governance + CI --strict gate)
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli audit --workspace . --strict --format json --compact --relative-paths

# 2. Non-destructive optimization plan
python -m skillorbit.cli plan --format text

# 3. Pack N prefix-* skills into Warm skill-library/<prefix>/ with 1 router (dry-run first!)
python -m skillorbit.cli pack --prefix demo --router demo-suite
python -m skillorbit.cli pack --prefix demo --router demo-suite --apply

# 4. Archive identical host-local duplicates (dry-run first; divergent copies never auto-deleted)
python -m skillorbit.cli dedupe
python -m skillorbit.cli dedupe --apply

# 5. Generate cross-agent READY_FOR_REVIEW handoff for a second agent (Codex / Claude Code)
python -m skillorbit.cli handoff --relative-paths

# 5b. Split a monolithic HANDOFF.md into dashboard + per-project files + byte-exact archive
python -m skillorbit.cli handoff split --workspace .
python -m skillorbit.cli handoff split --workspace . --apply

# 6. Verify SHA-256 checksums and restore any backup snapshot
python -m skillorbit.cli rollback <backup-dir>
python -m skillorbit.cli rollback <backup-dir> --apply
```

## Safety Contract

- **Read-only / Dry-run by default:** `audit`, `plan`, and `handoff` never modify files; `pack`, `dedupe`, and `rollback` require `--apply`.
- **Pre-flight conflict protection (`pack`):** Refuses to delete existing Warm library targets or overwrite existing routers, listing all conflicts before any write or backup.
- **Full-directory deduplication (`dedupe`):** Compares complete directory contents (files, symlinks, subdirectories), not just `SKILL.md`; divergent copies are skipped and preserved.
- **Verified rollback protection (`rollback`):** Validates manifest path boundaries (both Home and Workspace scopes), detects post-operation user modifications or extra files in created/moved/original paths, and refuses destructive overwrites.
- **Workspace context protection (`audit --workspace` / `handoff split`):** Flags bloated `HANDOFF.md`/rule files (heuristic `~4 chars/token` estimate), `AGENTS.md ↔ CLAUDE.md` drift (zero body text emitted), and cloud-sync worktree risk; `handoff split` creates a SHA-256-verified byte-exact archive before rewriting the dashboard.
- **Atomic backups:** Every `--apply` saves a timestamped SHA-256 manifest under `<home>/.agents/backups/skillorbit-YYYYMMDD-HHMMSS/`.
- **Secret redaction:** MCP allowlist parsing redacts `api_key`, `token`, `secret`, `cookie`, `auth`, `password`, and sensitive URL query strings.
- **No private IDE mutation:** Reads `plugins.<name>.enabled` from `~/.gemini/config/config.json` read-only and never modifies IDE state.
