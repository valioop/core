"""Adapter registry and pipeline orchestration for ValiOOP.

The registry knows how to:

* hold manually-registered adapters,
* discover adapters published by Phase tools through the ``valioop.tools``
  entry-point group, and
* run a single tool or a whole pipeline, always returning the shared
  :mod:`valioop.core.contracts` types.

Crucially, discovery uses :mod:`importlib.metadata` so that valioop-core never
needs a static import of any Phase tool. The one-way dependency rule holds.
"""

from __future__ import annotations

import time
from importlib import metadata
from typing import Any

from valioop.core.contracts import (
    Phase,
    PipelineResult,
    Status,
    ToolAdapter,
    ToolResult,
)

__all__ = ["ENTRY_POINT_GROUP", "AdapterRegistry", "registry"]

ENTRY_POINT_GROUP = "valioop.tools"


class AdapterRegistry:
    """A registry of :class:`~valioop.core.contracts.ToolAdapter` instances."""

    def __init__(self) -> None:
        self._adapters: dict[str, ToolAdapter] = {}

    # -- registration ----------------------------------------------------

    def register(self, name: str, adapter: ToolAdapter) -> None:
        """Manually register ``adapter`` under ``name``.

        Raises:
            TypeError: if ``adapter`` does not satisfy the ToolAdapter protocol.
        """
        if not isinstance(adapter, ToolAdapter):
            raise TypeError(
                f"{adapter!r} does not implement the ToolAdapter protocol "
                "(missing a callable 'run' method)."
            )
        self._adapters[name] = adapter

    def discover(self) -> tuple[str, ...]:
        """Auto-discover adapters via the ``valioop.tools`` entry-point group.

        Each entry point is expected to load to either a ToolAdapter instance or
        a zero-argument callable/class that produces one. Returns the names of
        the tools that were newly discovered this call.
        """
        discovered: list[str] = []
        for entry_point in metadata.entry_points(group=ENTRY_POINT_GROUP):
            if entry_point.name in self._adapters:
                continue
            loaded = entry_point.load()
            adapter = loaded() if not isinstance(loaded, ToolAdapter) else loaded
            self.register(entry_point.name, adapter)
            discovered.append(entry_point.name)
        return tuple(discovered)

    # -- introspection ---------------------------------------------------

    @property
    def registered_tools(self) -> tuple[str, ...]:
        """Names of all currently registered tools, sorted."""
        return tuple(sorted(self._adapters))

    def is_registered(self, name: str) -> bool:
        """True if a tool named ``name`` is registered."""
        return name in self._adapters

    # -- execution -------------------------------------------------------

    def run_tool(self, name: str, config: dict[str, Any]) -> ToolResult:
        """Run a single tool. Returns a SKIPPED result if it is not registered."""
        adapter = self._adapters.get(name)
        if adapter is None:
            return ToolResult(
                tool=name,
                phase=Phase.MAIN,
                status=Status.SKIPPED,
                error_message=f"No adapter registered for tool {name!r}.",
            )

        start = time.perf_counter()
        try:
            result = adapter.run(config)
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000.0
            return ToolResult(
                tool=name,
                phase=Phase.MAIN,
                status=Status.FATAL,
                duration_ms=duration_ms,
                error_message=f"{type(exc).__name__}: {exc}",
            )

        # If the adapter did not time itself, fill in the measured duration.
        if result.duration_ms == 0.0:
            duration_ms = (time.perf_counter() - start) * 1000.0
            result = ToolResult(
                tool=result.tool,
                phase=result.phase,
                status=result.status,
                version=result.version,
                ran_at=result.ran_at,
                duration_ms=duration_ms,
                payload=result.payload,
                findings=result.findings,
                error_message=result.error_message,
                metadata=result.metadata,
            )
        return result

    def run_pipeline(
        self,
        config: dict[str, Any],
        phases: list[Phase] | tuple[Phase, ...] | None = None,
        fail_fast: bool = False,
    ) -> PipelineResult:
        """Run registered tools as a pipeline.

        Args:
            config: Per-tool configuration. ``config[name]`` (if present) is
                passed to each tool; otherwise the whole ``config`` is passed.
            phases: If given, only run tools whose result phase is in this set.
                Tools are probed by running them and filtering, so when
                ``phases`` is set a tool that reports an out-of-scope phase is
                dropped from the results.
            fail_fast: If True, stop after the first tool that has errors.
        """
        start = time.perf_counter()
        project_name = str(config.get("project_name", "valioop-project"))
        phase_filter = set(phases) if phases is not None else None

        results: list[ToolResult] = []
        for name in self.registered_tools:
            tool_config = config.get(name, config)
            result = self.run_tool(name, tool_config)

            if phase_filter is not None and result.phase not in phase_filter:
                continue

            results.append(result)
            if fail_fast and result.has_errors:
                break

        duration_ms = (time.perf_counter() - start) * 1000.0
        overall = _overall_status(results)
        return PipelineResult(
            project_name=project_name,
            duration_ms=duration_ms,
            results=tuple(results),
            overall=overall,
        )


def _overall_status(results: list[ToolResult]) -> Status:
    """Derive the pipeline's overall status from its tool results."""
    if not results:
        return Status.OK
    if any(r.status is Status.FATAL for r in results):
        return Status.FATAL
    if any(r.status is Status.ERROR or r.error_count > 0 for r in results):
        return Status.ERROR
    if any(r.status is Status.WARN or r.warn_count > 0 for r in results):
        return Status.WARN
    if all(r.status is Status.SKIPPED for r in results):
        return Status.SKIPPED
    return Status.OK


# Module-level singleton shared across the process.
registry = AdapterRegistry()
