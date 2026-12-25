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

## Measured Results (`v0.5.0`, 6-Task Bohrium A/B Suite, `chenkun/gpt-5-nano`)

![SkillOrbit Control vs Treatment Benchmark](./docs/assets/benchmark.svg)

Aggregate across all 5 LLM-graded A/B tasks: **accuracy `20/24` (83.3%) → `24/24` (100%)**, **total tokens `23,023` → `8,464` (-63.2%)**, **3× byte-identical repeatability**. Full records: [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json).

| Task | Control (No Tool) | Treatment (`SkillOrbit v0.5.0`) | Delta |
| :--- | :--- | :--- | :--- |
| **T1: 69-file conflict audit** (8 checks) | 7/8 *(leaked secret)* · 37.1s · 9,548 tok | **8/8 (0 leak)** · 8.9s (CLI `56.9 ms`) · **2,249 tok** | **+1 · -76.4% tok · -76.1% time** |
| **T2: Pack & rollback** (6 `lab-*` skills) | — | `284.7 ms` · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **T3: 8-file clean baseline** | `CLEAN` · 6.6s · 1,560 tok (P: 141) | **`CLEAN` (0 FP)** · 13.1s · **987 tok** (P: **80**) | **-36.7% tok · -43.3% prompt** |
| **T4: 410-file scale audit** (7 checks) | 6/7 *(missed `zeta-plot`)* · 16.1s · 5,880 tok | **7/7 (0 leak)** · 8.9s (CLI `315.7 ms`) · **2,110 tok** | **+1 · -64.1% tok · -44.9% time** |
| **T5: Corrupt / UTF-8 / casefold** (5 checks) | 5/5 *(false-flagged `config.json`)* · 10.0s · 3,040 tok | **5/5** · 9.5s (CLI `28.3 ms`) · **1,992 tok** | **-34.5% tok · 0 false defect** |
| **T6: Cross-agent handoff** (4 checks) | 2/4 · 15.9s · 2,995 tok | **4/4** · 5.7s (CLI `9.9 ms`) · **1,126 tok** | **+2 · -62.4% tok · -64.2% time** |

### 3-Model Matrix (`gpt-5-nano` + `deepseek-v4.1-flash-1214` + `kimi-k3.2-flash`)

| Model | Control Accuracy | Treatment Accuracy | Total Tokens (Ctrl → Treat) |
| :--- | :---: | :---: | :--- |
| `chenkun/gpt-5-nano` (`bohr chat`) | 20 / 24 (83.3%) | **24 / 24 (100%)** | 23,023 → **8,464 (-63.2%)** |
| `deepseek-v4.1-flash-1214` (Gateway, `max_tokens=2048`) | 3 / 24 *(reasoning truncated)* | **24 / 24 (100%)** | 13,128* → **7,097 (-45.9%)** |
| `kimi-k3.2-flash` (Gateway, `max_tokens=2048`) | 5 / 24 *(reasoning truncated)* | **24 / 24 (100%)** | 12,633* → **6,028 (-52.3%)** |

*\*At `max_tokens=2048`, both DeepSeek and Kimi Control exhausted their 2,048-token budget on raw files before finishing. With `SkillOrbit`, all 3 models scored **24/24 (100%)** with zero secret leaks.*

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
