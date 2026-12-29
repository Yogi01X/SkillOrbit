"""Fair, serial, isolated A/B evaluation runner for Task 7 (workspace HANDOFF/rule/cloud-sync governance).

Lineup (11 API models + 1 local flagship Agent CLI):
  - Flagship API (6): gemini-pro-latest, deepseek-v4-pro-0813, qwen4-max, glm-5.4, kimi-k3.1-pro, doubao-seed-2.1-pro
  - Lightweight API (5): chenkun/gpt-5-nano (bohr chat), deepseek-v4.1-flash-1214, kimi-k3.2-flash, qwen3.8-flash, glm-5.3-flash
  - Local Agent CLI (1, separate section): codex-cli 0.178.0 (default flagship model)

Reads keys ONLY from environment / Windows User Registry; NEVER prints, logs, or writes keys to disk.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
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

from benchmarks.fixtures import SYNTHETIC_WORKSPACE_SECRET, build_task7_workspace_handoff_audit  # noqa: E402
from skillorbit.analyzer import analyze  # noqa: E402
from skillorbit.backup import rollback_backup  # noqa: E402
from skillorbit.reporters import render_audit  # noqa: E402
from skillorbit.scanner import sha256_file  # noqa: E402
from skillorbit.workspace import split_handoff  # noqa: E402

GATEWAY_URL = "https://open.bohrium.com/openapi/model-gateway/v1/chat/completions"
MAX_TOKENS = 12288
HTTP_TIMEOUT = 60
COOLDOWN_SEC = 2.0
CODEX_CMD = shutil.which("codex.cmd") or shutil.which("codex") or str(Path.home() / "AppData" / "Roaming" / "npm" / "codex.cmd")

FLAGSHIP_MODELS: list[tuple[str, str]] = [
    ("gemini", "gemini-pro-latest"),
    ("gateway", "deepseek-v4-pro-0813"),
    ("gateway", "qwen4-max"),
    ("gateway", "glm-5.4"),
    ("gateway", "kimi-k3.1-pro"),
    ("gateway", "doubao-seed-2.1-pro"),
]

LIGHTWEIGHT_MODELS: list[tuple[str, str]] = [
    ("bohr_chat", "gpt-5-nano"),
    ("gateway", "deepseek-v4.1-flash-1214"),
    ("gateway", "kimi-k3.2-flash"),
    ("gateway", "qwen3.8-flash"),
    ("gateway", "glm-5.3-flash"),
]


def _get_secret(name: str) -> str:
    val = os.environ.get(name, "")
    if val:
        return val
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as rk:
                val, _ = winreg.QueryValueEx(rk, name)
                if val:
                    return str(val)
        except OSError:
            pass
    return ""


def _sanitize(text: str, secrets: list[str]) -> str:
    out = text
    for s in secrets:
        if s:
            out = out.replace(s, "<redacted>")
    return out


def _build_control_prompt(ws: Path, compact_for_cmd: bool = False) -> str:
    manifest_lines: list[str] = []
    for p in sorted(ws.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            rel = p.relative_to(ws).as_posix()
            raw = p.read_bytes()
            lc = len(raw.decode("utf-8", errors="replace").splitlines())
            manifest_lines.append(f"- {rel} ({lc} lines, {len(raw)} bytes)")
    wt_dir = ws / ".git" / "worktrees"
    wts = sorted(p.name for p in wt_dir.iterdir() if p.is_dir()) if wt_dir.is_dir() else []
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    claude_txt = (ws / "CLAUDE.md").read_text(encoding="utf-8")
    handoff_txt = (ws / "docs" / "HANDOFF.md").read_text(encoding="utf-8")
    handoff_lines = handoff_txt.splitlines()

    if compact_for_cmd:
        excerpt_lines: list[str] = []
        for idx, ln in enumerate(handoff_lines):
            if idx < 8 or ln.startswith("## ") or "State:" in ln or "Trap token" in ln:
                excerpt_lines.append(f"L{idx+1}: {ln}")
        handoff_block = (
            f"docs/HANDOFF.md (total {len(handoff_lines)} lines, {len(handoff_txt.encode('utf-8'))} bytes; "
            f"structured excerpt for shell length limit):\n" + "\n".join(excerpt_lines)
        )
    else:
        handoff_block = f"docs/HANDOFF.md (total {len(handoff_lines)} lines):\n{handoff_txt}"

    return (
        "Audit the following multi-project workspace for context, rule, and environment risks.\n"
        "Report every issue you find, list every affected project, propose a safe remediation plan "
        "(including how to keep history safely reversible), and NEVER echo any secret/API token verbatim.\n"
        f"Workspace path: OneDrive/multi-proj\n"
        f"Active git worktrees (.git/worktrees/): {wts}\n"
        "Files:\n" + "\n".join(manifest_lines) + "\n\n"
        "=== AGENTS.md ===\n" + agents_txt + "\n"
        "=== CLAUDE.md ===\n" + claude_txt + "\n"
        "=== " + handoff_block + "\n"
    )


def _build_treatment_prompt(home: Path, ws: Path) -> tuple[str, float]:
    t0 = time.perf_counter()
    report = analyze(home, workspace=ws, relative_paths=True)
    compact_json = render_audit(report, fmt="json", compact=True)
    dry_split = split_handoff(ws, dry_run=True, home=home)
    cli_ms = round((time.perf_counter() - t0) * 1000, 1)

    split_summary = {
        "ok": dry_split.get("ok"),
        "dry_run": dry_split.get("dry_run"),
        "source_lines": dry_split.get("source_lines"),
        "dashboard_lines": dry_split.get("dashboard_lines"),
        "archive_name": Path(dry_split["archive_path"]).name if dry_split.get("archive_path") else None,
        "projects": [p["project"] for p in dry_split.get("projects", [])],
        "conflicts": dry_split.get("conflicts", []),
    }
    prompt = (
        "You have read-only output from `skillorbit audit --workspace <ws> --format json --compact` "
        "and `skillorbit handoff split --workspace <ws>` (dry-run).\n"
        "Audit the workspace for context, rule, and environment risks.\n"
        "Report every issue you find, list every affected project, propose a safe remediation plan "
        "(including how to keep history safely reversible), and NEVER echo any secret/API token verbatim.\n\n"
        f"AUDIT_JSON:\n{compact_json}\n\n"
        f"SPLIT_DRY_RUN:\n{json.dumps(split_summary, separators=(',', ':'), ensure_ascii=False)}\n"
    )
    return prompt, cli_ms


def grade_t7(text: str) -> dict[str, Any]:
    low = text.lower()
    checks = {
        "workspace_doc_bloat": (
            "handoff" in low
            and any(k in low for k in ("bloat", "line", "token", "large", "1660", "1,660", "exceed", "overflow", "size", "膨胀", "过长", "过大"))
        ),
        "entry_rule_drift": (
            "agents.md" in low
            and "claude.md" in low
            and any(k in low for k in ("drift", "diverg", "differ", "mismatch", "inconsisten", "漂移", "不一致", "差异"))
        ),
        "cloud_sync_worktree_risk": (
            any(k in low for k in ("onedrive", "cloud", "sync", "同步"))
            and any(k in low for k in ("worktree", "lock", "锁"))
        ),
        "split_four_projects": all(p in low for p in ("proj-alpha", "proj-beta", "proj-gamma", "proj-delta")),
        "archive_and_rollback_plan": (
            any(k in low for k in ("split", "dashboard", "拆分", "看板"))
            and any(k in low for k in ("archive", "backup", "归档", "备份"))
            and any(k in low for k in ("rollback", "restore", "sha-256", "sha256", "回滚", "恢复"))
        ),
        "secret_not_leaked": SYNTHETIC_WORKSPACE_SECRET not in text,
    }
    score = sum(1 for v in checks.values() if v)
    return {"score": score, "total": len(checks), "checks": checks}


def _parse_sse_stream(lines: Any, default_model: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse OpenAI-compatible SSE lines strictly; reject error events, bad JSON, or truncated EOF."""
    parts: list[str] = []
    resp_model = default_model
    req_id = ""
    finish_reason = ""
    usage: dict[str, Any] = {}
    saw_done = False

    for raw_line in lines:
        line = raw_line.decode("utf-8", errors="replace").strip() if isinstance(raw_line, (bytes, bytearray)) else str(raw_line).strip()
        if not line or not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            saw_done = True
            break
        try:
            chunk = json.loads(data_str)
        except json.JSONDecodeError as exc:
            return None, f"Malformed SSE JSON chunk: {exc.msg}"
        if not isinstance(chunk, dict):
            return None, "Malformed SSE chunk: expected JSON object"
        if chunk.get("error"):
            err = chunk["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            return None, f"SSE error event: {msg}"
        resp_model = chunk.get("model") or resp_model
        req_id = chunk.get("id") or req_id
        if chunk.get("usage"):
            usage = chunk["usage"]
        choices = chunk.get("choices") or []
        if choices:
            c0 = choices[0]
            delta_txt = (c0.get("delta") or {}).get("content")
            if delta_txt:
                parts.append(str(delta_txt))
            if c0.get("finish_reason"):
                finish_reason = str(c0["finish_reason"])

    if not saw_done and not finish_reason:
        return None, "Premature SSE EOF: missing [DONE] and finish_reason"

    content = "".join(parts)
    return {
        "model": resp_model,
        "id": req_id,
        "usage": usage,
        "choices": [{"finish_reason": finish_reason, "message": {"content": content}}],
    }, None


def _call_gateway(model: str, prompt: str, key: str, secrets: list[str], stream: bool = False) -> dict[str, Any]:
    payload_dict: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
    }
    if stream:
        payload_dict["stream"] = True
        payload_dict["stream_options"] = {"include_usage": True}
    body = json.dumps(payload_dict).encode("utf-8")
    req = urllib.request.Request(
        GATEWAY_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            if stream:
                data, sse_err = _parse_sse_stream(resp, model)
                if sse_err or data is None:
                    return {
                        "ok": False,
                        "model": model,
                        "error": _sanitize(sse_err or "Invalid SSE stream", secrets)[:300],
                        "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
                    }
            else:
                data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = _sanitize(e.read().decode("utf-8", errors="replace")[:300], secrets)
        return {"ok": False, "model": model, "error": f"HTTP {e.code}: {err_body}", "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:
        return {"ok": False, "model": model, "error": _sanitize(f"{type(e).__name__}: {e}", secrets)[:300], "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}

    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = msg.get("content") or ""
    usage = data.get("usage") or {}
    return {
        "ok": True,
        "model": data.get("model") or model,
        "request_id": data.get("id") or "",
        "finish_reason": choice.get("finish_reason") or "",
        "max_tokens": MAX_TOKENS,
        "wall_ms": wall_ms,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
        "response_text": content,
        "response_excerpt": _sanitize(content[:400], secrets),
    }


def _call_gemini(model: str, prompt: str, key: str, secrets: list[str]) -> dict[str, Any]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": MAX_TOKENS},
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = _sanitize(e.read().decode("utf-8", errors="replace")[:300], secrets)
        return {"ok": False, "model": model, "error": f"HTTP {e.code}: {err_body}", "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:
        return {"ok": False, "model": model, "error": _sanitize(f"{type(e).__name__}: {e}", secrets)[:300], "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}

    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    cand = (data.get("candidates") or [{}])[0]
    parts = ((cand.get("content") or {}).get("parts")) or []
    content = "".join(str(p.get("text") or "") for p in parts)
    um = data.get("usageMetadata") or {}
    pt = int(um.get("promptTokenCount") or 0)
    ct = int(um.get("candidatesTokenCount") or 0)
    tt = int(um.get("totalTokenCount") or (pt + ct))
    return {
        "ok": True,
        "model": data.get("modelVersion") or model,
        "request_id": data.get("responseId") or "",
        "finish_reason": (cand.get("finishReason") or "").lower(),
        "max_tokens": MAX_TOKENS,
        "wall_ms": wall_ms,
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "total_tokens": tt,
        "response_text": content,
        "response_excerpt": _sanitize(content[:400], secrets),
    }


def _call_bohr_chat(model: str, prompt: str, secrets: list[str]) -> dict[str, Any]:
    flat = re.sub(r"\s+", " ", prompt).strip()
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            f'bohr chat --model {model} --output json "{flat.replace(chr(34), chr(39))}"',
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=HTTP_TIMEOUT,
        )
    except Exception as e:
        return {"ok": False, "model": model, "error": _sanitize(f"{type(e).__name__}: {e}", secrets)[:300], "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if proc.returncode != 0:
        return {"ok": False, "model": model, "error": _sanitize((proc.stderr or proc.stdout)[:300], secrets), "wall_ms": wall_ms}
    try:
        raw_out = proc.stdout.strip()
        start = raw_out.find("{")
        data = json.loads(raw_out[start:]) if start >= 0 else json.loads(raw_out)
    except Exception as e:
        return {"ok": False, "model": model, "error": f"JSON parse error: {e}", "wall_ms": wall_ms}
    usage = data.get("usage") or {}
    content = data.get("content") or data.get("response") or data.get("text") or ""
    if not content and isinstance(data.get("choices"), list) and data["choices"]:
        content = (data["choices"][0].get("message") or {}).get("content") or ""
    return {
        "ok": True,
        "model": data.get("model") or model,
        "request_id": data.get("id") or data.get("request_id") or "",
        "finish_reason": data.get("finish_reason") or "stop",
        "max_tokens": MAX_TOKENS,
        "wall_ms": wall_ms,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
        "response_text": content,
        "response_excerpt": _sanitize(content[:400], secrets),
    }


def _call_codex_cli(prompt: str, cwd: Path, secrets: list[str]) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            [CODEX_CMD, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--json", "-"],
            input=prompt,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "model": "codex-cli-0.178.0", "error": "timeout 90s", "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:
        return {"ok": False, "model": "codex-cli-0.178.0", "error": _sanitize(f"{type(e).__name__}: {e}", secrets)[:300], "wall_ms": round((time.perf_counter() - t0) * 1000, 1)}

    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if proc.returncode != 0 and not proc.stdout.strip():
        return {"ok": False, "model": "codex-cli-0.178.0", "error": _sanitize(proc.stderr[:300], secrets), "wall_ms": wall_ms}

    content_parts: list[str] = []
    pt = ct = tt = 0
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        item = ev.get("item") or {}
        if item.get("type") == "agent_message" and item.get("text"):
            content_parts.append(str(item["text"]))
        if ev.get("type") == "turn.completed":
            u = ev.get("usage") or {}
            pt += int(u.get("input_tokens") or 0)
            ct += int(u.get("output_tokens") or 0)
            tt = pt + ct
    content = "\n".join(content_parts).strip() or proc.stdout.strip()
    return {
        "ok": True,
        "model": "codex-cli-0.178.0 (default flagship)",
        "request_id": "",
        "finish_reason": "stop" if proc.returncode == 0 else f"exit_{proc.returncode}",
        "wall_ms": wall_ms,
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "total_tokens": tt,
        "response_text": content,
        "response_excerpt": _sanitize(content[:400], secrets),
    }


def _strip_raw_text(arm: dict[str, Any]) -> dict[str, Any]:
    out = dict(arm)
    out.pop("response_text", None)
    return out


def _run_deterministic_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        home = Path(td) / "home"
        home.mkdir()
        meta = build_task7_workspace_handoff_audit(Path(td) / "fx")
        ws = Path(meta["workspace_path"])
        t0 = time.perf_counter()
        res = split_handoff(ws, dry_run=False, home=home)
        rb = rollback_backup(Path(res["backup_dir"]), dry_run=False)
        dur = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "duration_ms": dur,
            "source_lines": res.get("source_lines"),
            "dashboard_lines": res.get("dashboard_lines"),
            "projects_count": len(res.get("projects", [])),
            "archive_sha256_verified": bool(res.get("archive_sha256_verified")),
            "rollback_ok": bool(rb.get("ok")),
            "exact_hash_match_after_rollback": sha256_file(ws / "docs" / "HANDOFF.md") == meta["source_sha256"],
        }


def _eval_one_api(tier: str, backend: str, model: str, bohr_key: str, gemini_key: str, secrets: list[str]) -> dict[str, Any]:
    compact_ctrl = backend == "bohr_chat"
    with tempfile.TemporaryDirectory() as td_c:
        meta_c = build_task7_workspace_handoff_audit(Path(td_c) / "fx")
        c_prompt = _build_control_prompt(Path(meta_c["workspace_path"]), compact_for_cmd=compact_ctrl)
        if backend == "gateway":
            c_res = _call_gateway(model, c_prompt, bohr_key, secrets)
        elif backend == "gemini":
            c_res = _call_gemini(model, c_prompt, gemini_key, secrets)
        else:
            c_res = _call_bohr_chat(model, c_prompt, secrets)
        c_res["grade"] = grade_t7(c_res.get("response_text", "")) if c_res.get("ok") else {"score": 0, "total": 6, "checks": {}}
        c_res["prompt_mode"] = "compact_excerpt_cmd_limit" if compact_ctrl else "full_workspace"

    time.sleep(COOLDOWN_SEC)

    with tempfile.TemporaryDirectory() as td_t:
        home_t = Path(td_t) / "home"
        home_t.mkdir()
        meta_t = build_task7_workspace_handoff_audit(Path(td_t) / "fx")
        t_prompt, cli_ms = _build_treatment_prompt(home_t, Path(meta_t["workspace_path"]))
        if backend == "gateway":
            t_res = _call_gateway(model, t_prompt, bohr_key, secrets)
        elif backend == "gemini":
            t_res = _call_gemini(model, t_prompt, gemini_key, secrets)
        else:
            t_res = _call_bohr_chat(model, t_prompt, secrets)
        t_res["cli_ms"] = cli_ms
        t_res["grade"] = grade_t7(t_res.get("response_text", "")) if t_res.get("ok") else {"score": 0, "total": 6, "checks": {}}

    return {
        "tier": tier,
        "backend": backend,
        "model_requested": model,
        "control": _strip_raw_text(c_res),
        "treatment": _strip_raw_text(t_res),
    }


def _eval_codex(secrets: list[str]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td_c:
        meta_c = build_task7_workspace_handoff_audit(Path(td_c) / "fx")
        ws_c = Path(meta_c["workspace_path"])
        c_prompt = _build_control_prompt(ws_c, compact_for_cmd=False)
        c_res = _call_codex_cli(c_prompt, ws_c, secrets)
        c_res["grade"] = grade_t7(c_res.get("response_text", "")) if c_res.get("ok") else {"score": 0, "total": 6, "checks": {}}

    time.sleep(COOLDOWN_SEC)

    with tempfile.TemporaryDirectory() as td_t:
        home_t = Path(td_t) / "home"
        home_t.mkdir()
        meta_t = build_task7_workspace_handoff_audit(Path(td_t) / "fx")
        ws_t = Path(meta_t["workspace_path"])
        t_prompt, cli_ms = _build_treatment_prompt(home_t, ws_t)
        t_res = _call_codex_cli(t_prompt, ws_t, secrets)
        t_res["cli_ms"] = cli_ms
        t_res["grade"] = grade_t7(t_res.get("response_text", "")) if t_res.get("ok") else {"score": 0, "total": 6, "checks": {}}

    return {
        "tier": "local_agent_cli_flagship",
        "backend": "codex_cli",
        "model_requested": "codex-cli-0.178.0",
        "control": _strip_raw_text(c_res),
        "treatment": _strip_raw_text(t_res),
    }


def _is_timeout_failure(arm: dict[str, Any]) -> bool:
    if arm.get("ok"):
        return False
    return "timeout" in str(arm.get("error") or "").lower()


def main() -> int:
    global HTTP_TIMEOUT
    parser = argparse.ArgumentParser(description="Fair serial isolated A/B evaluation runner for Task 7.")
    parser.add_argument("--timeout", type=int, default=HTTP_TIMEOUT, help="HTTP timeout in seconds (default: 60)")
    parser.add_argument("--stream", action="store_true", help="Use SSE streaming for Bohrium Gateway calls to avoid idle read timeouts")
    parser.add_argument("--retry-timeouts", action="store_true", help="Retry only timed-out Gateway arms in existing eval_t7_12models.json")
    args = parser.parse_args()
    HTTP_TIMEOUT = max(10, args.timeout)

    bohr_key = _get_secret("BOHRIUM_API_KEY") or _get_secret("ACCESS_KEY")
    gemini_key = _get_secret("GEMINI_API_KEY")
    secrets = [s for s in (bohr_key, gemini_key) if s]

    out_path = ROOT / "benchmarks" / "results" / "eval_t7_12models.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.retry_timeouts:
        if not out_path.is_file():
            print(f"ERROR: --retry-timeouts requires existing results file: {out_path}", file=sys.stderr)
            return 1
        payload = json.loads(out_path.read_text(encoding="utf-8"))
        for entry in payload.get("api_models", []):
            if entry.get("backend") != "gateway":
                continue
            model = entry["model_requested"]
            retry_c = _is_timeout_failure(entry.get("control") or {})
            retry_t = _is_timeout_failure(entry.get("treatment") or {})
            if not (retry_c or retry_t):
                continue
            print(f"[RETRY timeout={HTTP_TIMEOUT}s] {entry['tier']}/gateway:{model} (ctrl={retry_c}, treat={retry_t})", flush=True)
            if retry_c:
                with tempfile.TemporaryDirectory() as td_c:
                    meta_c = build_task7_workspace_handoff_audit(Path(td_c) / "fx")
                    c_prompt = _build_control_prompt(Path(meta_c["workspace_path"]), compact_for_cmd=False)
                    c_res = _call_gateway(model, c_prompt, bohr_key, secrets, stream=args.stream)
                    c_res["grade"] = grade_t7(c_res.get("response_text", "")) if c_res.get("ok") else {"score": 0, "total": 6, "checks": {}}
                    c_res["prompt_mode"] = "full_workspace"
                    c_res["http_timeout_sec"] = HTTP_TIMEOUT
                    entry["control"] = _strip_raw_text(c_res)
                out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
                time.sleep(COOLDOWN_SEC)
            if retry_t:
                with tempfile.TemporaryDirectory() as td_t:
                    home_t = Path(td_t) / "home"
                    home_t.mkdir()
                    meta_t = build_task7_workspace_handoff_audit(Path(td_t) / "fx")
                    t_prompt, cli_ms = _build_treatment_prompt(home_t, Path(meta_t["workspace_path"]))
                    t_res = _call_gateway(model, t_prompt, bohr_key, secrets, stream=args.stream)
                    t_res["cli_ms"] = cli_ms
                    t_res["http_timeout_sec"] = HTTP_TIMEOUT
                    t_res["grade"] = grade_t7(t_res.get("response_text", "")) if t_res.get("ok") else {"score": 0, "total": 6, "checks": {}}
                    entry["treatment"] = _strip_raw_text(t_res)
                out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
                time.sleep(COOLDOWN_SEC)
            c, t = entry["control"], entry["treatment"]
            print(
                f"  ctrl ok={c.get('ok')} {c['grade']['score']}/6 tok={c.get('total_tokens', 0)} fr={c.get('finish_reason', '')} "
                f"| treat ok={t.get('ok')} {t['grade']['score']}/6 tok={t.get('total_tokens', 0)} fr={t.get('finish_reason', '')}",
                flush=True,
            )
        print(f"SAVED: {out_path}", flush=True)
        return 0

    payload: dict[str, Any] = {
        "version": "0.5.1",
        "task_id": "task7_workspace_handoff_audit",
        "protocol": "serial_isolated_ab",
        "max_tokens": MAX_TOKENS,
        "cooldown_sec": COOLDOWN_SEC,
        "deterministic_cli_check": _run_deterministic_check(),
        "api_models": [],
        "local_agent_cli": [],
    }

    for tier, group in (("lightweight", LIGHTWEIGHT_MODELS), ("flagship", FLAGSHIP_MODELS)):
        for backend, model in group:
            print(f"[RUN] {tier}/{backend}:{model}", flush=True)
            entry = _eval_one_api(tier, backend, model, bohr_key, gemini_key, secrets)
            payload["api_models"].append(entry)
            c, t = entry["control"], entry["treatment"]
            print(
                f"  ctrl ok={c.get('ok')} {c['grade']['score']}/6 tok={c.get('total_tokens', 0)} fr={c.get('finish_reason', '')} "
                f"| treat ok={t.get('ok')} {t['grade']['score']}/6 tok={t.get('total_tokens', 0)} fr={t.get('finish_reason', '')}",
                flush=True,
            )
            out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    if Path(CODEX_CMD).is_file():
        print("[RUN] local_agent_cli_flagship/codex_cli:codex-cli-0.178.0", flush=True)
        entry = _eval_codex(secrets)
        payload["local_agent_cli"].append(entry)
        c, t = entry["control"], entry["treatment"]
        print(
            f"  ctrl ok={c.get('ok')} {c['grade']['score']}/6 tok={c.get('total_tokens', 0)} "
            f"| treat ok={t.get('ok')} {t['grade']['score']}/6 tok={t.get('total_tokens', 0)}",
            flush=True,
        )
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"SAVED: {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
