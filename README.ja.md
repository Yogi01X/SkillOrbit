# SkillOrbit

[![CI](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Yogi01X/SkillOrbit?color=16a34a)](https://github.com/Yogi01X/SkillOrbit/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

[English](./README.md) · [简体中文](./README.zh-CN.md) · **[日本語](./README.ja.md)** · [한국어](./README.ko.md) · [Français](./README.fr.md)

**[オンラインサイト GitHub Pages](https://yogi01x.github.io/SkillOrbit/)** · [提出サマリー](./SUBMISSION.md) · [評価レポート](./docs/EVALUATION.md) · [既知の制限](./KNOWN-ISSUES.md)

![4層コンテキストアーキテクチャ](./docs/assets/architecture.svg)

クロスエージェント対応・依存関係ゼロの **Skill / Rule / MCP ガバナンス CLI**：**`Audit（診断）→ Plan（計画）→ Pack（1→N ルーター収納）→ Dedupe（重複整理）→ Handoff（エージェント間レビュー引き継ぎ）→ Rollback（SHA-256 復元）`**。**Antigravity / Codex CLI / Claude Code / DSH** に対応しています。

## なぜ `SkillOrbit` が必要か

| 課題 | 放置した場合に起きること | `SkillOrbit` の解決策 |
| :--- | :--- | :--- |
| **カタログ予算の切り詰め** | 150 個以上の Skill を入れると上限を超え、よく使う Skill が無言で一覧から消える。 | 同系統の `prefix-*` を `skill-library/` に収納し、アクティブ領域には 1 つの `1 → N` ルーターだけ残す。 |
| **重いプラグインによる圧迫** | 普段使わない大規模 MCP（100+ スキーマ）や長い常駐ルールが日常ツールを圧迫する。 | `plugin.json` + `config.json` を読み取り専用で判定し、低頻度プラグインを Cold 候補として提示。 |
| **クロスホストの重複とドリフト** | `.agents/`、`.codex/`、`.claude/` 間で同名 Skill の内容が食い違う。 | Unicode NFC + `casefold` で正規化し、ディレクトリ全体（ファイル・シンボリックリンク・サブディレクトリ）を比較。差分があるものは絶対に自動削除しない。 |
| **相対参照切れと lockfile ドリフト** | 移動後に `../*-shared` が壊れたり、更新で個別フォルダが再生成される。 | ミリ秒単位で相対参照と lockfile ドリフトを検出。 |
| **LLM 単体診断のコストと漏えい** | ファイル一覧をそのまま LLM に渡すとトークンを浪費し、API キーを出力する恐れがある。 | 秘密情報の自動マスク＋コンパクト JSON で最大 **-76.4%**（T1）削減し、**漏えい 0 件**。 |
| **エージェント間のレビュー摩擦** | 変更内容や復元手段が整理されず、別エージェントが独立検証しにくい。 | `skillorbit handoff` で秘密情報ゼロの `READY_FOR_REVIEW` レポートと復元コマンドを生成。 |
| **巨大 `HANDOFF.md` とルールドリフト（`v0.5.1`）** | 1,600 行超の共有ログがトークン浪費やタイムアウトを招き、`AGENTS.md`/`CLAUDE.md` が乖離。 | `audit --workspace` で肥大化・ドリフト・クラウド同期 worktree リスクを検出し、`handoff split` でダッシュボード + プロジェクト別 + バイト完全一致アーカイブに分割（`32.5 ms`）。 |

## 実測結果（`v0.5.0`、Bohrium 6 タスク A/B 評価、`chenkun/gpt-5-nano`）

![SkillOrbit 比較ベンチマーク](./docs/assets/benchmark.svg)

全 6 タスク = **採点対象 4 タスク**（`T1, T4, T5, T6`、計 **24 項目**）、**LLM A/B 5 タスク**（`T1, T3, T4, T5, T6`、トークンとレイテンシ計測；`T3` は `CLEAN` 誤検知チェック）、**決定的 CLI タスク 1 件**（`T2`）。`chenkun/gpt-5-nano` では：**正答率 `20/24`（83.3%）→ `24/24`（100%）**、**総トークン `23,023` → `8,464`（-63.2%）**、**3 回連続バイト単位で完全一致**。元データ：[`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json)。注：既定の Hot 層上限 `k_cap=50` は調整可能な経験的ヒューリスティックであり、特定 IDE の固定制限ではありません。

### 公正な 3 モデル比較（`max_tokens=12288`、全呼び出し `finish_reason=stop`）

| モデル | 対照群の正答率 | 実験群の正答率 | 総トークン（対照 → 実験） | レイテンシ（対照 → 実験） |
| :--- | :---: | :---: | :--- | :--- |
| `chenkun/gpt-5-nano`（`bohr chat`） | 20 / 24（83.3%） | **24 / 24（100%）** | 23,023 → **8,464（-63.2%）** | 85.7s → **46.1s（-46.2%）** |
| `deepseek-v4.1-flash-1214`（Gateway） | 21 / 24（87.5%） | **24 / 24（100%）** | 20,870 → **6,961（-66.6%）** | 100.8s → **39.1s（-61.2%）** |
| `kimi-k3.2-flash`（Gateway） | 20 / 24（83.3%） | **23 / 24（95.8%）** | 19,331 → **6,448（-66.6%）** | 115.2s → **38.1s（-66.9%）** |

3 モデルすべてで **Task 4（410 ファイル）** の対照群が `zeta-plot` を見落とし（`6/7`）、実験群は **`7/7`** を達成。**Task 6（`handoff`）** も全モデル `2/4 → 4/4`、秘密情報漏えい 0 件。

> **`v0.5.1` Task 7（1,660 行 `HANDOFF.md` + ルールドリフト + OneDrive worktree — 9/12 モデル `6/6`）：** **完全ペア 6 モデル**（`glm-5.4`, `glm-5.3-flash`, `qwen4-max`, `deepseek-v4.1-flash-1214`, `deepseek-v4-pro-0813`, `kimi-k3.2-flash`）すべて **`6/6`**（`stop`）、トークン **`-73.1% ~ -84.5%`** 削減（`qwen4-max`/`kimi-k3.2-flash`: `1/6 → 6/6`）。対照群タイムアウト 3 件（`doubao-seed-2.1-pro`, `qwen3.8-flash`, `codex-cli 0.178.0`）も実験群は **`6/6`**。詳細は [`docs/EVALUATION.md`](./docs/EVALUATION.md)。

## クイックスタート

```bash
# ワンライナー実行 / インストール（外部依存ゼロ）
uvx --from git+https://github.com/Yogi01X/SkillOrbit.git skillorbit audit --format text
pip install git+https://github.com/Yogi01X/SkillOrbit.git

# Python 3.11+ のみで動作（外部依存ゼロ）
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths
```

## 検証スイート

```bash
python -m unittest discover -s tests -v         # 32/32 ユニットテスト
python benchmarks/run_boundary_tests.py         # 6/6 境界テスト
python benchmarks/eval_runner.py                # 隔離シリアル A/B 評価の再実行（bohr CLI 必須）
```

## 謝辞

モデル評価およびゲートウェイ環境を提供いただいた [Bohrium（玻尔）](https://www.bohrium.com/) プラットフォームに感謝します。

## License

MIT
