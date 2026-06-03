"""Tests for valioop.core.contracts."""

from __future__ import annotations

import dataclasses
from datetime import datetime

import pytest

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

# -- enums ---------------------------------------------------------------


def test_status_members() -> None:
    assert {s.name for s in Status} == {"OK", "WARN", "ERROR", "SKIPPED", "FATAL"}


def test_phase_members() -> None:
    assert {p.name for p in Phase} == {"ONE", "TWO", "THREE", "MAIN"}


def test_severity_members() -> None:
    assert {s.name for s in Severity} == {"INFO", "WARN", "ERROR"}


def test_enums_are_str() -> None:
    assert isinstance(Status.OK, str)
    assert Status.OK.value == "ok"
    assert Phase.ONE.value == "one"
    assert Severity.INFO.value == "info"


# -- frozen-ness ---------------------------------------------------------


@pytest.mark.parametrize(
    ("obj", "field_name"),
    [
        (Finding(severity=Severity.INFO, message="hi"), "message"),
        (DataResult(), "row_count"),
        (ConfigResult(valid=True), "valid"),
        (ScaffoldResult(), "template_used"),
        (ToolResult(tool="t", phase=Phase.ONE, status=Status.OK), "tool"),
        (PipelineResult(project_name="p"), "project_name"),
    ],
)
def test_dataclasses_are_frozen(obj: object, field_name: str) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, field_name, "mutated")


def test_finding_defaults() -> None:
    f = Finding(severity=Severity.ERROR, message="boom")
    assert f.source is None
    assert f.line is None
    assert f.rule is None


def test_dataresult_defaults() -> None:
    d = DataResult()
    assert d.records == ()
    assert d.schema == {}
    assert d.row_count == 0
    assert d.warnings == ()


def test_configresult_holds_findings() -> None:
    f = Finding(severity=Severity.WARN, message="meh")
    c = ConfigResult(valid=False, findings=(f,))
    assert c.valid is False
    assert c.findings == (f,)


def test_scaffoldresult_defaults() -> None:
    s = ScaffoldResult()
    assert s.files_created == ()
    assert s.hooks_installed == ()
    assert s.template_used is None


# -- ToolResult properties ----------------------------------------------


def _result(status: Status, findings: tuple[Finding, ...] = ()) -> ToolResult:
    return ToolResult(tool="t", phase=Phase.MAIN, status=status, findings=findings)


def test_toolresult_defaults() -> None:
    r = _result(Status.OK)
    assert r.version == "0.0.0"
    assert isinstance(r.ran_at, datetime)
    assert r.duration_ms == 0.0
    assert r.payload is None
    assert r.metadata == {}


def test_toolresult_ok_property() -> None:
    assert _result(Status.OK).ok is True
    assert _result(Status.WARN).ok is True
    assert _result(Status.SKIPPED).ok is True
    assert _result(Status.ERROR).ok is False
    assert _result(Status.FATAL).ok is False


def test_toolresult_has_errors_by_status() -> None:
    assert _result(Status.ERROR).has_errors is True
    assert _result(Status.FATAL).has_errors is True
    assert _result(Status.OK).has_errors is False


def test_toolresult_has_errors_by_finding() -> None:
    findings = (Finding(severity=Severity.ERROR, message="x"),)
    assert _result(Status.OK, findings).has_errors is True


def test_toolresult_counts() -> None:
    findings = (
        Finding(severity=Severity.ERROR, message="e1"),
        Finding(severity=Severity.ERROR, message="e2"),
        Finding(severity=Severity.WARN, message="w1"),
        Finding(severity=Severity.INFO, message="i1"),
    )
    r = _result(Status.ERROR, findings)
    assert r.error_count == 2
    assert r.warn_count == 1


def test_toolresult_findings_by_severity() -> None:
    findings = (
        Finding(severity=Severity.ERROR, message="e"),
        Finding(severity=Severity.INFO, message="i"),
        Finding(severity=Severity.INFO, message="i2"),
    )
    grouped = _result(Status.ERROR, findings).findings_by_severity()
    assert set(grouped) == {Severity.ERROR, Severity.INFO}
    assert len(grouped[Severity.INFO]) == 2
    assert Severity.WARN not in grouped


# -- PipelineResult properties ------------------------------------------


def test_pipeline_by_phase() -> None:
    r1 = ToolResult(tool="a", phase=Phase.ONE, status=Status.OK)
    r2 = ToolResult(tool="b", phase=Phase.TWO, status=Status.OK)
    r3 = ToolResult(tool="c", phase=Phase.ONE, status=Status.OK)
    p = PipelineResult(project_name="p", results=(r1, r2, r3))
    by_phase = p.by_phase
    assert set(by_phase) == {Phase.ONE, Phase.TWO}
    assert by_phase[Phase.ONE] == (r1, r3)


def test_pipeline_failed_tools() -> None:
    ok = ToolResult(tool="a", phase=Phase.ONE, status=Status.OK)
    bad = ToolResult(tool="b", phase=Phase.TWO, status=Status.FATAL)
    p = PipelineResult(project_name="p", results=(ok, bad))
    assert p.failed_tools == (bad,)


def test_pipeline_all_findings() -> None:
    f1 = Finding(severity=Severity.INFO, message="1")
    f2 = Finding(severity=Severity.ERROR, message="2")
    r1 = ToolResult(tool="a", phase=Phase.ONE, status=Status.OK, findings=(f1,))
    r2 = ToolResult(tool="b", phase=Phase.TWO, status=Status.ERROR, findings=(f2,))
    p = PipelineResult(project_name="p", results=(r1, r2))
    assert p.all_findings == (f1, f2)


# -- ToolAdapter protocol -----------------------------------------------


def test_tooladapter_runtime_checkable() -> None:
    class Good:
        def run(self, config: dict[str, object]) -> ToolResult:
            return ToolResult(tool="g", phase=Phase.MAIN, status=Status.OK)

    class Bad:
        pass

    assert isinstance(Good(), ToolAdapter)
    assert not isinstance(Bad(), ToolAdapter)
