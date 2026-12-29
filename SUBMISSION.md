# Submission Summary（提交说明 — `SkillOrbit v0.5.2`）

- **GitHub 仓库：** https://github.com/Yogi01X/SkillOrbit
- **在线主页：** https://yogi01x.github.io/SkillOrbit/

## 1. 好任务

解决多端 AI Agent（Antigravity / Codex CLI / Claude Code / DSH）安装大量 Skill 与插件后的五大真实问题：目录预算截断、重型插件拖垮日常工具、跨端同名 Skill 漂移、断链与更新回流、纯 LLM 扫描费 Token 且易泄露密钥。

代表性任务（`benchmarks/fixtures.py` 确定性生成，带 SHA-256 指纹）：
- `task1_conflict_audit`（69 文件 / 8 项检查）
- `task2_pack_rollback`（确定性 CLI 任务：6 个 `lab-*` Skill 打包为 `lab-suite` 路由并校验回滚 SHA-256）
- `task3_clean_baseline`（LLM `CLEAN` 零误报检查，8 个合规 Skill）
- `task4_scale_400_audit`（410 文件规模，7 项深埋陷阱）
- `task5_corrupt_and_unicode_audit`（损坏 JSON/TOML、无效 UTF-8、大小写重名与冷插件，5 项检查）
- `task6_handoff_review`（跨智能体 `handoff` 验收单核查，4 项检查）
- `task7_workspace_handoff_audit`（`v0.5.1` 多项目巨型 `HANDOFF.md` 1,660 行 + 规则漂移 + OneDrive worktree 风险 + 隐藏密钥陷阱，6 项检查）

## 2. 好作品

- 根目录含 `SKILL.md`、`LICENSE`、`pyproject.toml`；Python 3.11+ 纯标准库零依赖；CLI 为 `skillorbit`（兼容别名 `skillmgr`）。
- `v0.5.0` 形成 **`Audit → Plan → Pack/Dedupe → Handoff → Rollback`** 完整闭环，并内置发布前安全加固：`pack` 写前冲突预检（绝不删已有 Warm 目录或覆盖已有 Router）、`dedupe` 全目录内容快照比对、`rollback` 操作后修改检测与路径边界校验。

## 3. 好效果与遗憾

评测口径（唯一数据源为 `benchmarks/results/` 下三份 JSON）：共 **6 组任务** = **4 个计分准确率任务**（`T1` 8 + `T4` 7 + `T5` 5 + `T6` 4 = **24 项检查**）、**5 个 LLM A/B 任务**（`T1, T3, T4, T5, T6`，统计 Token 与耗时；`T3` 为二元 `CLEAN` 零误报检查）及 **1 个确定性 CLI 任务**（`T2` 打包与回滚）。

| 模型 | 对照组准确率 | 实验组准确率 | 总 Token（对照 → 实验） | 总耗时（对照 → 实验） | T2 打包与回滚 |
| :--- | :---: | :---: | :--- | :--- | :--- |
| `chenkun/gpt-5-nano`（`bohr chat`） | 20 / 24（83.3%） | **24 / 24（100%）** | 23,023 → **8,464（-63.2%）** | 85.7s → **46.1s（-46.2%）** | `284.7 ms` · 省 5 槽位 · 0 断链 |
| `deepseek-v4.1-flash-1214`（Gateway） | 21 / 24（87.5%） | **24 / 24（100%）** | 20,870 → **6,961（-66.6%）** | 100.8s → **39.1s（-61.2%）** | `466.8 ms` · 省 5 槽位 · 0 断链 |
| `kimi-k3.2-flash`（Gateway） | 20 / 24（83.3%） | **23 / 24（95.8%）** | 19,331 → **6,448（-66.6%）** | 115.2s → **38.1s（-66.9%）** | `186.3 ms` · 省 5 槽位 · 0 断链 |

- **单任务最大 Token 降幅**（`gpt-5-nano` T1）：`9,548 → 2,249`（**-76.4%**），且对照组泄露合成密钥，实验组 **0 泄密**。
- **诚实遗憾**：`gpt-5-nano` T3 耗时高于对照（`13.1s` vs `6.6s`，但 Token `987` vs `1,560`）；`kimi-k3.2-flash` T3 Token 略高（`483` vs `420`，仍保持 `CLEAN`），且 T5 对照/实验均为 `4/5`。
- `v0.5.1` 新增 `audit --workspace`（文档膨胀、规则漂移、同步盘 worktree 风险）与 `handoff split`（轻量总看板 + 分项目文件 + 逐字节归档 + `rollback` 保护）。
- `v0.5.2` 补齐 `~/.gemini/skills/`（Gemini CLI）四端扫描/去重/回滚，并新增 `audit --strict`（有告警或超阈值时返回退出码 `2`）。
- **测试套件**：单元测试 **`32/32`**（18 核心 + 14 工作区）、边界测试 **`6/6`**、3× 重复性字节级完全一致。
- **`T7` 实测亮点（9/12 模型 Treatment 全部满分 `6/6`）**（[`benchmarks/results/eval_t7_12models.json`](./benchmarks/results/eval_t7_12models.json)）：
  - **6 组完整配对 API 模型**：全部 **`6/6`**（`finish_reason="stop"`），Token 节省 **`-73.1% ~ -84.5%`**，0 泄密：`glm-5.4` **`-84.5%`**、`glm-5.3-flash` **`-83.8%`**、`qwen4-max` **`1/6 → 6/6`（`-83.4%`）**、`deepseek-v4.1-flash-1214` **`-80.7%`**、`deepseek-v4-pro-0813` **`5/6 → 6/6`（`-74.3%`）**、`kimi-k3.2-flash` **`1/6 → 6/6`（`-73.1%`）**；
  - **3 组单侧成功**（Control 超时，Treatment 均 **`6/6`**）：`doubao-seed-2.1-pro`、`qwen3.8-flash`、本机旗舰 `codex-cli 0.178.0`；确定性拆分+归档+回滚 **`32.5 ms`**。

## 4. 授权与隐私

MIT 协议，零第三方运行时依赖；隐私扫描 `PRIVACY_HITS=0`。
