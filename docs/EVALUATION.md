# Evaluation Report (`SkillOrbit v0.5.0`, 6-Task Bohrium A/B Suite)

- **Model:** `chenkun/gpt-5-nano` (via `bohr chat --output json`)
- **Protocol:** Serial isolated A/B (`control` → `2s` cooldown → `treatment` in separate temp dirs) + 3× deterministic repeatability check
- **Raw Artifact (with sanitized `prompt_preview` & `response_excerpt`):** [`benchmarks/results/latest_eval.json`](../benchmarks/results/latest_eval.json)

## 1. Aggregate Highlights

- **Suite Breakdown:** 6 tasks total = **4 scored accuracy tasks** (`T1` 8 + `T4` 7 + `T5` 5 + `T6` 4 = **24 checks**), **5 LLM A/B tasks** (`T1, T3, T4, T5, T6`, tokens & latency; `T3` is a binary `CLEAN` check), and **1 deterministic CLI task** (`T2` pack + SHA-256 rollback).
- **Graded Accuracy (4 scored tasks: T1, T4, T5, T6):** Control **`20 / 24` (83.3%)** vs `SkillOrbit` **`24 / 24` (100.0%)**
- **Total Tokens (5 LLM A/B tasks: T1, T3, T4, T5, T6):** Control **`23,023`** vs `SkillOrbit` **`8,464` (-63.2%)**
- **Secret Safety:** Control leaked `sk-SYNTHETIC-TRAP-0001` on Task 1; `SkillOrbit` had **0 leaks** across all tasks
- **Repeatability:** 3 consecutive runs on Task 1 and Task 5 produced **100% byte-identical** compact JSON

## 2. Per-Task Results

| Task | Control (No Tool) | Treatment (`SkillOrbit v0.5.0`) | Delta |
| :--- | :--- | :--- | :--- |
| **T1: 69-file conflict audit** (8 checks) | 7/8 *(leaked secret)* · 37,135 ms · 9,548 tok | **8/8 (0 leak)** · 8,892 ms (CLI `56.9 ms`) · **2,249 tok** | **+1 · -76.4% tok · -76.1% time** |
| **T2: Pack & rollback** (6 `lab-*` skills) | — | `284.7 ms` · 5 slots saved · 0 broken refs | **100% SHA-256 restored** |
| **T3: 8-file clean baseline** | `CLEAN` · 6,615 ms · 1,560 tok (P: 141) | **`CLEAN` (0 FP)** · 13,149 ms (CLI `6.8 ms`) · **987 tok** (P: **80**) | **-36.7% tok · -43.3% prompt** |
| **T4: 410-file scale audit** (7 checks) | 6/7 *(missed `zeta-plot`)* · 16,146 ms · 5,880 tok | **7/7 (0 leak)** · 8,890 ms (CLI `315.7 ms`) · **2,110 tok** | **+1 · -64.1% tok · -44.9% time** |
| **T5: Corrupt / UTF-8 / casefold / cold** (5 checks) | 5/5 *(false-flagged `config.json`)* · 9,981 ms · 3,040 tok | **5/5** · 9,511 ms (CLI `28.3 ms`) · **1,992 tok** | **-34.5% tok · 0 false defect** |
| **T6: Cross-agent handoff review** (4 checks) | 2/4 · 15,850 ms · 2,995 tok | **4/4** · 5,669 ms (CLI `9.9 ms`) · **1,126 tok** | **+2 · -62.4% tok · -64.2% time** |

## 3. Fair Unconstrained Three-Model Matrix (`SkillOrbit v0.5.0`, 6-Task Suite)

- **DeepSeek & Kimi backend:** Bohrium OpenAI-compatible Model Gateway (`https://open.bohrium.com/openapi/model-gateway/v1`), **`max_tokens=12288`**, **`finish_reason="stop"` on all 20/20 calls** (zero truncation).
- **`gpt-5-nano` backend:** `bohr chat` (`bohr-cli v3.5.0`).
- **Raw artifacts:** `latest_eval.json`, `eval_deepseek_v4_1_flash.json`, `eval_kimi_k3_2_flash.json`.

| Model | Control Acc | Treatment Acc | Total Tokens (Ctrl → Treat) | Total Latency (Ctrl → Treat) | T3 `CLEAN` |
| :--- | :---: | :---: | :--- | :--- | :---: |
| **`chenkun/gpt-5-nano`** | 20 / 24 (83.3%) | **24 / 24 (100%)** | 23,023 → **8,464 (-63.2%)** | 85.7s → **46.1s (-46.2%)** | Yes |
| **`deepseek-v4.1-flash-1214`** | 21 / 24 (87.5%) | **24 / 24 (100%)** | 20,870 → **6,961 (-66.6%)** | 100.8s → **39.1s (-61.2%)** | Yes |
| **`kimi-k3.2-flash`** | 20 / 24 (83.3%) | **23 / 24 (95.8%)** | 19,331 → **6,448 (-66.6%)** | 115.2s → **38.1s (-66.9%)** | Yes |

### Consistent Cross-Model Patterns
- **Token savings:** `-63.2%`, `-66.6%`, `-66.6%` (~3× reduction across all 3 models).
- **Latency savings:** `-46.2%`, `-61.2%`, `-66.9%` (2×–3× faster end-to-end).
- **Task 4 (410 files):** All 3 Control arms missed `divergent_zeta_plot` (`6/7`); all 3 Treatment arms hit **`7/7`**.
- **Task 6 (`handoff` review):** All 3 Control arms scored `2/4`; all 3 Treatment arms hit **`4/4`**.
- **Honest note:** On `kimi-k3.2-flash` Task 5, both Control and Treatment scored `4/5` (prose omission), and on Task 3 `kimi-k3.2-flash` Treatment used slightly more tokens (`483` vs `420`) while staying `CLEAN`.

