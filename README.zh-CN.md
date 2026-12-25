# skill-manager

零依赖、跨端（**Antigravity / Codex CLI / Claude Code / DSH**）的 **Skill / Rule / MCP 冲突体检、去重、`1 → N` 路由收纳与 SHA-256 回滚工具**。

[English README](./README.md) · [提交说明](./SUBMISSION.md) · [评测报告](./docs/EVALUATION.md) · [已知限制](./KNOWN-ISSUES.md)

## 实测效果（`v0.3.0`，串行隔离 A/B，`chenkun/gpt-5-nano`）

使用 `--format json --compact`，并在 [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json) 中完整留存脱敏后的 `prompt_preview` 与 `response_excerpt`：

| 任务 | 对照组（无工具） | 实验组（`skill-manager --compact`） | 差值 |
| :--- | ---: | ---: | ---: |
| **Task 1：冲突体检**（69 文件 / 8 项） | 8/8 · 28,461 ms · 7,473 tokens | 7/8\* · 12,584 ms · 3,298 tokens（CLI 55.9 ms） | **Token -55.9% · 耗时 -55.8%** |
| **Task 2：打包与回滚**（6 个 `lab-*`） | — | 202.3 ms · 省 5 槽位 · 断链 0 | **回滚 SHA-256 100% 一致** |
| **Task 3：干净基线**（8 个合规 Skill） | 未确认 · 7,028 ms · 1,292 tokens | **CLEAN (0 FP)** · 4,501 ms · **475 tokens**（P: 80 vs 141） | **Token -63.2% · Prompt -43.3%** |
| **Task 4：410 文件规模体检**（7 项深埋陷阱） | 5/7（漏报 `zeta-plot` 且**泄露密钥**）· 18,419 ms · 6,623 tokens | **6/7\***（命中 `zeta-plot`，**零泄露**）· 9,331 ms · **1,980 tokens**（CLI 351.3 ms） | **Token -70.1% · Prompt -74.9% · 耗时 -49.3%** |

*\*真实 Trace 发现：`compact_audit_payload` 把 `overflow` 放在顶层而非 `issues` 内，导致 `gpt-5-nano` 仅汇总 `issues` 里的条目、未在文本里复述 `overflow`（虽 JSON 内已有 `"overflow": 13 / 353`）。已列入 `KNOWN-ISSUES.md` 与 `v0.3.1` 优先修复项。*

## 快速开始

```bash
python -m skill_manager.cli audit --format text
python -m skill_manager.cli audit --format json --compact --relative-paths
python -m skill_manager.cli plan --format text
```

## 验证与测试

```bash
python -m unittest discover -s tests -v         # 8/8 单元测试
python benchmarks/run_boundary_tests.py         # 6/6 独立边界测试
python benchmarks/eval_runner.py                # 复现串行隔离 A/B 评测（需 bohr CLI）
```

## License

MIT
