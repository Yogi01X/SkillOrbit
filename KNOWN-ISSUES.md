# Known Issues & Scope Boundaries

1. **Multi-model backend split:** `bohr chat` (`bohr-cli v3.5.0`) supports `chenkun/gpt-5-nano`, while `deepseek-v4.1-flash-1214` and `kimi-k3.2-flash` ran via the Bohrium OpenAI-compatible Model Gateway (`max_tokens=12288`, `finish_reason="stop"` on all 20/20 calls).
2. **Task 3 variance on tiny clean fixtures:** Across the 3-model matrix (`benchmarks/results/*.json`), all Treatment arms returned `CLEAN`: `gpt-5-nano` lowered tokens (`987` vs `1,560`, `-36.7%`) but took longer (`13.1s` vs `6.6s`); `kimi-k3.2-flash` used slightly more tokens (`483` vs `420`) and time (`3.6s` vs `3.4s`).
3. **Read-only on private IDE state:** `SkillOrbit` reads `plugins.<name>.enabled` from `~/.gemini/config/config.json` (read-only allowlist) and intentionally does **not** mutate private IDE state.
4. **Windows `cmd.exe` newline quirk in eval harness:** `benchmarks/eval_runner.py` flattens newlines before invoking `cmd /c bohr chat` to avoid truncation.
5. **YAML frontmatter parser scope:** Lightweight stdlib-only parser handles single-line, quoted, and folded (`>-`/`|`) scalars; deeply nested YAML objects are not fully parsed.
6. **Divergent duplicates & post-op edits require human review:** `dedupe --apply` compares full directory contents (files, symlinks, subdirs) and never auto-deletes divergent copies; `pack` refuses pre-existing Warm library targets or routers; `rollback` refuses to overwrite post-operation user modifications or out-of-bounds paths.
7. **K-shell capacity heuristic (`k_cap=50`):** `k_cap` defaults to `50` as a configurable engineering heuristic to flag catalog bloat, not a hard constant of any specific IDE or model.
8. **Public benchmark JSON metadata (`request_id` & model namespace):** `benchmarks/results/*.json` retains opaque provider/gateway `request_id` UUIDs for audit traceability (zero secrets or PII). `chenkun/gpt-5-nano` is the server-side routing namespace returned by Bohrium when `model_requested` is `gpt-5-nano`.
