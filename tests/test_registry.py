"""Tests for valioop.core.registry."""

from __future__ import annotations

from typing import Any

import pytest

from valioop.core.contracts import (
    Finding,
    Phase,
    Severity,
    Status,
    ToolResult,
)
from valioop.core.registry import AdapterRegistry, registry


class StubAdapter:
    """A configurable adapter for tests."""

    def __init__(
        self,
        name: str = "stub",
        phase: Phase = Phase.MAIN,
        status: Status = Status.OK,
        findings: tuple[Finding, ...] = (),
        raise_exc: bool = False,
    ) -> None:
        self._name = name
        self._phase = phase
        self._status = status
        self._findings = findings
        self._raise = raise_exc
        self.received: dict[str, Any] | None = None

    def run(self, config: dict[str, Any]) -> ToolResult:
        if self._raise:
            raise RuntimeError("kaboom")
        self.received = config
        return ToolResult(
            tool=self._name,
            phase=self._phase,
            status=self._status,
            findings=self._findings,
        )


@pytest.fixture
def reg() -> AdapterRegistry:
    return AdapterRegistry()


# -- registration --------------------------------------------------------


def test_register_and_introspect(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a"))
    assert reg.is_registered("a")
    assert not reg.is_registered("b")
    assert reg.registered_tools == ("a",)


def test_registered_tools_sorted(reg: AdapterRegistry) -> None:
    reg.register("z", StubAdapter("z"))
    reg.register("a", StubAdapter("a"))
    assert reg.registered_tools == ("a", "z")


def test_register_rejects_non_adapter(reg: AdapterRegistry) -> None:
    with pytest.raises(TypeError):
        reg.register("bad", object())  # type: ignore[arg-type]


# -- run_tool ------------------------------------------------------------


def test_run_tool_missing_returns_skipped(reg: AdapterRegistry) -> None:
    result = reg.run_tool("nope", {})
    assert result.status is Status.SKIPPED
    assert result.tool == "nope"
    assert result.error_message is not None


def test_run_tool_passes_config(reg: AdapterRegistry) -> None:
    adapter = StubAdapter("a")
    reg.register("a", adapter)
    reg.run_tool("a", {"k": "v"})
    assert adapter.received == {"k": "v"}


def test_run_tool_fills_duration(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a"))
    result = reg.run_tool("a", {})
    assert result.duration_ms >= 0.0


def test_run_tool_catches_exceptions(reg: AdapterRegistry) -> None:
    reg.register("boom", StubAdapter("boom", raise_exc=True))
    result = reg.run_tool("boom", {})
    assert result.status is Status.FATAL
    assert "RuntimeError" in (result.error_message or "")


# -- run_pipeline --------------------------------------------------------


def test_run_pipeline_runs_all(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a", phase=Phase.ONE))
    reg.register("b", StubAdapter("b", phase=Phase.TWO))
    result = reg.run_pipeline({"project_name": "proj"})
    assert result.project_name == "proj"
    assert {r.tool for r in result.results} == {"a", "b"}
    assert result.overall is Status.OK


def test_run_pipeline_phase_filter(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a", phase=Phase.ONE))
    reg.register("b", StubAdapter("b", phase=Phase.TWO))
    result = reg.run_pipeline({}, phases=[Phase.ONE])
    assert {r.tool for r in result.results} == {"a"}


def test_run_pipeline_overall_error(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a", status=Status.OK))
    reg.register("b", StubAdapter("b", status=Status.ERROR))
    result = reg.run_pipeline({})
    assert result.overall is Status.ERROR


def test_run_pipeline_overall_warn(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a", status=Status.WARN))
    result = reg.run_pipeline({})
    assert result.overall is Status.WARN


def test_run_pipeline_overall_warn_from_findings(reg: AdapterRegistry) -> None:
    findings = (Finding(severity=Severity.WARN, message="w"),)
    reg.register("a", StubAdapter("a", status=Status.OK, findings=findings))
    result = reg.run_pipeline({})
    assert result.overall is Status.WARN


def test_run_pipeline_fail_fast(reg: AdapterRegistry) -> None:
    reg.register("a", StubAdapter("a", status=Status.FATAL))
    reg.register("b", StubAdapter("b", status=Status.OK))
    result = reg.run_pipeline({}, fail_fast=True)
    # 'a' sorts first and fails -> pipeline stops with a single result.
    assert len(result.results) == 1
    assert result.results[0].tool == "a"


def test_run_pipeline_empty_is_ok(reg: AdapterRegistry) -> None:
    result = reg.run_pipeline({})
    assert result.results == ()
    assert result.overall is Status.OK


def test_run_pipeline_per_tool_config(reg: AdapterRegistry) -> None:
    adapter = StubAdapter("a")
    reg.register("a", adapter)
    reg.run_pipeline({"a": {"scoped": True}, "project_name": "p"})
    assert adapter.received == {"scoped": True}


# -- discover ------------------------------------------------------------


def test_discover_via_entry_points(reg: AdapterRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeEntryPoint:
        name = "discovered"

        def load(self) -> type[StubAdapter]:
            return StubAdapter

    def fake_entry_points(group: str) -> list[FakeEntryPoint]:
        assert group == "valioop.tools"
        return [FakeEntryPoint()]

    from importlib import import_module
    reg_mod = import_module("valioop.core.registry")

    monkeypatch.setattr(reg_mod.metadata, "entry_points", fake_entry_points)

    discovered = reg.discover()
    assert discovered == ("discovered",)
    assert reg.is_registered("discovered")


def test_discover_skips_already_registered(
    reg: AdapterRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeEntryPoint:
        name = "a"

        def load(self) -> type[StubAdapter]:
            return StubAdapter

    from importlib import import_module
    reg_mod = import_module("valioop.core.registry")

    monkeypatch.setattr(reg_mod.metadata, "entry_points", lambda group: [FakeEntryPoint()])
    reg.register("a", StubAdapter("a"))
    assert reg.discover() == ()


def test_discover_accepts_instance(
    reg: AdapterRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    instance = StubAdapter("inst")

    class FakeEntryPoint:
        name = "inst"

        def load(self) -> StubAdapter:
            return instance

    from importlib import import_module
    reg_mod = import_module("valioop.core.registry")

    monkeypatch.setattr(reg_mod.metadata, "entry_points", lambda group: [FakeEntryPoint()])
    reg.discover()
    assert reg.is_registered("inst")


# -- singleton -----------------------------------------------------------


def test_module_singleton_exists() -> None:
    assert isinstance(registry, AdapterRegistry)
