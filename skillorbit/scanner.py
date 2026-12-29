"""Read-only, privacy-safe scanner for AI agent skills, rules, plugins, and MCPs."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from .models import McpRecord, PluginSummary, RuleRecord, SkillRecord

SENSITIVE_KEY_RE = re.compile(r"(api[_-]?key|token|secret|cookie|auth|password|credential)", re.I)


def real_path(path: Path) -> Path:
    """Resolve symlinks/junctions safely across Windows, macOS, and Linux."""
    return Path(os.path.realpath(path))


def format_path(path: Path, home: Path, relative_paths: bool = False) -> str:
    if not relative_paths:
        return str(path)
    try:
        return real_path(path).relative_to(real_path(home)).as_posix()
    except ValueError:
        return str(path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_frontmatter(text: str) -> tuple[bool, dict[str, str], str]:
    """Minimal YAML frontmatter parser using only Python stdlib."""
    if not text.startswith("---"):
        return False, {}, "missing leading ---"
    m = re.match(r"^---\s*\r?\n(.*?)\r?\n---(?:\s*\r?\n|$)", text, re.S)
    if not m:
        return False, {}, "unclosed YAML frontmatter"
    body = m.group(1)
    data: dict[str, str] = {}
    current_key: str | None = None
    for raw_line in body.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        if raw_line[0] in (" ", "\t") and current_key is not None:
            data[current_key] = (data[current_key] + " " + raw_line.strip()).strip()
            continue
        if ":" not in raw_line:
            return False, data, f"invalid frontmatter line: {raw_line[:60]}"
        k, v = raw_line.split(":", 1)
        current_key = k.strip()
        val = v.strip().strip('"').strip("'")
        if val in (">-", "|", ">", "|-"):
            val = ""
        data[current_key] = val
    return True, data, ""


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except Exception as exc:
        return None, str(exc)


def _extract_mcp_record(host: str, source: str, name: str, raw: dict[str, Any], disabled: bool = False) -> McpRecord:
    redacted: list[str] = []
    for k in raw:
        if SENSITIVE_KEY_RE.search(k):
            redacted.append(k)
    env = raw.get("env")
    if isinstance(env, dict):
        for ek in env:
            if SENSITIVE_KEY_RE.search(ek):
                redacted.append(f"env.{ek}")
    headers = raw.get("headers")
    if isinstance(headers, dict):
        for hk in headers:
            if SENSITIVE_KEY_RE.search(hk):
                redacted.append(f"headers.{hk}")

    raw_args = raw.get("args")
    args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []
    cmd = str(raw.get("command") or "")
    url = str(raw.get("url") or "")
    if "?" in url and SENSITIVE_KEY_RE.search(url.split("?", 1)[1]):
        url = url.split("?", 1)[0] + "?<redacted>"

    return McpRecord(
        host=host,
        source=source,
        name=name,
        command=cmd,
        args=args,
        url=url,
        disabled=disabled,
        redacted_keys=sorted(set(redacted)),
    )


def _scan_skill_md(
    md: Path,
    home: Path,
    source: str,
    relative_paths: bool = False,
    is_library: bool = False,
    plugin_disabled: bool = False,
) -> SkillRecord:
    try:
        text = md.read_text(encoding="utf-8")
        fm_ok, fm, fm_err = parse_frontmatter(text)
    except UnicodeDecodeError:
        text = ""
        fm_ok, fm, fm_err = False, {}, "UTF-8 decode failed"
    except OSError as exc:
        text = ""
        fm_ok, fm, fm_err = False, {}, f"read failed: {exc}"
    name = fm.get("name") or md.parent.name
    desc = fm.get("description") or ""
    is_router = (not is_library) and ("skill-library/" in text or "skill-library\\" in text)
    return SkillRecord(
        source=source,
        name=name,
        dir_name=md.parent.name,
        path=format_path(md, home, relative_paths=relative_paths),
        sha256=sha256_file(md) if md.is_file() else "",
        description=desc,
        frontmatter_ok=fm_ok,
        has_name=bool(fm.get("name")),
        has_description=bool(desc),
        frontmatter_error=fm_err,
        is_library=is_library,
        is_router=is_router,
        plugin_disabled=plugin_disabled,
    )


def scan_home(home: Path, relative_paths: bool = False) -> dict[str, Any]:
    """Scan standard shared, Codex, Claude, and Antigravity directories under home."""
    resolved_home = real_path(home)
    skills: list[SkillRecord] = []
    library_skills: list[SkillRecord] = []
    plugins: list[PluginSummary] = []
    mcps: list[McpRecord] = []
    rules: list[RuleRecord] = []
    syntax_errors: list[dict[str, str]] = []
    lockfile_entries: list[str] = []

    seen_real_skills: set[str] = set()
    direct_roots = [
        ("agents", resolved_home / ".agents" / "skills"),
        ("codex", resolved_home / ".codex" / "skills"),
        ("claude", resolved_home / ".claude" / "skills"),
        ("gemini-cli", resolved_home / ".gemini" / "skills"),
        ("gemini-global", resolved_home / ".gemini" / "config" / "skills"),
    ]
    for source, root in direct_roots:
        if not root.is_dir():
            continue
        for md in sorted(root.rglob("SKILL.md")):
            if source == "codex" and ".system" in md.parts:
                continue
            rp = str(real_path(md))
            # Avoid double-counting identical symlinked SKILL.md pointing to the same file
            if rp in seen_real_skills:
                continue
            seen_real_skills.add(rp)
            skills.append(_scan_skill_md(md, resolved_home, source=source, relative_paths=relative_paths))

    lib_root = resolved_home / ".agents" / "skill-library"
    if lib_root.is_dir():
        for md in sorted(lib_root.rglob("SKILL.md")):
            library_skills.append(
                _scan_skill_md(md, resolved_home, source="skill-library", relative_paths=relative_paths, is_library=True)
            )

    gem_mcp = resolved_home / ".gemini" / "config" / "mcp_config.json"
    if gem_mcp.is_file():
        data, err = _read_json(gem_mcp)
        if err:
            syntax_errors.append({"path": format_path(gem_mcp, resolved_home, relative_paths), "format": "json", "error": err})
        elif isinstance(data, dict):
            for name, cfg in (data.get("mcpServers") or {}).items():
                if isinstance(cfg, dict):
                    mcps.append(_extract_mcp_record("antigravity", "global", name, cfg, disabled=False))

    # Allowlist plugin enabled/disabled flags from Antigravity UI config.json
    cfg_disabled: set[str] = set()
    gem_cfg = resolved_home / ".gemini" / "config" / "config.json"
    if gem_cfg.is_file():
        cdata, cerr = _read_json(gem_cfg)
        if cerr:
            syntax_errors.append({"path": format_path(gem_cfg, resolved_home, relative_paths), "format": "json", "error": cerr})
        elif isinstance(cdata, dict) and isinstance(cdata.get("plugins"), dict):
            for pname, pentry in cdata["plugins"].items():
                if isinstance(pentry, dict) and pentry.get("enabled") is False:
                    cfg_disabled.add(str(pname))

    plugins_dir = resolved_home / ".gemini" / "config" / "plugins"
    if plugins_dir.is_dir():
        for p in sorted(plugins_dir.iterdir()):
            if not p.is_dir():
                continue
            disabled = p.name in cfg_disabled
            pj = p / "plugin.json"
            if pj.is_file():
                pdata, perr = _read_json(pj)
                if perr:
                    syntax_errors.append({"path": format_path(pj, resolved_home, relative_paths), "format": "json", "error": perr})
                elif isinstance(pdata, dict) and pdata.get("disabled") is True:
                    disabled = True

            p_skills = 0
            sd = p / "skills"
            if sd.is_dir():
                for md in sorted(sd.rglob("SKILL.md")):
                    p_skills += 1
                    skills.append(
                        _scan_skill_md(
                            md,
                            resolved_home,
                            source=f"plugin:{p.name}",
                            relative_paths=relative_paths,
                            plugin_disabled=disabled,
                        )
                    )

            p_always_count = 0
            p_always_chars = 0
            rd = p / "rules"
            if rd.is_dir():
                for rf in sorted(rd.glob("*.md")):
                    try:
                        text = rf.read_text(encoding="utf-8")
                    except (UnicodeDecodeError, OSError):
                        continue
                    fm_ok, fm, _ = parse_frontmatter(text)
                    always_on = rf.name.lower() == "agents.md" or (fm_ok and fm.get("trigger") == "always_on")
                    if not disabled:
                        rules.append(
                            RuleRecord(
                                source=f"plugin:{p.name}",
                                file=rf.name,
                                path=format_path(rf, resolved_home, relative_paths),
                                chars=len(text),
                                bytes=len(text.encode("utf-8")),
                                always_on=always_on,
                            )
                        )
                    if always_on:
                        p_always_count += 1
                        p_always_chars += len(text)

            p_mcps: list[str] = []
            mc = p / "mcp_config.json"
            if mc.is_file():
                mdata, merr = _read_json(mc)
                if merr:
                    syntax_errors.append({"path": format_path(mc, resolved_home, relative_paths), "format": "json", "error": merr})
                elif isinstance(mdata, dict):
                    for name, cfg in (mdata.get("mcpServers") or {}).items():
                        if isinstance(cfg, dict):
                            p_mcps.append(name)
                            mcps.append(
                                _extract_mcp_record("antigravity", f"plugin:{p.name}", name, cfg, disabled=disabled)
                            )

            if disabled:
                shell = "M"
            elif p_skills >= 10 or p_always_chars >= 5000:
                shell = "M-candidate"
            else:
                shell = "L"

            plugins.append(
                PluginSummary(
                    name=p.name,
                    disabled=disabled,
                    skills_count=p_skills,
                    always_on_rules_count=p_always_count,
                    always_on_rules_chars=p_always_chars,
                    mcp_servers=sorted(p_mcps),
                    shell=shell,
                )
            )

    codex_cfg = resolved_home / ".codex" / "config.toml"
    if codex_cfg.is_file():
        try:
            tdata = tomllib.loads(codex_cfg.read_text(encoding="utf-8"))
            for name, cfg in (tdata.get("mcp_servers") or {}).items():
                if isinstance(cfg, dict):
                    mcps.append(_extract_mcp_record("codex", "config.toml", name, cfg, disabled=False))
        except Exception as exc:
            syntax_errors.append({"path": format_path(codex_cfg, resolved_home, relative_paths), "format": "toml", "error": str(exc)})

    codex_agents = resolved_home / ".codex" / "AGENTS.md"
    if codex_agents.is_file():
        try:
            text = codex_agents.read_text(encoding="utf-8")
            rules.append(
                RuleRecord(
                    source="codex",
                    file="AGENTS.md",
                    path=format_path(codex_agents, resolved_home, relative_paths),
                    chars=len(text),
                    bytes=len(text.encode("utf-8")),
                    always_on=True,
                )
            )
        except (UnicodeDecodeError, OSError):
            pass

    lockfile = resolved_home / ".agents" / ".skill-lock.json"
    if lockfile.is_file():
        ldata, lerr = _read_json(lockfile)
        if lerr:
            syntax_errors.append({"path": format_path(lockfile, resolved_home, relative_paths), "format": "json", "error": lerr})
        elif isinstance(ldata, dict):
            lockfile_entries = sorted((ldata.get("skills") or {}).keys())

    return {
        "home": "." if relative_paths else str(resolved_home),
        "skills": skills,
        "library_skills": library_skills,
        "plugins": plugins,
        "mcps": mcps,
        "rules": rules,
        "syntax_errors": syntax_errors,
        "lockfile_entries": lockfile_entries,
    }
