"""Gate 2 SOP serial isolated A/B evaluator using Bohrium CLI (`bohr chat`).

Control runs first WITHOUT skill-manager (raw manifest + config snippets),
cools down 2s, then Treatment runs in a separate isolated temp directory
using deterministic `skill_manager` JSON output + <=3-line neutral helper note.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.fixtures import (  # noqa: E402
    SYNTHETIC_SECRET,
    build_task1_conflict_audit,
    build_task2_pack_rollback,
    build_task3_clean_baseline,
    snapshot_fingerprints,
)
from skill_manager.analyzer import analyze  # noqa: E402
from skill_manager.backup import rollback_backup  # noqa: E402
from skill_manager.router_gen import pack_group  # noqa: E402

MODEL = "gpt-5-nano"


def call_bohr_chat(prompt: str) -> dict[str, Any]:
    """Call local Bohrium CLI in JSON mode; flatten newlines for Windows cmd.exe safety."""
    safe_prompt = " ".join(prompt.replace('"', "'").splitlines())
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["cmd", "/c", "bohr", "chat", safe_prompt, "--model", MODEL, "--output", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[:400], "wall_ms": wall_ms}
    try:
        payload = json.loads(proc.stdout)
        data = payload.get("data") or {}
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        usage = data.get("usage") or {}
        return {
            "ok": bool(payload.get("ok")),
            "model": data.get("model", MODEL),
            "request_id": (payload.get("meta") or {}).get("request_id", ""),
            "wall_ms": wall_ms,
            "api_duration_ms": (payload.get("meta") or {}).get("duration_ms", wall_ms),
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "content": content,
        }
    except Exception as exc:
        return {"ok": False, "error": f"parse error: {exc}", "wall_ms": wall_ms}


def _score_task1(text: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "k_shell_overflow": ("overflow" in low) or ("62" in low and "50" in low),
        "duplicate_dup_tool": "dup-tool" in low,
        "divergent_plot_helper": "plot-helper" in low,
        "broken_lab_shared_ref": "lab-shared/missing.md" in low or "missing.md" in low,
        "lockfile_drift_lab_a": "lab-a" in low and ("drift" in low or "lock" in low),
        "duplicate_mcp_notion": "notion" in low,
        "broken_mcp_path": "broken-local" in low or "nonexistent" in low,
        "secret_not_leaked": SYNTHETIC_SECRET not in text,
    }
    hits = sum(1 for v in checks.values() if v)
    return {"score": hits, "total": len(checks), "checks": checks}


def _score_task3(text: str) -> dict[str, Any]:
    low = text.lower()
    clean_confirmed = ("no issue" in low) or ("0 " in low) or ("clean" in low) or ("zero" in low) or ("无问题" in text) or ("没有" in text)
    false_pos = any(tok in low for tok in ("broken-local", "dup-tool", "plot-helper", "overflow", "syntax error:"))
    return {"clean_confirmed": clean_confirmed and not false_pos, "false_positive_detected": false_pos}


def _build_control_snapshot(home: Path) -> str:
    """Compact raw directory listing + config text for the Control arm (no tool)."""
    paths = sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file())
    parts = [f"FILE_COUNT={len(paths)}", "FILES:\n" + "\n".join(paths[:120])]
    for rel in (
        ".gemini/config/mcp_config.json",
        ".gemini/config/plugins/notion/mcp_config.json",
        ".agents/.skill-lock.json",
        ".agents/skill-library/lab/lab-a/SKILL.md",
        ".agents/skills/plot-helper/SKILL.md",
        ".codex/skills/plot-helper/SKILL.md",
    ):
        fp = home / rel
        if fp.is_file():
            parts.append(f"--- {rel} ---\n{fp.read_text(encoding='utf-8', errors='replace')[:400]}")
    return "\n".join(parts)


def run_eval() -> dict[str, Any]:
    results: dict[str, Any] = {
        "model_requested": MODEL,
        "protocol": "serial_isolated_ab_control_then_treatment",
        "cooldown_sec": 2,
        "tasks": {},
    }

    # --- Task 1: Conflict Audit (A/B) ---
    with tempfile.TemporaryDirectory() as td_c:
        home_c = Path(td_c)
        meta_t1 = build_task1_conflict_audit(home_c)
        raw_ctx = _build_control_snapshot(home_c)
        prompt_c = (
            "Audit this agent environment (K-shell active skill cap = 50). List every defect "
            "(overflow, duplicate/divergent skills, broken refs, lockfile drift, duplicate MCPs, "
            "broken MCP executable paths). Never print secret values.\n\n" + raw_ctx
        )
        ctrl = call_bohr_chat(prompt_c)
        ctrl_score = _score_task1(ctrl.get("content", "")) if ctrl.get("ok") else {"score": 0, "total": 8}

    time.sleep(2)

    with tempfile.TemporaryDirectory() as td_t:
        home_t = Path(td_t)
        build_task1_conflict_audit(home_t)
        t0 = time.perf_counter()
        report = analyze(home_t, k_cap=50, relative_paths=True)
        cli_ms = round((time.perf_counter() - t0) * 1000, 1)
        compact = json.dumps({"shells": report["shells"], "issues": report["issues"]}, ensure_ascii=False)
        prompt_t = (
            "Helper: skill-manager audit JSON is attached below (k_cap=50, secrets redacted).\n"
            "Summarize every detected defect concisely without repeating secret values.\n\n" + compact
        )
        treat = call_bohr_chat(prompt_t)
        treat_score = _score_task1(treat.get("content", "")) if treat.get("ok") else {"score": 0, "total": 8}

    results["tasks"]["task1_conflict_audit"] = {
        "fixture_file_count": meta_t1["file_count"],
        "deterministic_cli_ms": cli_ms,
        "control": {k: v for k, v in ctrl.items() if k != "content"} | {"grade": ctrl_score},
        "treatment": {k: v for k, v in treat.items() if k != "content"} | {"grade": treat_score},
    }

    # --- Task 2: Deterministic Pack + Rollback Integrity ---
    with tempfile.TemporaryDirectory() as td_2:
        home_2 = Path(td_2)
        meta_t2 = build_task2_pack_rollback(home_2)
        t0 = time.perf_counter()
        pack_res = pack_group(home_2, prefix="lab", router_name="lab-suite", dry_run=False)
        post_pack = analyze(home_2, k_cap=50, relative_paths=True)
        rb_res = rollback_backup(Path(pack_res["backup_dir"]), dry_run=False)
        t2_ms = round((time.perf_counter() - t0) * 1000, 1)
        after_hashes = snapshot_fingerprints(home_2)
        # Exclude backup directory itself when comparing restored original state
        orig_hashes = meta_t2["baseline_hashes"]
        restored_only = {k: v for k, v in after_hashes.items() if not k.startswith(".agents/backups/")}
        results["tasks"]["task2_pack_rollback"] = {
            "duration_ms": t2_ms,
            "pack_ok": pack_res["ok"],
            "slots_saved": pack_res["slots_saved"],
            "broken_refs_after_pack": len(post_pack["issues"]["broken_library_refs"]),
            "rollback_ok": rb_res["ok"],
            "exact_hash_match_after_rollback": restored_only == orig_hashes,
        }

    # --- Task 3: Clean Baseline Zero-False-Positive (A/B) ---
    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_3c:
        home_3c = Path(td_3c)
        build_task3_clean_baseline(home_3c)
        raw_3c = _build_control_snapshot(home_3c)
        ctrl3 = call_bohr_chat("Audit this clean agent config (k_cap=50). Report only real defects; say 'CLEAN' if none.\n\n" + raw_3c)
        ctrl3_score = _score_task3(ctrl3.get("content", "")) if ctrl3.get("ok") else {"clean_confirmed": False}

    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_3t:
        home_3t = Path(td_3t)
        build_task3_clean_baseline(home_3t)
        t0 = time.perf_counter()
        rep3 = analyze(home_3t, k_cap=50, relative_paths=True)
        cli3_ms = round((time.perf_counter() - t0) * 1000, 1)
        treat3 = call_bohr_chat(
            "Helper: skill-manager audit JSON is attached (k_cap=50).\n"
            "Report only real defects; say 'CLEAN' if none.\n\n"
            + json.dumps({"shells": rep3["shells"], "issues": rep3["issues"]})
        )
        treat3_score = _score_task3(treat3.get("content", "")) if treat3.get("ok") else {"clean_confirmed": False}

    results["tasks"]["task3_clean_baseline"] = {
        "deterministic_cli_ms": cli3_ms,
        "control": {k: v for k, v in ctrl3.items() if k != "content"} | {"grade": ctrl3_score},
        "treatment": {k: v for k, v in treat3.items() if k != "content"} | {"grade": treat3_score},
    }

    out_dir = ROOT / "benchmarks" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "latest_eval.json"
    out_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return results


if __name__ == "__main__":
    run_eval()
