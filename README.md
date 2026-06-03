# valioop-core

The shared **contract and registry layer** for the ValiOOP open-source CLI
ecosystem. This package is the *only* shared dependency across every ValiOOP
tool. It contains no business logic — just the data types every tool speaks and
the registry that discovers and orchestrates them.

## The one-way dependency rule

```
            ┌─────────────────────────────┐
            │         valioop-core         │   (this package)
            │  contracts + registry only   │
            └──────────────▲──────────────┘
                           │  depends on
        ┌──────────┬───────┴───────┬──────────┐
   envcheck    dataload       configcheck   scaffold   ...   (Phase tools)
   (Phase 1)   (Phase 1)      (Phase 2)     (Phase 3)
```

**Phase tools depend on valioop-core. valioop-core NEVER imports a Phase tool.**

This is not a style preference — it is the architectural invariant that keeps
the ecosystem from collapsing into a dependency cycle:

* `valioop-core` has **zero runtime dependencies** and never names a Phase tool
  in an `import` statement.
* Phase tools are discovered **at runtime** through the
  [`valioop.tools` entry-point group](https://packaging.python.org/en/latest/specifications/entry-points/),
  not through static imports. See `registry.discover()`.
* The optional `integration` extra (`pip install valioop-core[integration]`)
  lists the Phase tools only so a full end-to-end environment is convenient to
  install. Even then, core reaches them through the registry — never an import.

If you ever find yourself adding `import valioop_envcheck` (or any Phase tool)
to this package, stop: that is the one change that is never allowed here.

## What's inside

| Module | Purpose |
| --- | --- |
| `valioop.core.contracts` | Frozen dataclasses and enums every tool exchanges: `Status`, `Phase`, `Severity`, `Finding`, `DataResult`, `ConfigResult`, `ScaffoldResult`, `ToolResult`, `PipelineResult`, and the `ToolAdapter` protocol. |
| `valioop.core.registry` | `AdapterRegistry` (manual `register`, entry-point `discover`, `run_tool`, `run_pipeline`) plus the module-level `registry` singleton. |
| `valioop.core.cli` | The `valioop` console script: `valioop list`, `valioop run`. |

## Quick start

```python
from valioop.core import registry, Phase

# Discover everything installed in the environment.
registry.discover()
print(registry.registered_tools)

# Run a whole pipeline.
result = registry.run_pipeline({"project_name": "my-project"})
print(result.overall)              # Status.OK / WARN / ERROR / ...
for tr in result.results:
    print(tr.tool, tr.status)

# Run just Phase 1 tools.
result = registry.run_pipeline({}, phases=[Phase.ONE])
```

## The versioning contract

The contracts in this package are a **public API consumed by tools that ship
independently**. They follow [semantic versioning](https://semver.org/) with a
strict reading:

* **MAJOR** (`1.x` → `2.0`) — any change that can break an existing consumer:
  removing or renaming a field, changing a field's type or meaning, removing an
  enum member, or tightening `run()`'s signature. Phase tools pin core with a
  major-bounded range (`valioop-core>=1.0.0,<2.0.0`).
* **MINOR** (`1.0` → `1.1`) — purely additive: a new optional field (with a
  default), a new enum member, a new helper property, a new tool result type.
  Existing code keeps working untouched.
* **PATCH** (`1.0.0` → `1.0.1`) — bug fixes and docs with no contract change.

Because Phase tools and core release on independent schedules, two rules keep
everyone safe:

1. **Core never makes a breaking change in a minor/patch release.** New fields
   are always optional with sensible defaults so older tools deserialize fine.
2. **Phase tools depend on a major-bounded range of core**, e.g.
   `valioop-core>=1.0.0,<2.0.0`. They may rely on anything present at their
   minimum and must tolerate additive changes above it.

When a genuinely breaking change is unavoidable, it lands in a new major version
and the migration is documented in `CHANGELOG.md`.

## Development

```bash
pip install -e ".[dev]"
pytest            # full test suite
ruff check .      # lint
mypy              # strict type-check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to build a Phase tool that plugs
into this registry.

## License

MIT
