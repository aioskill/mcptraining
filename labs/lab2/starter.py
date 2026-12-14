from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

mcp = FastMCP("Participant Inventory")
RECORDS = {"APP-100": ("Claims Portal", "in_review"), "APP-200": ("Billing Gateway", "draft")}


@mcp.tool()
def lookup_application(app_id: str) -> dict[str, str]:
    """Look up one synthetic application by its APP-NNN identifier."""
    raise ToolError("TODO: validate app_id, look up the record and return three named fields")


# TODO: Add the inventory://guide resource and the assessment(app_id) prompt.


if __name__ == "__main__":
    mcp.run()
