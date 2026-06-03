# Contributing — building a ValiOOP Phase tool

This guide is for authors of **Phase tools** (envcheck, dataload, configcheck,
scaffold, …). It explains how to implement the `ToolAdapter` contract so your
tool plugs into the shared registry.

> **The golden rule:** your tool depends on `valioop-core`. `valioop-core` never
> depends on your tool. You are discovered at runtime via an entry point — core
> never imports your package. Never send a PR to core that imports a Phase tool.

## 1. Depend on core (major-bounded)

In your tool's `pyproject.toml`:

```toml
[project]
dependencies = ["valioop-core>=1.0.0,<2.0.0"]
```

Pin to a **major-bounded range**. You may use anything in core at your minimum
version and must tolerate additive (minor) changes above it. See the "versioning
contract" section of the core README.

## 2. Implement `ToolAdapter`

`ToolAdapter` is a `runtime_checkable` `Protocol` with a single method:

```python
def run(self, config: dict) -> ToolResult: ...
```

You don't need to subclass anything — structural typing is enough. Just expose a
`run` method that takes a config dict and returns a `ToolResult`.

```python
from valioop.core import (
    Finding,
    Phase,
    Severity,
    Status,
    ToolResult,
    ConfigResult,
)


class ConfigCheckAdapter:
    """Phase 2 tool: validates a project's configuration."""

    def run(self, config: dict) -> ToolResult:
        findings: list[Finding] = []

        if "name" not in config:
            findings.append(
                Finding(
                    severity=Severity.ERROR,
                    message="missing required key 'name'",
                    source="config",
                    rule="required-keys",
                )
            )

        valid = not any(f.severity is Severity.ERROR for f in findings)
        payload = ConfigResult(valid=valid, findings=tuple(findings), source="config")

        return ToolResult(
            tool="configcheck",
            phase=Phase.TWO,
            status=Status.OK if valid else Status.ERROR,
            version="1.2.0",            # your tool's own version
            payload=payload,
            findings=tuple(findings),
        )
```

### Picking the right payload

| Phase | Typical payload type |
| --- | --- |
| `Phase.ONE` (data) | `DataResult` |
| `Phase.TWO` (config) | `ConfigResult` |
| `Phase.THREE` (scaffold) | `ScaffoldResult` |
| anything custom | a plain `dict` |

### Status conventions

* `Status.OK` — ran cleanly.
* `Status.WARN` — ran, but emitted warn-severity findings worth attention.
* `Status.ERROR` — ran, but found problems that should fail a strict pipeline.
* `Status.FATAL` — could not complete (core also sets this if your `run` raises).
* `Status.SKIPPED` — intentionally did nothing (core sets this when a tool is
  not registered).

You may leave `duration_ms=0.0`; the registry fills in the measured duration if
you don't time yourself.

## 3. Register via an entry point

This is how core finds you **without importing you**. In your `pyproject.toml`:

```toml
[project.entry-points."valioop.tools"]
configcheck = "valioop_configcheck.adapter:ConfigCheckAdapter"
```

The target may be either:

* a `ToolAdapter` **instance**, or
* a zero-argument **callable/class** that produces one (as above — the class is
  instantiated by the registry).

Once installed, `registry.discover()` picks it up:

```python
from valioop.core import registry
registry.discover()
assert registry.is_registered("configcheck")
```

## 4. Test against the contract

Because `ToolAdapter` is `runtime_checkable`, you can assert conformance
directly:

```python
from valioop.core import ToolAdapter
from valioop_configcheck.adapter import ConfigCheckAdapter

def test_is_adapter():
    assert isinstance(ConfigCheckAdapter(), ToolAdapter)
```

And exercise it through the registry the way core will:

```python
from valioop.core import AdapterRegistry

def test_run():
    reg = AdapterRegistry()
    reg.register("configcheck", ConfigCheckAdapter())
    result = reg.run_tool("configcheck", {"name": "demo"})
    assert result.ok
```

## 5. Checklist before you ship

- [ ] `valioop-core>=1.0.0,<2.0.0` in `dependencies`.
- [ ] An adapter class/instance implementing `run(self, config: dict) -> ToolResult`.
- [ ] A `valioop.tools` entry point pointing at it.
- [ ] `isinstance(YourAdapter(), ToolAdapter)` passes.
- [ ] You never `import` another Phase tool or patch `valioop-core` to import yours.
- [ ] Your `run` never raises for expected failures — return a `ToolResult` with
      an appropriate `Status` and `findings` instead.