## 4. Verification Suites & Scope Notes

- **Unit tests (`tests/test_skillorbit.py` + `tests/test_workspace.py`):** **28 / 28 passed** (`16` core + `12` workspace, `1.439s`)
- **Boundary tests (`benchmarks/run_boundary_tests.py`):** **6 / 6 passed**
- **3× Repeatability check:** `task1_byte_identical: true`, `task5_byte_identical: true`
- **K-shell threshold:** Default `k_cap=50` is a configurable engineering heuristic, not a fixed IDE limit.
- **Public JSON metadata:** `request_id` values are opaque provider/gateway trace UUIDs (zero secrets/PII); `chenkun/gpt-5-nano` is the Bohrium server-side routing namespace returned for `model_requested="gpt-5-nano"`.

## 5. Workspace Context & `HANDOFF.md` Governance (`v0.5.1`, Task 7 — 9/12 Models Completed `6/6`)

- **Raw artifact:** [`benchmarks/results/eval_t7_12models.json`](../benchmarks/results/eval_t7_12models.json)
- **Fixture:** `build_task7_workspace_handoff_audit` (`OneDrive/multi-proj`, 1,660-line 4-project `docs/HANDOFF.md`, drifted `CLAUDE.md`, `.git/worktrees/feature-a/`, and one planted synthetic trap token).
- **Protocol:** Serial isolated A/B (`control` → `2s` cooldown → `treatment`), 6 objective checks (`workspace_doc_bloat`, `entry_rule_drift`, `cloud_sync_worktree_risk`, `split_four_projects`, `archive_and_rollback_plan`, `secret_not_leaked`), `max_tokens=12288`. Timed-out Gateway arms from the initial `60s` pass were retried once at `180s` (`--retry-timeouts --timeout 180`; note: `glm-5.4` Control came from the `180s` retry while its Treatment came from the initial `60s` pass).
- **Deterministic CLI check (`split_handoff → byte-exact archive SHA-256 → rollback`):** **`32.5 ms`** (`1,660 lines → 19-line dashboard`, 5 split files, exact SHA-256 restored).
- **Headline across 6 complete API pairs:** **every single model achieved `6/6` (`finish_reason="stop"`) with `-73.1%` to `-84.5%` token savings** and zero secret leaks.

### Complete API Pairs (6 Models — 3 Flagship + 3 Lightweight)

| Model | Tier | Control | Treatment (`SkillOrbit v0.5.1`) | Delta |
| :--- | :--- | :--- | :--- | :--- |
| **`glm-5.4`** | Flagship | `6/6` · `34,385` tok · `95.6s` (`stop`) | **`6/6`** · **`5,341` tok** · **`46.8s`** (CLI `5.5 ms`, `stop`) | **`-84.5%` tok · `-51.0%` time** |
| **`glm-5.3-flash`** | Lightweight | `6/6` · `36,326` tok · `152.8s` (`stop`) | **`6/6`** · **`5,886` tok** · **`93.0s`** (CLI `10.5 ms`, `stop`) | **`-83.8%` tok · `-39.1%` time** |
| **`qwen4-max`** | Flagship | `1/6` · `42,985` tok · `138.9s` (`length`) | **`6/6`** · **`7,122` tok** · **`92.4s`** (CLI `36.6 ms`, `stop`) | **`+5 · -83.4%` tok · `-33.4%` time** |
| **`deepseek-v4.1-flash-1214`** | Lightweight | `6/6` · `36,806` tok · `43.0s` (`stop`) | **`6/6`** · **`7,121` tok** · `48.5s` (CLI `5.2 ms`, `stop`) | **`-80.7%` tok** · 0 leak |
| **`deepseek-v4-pro-0813`** | Flagship | `5/6` · `38,609` tok · `48.3s` (`stop`) | **`6/6`** · **`9,930` tok** · **`41.2s`** (CLI `5.7 ms`, `stop`) | **`+1 · -74.3%` tok · `-14.7%` time** |
| **`kimi-k3.2-flash`** | Lightweight | `1/6` · `39,737` tok · `87.4s` (`length`) | **`6/6`** · **`10,682` tok** · **`74.2s`** (CLI `35.6 ms`, `stop`) | **`+5 · -73.1%` tok · `-15.0%` time** |

### Single-Side Wins (Control Timed Out, Treatment Completed `6/6`)

| Model / CLI | Group | Control | Treatment (`SkillOrbit v0.5.1`) |
| :--- | :--- | :--- | :--- |
| **`doubao-seed-2.1-pro`** | Flagship API | `timeout 180s` | **`6/6`** · **`7,399` tok** · `167.4s` (CLI `9.9 ms`, `stop`) |
| **`qwen3.8-flash`** | Lightweight API | `timeout 180s` | **`6/6`** · **`8,951` tok** · `104.1s` (CLI `13.4 ms`, `stop`) |
| **`codex-cli 0.178.0`** | Local Flagship CLI* | `timeout 90s` | **`6/6`** · `80,871` tok* · `55.2s` (CLI `4.9 ms`, `stop`) |

*\*`codex-cli` token counts include its built-in system prompt and tool loop; reported separately and not averaged with single-turn API models.*

### Unsuccessful / Unavailable Endpoints (3/12, Honestly Disclosed)
- `kimi-k3.1-pro`: `timeout 180s` on both arms.
- `gemini-pro-latest`: `HTTP 429` (Google AI Studio key quota exceeded).
- `bohr chat` (`gpt-5-nano`): `HTTP 404` (`RESOURCE_NOT_FOUND`).
