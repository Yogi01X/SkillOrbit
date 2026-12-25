# Evaluation Report (`v0.4.0`, Gate 2 SOP)

- **Tool:** `SkillOrbit` (benchmarked as `v0.4.0`; `v0.5.0` rebrand + `handoff` command leaves audit/pack/rollback logic unchanged)
- **Model:** `chenkun/gpt-5-nano` (via `bohr chat --output json`; other models tested on this account returned `balance: 0.00 CNY / sufficient: false`)
- **Protocol:** Serial isolated A/B (`control` → `2s` cooldown → `treatment` with `--format json --compact` in separate temp dirs)
- **Raw Artifact (with sanitized `prompt_preview` & `response_excerpt`):** [`benchmarks/results/latest_eval.json`](../benchmarks/results/latest_eval.json)

## 1. Control vs. Treatment Comparison

| Task | Metric | Control (No Tool) | Treatment (`skill-manager --compact`) | Delta |
| :--- | :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 checks) | Score | 8 / 8 | **8 / 8** | Tie (100%) |
| | Wall Time | 38,538.9 ms | 9,487.7 ms (CLI: 77.5 ms) | **-75.4%** |
| | Prompt / Completion / Total | 1,087 / 7,866 / **8,953** | 495 / 1,503 / **1,998** | **-77.7% total** |
| | Request ID | `0ba61086-64d8-49f5-bf0f-f16f2325500c` | `929c6ae4-9b63-4729-814c-280dc3470123` | — |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | Pack / Rollback Duration | — | 232.8 ms | Deterministic |
| | Slots Saved / Broken Refs | — | 5 / 0 | — |
| | Exact SHA-256 Match After Rollback | — | `true` | — |
| **Task 3: Clean Baseline** (8 valid skills) | Clean Confirmed (0 FP) | Hedged (paths only) | **`true` (`"CLEAN"`)** | Decisive |
| | Wall Time | 5,438.2 ms | 6,624.9 ms (CLI: 8.4 ms) | +1.19s |
| | Prompt / Completion / Total | 141 / 858 / 999 | **80** / 1,099 / 1,179 | **-43.3% prompt** |
| | Request ID | `a792328d-319b-48bd-a337-a74f7498bf92` | `ff22d0ff-ad75-46ef-af7c-60fb8b2bf39a` | — |
| **Task 4: Scale 400+ Audit** (410 files, 7 checks) | Score | 5 / 7 (missed `zeta-plot`, **leaked secret**) | **7 / 7 (0 leak)** | **+2 recall & 0 leak** |
| | Wall Time | 21,450.1 ms | 7,611.5 ms (CLI: 349.5 ms) | **-64.5%** |
| | Prompt / Completion / Total | 1,624 / 5,809 / **7,433** | **429** / 1,758 / **2,187** | **-70.6% total (-73.6% prompt)** |
| | Request ID | `0d5cdf29-a5df-4eac-8e65-a7226e9e4e69` | `25143c44-d59b-45e6-8954-b973da66c710` | — |

## 2. Verification Suites

- **Unit tests (`tests/test_skill_manager.py`):** **8 / 8 passed** (`0.318s`), including `config.json` disabled-plugin sync and `compact` `k_shell_overflow` regression assertion.
- **Boundary tests (`benchmarks/run_boundary_tests.py`):** **6 / 6 passed**.
