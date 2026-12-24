# Known Issues & Scope Boundaries

1. **Synthetic benchmark scale:** `benchmarks/eval_runner.py` currently tests 69-file synthetic fixtures with `chenkun/gpt-5-nano`. On this small fixture, both Control and Treatment reached `8/8` defect detection; the measured advantage is **token (-75.8%) and latency (-68.0%) reduction** plus deterministic rollback safety.
2. **Task 3 prompt overhead:** In `task3_clean_baseline`, Treatment used more `prompt_tokens` (`191`) than Control (`134`) because of the JSON wrapper, though total tokens still dropped `2,088 → 714` (`-65.8%`).
3. **Read-only on private IDE state:** `skill-manager` intentionally does **not** mutate Antigravity `config.json`, plugin enable/disable flags, or third-party plugin directories. It only emits `disable-to-m-shell` recommendations.
4. **Windows `cmd.exe` newline quirk in eval harness:** `benchmarks/eval_runner.py` flattens newlines before passing prompts through `cmd /c bohr chat` to prevent truncation.
5. **YAML frontmatter parser scope:** `skill_manager/scanner.py` uses a lightweight stdlib-only parser covering single-line, quoted, and folded (`>-`/`|`) scalars; deeply nested YAML objects inside frontmatter are not fully parsed.
6. **Divergent duplicates require human review:** `dedupe --apply` never auto-deletes same-name skills with differing `SKILL.md` SHA-256 hashes.
