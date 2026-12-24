# Submission Summary（提交说明）

## 1. 好任务（Problem & Representative Tasks）

- **真实痛点**：科研与开发用户同时使用 Antigravity、Codex CLI、Claude Code 等多个 Agent 客户端，积累 100+ Skills 后出现：目录索引超预算被截断、同名 Skill 跨目录内容漂移、重复 MCP 浪费上下文、更新后重新生成散装 Skill、硬编码路径断裂。
- **原来做法差在哪**：靠人工翻目录或直接把整棵文件树喂给 LLM 排查，耗时久、Token 高（69 文件合成场景下 `8,920` tokens / `29.2s`），且容易误删不同内容的同名 Skill 或在输出中泄露配置里的 API Key。
- **代表性任务**（全部由 `benchmarks/fixtures.py` 确定性生成，无真实个人数据）：
  1. `task1_conflict_audit`（69 文件，含 8 项判定：K 层溢出、完全重复 Skill、同名异构 Skill、`../lab-shared/missing.md` 断链、lockfile 漂移、重复 MCP、失效本地 MCP 命令、伪造密钥脱敏）。
  2. `task2_pack_rollback`（6 个 `lab-*` Skill 打包为 `lab-suite` 路由并校验断链 = 0，随后回滚并比对全部文件 SHA-256）。
  3. `task3_clean_baseline`（8 个干净 Skill，验证 0 误报）。

## 2. 好作品（Installability & Design）

- **可装可跑**：根目录含 `SKILL.md`、`LICENSE`、`pyproject.toml`；Python 3.11+ 纯标准库（零第三方依赖）；CLI 名为 `skill-manager` / `skillmgr`，避免与官方 `bohr` CLI 冲突。
- **独到设计**：
  - 壳层分层（Nucleus / K / L / M），用 `1 → N` 相对路径路由代替把几十个 Skill 摊平在自动发现目录；
  - 结合 Bohrium 模型审查反馈补齐 Unicode NFC + `casefold()` 近重名归一化、`os.path.realpath` 软链去重、访问集合防循环、JSON/TOML/UTF-8 显式报错；
  - 所有写操作默认 dry-run，`--apply` 前强制生成 SHA-256 校验快照；
  - MCP 白名单字段解析与敏感键/URL 参数脱敏。

## 3. 好效果与遗憾（Measured Results & Limitations）

- **实测亮点**（详见 [`docs/EVALUATION.md`](./docs/EVALUATION.md) 与 [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)）：
  - Task 1：准确率同为 `8/8`，总 Token **`8,920 → 2,156`（-75.8%）**，耗时 **`29.2s → 9.3s`（-68.0%）**，CLI 确定性扫描 **`57.8 ms`**；
  - Task 2：`pack` 节省 **5 个槽位**、断链 **0**、回滚 **SHA-256 100% 一致**（`290.9 ms`）；
  - Task 3：零误报（`0 FP`），总 Token **`2,088 → 714`（-65.8%）**，耗时 **`8.8s → 5.2s`（-40.6%）**；
  - 单元测试 `6/6`、独立边界测试 `6/6` 全通过。
- **遗憾与不适用场景**（详见 [`KNOWN-ISSUES.md`](./KNOWN-ISSUES.md)）：
  - 本次 A/B 评测使用**合成数据 + `gpt-5-nano`**，尚未在大规模真实第三方仓库或多模型矩阵上复测；
  - 对照组在 `69` 文件的小型快照上同样达到了 `8/8` 召回，因此本工具在当前小夹具上的主要收益是 **Token/耗时与确定性防误删**，尚未证明对超大规模（500+ 文件）场景的召回倍率优势；
  - 不自动修改第三方插件的启用状态或 IDE 私有 `config.json`（只给建议）。

## 4. 授权与隐私

- 协议：MIT License（原创代码，零第三方运行时依赖）。
- 隐私：仓库中无个人用户名、私有本地路径、API Key 或真实认证配置；所有测试密钥均为显式标注的合成字符串 `sk-SYNTHETIC-TRAP-0001`。
