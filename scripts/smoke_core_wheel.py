"""Check a wheel installed in an isolated Python environment with synthetic data."""

import argparse
import asyncio
import json
import subprocess
import sys
from importlib.metadata import distribution
from importlib.resources import files
from importlib.util import find_spec
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pc_agent_core
from pc_agent_core import json_format
from pc_agent_core.collector import CoreSnapshot, CpuMetrics, DiskMetrics
from pc_agent_core.measurements import Reading, unavailable


SERVER_MODULE = "pc_agent_core.mcp_server"
EXAMPLE = "examples/core-snapshot-v1.json"
RUN_WITH_FIXTURE = """
import runpy
from importlib.resources import files
from unittest.mock import patch

from pc_agent_core import json_format

example_path = files("pc_agent_core").joinpath("examples", "core-snapshot-v1.json")
example = example_path.read_text(encoding="utf-8")
with patch.object(json_format, "collect_snapshot_json", return_value=example):
    runpy.run_module("pc_agent_core.mcp_server", run_name="__main__")
"""


def check_json_export(schema: dict[str, Any], example: dict[str, Any]) -> None:
    snapshot = CoreSnapshot(
        timestamp_utc=example["timestamp_utc"],
        cpu=CpuMetrics(**{field: Reading(**reading) for field, reading in example["cpu"].items()}),
        ram=unavailable("synthetic RAM", "bytes, percent", "not_supported"),
        gpus=unavailable("synthetic GPU", "devices", "not_supported"),
        disks=DiskMetrics(
            volumes=unavailable("synthetic disk", "volumes", "not_supported"),
            temperature_celsius=unavailable("synthetic disk", "celsius", "not_supported"),
        ),
        process_count=Reading(**example["process_count"]),
    )
    with patch.object(json_format, "collect_snapshot", return_value=snapshot):
        exported = json.loads(pc_agent_core.collect_snapshot_json())

    assert set(exported) == set(example) == set(schema["required"])
    assert schema["properties"]["schema_version"]["const"] == 1
    assert exported["schema_version"] == example["schema_version"] == 1
    assert exported["cpu"] == example["cpu"]
    assert exported["process_count"] == example["process_count"]
    assert exported["ram"]["value"] is None


async def check_mcp(schema: dict[str, Any], example: dict[str, Any]) -> None:
    from mcp import Client, StdioServerParameters

    server = StdioServerParameters(command=sys.executable, args=["-I", "-c", RUN_WITH_FIXTURE])
    async with Client(server, read_timeout_seconds=15) as client:
        listing = await client.list_tools()
        assert [tool.name for tool in listing.tools] == ["get_system_snapshot"]
        (tool,) = listing.tools
        assert tool.output_schema == schema
        assert tool.annotations is not None and tool.annotations.read_only_hint is True
        invalid = await client.call_tool(tool.name, {"unexpected": True})
        assert invalid.is_error and invalid.structured_content is None
        response = await client.call_tool(tool.name, {})
        assert not response.is_error and response.structured_content == example

    process = subprocess.run(
        [sys.executable, "-I", "-m", SERVER_MODULE],
        input=b"",
        capture_output=True,
        timeout=15,
    )
    assert process.returncode == 0 and not process.stdout and not process.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp", action="store_true", help="Check an environment with the MCP extra installed.")
    args = parser.parse_args()

    installed = distribution("pc-agent-core").locate_file("pc_agent_core/__init__.py")
    assert pc_agent_core.__file__ is not None
    assert Path(pc_agent_core.__file__).resolve() == installed.resolve(), "Core was imported from outside the wheel."
    assert find_spec("pc_agent") is None, "The private package is importable."

    package = files("pc_agent_core")
    schema = json.loads(package.joinpath("snapshot-v1.schema.json").read_text(encoding="utf-8"))
    example = json.loads(package.joinpath(EXAMPLE).read_text(encoding="utf-8"))
    check_json_export(schema, example)
    if args.mcp:
        asyncio.run(check_mcp(schema, example))
        print("Installed Core, synthetic MCP response, and stdio shutdown verified.")
    else:
        assert find_spec("mcp") is None, "The base installation includes MCP."
        print("Installed Core and synthetic JSON export verified without MCP.")


if __name__ == "__main__":
    main()
