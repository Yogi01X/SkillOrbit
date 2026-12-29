# SkillOrbit

[![CI](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Yogi01X/SkillOrbit?color=16a34a)](https://github.com/Yogi01X/SkillOrbit/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

Universal, zero-dependency cross-agent **Skill, Rule & MCP** governance CLI: **Audit → Plan → Pack (`1 → N` routers) → Dedupe → Cross-Agent Handoff → SHA-256 Rollback**. Works across **Antigravity, Codex CLI, Claude Code, Gemini CLI (`~/.gemini/skills/`), and DSH**.

**[English](./README.md)** · [简体中文](./README.zh-CN.md) · [日本語](./README.ja.md) · [한국어](./README.ko.md) · [Français](./README.fr.md)

**[Live Pages Site](https://yogi01x.github.io/SkillOrbit/)** · [Submission Summary](./SUBMISSION.md) · [Evaluation Report](./docs/EVALUATION.md) · [Known Issues](./KNOWN-ISSUES.md)

![4-Layer Context Architecture](./docs/assets/architecture.svg)

## Why You Need `SkillOrbit`

| Problem | What Breaks Without Governance | How `SkillOrbit` Solves It |
| :--- | :--- | :--- |
| **Catalog budget truncation** | 150+ skills overflow the prompt index; core skills silently disappear. | Packs `prefix-*` suites into `skill-library/` behind a single `1 → N` router. |
| **Heavy plugins starving tools** | Idle MCP suites (100+ schemas) & long rules slow turns and crowd out everyday tools. | Tracks enabled/disabled state (`plugin.json` + `config.json`) and flags Cold candidates. |
| **Cross-host duplicates & drift** | Same-name skills diverge across `.agents/`, `.codex/`, and `.claude/`. | Normalizes via Unicode NFC + `casefold`; compares full directory contents, protects divergent copies. |
| **Broken relative refs & lockfile drift** | Reorganizing breaks `../*-shared` links; updates re-create standalone folders. | Deterministic reference validator and lockfile-drift check catch issues in milliseconds. |
| **Costly, leaky LLM-only audits** | Raw file dumps burn thousands of tokens, miss deep traps, and can leak secrets. | Compact redacted JSON cuts tokens up to **-76.4%** (T1) with **0 secret leaks**. |
| **Multi-agent review friction** | One agent edits configs with no verifiable trail for a second reviewer agent. | `skillorbit handoff` emits a zero-secret `READY_FOR_REVIEW` report with SHA-256 & rollback. |
| **Monolithic `HANDOFF.md` & rule drift (`v0.5.1`)** | 1,600+ line shared logs burn tokens/time out; `AGENTS.md`/`CLAUDE.md` diverge; cloud-sync worktrees lock files. | `audit --workspace` flags bloat/drift/cloud-sync risks; `handoff split` creates dashboard + per-project files + byte-exact archive (`32.5 ms`). |

## Measured Results (`v0.5.0`, 6-Task Bohrium A/B Suite, `chenkun/gpt-5-nano`)

![SkillOrbit Control vs Treatment Benchmark](./docs/assets/benchmark.svg)

6 tasks total = **4 scored accuracy tasks** (`T1, T4, T5, T6`, **24 checks**), **5 LLM A/B tasks** (`T1, T3, T4, T5, T6`, tokens/latency; `T3` is binary `CLEAN`), and **1 deterministic CLI task** (`T2`). On `chenkun/gpt-5-nano`: **accuracy `20/24` (83.3%) → `24/24` (100%)**, **total tokens `23,023` → `8,464` (-63.2%)**, **3× byte-identical repeatability**. Full records: [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json). Note: default Hot-shell cap `k_cap=50` is a configurable engineering heuristic, not a fixed IDE limit.

| Task | Control (No Tool) | Treatment (`SkillOrbit v0.5.0`) | Delta |
| :--- | :--- | :--- | :--- |
| **T1: 69-file conflict audit** (8 checks) | 7/8 *(leaked secret)* · 37.1s · 9,548 tok | **8/8 (0 leak)** · 8.9s (CLI `56.9 ms`) · **2,249 tok** | **+1 · -76.4% tok · -76.1% time** |
| **T2: Pack & rollback** (6 `lab-*` skills) | — | `284.7 ms` · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **T3: 8-file clean baseline** | `CLEAN` · 6.6s · 1,560 tok (P: 141) | **`CLEAN` (0 FP)** · 13.1s · **987 tok** (P: **80**) | **-36.7% tok · -43.3% prompt** |
| **T4: 410-file scale audit** (7 checks) | 6/7 *(missed `zeta-plot`)* · 16.1s · 5,880 tok | **7/7 (0 leak)** · 8.9s (CLI `315.7 ms`) · **2,110 tok** | **+1 · -64.1% tok · -44.9% time** |
| **T5: Corrupt / UTF-8 / casefold** (5 checks) | 5/5 *(false-flagged `config.json`)* · 10.0s · 3,040 tok | **5/5** · 9.5s (CLI `28.3 ms`) · **1,992 tok** | **-34.5% tok · 0 false defect** |
| **T6: Cross-agent handoff** (4 checks) | 2/4 · 15.9s · 2,995 tok | **4/4** · 5.7s (CLI `9.9 ms`) · **1,126 tok** | **+2 · -62.4% tok · -64.2% time** |

### Fair 3-Model Matrix (`max_tokens=12288`, `finish_reason=stop` on all calls)

| Model | Control Accuracy | Treatment Accuracy | Total Tokens (Ctrl → Treat) | Latency (Ctrl → Treat) |
| :--- | :---: | :---: | :--- | :--- |
| `chenkun/gpt-5-nano` (`bohr chat`) | 20 / 24 (83.3%) | **24 / 24 (100%)** | 23,023 → **8,464 (-63.2%)** | 85.7s → **46.1s (-46.2%)** |
| `deepseek-v4.1-flash-1214` (Gateway) | 21 / 24 (87.5%) | **24 / 24 (100%)** | 20,870 → **6,961 (-66.6%)** | 100.8s → **39.1s (-61.2%)** |
| `kimi-k3.2-flash` (Gateway) | 20 / 24 (83.3%) | **23 / 24 (95.8%)** | 19,331 → **6,448 (-66.6%)** | 115.2s → **38.1s (-66.9%)** |

All 3 models hit `7/7` on Task 4 (410 files, vs `6/7` in Control) and `4/4` on Task 6 (`handoff`, vs `2/4` in Control) with zero secret leaks.

> **`v0.5.1` Task 7 (`HANDOFF.md` 1,660 lines + rule drift + OneDrive worktree — 9/12 models `6/6`):** Across **6 complete API pairs** (`glm-5.4`, `glm-5.3-flash`, `qwen4-max`, `deepseek-v4.1-flash-1214`, `deepseek-v4-pro-0813`, `kimi-k3.2-flash`), Treatment hit **`6/6`** (`stop`) on every model with **`-73.1%` to `-84.5%` tokens** (`qwen4-max` & `kimi-k3.2-flash`: `1/6 → 6/6`). Plus 3 single-side wins where Control timed out (`doubao-seed-2.1-pro`, `qwen3.8-flash`, local `codex-cli 0.178.0`). Zero secret leaks; full table & 3 failed endpoints in [`docs/EVALUATION.md`](./docs/EVALUATION.md).

## Quick Start

```bash
# Run directly with Python 3.11+ (zero external dependencies)
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths

# Or run / install in one command (zero external dependencies)
uvx --from git+https://github.com/Yogi01X/SkillOrbit.git skillorbit audit --format text
pip install git+https://github.com/Yogi01X/SkillOrbit.git

# Or install editable as `skillorbit` (alias: `skillmgr`)
pip install -e .
skillorbit audit --format md --relative-paths
```

## Verification Suites

```bash
python -m unittest discover -s tests -v         # 32/32 unit tests
python benchmarks/run_boundary_tests.py         # 6/6 boundary tests
python benchmarks/eval_runner.py                # Re-run serial A/B eval (requires bohr CLI)
```

## Acknowledgments

Thanks to the [Bohrium (玻尔)](https://www.bohrium.com/) platform for model evaluation and gateway support.

## License

MIT
