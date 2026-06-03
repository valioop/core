"""valioop-core: the shared contract and registry layer for the ValiOOP CLI ecosystem.

This package is the ONLY shared dependency across all ValiOOP tools. It defines
the data contracts (``contracts``) every Phase tool must speak and the registry
(``registry``) that discovers and orchestrates them.

The one-way dependency rule: Phase tools depend on valioop-core. valioop-core
NEVER imports a Phase tool. See README.md for the full rationale.
"""

from valioop.core.contracts import (
    ConfigResult,
    DataResult,
    Finding,
    Phase,
    PipelineResult,
    ScaffoldResult,
    Severity,
    Status,
    ToolAdapter,
    ToolResult,
)
from valioop.core.registry import AdapterRegistry, registry

__all__ = [
    "AdapterRegistry",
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
    "registry",
]

__version__ = "1.0.0"
