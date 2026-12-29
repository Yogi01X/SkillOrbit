# SkillOrbit

[![CI](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Yogi01X/SkillOrbit?color=16a34a)](https://github.com/Yogi01X/SkillOrbit/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

普适、易用、零依赖的跨智能体 **Skill / Rule / MCP 治理工具**：**`Audit（体检）→ Plan（规划）→ Pack（1→N 收纳）→ Dedupe（去重）→ Handoff（双 Agent 验收交接）→ Rollback（SHA-256 回滚）`**。适用于 **Antigravity / Codex CLI / Claude Code / Gemini CLI（`~/.gemini/skills/`）/ DSH**，支持 **`audit --strict`** CI / pre-commit 退出码门禁。

[English](./README.md) · **[简体中文](./README.zh-CN.md)** · [日本語](./README.ja.md) · [한국어](./README.ko.md) · [Français](./README.fr.md)

**[在线主页 GitHub Pages](https://yogi01x.github.io/SkillOrbit/)** · [提交说明](./SUBMISSION.md) · [评测报告](./docs/EVALUATION.md) · [已知限制](./KNOWN-ISSUES.md)

![四层上下文架构](./docs/assets/architecture.svg)

## 为什么需要 `SkillOrbit`？

| 痛点 | 不治理会发生什么 | `SkillOrbit` 怎么解决 |
| :--- | :--- | :--- |
| **目录预算爆掉被截断** | 装了 150+ Skill，核心常用 Skill 被静默挤出上下文，模型看不见。 | 将同类 `prefix-*` 收进 `skill-library/`，只在活跃目录留 1 个 `1 → N` 路由。 |
| **重型插件拖垮其他工具** | 平时不用的大 MCP（100+ schema）和长规则每轮白烧 Token，甚至挤掉日常工具。 | 只读识别 `plugin.json` + `config.json` 开关状态，把低频插件标为 Cold（按需开启）。 |
| **多端重复与内容漂移** | `.agents/`、`.codex/`、`.claude/` 下同名 Skill 版本不一致，互相打架。 | Unicode NFC + `casefold` 归一化检重；按完整目录内容比对，差异副本绝不误删。 |
| **断链与更新回流** | 迁移后 `../*-shared` 相对路径失效，升级重新生成散装 Skill。 | 毫秒级校验所有相对引用与 lockfile 漂移。 |
| **纯 LLM 体检太贵且易泄密** | 把文件树喂给大模型既烧 Token、大目录易漏报，还可能把配置里的 API Key 打印出来。 | 白名单脱敏 + 精简 JSON，Token 最高降 **76.4%**（T1），410 文件 **7/7 全中且零泄密**。 |
| **跨 Agent 改动难验收** | 主 Agent 改完配置后，另一位审查 Agent 缺少统一交接单和回滚锚点。 | `skillorbit handoff` 自动生成零密钥 `READY_FOR_REVIEW` 验收单与一键回滚命令。 |
| **巨型 `HANDOFF.md` 与规则漂移（`v0.5.1`）** | 1,600+ 行共享交接单吞爆 Token 甚至超时，`AGENTS.md`/`CLAUDE.md` 漂移，同步盘 worktree 易锁文件。 | `audit --workspace` 零正文泄露检测膨胀/漂移/同步盘风险；`handoff split` 拆分为总看板 + 分项目文件 + 逐字节归档（`32.5 ms`）。 |

## 实测效果（`v0.5.0`，6 组玻尔 A/B 测试，`chenkun/gpt-5-nano`）

![SkillOrbit 实测对比图](./docs/assets/benchmark.svg)

共 6 组任务 = **4 个计分准确率任务**（`T1, T4, T5, T6`，共 **24 项检查**）、**5 个 LLM A/B 任务**（`T1, T3, T4, T5, T6`，统计 Token 与耗时；`T3` 为二元 `CLEAN` 检查）及 **1 个确定性 CLI 任务**（`T2` 打包与回滚）。`chenkun/gpt-5-nano` 下：**准确率 `20/24`（83.3%）→ `24/24`（100%）**，**总 Token `23,023` → `8,464`（-63.2%）**，**3× 重复性字节级完全一致**。原始数据见 [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)。注：默认 Hot 层阈值 `k_cap=50` 为可配置的工程启发式预算，并非某款 IDE 的硬上限。

| 任务 | 对照组（无工具） | 实验组（`SkillOrbit v0.5.0`） | 差值 |
| :--- | :--- | :--- | :--- |
| **T1：69 文件冲突体检**（8 项） | 7/8（**泄露密钥**）· 37.1s · 9,548 tok | **8/8（零泄密）** · 8.9s（CLI `56.9 ms`）· **2,249 tok** | **+1 · Token -76.4% · 耗时 -76.1%** |
| **T2：打包与回滚**（6 个 `lab-*`） | — | `284.7 ms` · 省 **5** 槽位 · 断链 **0** | **回滚 SHA-256 100% 一致** |
| **T3：8 文件干净基线** | `CLEAN` · 6.6s · 1,560 tok（P: 141） | **`CLEAN` (0 FP)** · 13.1s · **987 tok**（P: **80**） | **Token -36.7% · Prompt -43.3%** |
| **T4：410 文件规模体检**（7 项） | 6/7（漏报 `zeta-plot`）· 16.1s · 5,880 tok | **7/7（零泄密）** · 8.9s（CLI `315.7 ms`）· **2,110 tok** | **+1 · Token -64.1% · 耗时 -44.9%** |
| **T5：损坏配置/UTF-8/大小写重名**（5 项） | 5/5（误报 `config.json` 损坏）· 10.0s · 3,040 tok | **5/5** · 9.5s（CLI `28.3 ms`）· **1,992 tok** | **Token -34.5% · 0 误报** |
| **T6：跨智能体交接审查**（4 项） | 2/4 · 15.9s · 2,995 tok | **4/4** · 5.7s（CLI `9.9 ms`）· **1,126 tok** | **+2 · Token -62.4% · 耗时 -64.2%** |

### 公平无截断三模型矩阵（`max_tokens=12288`，全部 `finish_reason=stop`）

| 模型 | 对照组准确率 | 实验组准确率 | 总 Token（对照 → 实验） | 耗时（对照 → 实验） |
| :--- | :---: | :---: | :--- | :--- |
| `chenkun/gpt-5-nano`（`bohr chat`） | 20 / 24（83.3%） | **24 / 24（100%）** | 23,023 → **8,464（-63.2%）** | 85.7s → **46.1s（-46.2%）** |
| `deepseek-v4.1-flash-1214`（Gateway） | 21 / 24（87.5%） | **24 / 24（100%）** | 20,870 → **6,961（-66.6%）** | 100.8s → **39.1s（-61.2%）** |
| `kimi-k3.2-flash`（Gateway） | 20 / 24（83.3%） | **23 / 24（95.8%）** | 19,331 → **6,448（-66.6%）** | 115.2s → **38.1s（-66.9%）** |

三个模型在 **Task 4（410 文件）** 对照组全部漏报 `zeta-plot`（`6/7`），实验组全部 **`7/7`**；在 **Task 6（`handoff`）** 对照组全部 `2/4`，实验组全部 **`4/4`**；零密钥泄露。

> **`v0.5.1` Task 7（1,660 行 `HANDOFF.md` + 规则漂移 + OneDrive worktree — 9/12 模型 `6/6`）：** **6 组完整配对 API 模型**（`glm-5.4`、`glm-5.3-flash`、`qwen4-max`、`deepseek-v4.1-flash-1214`、`deepseek-v4-pro-0813`、`kimi-k3.2-flash`）实验组全部 **`6/6`**（`stop`），Token 节省 **`-73.1% ~ -84.5%`**（`qwen4-max` 与 `kimi-k3.2-flash`：`1/6 → 6/6`）；另有 3 组对照组超时而实验组 **`6/6`**（`doubao-seed-2.1-pro`、`qwen3.8-flash`、本机 `codex-cli 0.178.0`）。零密钥泄露，完整表格与 3 个未通端点见 [`docs/EVALUATION.md`](./docs/EVALUATION.md)。

## 快速开始

```bash
# 或一行命令直接运行 / 安装（零第三方依赖）
uvx --from git+https://github.com/Yogi01X/SkillOrbit.git skillorbit audit --format text
pip install git+https://github.com/Yogi01X/SkillOrbit.git

# 源码运行
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths
```

## 验证与测试

```bash
python -m unittest discover -s tests -v         # 30/30 单元测试
python benchmarks/run_boundary_tests.py         # 6/6 独立边界测试
python benchmarks/eval_runner.py                # 复现串行隔离 A/B 评测（需 bohr CLI）
```

## 致谢

感谢 [玻尔（Bohrium）](https://www.bohrium.com/) 平台提供的模型网关与评测支持。

## License

MIT
