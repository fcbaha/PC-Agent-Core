"""Serve the Core JSON v1 snapshot over local MCP stdio."""

import asyncio
import json
import sys
from importlib.resources import files

from .json_format import collect_snapshot_json


async def serve() -> None:
    from mcp import MCPError
    from mcp.server import Server, ServerRequestContext
    from mcp.server.stdio import stdio_server
    from mcp.types import (
        INVALID_PARAMS,
        CallToolRequestParams,
        CallToolResult,
        ListToolsResult,
        PaginatedRequestParams,
        TextContent,
        Tool,
        ToolAnnotations,
    )

    schema = files("pc_agent_core").joinpath("snapshot-v1.schema.json").read_text(encoding="utf-8")
    snapshot_tool = Tool(
        name="get_system_snapshot",
        description="Read one Windows system metrics snapshot in Core JSON v1.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        output_schema=json.loads(schema),
        annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
    )

    async def list_tools(
        context: ServerRequestContext, params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        return ListToolsResult(tools=[snapshot_tool])

    async def call_tool(context: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
        if params.name != snapshot_tool.name:
            raise MCPError(code=INVALID_PARAMS, message="Unknown tool.")
        if params.arguments:
            return CallToolResult(
                content=[TextContent(type="text", text="get_system_snapshot takes no arguments.")],
                is_error=True,
            )

        try:
            snapshot_json = collect_snapshot_json()
        except Exception:
            return CallToolResult(
                content=[TextContent(type="text", text="Could not collect the system snapshot.")],
                is_error=True,
            )
        return CallToolResult(
            content=[TextContent(type="text", text=snapshot_json)],
            structured_content=json.loads(snapshot_json),
        )

    server = Server(
        "pc-agent-core",
        version="0.1.0",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    # Disable the SDK's default OpenTelemetry middleware for this local adapter.
    server.middleware.clear()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> int:
    try:
        asyncio.run(serve())
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        print("Reinstall the project or wheel with the optional [mcp] extra.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
