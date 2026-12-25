# Known Issues & Scope Boundaries

1. **Top-level `overflow` field in compact JSON:** In `skill_manager/reporters.py`, `compact_audit_payload()` emits `"overflow": N` at top level instead of inside `"issues"`. On `gpt-5-nano` (Tasks 1 & 4), this caused the model to omit mentioning overflow in its summary prose even though the count was accurate in JSON. Planned fix for `v0.3.1`: mirror `k_shell_overflow` inside `"issues"` when `overflow > 0`.
2. **Single-model billing limit in current account:** Only `chenkun/gpt-5-nano` succeeded on this Bohrium account; `deepseek-v3.2`, `litellm/deepseek-v3.2`, and `gemini-2.5-flash` returned `balance: 0.00 CNY / sufficient: false`.
3. **Read-only on private IDE state:** `skill-manager` reads `plugins.<name>.enabled` from `~/.gemini/config/config.json` (read-only allowlist) but intentionally does **not** mutate private IDE state.
4. **Windows `cmd.exe` newline quirk in eval harness:** `benchmarks/eval_runner.py` flattens newlines before invoking `cmd /c bohr chat` to avoid truncation.
5. **YAML frontmatter parser scope:** Lightweight stdlib-only parser handles single-line, quoted, and folded (`>-`/`|`) scalars; deeply nested YAML objects are not fully parsed.
6. **Divergent duplicates require human review:** `dedupe --apply` never auto-deletes same-name skills with differing `SKILL.md` SHA-256 hashes.
