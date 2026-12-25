# SkillOrbit

普适、易用、零依赖的跨智能体 **Skill / Rule / MCP 治理工具**：**`Audit（体检）→ Plan（规划）→ Pack（1→N 收纳）→ Dedupe（去重）→ Handoff（双 Agent 验收交接）→ Rollback（SHA-256 回滚）`**。适用于 **Antigravity / Codex CLI / Claude Code / DSH**。

**[在线主页 GitHub Pages](https://yogi01x.github.io/SkillOrbit/)** · [English README](./README.md) · [提交说明](./SUBMISSION.md) · [评测报告](./docs/EVALUATION.md) · [已知限制](./KNOWN-ISSUES.md)

![四层上下文架构](./docs/assets/architecture.svg)

## 为什么需要 `SkillOrbit`？

| 痛点 | 不治理会发生什么 | `SkillOrbit` 怎么解决 |
| :--- | :--- | :--- |
| **目录预算爆掉被截断** | 装了 150+ Skill，核心常用 Skill 被静默挤出上下文，模型看不见。 | 将同类 `prefix-*` 收进 `skill-library/`，只在活跃目录留 1 个 `1 → N` 路由。 |
| **重型插件拖垮其他工具** | 平时不用的大 MCP（100+ schema）和长规则每轮白烧 Token，甚至挤掉日常工具。 | 只读识别 `plugin.json` + `config.json` 开关状态，把低频插件标为 Cold（按需开启）。 |
| **多端重复与内容漂移** | `.agents/`、`.codex/`、`.claude/` 下同名 Skill 版本不一致，互相打架。 | Unicode NFC + `casefold` 归一化检重；完全一致副本可归档，内容不同绝不误删。 |
| **断链与更新回流** | 迁移后 `../*-shared` 相对路径失效，升级重新生成散装 Skill。 | 毫秒级校验所有相对引用与 lockfile 漂移。 |
| **纯 LLM 体检太贵且易泄密** | 把文件树喂给大模型既烧 Token、大目录易漏报，还可能把配置里的 API Key 打印出来。 | 白名单脱敏 + 精简 JSON，Token 最高降 **77.7%**，410 文件 **7/7 全中且零泄密**。 |
| **跨 Agent 改动难验收** | 主 Agent 改完配置后，另一位审查 Agent 缺少统一交接单和回滚锚点。 | `skillorbit handoff` 自动生成零密钥 `READY_FOR_REVIEW` 验收单与一键回滚命令。 |

## 实测效果（`v0.4.0` 基准，`chenkun/gpt-5-nano`）

![SkillOrbit 实测对比图](./docs/assets/benchmark.svg)

| 任务 | 对照组（无工具） | 实验组（`SkillOrbit --compact`） | 差值 |
| :--- | ---: | ---: | ---: |
| **Task 1：69 文件冲突体检**（8 项） | 8/8 · 38,539 ms · 8,953 tokens | **8/8** · 9,488 ms（CLI `77.5 ms`）· **1,998 tokens** | **Token -77.7% · 耗时 -75.4%** |
| **Task 2：打包与回滚**（6 个 `lab-*`） | — | `232.8 ms` · 省 **5** 槽位 · 断链 **0** | **回滚 SHA-256 100% 一致** |
| **Task 3：8 文件干净基线** | 拒答未确认 · 5,438 ms · 999 tok（P: 141） | **`CLEAN` (0 FP)** · 6,625 ms · 1,179 tok（P: **80**） | **Prompt -43.3%** |
| **Task 4：410 文件规模体检**（7 项） | 5/7（漏报 `zeta-plot` 且**泄露密钥**）· 21,450 ms · 7,433 tok | **7/7（零泄密）** · 7,612 ms（CLI `349.5 ms`）· **2,187 tok** | **召回 +2 · Token -70.6% · 耗时 -64.5%** |

## 快速开始

```bash
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths
```

## 验证与测试

```bash
python -m unittest discover -s tests -v         # 9/9 单元测试
python benchmarks/run_boundary_tests.py         # 6/6 独立边界测试
python benchmarks/eval_runner.py                # 复现串行隔离 A/B 评测（需 bohr CLI）
```

## License

MIT
