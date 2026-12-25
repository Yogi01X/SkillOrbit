# Known Issues & Scope Boundaries

1. **Single-model billing limit in current account:** Only `chenkun/gpt-5-nano` succeeded on this Bohrium account; `deepseek-v3.2`, `litellm/deepseek-v3.2`, and `gemini-2.5-flash` returned `balance: 0.00 CNY / sufficient: false`.
2. **Task 3 completion variance:** On the tiny 8-file clean baseline, Treatment reduced `prompt_tokens` by 43.3% (`80` vs `141`) and returned a clean `"CLEAN"` answer, though `completion_tokens` (`1,099` vs `858`) was slightly higher in this single run.
3. **Read-only on private IDE state:** `skill-manager` reads `plugins.<name>.enabled` from `~/.gemini/config/config.json` (read-only allowlist) but intentionally does **not** mutate private IDE state.
4. **Windows `cmd.exe` newline quirk in eval harness:** `benchmarks/eval_runner.py` flattens newlines before invoking `cmd /c bohr chat` to avoid truncation.
5. **YAML frontmatter parser scope:** Lightweight stdlib-only parser handles single-line, quoted, and folded (`>-`/`|`) scalars; deeply nested YAML objects are not fully parsed.
6. **Divergent duplicates require human review:** `dedupe --apply` never auto-deletes same-name skills with differing `SKILL.md` SHA-256 hashes.
