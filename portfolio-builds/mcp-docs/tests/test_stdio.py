import importlib.util
from pathlib import Path
import sys
import unittest

if importlib.util.find_spec("mcp"):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP dependency is not installed")
class Stdio(unittest.IsolatedAsyncioTestCase):
    async def test_actual_mcp_stdio_roundtrip(self):
        server = Path(__file__).resolve().parents[1] / "server.py"
        params = StdioServerParameters(command=sys.executable, args=[str(server)])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual({t.name for t in tools}, {"get_endpoint", "list_changes", "search_docs"})
                self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                result = await session.call_tool("get_endpoint", {"method":"GET", "path":"/v1/orders/{id}"})
                self.assertFalse(result.isError)
                self.assertIn("docs.json#D-101", str(result))
                self.assertIn("/v2/orders/{id}", str(result))
