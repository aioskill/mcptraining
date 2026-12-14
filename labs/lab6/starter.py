"""Copy this file to participant.py and wire up the three read-only MCP tools."""
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from lab6 import mysql_tools

mcp = FastMCP("Participant MySQL Inventory")


@mcp.tool()
def list_databases() -> mysql_tools.DatabaseList:
    """List the MySQL databases exposed to this lab."""
    raise ToolError("TODO: call the shared database discovery function.")


@mcp.tool()
def list_tables(database: str) -> mysql_tools.SchemaResult:
    """List permitted tables and their column schema."""
    raise ToolError("TODO: call the shared schema discovery function.")


@mcp.tool()
def run_select(sql: str) -> mysql_tools.QueryResult:
    """Run one approved SELECT and return a structured, bounded result."""
    raise ToolError("TODO: call the shared SELECT executor.")


if __name__ == "__main__":
    mcp.run(transport="stdio")
