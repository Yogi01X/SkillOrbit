# skill-manager

零依赖、跨端（**Antigravity / Codex CLI / Claude Code / DSH**）的 **Skill / Rule / MCP 冲突体检、去重、`1 → N` 路由收纳与 SHA-256 回滚工具**。

[English README](./README.md) · [提交说明](./SUBMISSION.md) · [评测报告](./docs/EVALUATION.md) · [已知限制](./KNOWN-ISSUES.md)

## 解决什么问题？

当本地 AI Coding Agent 积累上百个 Skill 和多个 MCP 插件时，常见问题有三个：

1. **目录索引爆预算被截断**：常用核心 Skill 被挤出初始上下文，模型看不到它们。
2. **跨端重复与规则冲突**：`.agents/`、`.codex/`、`.claude/` 下同名 Skill 发生漂移，重复 MCP 白占上下文且认证状态容易不一致。
3. **纯靠大模型人工体检太贵**：让模型反复扫描几十上百个目录和配置 JSON/TOML，会把大量 Token 花在确定性代码 50ms 就能做完的事情上。

`skill-manager` 采用**原子壳层分层模型**（`Nucleus 核心规则 / K 热层活跃 Skill / L 温层 skill-library 路由 / M 冷层重型插件`），用确定性脚本完成体检、打包与回滚，默认只读 / dry-run。

## 实测效果（合成基准 A/B，`gpt-5-nano`）

使用本机 `bohr chat --model gpt-5-nano --output json` 在相互隔离的临时目录串行跑完对照组与实验组（原始数据见 [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)）：

| 任务 | 对照组（无工具） | 实验组（`skill-manager` + 模型汇总） | 差值 |
| :--- | ---: | ---: | ---: |
| **Task 1：冲突与陷阱体检**（69 文件，8 项判定） | 8/8 · 29,176 ms · 8,920 tokens | 8/8 · 9,342 ms · 2,156 tokens（CLI 耗时 57.8 ms） | **Token -75.8% · 耗时 -68.0%** |
| **Task 2：打包与回滚**（6 个 `lab-*` Skill） | — | 290.9 ms · 省 5 槽位 · 断链 0 | **回滚 SHA-256 100% 一致** |
| **Task 3：干净基线零误报**（8 个合规 Skill） | 0 误报 · 8,822 ms · 2,088 tokens | 0 误报 · 5,238 ms · 714 tokens（CLI 耗时 10.0 ms） | **Token -65.8% · 耗时 -40.6%** |

> *诚实说明*：在 Task 3 中，实验组的 `prompt_tokens`（191）略高于对照组（134），因为多了一层结构化 JSON 包装；整体 Token 下降来自模型推理 `completion_tokens` 从 `1,954` 降到 `523`。

## 快速开始

```bash
# 无需安装，直接运行（Python 3.11+，零第三方依赖）
python -m skill_manager.cli audit --format text
python -m skill_manager.cli plan --format text

# 或以可编辑模式安装 `skill-manager` / `skillmgr`（不与官方 `bohr` CLI 冲突）
pip install -e .
skillmgr audit --format md --relative-paths
```

## 验证与测试

```bash
python -m unittest discover -s tests -v         # 6/6 单元测试
python benchmarks/run_boundary_tests.py         # 6/6 独立边界测试
python benchmarks/eval_runner.py                # 复现串行隔离 A/B 评测（需 bohr CLI）
```

## License

MIT
