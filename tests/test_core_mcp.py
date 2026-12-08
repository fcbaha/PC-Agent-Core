import json
import subprocess
import sys
import unittest
from importlib.resources import files
from importlib.util import find_spec
from pathlib import Path


MCP_SDK_AVAILABLE = find_spec("mcp") is not None
if MCP_SDK_AVAILABLE:
    from mcp import Client, StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PATH = PROJECT_ROOT / "pc_agent_core" / "examples" / "core-snapshot-v1.json"
SERVER_MODULE = "pc_agent_core.mcp_server"
RUN_WITH_FIXTURE = """
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

from pc_agent_core import json_format

snapshot = Path(sys.argv[2]).read_text(encoding="utf-8")
with patch.object(json_format, "collect_snapshot_json", return_value=snapshot):
    runpy.run_module(sys.argv[1], run_name="__main__")
"""


@unittest.skipUnless(MCP_SDK_AVAILABLE, "optional MCP SDK is not installed")
class CoreMcpTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_discovery_and_snapshot(self) -> None:
        schema_path = files("pc_agent_core").joinpath("snapshot-v1.schema.json")
        expected_schema = json.loads(schema_path.read_text(encoding="utf-8"))
        expected_snapshot = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))
        server = StdioServerParameters(
            command=sys.executable,
            args=["-c", RUN_WITH_FIXTURE, SERVER_MODULE, str(EXAMPLE_PATH)],
            cwd=PROJECT_ROOT,
        )

        async with Client(server, read_timeout_seconds=15) as client:
            listing = await client.list_tools()
            self.assertEqual([tool.name for tool in listing.tools], ["get_system_snapshot"])
            self.assertIsNone(listing.next_cursor)
            (tool,) = listing.tools
            self.assertEqual(tool.input_schema["type"], "object")
            self.assertEqual(tool.input_schema.get("properties", {}), {})
            self.assertIs(tool.input_schema["additionalProperties"], False)
            self.assertEqual(tool.output_schema, expected_schema)
            self.assertIsNotNone(tool.annotations)
            self.assertIs(tool.annotations.read_only_hint, True)
            self.assertIs(tool.annotations.destructive_hint, False)
            self.assertIs(tool.annotations.open_world_hint, False)

            invalid = await client.call_tool(tool.name, {"unexpected": True})
            self.assertTrue(invalid.is_error)
            self.assertIsNone(invalid.structured_content)

            snapshot = await client.call_tool(tool.name, {})
            self.assertFalse(snapshot.is_error)
            self.assertEqual(snapshot.structured_content, expected_snapshot)
            self.assertEqual([block.type for block in snapshot.content], ["text"])
            (text_block,) = snapshot.content
            self.assertEqual(json.loads(text_block.text), expected_snapshot)

    def test_module_exits_on_stdio_eof(self) -> None:
        process = subprocess.run(
            [sys.executable, "-m", SERVER_MODULE],
            cwd=PROJECT_ROOT,
            input=b"",
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(process.returncode, 0)
        self.assertEqual(process.stdout, b"")
        self.assertEqual(process.stderr, b"")


if __name__ == "__main__":
    unittest.main()
