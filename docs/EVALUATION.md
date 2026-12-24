# Evaluation Report (Gate 2 SOP)

- **Tool:** `skill-manager` `v0.2.0`
- **Model:** `chenkun/gpt-5-nano` (via `bohr chat --output json`)
- **Protocol:** Serial isolated A/B (`control` → `2s` cooldown → `treatment` in separate temp dirs)
- **Raw Artifact:** [`benchmarks/results/latest_eval.json`](../benchmarks/results/latest_eval.json)

## 1. Control vs. Treatment Comparison

| Task | Metric | Control (No Tool) | Treatment (`skill-manager`) | Delta |
| :--- | :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 traps) | Score | 8 / 8 | 8 / 8 | 0 |
| | Wall Time | 29,176.2 ms | 9,341.5 ms (CLI: 57.8 ms) | **-68.0%** |
| | Prompt / Completion / Total Tokens | 1,084 / 7,836 / **8,920** | 606 / 1,550 / **2,156** | **-75.8% total** |
| | Request ID | `7683afc0-4ebd-43c4-aa61-365172cd098e` | `dbdae7ea-f412-4a0f-a24c-152ed6734f02` | — |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | Pack / Rollback Duration | — | 290.9 ms | Deterministic |
| | K-Shell Slots Saved | — | 5 (6 → 1 router) | — |
| | Broken Refs After Pack | — | 0 | — |
| | Exact SHA-256 Match After Rollback | — | `true` | — |
| **Task 3: Clean Baseline** (8 valid skills) | Clean Confirmed (0 FP) | `true` | `true` | 0 FP |
| | Wall Time | 8,822.0 ms | 5,237.6 ms (CLI: 10.0 ms) | **-40.6%** |
| | Prompt / Completion / Total Tokens | 134 / 1,954 / **2,088** | 191 / 523 / **714** | **-65.8% total** |
| | Request ID | `e2b8a0c3-86d1-40bb-945d-f2b82bd54f65` | `b0cd52b8-2dae-475a-8373-ccfc059321dc` | — |

*(Full raw response metadata is stored verbatim in `benchmarks/results/latest_eval.json`.)*

## 2. Standalone Boundary Tests (`benchmarks/run_boundary_tests.py`)

6 / 6 passed outside the A/B model harness:
1. `missing_home_dir` — graceful empty report
2. `corrupted_json_and_toml` — explicit `syntax_errors` for both JSON and TOML
3. `invalid_utf8_skill_md` — explicit UTF-8 error reported, no crash
4. `pack_missing_prefix` — returns `ok: false` with clear message
5. `dedupe_protects_divergent` — refuses to delete differing-content duplicate
6. `rollback_rejects_tampered_sha256` — aborts restore on checksum mismatch

## 3. Unit Tests (`tests/test_skill_manager.py`)

6 / 6 passed in `0.373s`.
