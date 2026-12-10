"""Local MCP stdio server with only read-only, static-catalog tools."""
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from catalog import get_endpoint, list_changes, search_docs

mcp = FastMCP("Synthetic Developer Docs")
read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

for fn in (get_endpoint, list_changes, search_docs):
    mcp.tool(annotations=read_only)(fn)

if __name__ == "__main__":
    mcp.run(transport="stdio")
