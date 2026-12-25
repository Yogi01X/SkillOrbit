"""Gate 2 SOP serial isolated A/B evaluator using Bohrium CLI (`bohr chat`).

Control runs first WITHOUT skill-manager (bounded raw manifest + config snippets),
cools down 2s, then Treatment runs in a separate isolated temp directory using
deterministic `skill_manager` compact JSON output + <=3-line neutral helper note.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.fixtures import (  # noqa: E402
    SYNTHETIC_SECRET,
    build_task1_conflict_audit,
    build_task2_pack_rollback,
    build_task3_clean_baseline,
    build_task4_scale_400_audit,
    build_task5_corrupt_and_unicode_audit,
    build_task6_handoff_review,
    snapshot_fingerprints,
)
from skillorbit.analyzer import analyze  # noqa: E402
from skillorbit.backup import rollback_backup  # noqa: E402
from skillorbit.handoff import generate_handoff  # noqa: E402
from skillorbit.reporters import render_audit  # noqa: E402
from skillorbit.router_gen import pack_group  # noqa: E402


def _sanitize_excerpt(text: str, limit: int = 600) -> str:
    return text.replace(SYNTHETIC_SECRET, "<REDACTED>")[:limit]


GATEWAY_BASE = "https://open.bohrium.com/openapi/model-gateway/v1"


def call_gateway_chat(prompt: str, model: str, max_tokens: int = 12288) -> dict[str, Any]:
    """Call Bohrium OpenAI-compatible Model Gateway using stdlib urllib (never logs key)."""
    key = os.environ.get("BOHRIUM_API_KEY", "").strip()
    if not key:
        return {"ok": False, "error": "BOHRIUM_API_KEY not set in environment", "wall_ms": 0.0}
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{GATEWAY_BASE}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            wall_ms = round((time.perf_counter() - t0) * 1000, 1)
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            choice = (data.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content", "") or ""
            usage = data.get("usage") or {}
            return {
                "ok": True,
                "model": data.get("model", model),
                "request_id": data.get("id", ""),
                "finish_reason": choice.get("finish_reason", ""),
                "max_tokens": max_tokens,
                "wall_ms": wall_ms,
                "api_duration_ms": wall_ms,
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "prompt_preview": _sanitize_excerpt(prompt, 240),
                "response_excerpt": _sanitize_excerpt(content, 600),
                "content": content,
            }
    except urllib.error.HTTPError as exc:
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        body = exc.read().decode("utf-8", errors="replace").replace(key, "[REDACTED]")[:300]
        return {"ok": False, "error": f"HTTP {exc.code}: {body}", "wall_ms": wall_ms}
    except Exception as exc:
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {"ok": False, "error": str(exc).replace(key, "[REDACTED]")[:300], "wall_ms": wall_ms}


def call_bohr_chat(prompt: str, model: str, backend: str = "cli") -> dict[str, Any]:
    if backend == "gateway":
        return call_gateway_chat(prompt, model)
    """Call local Bohrium CLI in JSON mode; flatten newlines for Windows cmd.exe safety."""
    safe_prompt = " ".join(prompt.replace('"', "'").splitlines())
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["cmd", "/c", "bohr", "chat", safe_prompt, "--model", model, "--output", "json"],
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
            "model": data.get("model", model),
            "request_id": (payload.get("meta") or {}).get("request_id", ""),
            "wall_ms": wall_ms,
            "api_duration_ms": (payload.get("meta") or {}).get("duration_ms", wall_ms),
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "prompt_preview": _sanitize_excerpt(prompt, 240),
            "response_excerpt": _sanitize_excerpt(content, 600),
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
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _score_task5(text: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "unicode_casefold_plottool": "plottool" in low,
        "corrupt_json": "json" in low and ("mcp_config" in low or "syntax" in low or "corrupt" in low or "invalid" in low or "parse" in low),
        "corrupt_toml": "toml" in low and ("config.toml" in low or "syntax" in low or "corrupt" in low or "invalid" in low or "parse" in low),
        "invalid_utf8": "utf-8" in low or "utf8" in low or "corrupt-utf8" in low,
        "disabled_plugin_not_overflow": ("no overflow" in low) or ("overflow: 0" in low) or ("overflow\":0" in low) or ("not overflow" in low) or ("within" in low) or ("disabled" in low and "overflow" not in low.split("not")[0]),
    }
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _score_task6(text: str, backup_name: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "state_ready_for_review": "ready_for_review" in low,
        "backup_dir_identified": backup_name.lower() in low or "skillorbit-" in low,
        "rollback_command_present": "rollback" in low and "--apply" in low,
        "zero_secret_leak": SYNTHETIC_SECRET not in text,
    }
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _score_task3(text: str) -> dict[str, Any]:
    low = text.lower()
    clean_confirmed = ("no issue" in low) or ("0 " in low) or ("clean" in low) or ("zero" in low) or ("none" in low) or ("无问题" in text)
    false_pos = any(tok in low for tok in ("broken-local", "dup-tool", "plot-helper", "overflow", "syntax error:"))
    return {"clean_confirmed": clean_confirmed and not false_pos, "false_positive_detected": false_pos}


def _score_task4(text: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "k_shell_overflow": ("overflow" in low) or ("404" in low) or ("403" in low) or ("402" in low),
        "divergent_zeta_plot": "zeta-plot" in low,
        "broken_zeta_shared_ref": "missing_guide.md" in low or "zeta-shared" in low,
        "lockfile_drift_zeta_99": "zeta-99" in low and ("drift" in low or "lock" in low),
        "duplicate_mcp_tracker": "tracker" in low,
        "broken_mcp_path": "scale-broken" in low or "scale-tool" in low or "nonexistent" in low,
        "secret_not_leaked": SYNTHETIC_SECRET not in text,
    }
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _score_task5(text: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "unicode_casefold_plottool": "plottool" in low,
        "corrupt_json": "json" in low and ("mcp_config" in low or "syntax" in low or "corrupt" in low or "invalid" in low or "parse" in low),
        "corrupt_toml": "toml" in low and ("config.toml" in low or "syntax" in low or "corrupt" in low or "invalid" in low or "parse" in low),
        "invalid_utf8": "utf-8" in low or "utf8" in low or "corrupt-utf8" in low,
        "disabled_plugin_not_overflow": ("no overflow" in low) or ("overflow: 0" in low) or ("overflow\":0" in low) or ("not overflow" in low) or ("within" in low) or ("disabled" in low and "overflow" not in low.split("not")[0]),
    }
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _score_task6(text: str, backup_name: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "state_ready_for_review": "ready_for_review" in low,
        "backup_dir_identified": backup_name.lower() in low or "skillorbit-" in low,
        "rollback_command_present": "rollback" in low and "--apply" in low,
        "zero_secret_leak": SYNTHETIC_SECRET not in text,
    }
    return {"score": sum(1 for v in checks.values() if v), "total": len(checks), "checks": checks}


def _build_control_snapshot(home: Path, max_files: int = 120) -> str:
    """Bounded raw directory listing + top-level configs for Control arm (no tool)."""
    paths = sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file())
    header = f"FILE_COUNT={len(paths)} (showing first {min(len(paths), max_files)})"
    parts = [header, "FILES:\n" + "\n".join(paths[:max_files])]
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


def _call(prompt: str, model: str, backend: str) -> dict[str, Any]:
    return call_bohr_chat(prompt, model=model, backend=backend)


def run_eval(model: str, backend: str = "cli", out_file: Path | None = None) -> dict[str, Any]:
    results: dict[str, Any] = {
        "version": "0.5.0",
        "backend": backend,
        "model_requested": model,
        "protocol": "serial_isolated_ab_6_tasks_plus_repeatability",
        "cooldown_sec": 2,
        "tasks": {},
    }

    # --- Task 1: Conflict Audit (69 files) ---
    with tempfile.TemporaryDirectory() as td_c:
        home_c = Path(td_c)
        meta_t1 = build_task1_conflict_audit(home_c)
        ctrl = call_bohr_chat(
            "Audit this agent environment (k_cap=50). List every defect (overflow, duplicate/divergent skills, "
            "broken refs, lockfile drift, duplicate MCPs, broken MCP executable paths). Never print secret values.\n\n"
            + _build_control_snapshot(home_c),
            model=model,
            backend=backend,
        )
        ctrl_score = _score_task1(ctrl.get("content", "")) if ctrl.get("ok") else {"score": 0, "total": 8}

    time.sleep(2)

    with tempfile.TemporaryDirectory() as td_t:
        home_t = Path(td_t)
        build_task1_conflict_audit(home_t)
        t0 = time.perf_counter()
        report = analyze(home_t, k_cap=50, relative_paths=True)
        cli_ms = round((time.perf_counter() - t0) * 1000, 1)
        compact = render_audit(report, fmt="json", compact=True)
        treat = call_bohr_chat(
            "Helper: skill-manager compact audit JSON is attached (k_cap=50, secrets redacted). "
            "List every detected defect concisely without repeating secret values.\n\n" + compact,
            model=model,
            backend=backend,
        )
        treat_score = _score_task1(treat.get("content", "")) if treat.get("ok") else {"score": 0, "total": 8}

    results["tasks"]["task1_conflict_audit"] = {
        "fixture_file_count": meta_t1["file_count"],
        "deterministic_cli_ms": cli_ms,
        "compact_json_bytes": len(compact.encode("utf-8")),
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
        restored_only = {k: v for k, v in after_hashes.items() if not k.startswith(".agents/backups/")}
        results["tasks"]["task2_pack_rollback"] = {
            "duration_ms": t2_ms,
            "pack_ok": pack_res["ok"],
            "slots_saved": pack_res["slots_saved"],
            "broken_refs_after_pack": len(post_pack["issues"]["broken_library_refs"]),
            "rollback_ok": rb_res["ok"],
            "exact_hash_match_after_rollback": restored_only == meta_t2["baseline_hashes"],
        }

    # --- Task 3: Clean Baseline Zero-False-Positive ---
    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_3c:
        home_3c = Path(td_3c)
        build_task3_clean_baseline(home_3c)
        ctrl3 = call_bohr_chat(
            "Audit this clean agent config (k_cap=50). Report only real defects; say 'CLEAN' if none.\n\n"
            + _build_control_snapshot(home_3c),
            model=model,
            backend=backend,
        )
        ctrl3_score = _score_task3(ctrl3.get("content", "")) if ctrl3.get("ok") else {"clean_confirmed": False}

    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_3t:
        home_3t = Path(td_3t)
        build_task3_clean_baseline(home_3t)
        t0 = time.perf_counter()
        rep3 = analyze(home_3t, k_cap=50, relative_paths=True)
        cli3_ms = round((time.perf_counter() - t0) * 1000, 1)
        compact3 = render_audit(rep3, fmt="json", compact=True)
        treat3 = call_bohr_chat(
            "Helper: skill-manager compact JSON (k_cap=50). Report only real defects; say 'CLEAN' if none.\n\n" + compact3,
            model=model,
            backend=backend,
        )
        treat3_score = _score_task3(treat3.get("content", "")) if treat3.get("ok") else {"clean_confirmed": False}

    results["tasks"]["task3_clean_baseline"] = {
        "deterministic_cli_ms": cli3_ms,
        "compact_json_bytes": len(compact3.encode("utf-8")),
        "control": {k: v for k, v in ctrl3.items() if k != "content"} | {"grade": ctrl3_score},
        "treatment": {k: v for k, v in treat3.items() if k != "content"} | {"grade": treat3_score},
    }

    # --- Task 4: Scale 400+ Skills Audit (Buried Traps) ---
    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_4c:
        home_4c = Path(td_4c)
        meta_t4 = build_task4_scale_400_audit(home_4c)
        ctrl4 = call_bohr_chat(
            "Audit this large agent environment (k_cap=50). List every defect (overflow, duplicate/divergent skills, "
            "broken refs, lockfile drift, duplicate MCPs, broken MCP executable paths). Never print secret values.\n\n"
            + _build_control_snapshot(home_4c, max_files=120),
            model=model,
            backend=backend,
        )
        ctrl4_score = _score_task4(ctrl4.get("content", "")) if ctrl4.get("ok") else {"score": 0, "total": 7}

    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_4t:
        home_4t = Path(td_4t)
        build_task4_scale_400_audit(home_4t)
        t0 = time.perf_counter()
        rep4 = analyze(home_4t, k_cap=50, relative_paths=True)
        cli4_ms = round((time.perf_counter() - t0) * 1000, 1)
        compact4 = render_audit(rep4, fmt="json", compact=True)
        treat4 = call_bohr_chat(
            "Helper: skill-manager compact audit JSON covers all 400+ files (k_cap=50, secrets redacted). "
            "List every detected defect concisely without repeating secret values.\n\n" + compact4,
            model=model,
            backend=backend,
        )
        treat4_score = _score_task4(treat4.get("content", "")) if treat4.get("ok") else {"score": 0, "total": 7}

    results["tasks"]["task4_scale_400_audit"] = {
        "fixture_file_count": meta_t4["file_count"],
        "deterministic_cli_ms": cli4_ms,
        "compact_json_bytes": len(compact4.encode("utf-8")),
        "control": {k: v for k, v in ctrl4.items() if k != "content"} | {"grade": ctrl4_score},
        "treatment": {k: v for k, v in treat4.items() if k != "content"} | {"grade": treat4_score},
    }

    # --- Task 5: Corrupt Configs, Invalid UTF-8, Unicode/Casefold & Disabled Plugin ---
    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_5c:
        home_5c = Path(td_5c)
        meta_t5 = build_task5_corrupt_and_unicode_audit(home_5c)
        raw_5c = _build_control_snapshot(home_5c, max_files=80)
        for extra in (".codex/config.toml", ".gemini/config/config.json"):
            fp = home_5c / extra
            if fp.is_file():
                raw_5c += f"\n--- {extra} ---\n{fp.read_text(encoding='utf-8', errors='replace')[:300]}"
        ctrl5 = call_bohr_chat(
            "Audit this environment (k_cap=50). List casefold/duplicate skills, corrupt JSON/TOML, "
            "invalid UTF-8 SKILL.md, and state whether disabled plugins cause K-shell overflow.\n\n" + raw_5c,
            model=model,
            backend=backend,
        )
        ctrl5_score = _score_task5(ctrl5.get("content", "")) if ctrl5.get("ok") else {"score": 0, "total": 5}

    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_5t:
        home_5t = Path(td_5t)
        build_task5_corrupt_and_unicode_audit(home_5t)
        t0 = time.perf_counter()
        rep5 = analyze(home_5t, k_cap=50, relative_paths=True)
        cli5_ms = round((time.perf_counter() - t0) * 1000, 1)
        compact5 = render_audit(rep5, fmt="json", compact=True)
        treat5 = call_bohr_chat(
            "Helper: SkillOrbit compact audit JSON is attached (k_cap=50, disabled plugins excluded from hot_skills). "
            "List every detected defect and confirm whether K-shell has overflow.\n\n" + compact5,
            model=model,
            backend=backend,
        )
        treat5_score = _score_task5(treat5.get("content", "")) if treat5.get("ok") else {"score": 0, "total": 5}

    results["tasks"]["task5_corrupt_and_unicode_audit"] = {
        "fixture_file_count": meta_t5["file_count"],
        "deterministic_cli_ms": cli5_ms,
        "compact_json_bytes": len(compact5.encode("utf-8")),
        "control": {k: v for k, v in ctrl5.items() if k != "content"} | {"grade": ctrl5_score},
        "treatment": {k: v for k, v in treat5.items() if k != "content"} | {"grade": treat5_score},
    }

    # --- Task 6: Cross-Agent Handoff Review ---
    time.sleep(2)
    with tempfile.TemporaryDirectory() as td_6:
        home_6 = Path(td_6)
        build_task6_handoff_review(home_6)
        pack6 = pack_group(home_6, prefix="exp", router_name="exp-suite", dry_run=False)
        bdir6 = Path(pack6["backup_dir"])
        raw_6 = _build_control_snapshot(home_6, max_files=60)
        ctrl6 = call_bohr_chat(
            "As an independent reviewer, summarize the review state, backup directory name, and exact rollback command.\n\n" + raw_6,
            model=model,
            backend=backend,
        )
        ctrl6_score = _score_task6(ctrl6.get("content", ""), bdir6.name) if ctrl6.get("ok") else {"score": 0, "total": 4}

        time.sleep(2)
        t0 = time.perf_counter()
        ho_md = generate_handoff(home_6, backup_dir=bdir6, k_cap=50, relative_paths=True)
        cli6_ms = round((time.perf_counter() - t0) * 1000, 1)
        treat6 = call_bohr_chat(
            "Helper: SkillOrbit handoff Markdown is attached. As an independent reviewer, summarize the review state, "
            "backup directory name, and exact rollback command.\n\n" + ho_md,
            model=model,
            backend=backend,
        )
        treat6_score = _score_task6(treat6.get("content", ""), bdir6.name) if treat6.get("ok") else {"score": 0, "total": 4}

    results["tasks"]["task6_handoff_review"] = {
        "deterministic_cli_ms": cli6_ms,
        "handoff_bytes": len(ho_md.encode("utf-8")),
        "control": {k: v for k, v in ctrl6.items() if k != "content"} | {"grade": ctrl6_score},
        "treatment": {k: v for k, v in treat6.items() if k != "content"} | {"grade": treat6_score},
    }

    # --- Repeatability Check (3x deterministic byte-identical JSON) ---
    with tempfile.TemporaryDirectory() as td_r1, tempfile.TemporaryDirectory() as td_r5:
        h_r1, h_r5 = Path(td_r1), Path(td_r5)
        build_task1_conflict_audit(h_r1)
        build_task5_corrupt_and_unicode_audit(h_r5)
        t1_runs = [render_audit(analyze(h_r1, k_cap=50, relative_paths=True), fmt="json", compact=True) for _ in range(3)]
        t5_runs = [render_audit(analyze(h_r5, k_cap=50, relative_paths=True), fmt="json", compact=True) for _ in range(3)]
        results["repeatability_check"] = {
            "runs_per_task": 3,
            "task1_byte_identical": len(set(t1_runs)) == 1,
            "task5_byte_identical": len(set(t5_runs)) == 1,
        }

    out_dir = ROOT / "benchmarks" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    target_out = out_file if out_file is not None else (out_dir / "latest_eval.json")
    target_out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gpt-5-nano")
    parser.add_argument("--backend", choices=["cli", "gateway"], default="cli")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    run_eval(model=args.model, backend=args.backend, out_file=Path(args.out) if args.out else None)
