# Submission Summary（提交说明 — `v0.3.0`）

## 1. 好任务

- **真实痛点**：多端（Antigravity / Codex CLI / Claude Code / DSH）积累 100+ Skills 后出现目录预算截断、跨端同名 Skill 内容漂移、重复 MCP 占上下文，且让 LLM 直接扫描原始目录树既烧 Token 又容易漏报深埋冲突或泄露配置中的密钥。
- **代表性任务**（`benchmarks/fixtures.py` 确定性生成，含 SHA-256 指纹）：
  - `task1_conflict_audit`（69 文件 / 8 项判定）
  - `task2_pack_rollback`（6 个 `lab-*` Skill 打包为 `lab-suite` 路由并校验回滚 SHA-256）
  - `task3_clean_baseline`（8 个合规 Skill，零误报）
  - `task4_scale_400_audit`（410 文件规模，深埋 `zeta-plot` 异构冲突、`zeta-shared` 断链、`zeta-99` lockfile 漂移、重复 MCP、失效命令与伪造密钥）

## 2. 好作品

- 根目录含 `SKILL.md`、`LICENSE`、`pyproject.toml`；Python 3.11+ 纯标准库零依赖；CLI 为 `skill-manager` / `skillmgr`（不与官方 `bohr` 冲突）。
- `v0.3.0` 新增：读取 Antigravity `config.json` 中 `plugins.<name>.enabled == false` 状态（严格白名单只读）；`--compact` 精简 JSON 输出；报告改用更直白的 `Core / Hot / Warm / Cold` 层级标签。

## 3. 好效果与遗憾

- **实测亮点**（原始数据及脱敏 `prompt_preview` / `response_excerpt` 见 [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)）：
  - **410 文件规模体检（Task 4）**：对照组 `5/7`（漏报 `zeta-plot` 且**泄露伪造密钥**）vs 实验组 `6/7`（命中 `zeta-plot` 且**零泄露**）；总 Token **`6,623 → 1,980`（-70.1%）**，Prompt Token **`1,624 → 407`（-74.9%）**，耗时 **`18.4s → 9.3s`（-49.3%）**，CLI 确定性扫描 **`351.3 ms`**。
  - **干净基线（Task 3）**：实验组 **`prompt_tokens: 80`（比对照组 `141` 低 43.3%）**，总 Token **`1,292 → 475`（-63.2%）**，直接输出 `"CLEAN"`（对照组因只看到路径拒答）。
  - **打包与回滚（Task 2）**：`202.3 ms`、省 **5** 槽位、断链 **0**、回滚 **SHA-256 100% 一致**。
  - 单元测试 `8/8`、独立边界测试 `6/6` 全通过。
- **遗憾（诚实披露）**：详见 [`KNOWN-ISSUES.md`](./KNOWN-ISSUES.md) — ① `compact_audit_payload` 的 `overflow` 在顶层而非 `issues` 内，导致 `gpt-5-nano` 摘要漏提 `overflow`；② 当前账户仅 `gpt-5-nano` 有余额，尚未完成第二模型矩阵；③ 暂无外部真实用户跨平台样本。

## 4. 授权与隐私

- MIT 协议，零第三方运行时依赖；隐私扫描 `PRIVACY_HITS=0`。
