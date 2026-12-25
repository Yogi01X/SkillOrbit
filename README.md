# skill-manager

Zero-dependency cross-agent **Skill, Rule & MCP** auditor, deduplicator, `1 → N` router packer, and SHA-256 verified rollback CLI — for **Antigravity, Codex CLI, Claude Code, and DSH**.

[中文文档](./README.zh-CN.md) · [Submission Summary](./SUBMISSION.md) · [Evaluation Report](./docs/EVALUATION.md) · [Known Issues](./KNOWN-ISSUES.md)

## Why?

When an AI coding environment accumulates 100+ skills and multiple MCP plugins:

1. **Catalog budget truncation:** Active skill indexes overflow and high-value skills silently drop out of context.
2. **Duplicate & conflicting tools:** Same-name skills drift across `.agents/`, `.codex/`, and `.claude/`, and duplicate MCP servers waste context and risk split auth state.
3. **Expensive (and leaky) LLM-only audits:** Asking an LLM to scan raw directory trees burns thousands of tokens, misses buried duplicates past context limits, and can leak secret strings in responses.

`skill-manager` separates capabilities into four transparent layers: **Core Rules (always-on) / Hot Active Skills (budget-capped) / Warm Library (`1 → N` on-demand routers) / Cold Plugins (disabled in `config.json` / `plugin.json` when idle)**.

## Measured Results (`v0.3.0`, Serial Isolated A/B on `chenkun/gpt-5-nano`)

Executed serially in isolated temp directories via `bohr chat --model gpt-5-nano --output json` with `--format json --compact` and sanitized excerpts saved in [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json):

| Task | Control (No Tool) | Treatment (`skill-manager --compact`) | Delta |
| :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 checks) | 8/8 · 28,461 ms · 7,473 tokens | 7/8* · 12,584 ms · 3,298 tokens (CLI: 55.9 ms) | **-55.9% tokens · -55.8% latency** |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | — | 202.3 ms · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **Task 3: Clean Baseline** (8 valid skills) | Unconfirmed · 7,028 ms · 1,292 tokens | **CLEAN (0 FP)** · 4,501 ms · **475 tokens** (P: 80 vs 141) | **-63.2% tokens · -43.3% prompt tokens** |
| **Task 4: Scale 400+ Audit** (410 files, 7 checks) | 5/7 (missed `zeta-plot` **& leaked secret**) · 18,419 ms · 6,623 tokens | **6/7\*** (caught `zeta-plot`, **0 leak**) · 9,331 ms · **1,980 tokens** (CLI: 351.3 ms) | **-70.1% tokens · -74.9% prompt · -49.3% latency** |

*\*Honest finding from saved `response_excerpt`: in `v0.3.0`, `compact_audit_payload` placed `overflow` at top-level rather than inside `issues`, so `gpt-5-nano` summarized only keys inside `issues` and skipped mentioning `overflow` in prose even though `"overflow": 13` / `"overflow": 353` was present in the JSON.*

## Quick Start

```bash
# Run directly with Python 3.11+ (zero external dependencies)
python -m skill_manager.cli audit --format text
python -m skill_manager.cli audit --format json --compact --relative-paths
python -m skill_manager.cli plan --format text

# Or install editable as `skill-manager` / `skillmgr`
pip install -e .
skillmgr audit --format md --relative-paths
```

## Commands

| Command | Default | Description |
| :--- | :--- | :--- |
| `skillmgr audit [--format text\|md\|json] [--compact] [--k-cap 50] [--relative-paths]` | Read-only | Classify Core/Hot/Warm/Cold layers (respects both `plugin.json` and Antigravity `config.json` `enabled: false`); detect duplicates (Unicode NFC + `casefold`), divergent copies, frontmatter errors, JSON/TOML syntax errors, duplicate MCPs, broken local MCP executables, broken `../*-shared` refs, and lockfile drift. |
| `skillmgr plan [--format text\|md\|json] [--compact] [--k-cap 50]` | Read-only | Recommend `pack`, `dedupe`, `manual-merge`, and `disable-to-m-shell` actions. |
| `skillmgr pack --prefix <p> [--router <name>] [--apply]` | Dry-run | Move `~/.agents/skills/<p>-*` into `~/.agents/skill-library/<p>/` (preserving sibling relative refs) and generate a host-agnostic `SKILL.md` router. |
| `skillmgr dedupe [--apply]` | Dry-run | Archive identical secondary copies in `~/.codex/skills` / `~/.claude/skills` when `~/.agents/skills` holds the canonical copy. Divergent copies are **never** auto-deleted. |
| `skillmgr rollback <backup-dir> [--apply]` | Dry-run | Verify backup SHA-256 checksums and restore files/directories atomically. |

## Verification Suites

```bash
python -m unittest discover -s tests -v         # 8/8 unit tests
python benchmarks/run_boundary_tests.py         # 6/6 boundary tests
python benchmarks/eval_runner.py                # Re-run serial A/B eval (requires bohr CLI)
```

## License

MIT
