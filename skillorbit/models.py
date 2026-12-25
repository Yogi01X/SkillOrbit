"""Data models for skill-manager."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SkillRecord:
    source: str
    name: str
    dir_name: str
    path: str
    sha256: str
    description: str = ""
    frontmatter_ok: bool = True
    has_name: bool = True
    has_description: bool = True
    frontmatter_error: str = ""
    is_library: bool = False
    is_router: bool = False
    plugin_disabled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class McpRecord:
    host: str
    source: str
    name: str
    command: str = ""
    args: list[str] = field(default_factory=list)
    url: str = ""
    disabled: bool = False
    redacted_keys: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RuleRecord:
    source: str
    file: str
    path: str
    chars: int
    bytes: int
    always_on: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PluginSummary:
    name: str
    disabled: bool
    skills_count: int
    always_on_rules_count: int
    always_on_rules_chars: int
    mcp_servers: list[str] = field(default_factory=list)
    shell: str = "L"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PlanAction:
    action: str
    shell_transition: str
    target: str
    reason: str
    command_hint: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuditReport:
    version: str
    home: str
    k_cap: int
    shells: dict[str, Any]
    skills: list[dict[str, Any]]
    library_skills: list[dict[str, Any]]
    plugins: list[dict[str, Any]]
    mcps: list[dict[str, Any]]
    rules: list[dict[str, Any]]
    issues: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
