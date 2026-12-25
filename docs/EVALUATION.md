# Evaluation Report (`v0.3.0`, Gate 2 SOP)

- **Tool:** `skill-manager` `v0.3.0`
- **Model:** `chenkun/gpt-5-nano` (via `bohr chat --output json`; note: other models tested in this account returned insufficient balance)
- **Protocol:** Serial isolated A/B (`control` → `2s` cooldown → `treatment` with `--format json --compact` in separate temp dirs)
- **Raw Artifact (with sanitized `prompt_preview` & `response_excerpt`):** [`benchmarks/results/latest_eval.json`](../benchmarks/results/latest_eval.json)

## 1. Control vs. Treatment Comparison

| Task | Metric | Control (No Tool) | Treatment (`skill-manager --compact`) | Delta |
| :--- | :--- | ---: | ---: | ---: |
| **Task 1: Conflict Audit** (69 files, 8 checks) | Score | 8 / 8 | 7 / 8* | -1 (prose omission; see note) |
| | Wall Time | 28,461.4 ms | 12,584.0 ms (CLI: 55.9 ms) | **-55.8%** |
| | Prompt / Completion / Total | 1,087 / 6,386 / **7,473** | 473 / 2,825 / **3,298** | **-55.9% total** |
| | Compact JSON Bytes | — | 1,348 bytes | — |
| | Request ID | `497ae576-d6ae-4410-b54b-82a59bb54ad1` | `c977d975-73bc-41e2-9c07-5214a1494e6b` | — |
| **Task 2: Pack & Rollback** (6 `lab-*` skills) | Pack / Rollback Duration | — | 202.3 ms | Deterministic |
| | Slots Saved / Broken Refs | — | 5 / 0 | — |
| | Exact SHA-256 Match After Rollback | — | `true` | — |
| **Task 3: Clean Baseline** (8 valid skills) | Clean Confirmed (0 FP) | `false` (hedged) | **`true` (`"CLEAN"`)** | Resolved |
| | Wall Time | 7,027.9 ms | 4,500.7 ms (CLI: 8.3 ms) | **-35.9%** |
| | Prompt / Completion / Total | 141 / 1,151 / **1,292** | **80** / 395 / **475** | **-63.2% total (-43.3% prompt)** |
| | Compact JSON Bytes | — | 125 bytes | — |
| | Request ID | `eee936a0-fd8c-4523-a41f-5c4e6a65b97d` | `a7e6c174-0c25-4530-a5bf-f52b0dc9a527` | — |
| **Task 4: Scale 400+ Audit** (410 files, 7 checks) | Score | 5 / 7 (missed `zeta-plot`, **leaked secret**) | **6 / 7*** (caught `zeta-plot`, **0 leak**) | **+1 & 0 secret leak** |
| | Wall Time | 18,419.1 ms | 9,330.9 ms (CLI: 351.3 ms) | **-49.3%** |
| | Prompt / Completion / Total | 1,624 / 4,999 / **6,623** | **407** / 1,573 / **1,980** | **-70.1% total (-74.9% prompt)** |
| | Compact JSON Bytes | — | 1,103 bytes | — |
| | Request ID | `58bc9235-ff5d-4f79-b534-6a05d83c084c` | `b89fe0aa-7c91-46dd-819e-eded99b3048d` | — |

*\*Why `k_shell_overflow` scored `false` in Treatment prose on Tasks 1 & 4: `compact_audit_payload()` placed `"overflow": 13` / `"overflow": 353` at top-level rather than inside `"issues"`. `gpt-5-nano` summarized only keys inside `"issues"`. Moving `k_shell_overflow` into `issues` is the #1 high-leverage fix for `v0.3.1`.*

## 2. Standalone Boundary Tests (`benchmarks/run_boundary_tests.py`)

6 / 6 passed outside the A/B model harness.

## 3. Unit Tests (`tests/test_skill_manager.py`)

8 / 8 passed in `0.384s` (includes `config.json` `enabled: false` plugin handling and `--compact` JSON verification).
