# SkillOrbit

Universal, zero-dependency cross-agent **Skill, Rule & MCP** governance CLI: **Audit → Plan → Pack (`1 → N` routers) → Dedupe → Cross-Agent Handoff → SHA-256 Rollback**. Works across **Antigravity, Codex CLI, Claude Code, and DSH**.

**[Live Pages Site](https://yogi01x.github.io/SkillOrbit/)** · [中文文档](./README.zh-CN.md) · [Submission Summary](./SUBMISSION.md) · [Evaluation Report](./docs/EVALUATION.md) · [Known Issues](./KNOWN-ISSUES.md)

![4-Layer Context Architecture](./docs/assets/architecture.svg)

## Why You Need `SkillOrbit`

| Problem | What Breaks Without Governance | How `SkillOrbit` Solves It |
| :--- | :--- | :--- |
| **Catalog budget truncation** | 150+ skills overflow the prompt index; core skills silently disappear. | Packs `prefix-*` suites into `skill-library/` behind a single `1 → N` router. |
| **Heavy plugins starving tools** | Idle MCP suites (100+ schemas) & long rules slow turns and crowd out everyday tools. | Tracks enabled/disabled state (`plugin.json` + `config.json`) and flags Cold candidates. |
| **Cross-host duplicates & drift** | Same-name skills diverge across `.agents/`, `.codex/`, and `.claude/`. | Normalizes via Unicode NFC + `casefold`; archives identical copies, protects divergent ones. |
| **Broken relative refs & lockfile drift** | Reorganizing breaks `../*-shared` links; updates re-create standalone folders. | Deterministic reference validator and lockfile-drift check catch issues in milliseconds. |
| **Costly, leaky LLM-only audits** | Raw file dumps burn thousands of tokens, miss deep traps, and can leak secrets. | Compact redacted JSON cuts tokens up to **-77.7%** with **0 secret leaks**. |
| **Multi-agent review friction** | One agent edits configs with no verifiable trail for a second reviewer agent. | `skillorbit handoff` emits a zero-secret `READY_FOR_REVIEW` report with SHA-256 & rollback. |

## Measured Results (`v0.4.0` Benchmark, `chenkun/gpt-5-nano`)

![SkillOrbit Control vs Treatment Benchmark](./docs/assets/benchmark.svg)

Full raw records and sanitized excerpts: [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json).

| Task | Control (No Tool) | Treatment (`SkillOrbit --compact`) | Delta |
| :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 checks) | 8/8 · 38,539 ms · 8,953 tokens | **8/8** · 9,488 ms (CLI: 77.5 ms) · **1,998 tokens** | **-77.7% tokens · -75.4% latency** |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | — | 232.8 ms · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **Task 3: Clean Baseline** (8 valid skills) | Hedged · 5,438 ms · 999 tok (P: 141) | **CLEAN (0 FP)** · 6,625 ms · 1,179 tok (P: **80**) | **-43.3% prompt tokens** |
| **Task 4: Scale 400+ Audit** (410 files, 7 checks) | 5/7 (missed `zeta-plot`, **leaked secret**) · 21,450 ms · 7,433 tok | **7/7 (0 leak)** · 7,612 ms (CLI: 349.5 ms) · **2,187 tok** | **+2 recall · -70.6% tokens · -64.5% latency** |

## Quick Start

```bash
# Run directly with Python 3.11+ (zero external dependencies)
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths

# Or install editable as `skillorbit` (alias: `skillmgr`)
pip install -e .
skillorbit audit --format md --relative-paths
```

## Verification Suites

```bash
python -m unittest discover -s tests -v         # 9/9 unit tests
python benchmarks/run_boundary_tests.py         # 6/6 boundary tests
python benchmarks/eval_runner.py                # Re-run serial A/B eval (requires bohr CLI)
```

## License

MIT
