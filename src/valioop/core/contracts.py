"""Data contracts for the ValiOOP ecosystem.

Every Phase tool communicates with the rest of the world through the frozen
dataclasses defined here. These types are intentionally dependency-free and
immutable so they can be shared, cached, and serialized safely.

Backwards compatibility of these contracts is governed by the versioning rule
described in README.md: additive changes are minor releases; any change that
breaks an existing field is a major release.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any, Protocol, runtime_checkable

__all__ = [
    "ConfigResult",
    "DataResult",
    "Finding",
    "Phase",
    "PipelineResult",
    "ScaffoldResult",
    "Severity",
    "Status",
    "ToolAdapter",
    "ToolResult",
]


class Status(str, Enum):
    """Terminal outcome of a tool or pipeline run."""

    OK = "ok"
    WARN = "warn"
    ERROR = "error"
    SKIPPED = "skipped"
    FATAL = "fatal"


class Phase(str, Enum):
    """The lifecycle phase a tool belongs to."""

    ONE = "one"
    TWO = "two"
    THREE = "three"
    MAIN = "main"


class Severity(str, Enum):
    """Severity of an individual :class:`Finding`."""

    INFO = "info"
    WARN = "warn"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Finding:
    """A single observation emitted by a tool."""

    severity: Severity
    message: str
    source: str | None = None
    line: int | None = None
    rule: str | None = None


@dataclass(frozen=True, slots=True)
class DataResult:
    """Result payload for data-producing tools (Phase ONE)."""

    records: tuple[dict[str, Any], ...] = ()
    schema: dict[str, Any] = field(default_factory=dict)
    source: str | None = None
    row_count: int = 0
    format: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ConfigResult:
    """Result payload for configuration-validating tools (Phase TWO)."""

    valid: bool
    findings: tuple[Finding, ...] = ()
    snapshot: dict[str, Any] = field(default_factory=dict)
    source: str | None = None


@dataclass(frozen=True, slots=True)
class ScaffoldResult:
    """Result payload for scaffolding tools (Phase THREE)."""

    files_created: tuple[str, ...] = ()
    hooks_installed: tuple[str, ...] = ()
    findings: tuple[Finding, ...] = ()
    template_used: str | None = None


@dataclass(frozen=True, slots=True)
class ToolResult:
    """The canonical result of running a single tool."""

    tool: str
    phase: Phase
    status: Status
    version: str = "0.0.0"
    ran_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    duration_ms: float = 0.0
    payload: DataResult | ConfigResult | ScaffoldResult | dict[str, Any] | None = None
    findings: tuple[Finding, ...] = ()
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """True when the tool completed without error or fatal status."""
        return self.status in (Status.OK, Status.WARN, Status.SKIPPED)

    @property
    def has_errors(self) -> bool:
        """True when the run failed or produced any error-severity finding."""
        return self.status in (Status.ERROR, Status.FATAL) or self.error_count > 0

    @property
    def error_count(self) -> int:
        """Number of error-severity findings."""
        return sum(1 for f in self.findings if f.severity is Severity.ERROR)

    @property
    def warn_count(self) -> int:
        """Number of warn-severity findings."""
        return sum(1 for f in self.findings if f.severity is Severity.WARN)

    def findings_by_severity(self) -> dict[Severity, tuple[Finding, ...]]:
        """Group this tool's findings by severity."""
        grouped: dict[Severity, list[Finding]] = defaultdict(list)
        for finding in self.findings:
            grouped[finding.severity].append(finding)
        return {sev: tuple(grouped[sev]) for sev in Severity if sev in grouped}


@dataclass(frozen=True, slots=True)
class PipelineResult:
    """Aggregate result of running several tools as a pipeline."""

    project_name: str
    ran_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    duration_ms: float = 0.0
    results: tuple[ToolResult, ...] = ()
    overall: Status = Status.OK

    @property
    def by_phase(self) -> dict[Phase, tuple[ToolResult, ...]]:
        """Group the tool results by their phase."""
        grouped: dict[Phase, list[ToolResult]] = defaultdict(list)
        for result in self.results:
            grouped[result.phase].append(result)
        return {phase: tuple(grouped[phase]) for phase in Phase if phase in grouped}

    @property
    def failed_tools(self) -> tuple[ToolResult, ...]:
        """All tool results that did not complete cleanly."""
        return tuple(r for r in self.results if r.has_errors)

    @property
    def all_findings(self) -> tuple[Finding, ...]:
        """Every finding from every tool, flattened."""
        return tuple(f for r in self.results for f in r.findings)


@runtime_checkable
class ToolAdapter(Protocol):
    """The interface every Phase tool exposes to valioop-core.

    A Phase tool implements this protocol (structurally — no import of core is
    required beyond the type hints) and registers it via the ``valioop.tools``
    entry-point group.
    """

    def run(self, config: dict[str, Any]) -> ToolResult:
        """Run the tool against ``config`` and return a :class:`ToolResult`."""
        ...
