# skill-manager

Zero-dependency cross-agent **Skill, Rule & MCP** auditor, deduplicator, `1 → N` router packer, and SHA-256 verified rollback CLI — for **Antigravity, Codex CLI, Claude Code, and DSH**.

[中文文档](./README.zh-CN.md) · [Submission Summary](./SUBMISSION.md) · [Evaluation Report](./docs/EVALUATION.md) · [Known Issues](./KNOWN-ISSUES.md)

## Why?

When an AI coding environment accumulates 100+ skills and multiple MCP plugins:

1. **Catalog budget truncation:** Active skill indexes overflow and high-value skills silently drop out of context.
2. **Duplicate & conflicting tools:** Same-name skills drift across `.agents/`, `.codex/`, and `.claude/`, and duplicate MCP servers waste context and risk split auth state.
3. **Expensive LLM-only audits:** Asking an LLM to inspect raw directory trees and config files burns thousands of reasoning tokens on work that deterministic code solves in ~50 ms.

`skill-manager` organizes capabilities into four concentric layers (**Nucleus core rules / K hot active skills / L warm `skill-library/` routers / M cold heavy plugins**), inspired by atomic shell budgets.

## Measured Results (Synthetic A/B Benchmark, `gpt-5-nano`)

Executed serially in isolated temp directories using `bohr chat --model gpt-5-nano --output json` (full raw data in [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)):

| Task | Control (No Tool) | Treatment (`skill-manager` + LLM Summary) | Delta |
| :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 traps) | 8/8 · 29,176 ms · 8,920 tokens | 8/8 · 9,342 ms · 2,156 tokens (CLI: 57.8 ms) | **-75.8% tokens · -68.0% latency** |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | — | 290.9 ms · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **Task 3: Clean Baseline** (8 valid skills) | 0 FP · 8,822 ms · 2,088 tokens | 0 FP · 5,238 ms · 714 tokens (CLI: 10.0 ms) | **-65.8% tokens · -40.6% latency** |

> *Honest note:* On Task 3, `prompt_tokens` was slightly higher in Treatment (`191` vs `134`) because of the structured JSON wrapper; total savings came from cutting completion reasoning tokens (`1,954 → 523`).

## Quick Start

```bash
# Run directly with Python 3.11+ (zero external dependencies)
python -m skill_manager.cli audit --format text
python -m skill_manager.cli plan --format text

# Or install editable as `skill-manager` / `skillmgr`
pip install -e .
skillmgr audit --format md --relative-paths
```

## Commands

| Command | Default | Description |
| :--- | :--- | :--- |
| `skillmgr audit [--format text\|md\|json] [--k-cap 50] [--relative-paths]` | Read-only | Classify Nucleus/K/L/M layers; detect duplicates (Unicode NFC + `casefold`), divergent copies, frontmatter errors, JSON/TOML syntax errors, duplicate MCPs, broken local MCP executables, broken `../*-shared` refs, and lockfile drift. |
| `skillmgr plan [--format text\|md\|json] [--k-cap 50]` | Read-only | Recommend `pack`, `dedupe`, `manual-merge`, and `disable-to-m-shell` actions. |
| `skillmgr pack --prefix <p> [--router <name>] [--apply]` | Dry-run | Move `~/.agents/skills/<p>-*` into `~/.agents/skill-library/<p>/` (preserving sibling relative refs) and generate a host-agnostic `SKILL.md` router. |
| `skillmgr dedupe [--apply]` | Dry-run | Archive identical secondary copies in `~/.codex/skills` / `~/.claude/skills` when `~/.agents/skills` holds the canonical copy. Divergent copies are **never** auto-deleted. |
| `skillmgr rollback <backup-dir> [--apply]` | Dry-run | Verify backup SHA-256 checksums and restore files/directories atomically. |

## Verification Suites

```bash
python -m unittest discover -s tests -v         # 6/6 unit tests
python benchmarks/run_boundary_tests.py         # 6/6 boundary tests
python benchmarks/eval_runner.py                # Re-run serial A/B eval (requires bohr CLI)
```

## Safety & Privacy

- **Zero dependencies & offline:** Pure Python 3.11+ stdlib.
- **No CLI name collisions:** Installs `skill-manager` / `skillmgr` (does not shadow `bohr`).
- **Dry-run by default:** Mutating commands require `--apply` and create timestamped backups with SHA-256 manifests.
- **Secret redaction:** Allowlist MCP parsing redacts `api_key`, `token`, `secret`, `cookie`, `auth`, `password`, and sensitive URL query strings.

## License

MIT
