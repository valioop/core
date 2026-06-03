"""Minimal CLI for valioop-core.

This CLI does NOT run Phase tools directly with hard imports — it discovers them
through the registry's entry-point mechanism, preserving the one-way dependency
rule. It exists mostly for diagnostics: listing discovered tools and running the
pipeline over whatever is installed.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from valioop.core import __version__
from valioop.core.registry import registry


def _cmd_list(_: argparse.Namespace) -> int:
    registry.discover()
    tools = registry.registered_tools
    if not tools:
        print("No valioop tools discovered.")
        return 0
    print("Discovered tools:")
    for name in tools:
        print(f"  - {name}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    registry.discover()
    result = registry.run_pipeline({"project_name": args.project})
    print(f"Pipeline '{result.project_name}' -> {result.overall.value}")
    for tool_result in result.results:
        print(f"  {tool_result.tool}: {tool_result.status.value}")
    return 0 if not result.failed_tools else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``valioop`` console script."""
    parser = argparse.ArgumentParser(prog="valioop", description="ValiOOP core CLI")
    parser.add_argument("--version", action="version", version=f"valioop-core {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List discovered tools")
    p_list.set_defaults(func=_cmd_list)

    p_run = sub.add_parser("run", help="Run the discovered pipeline")
    p_run.add_argument("--project", default="valioop-project", help="Project name")
    p_run.set_defaults(func=_cmd_run)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
