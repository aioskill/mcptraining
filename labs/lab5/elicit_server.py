"""Lab 5 Part E: a tool that pauses to ask the user for confirmation."""
import re

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

mcp = FastMCP("Elicitation Demo")
RECORDS = {
    "APP-100": {"name": "Claims Portal", "status": "in_review"},
    "APP-200": {"name": "Billing Gateway", "status": "draft"},
}


class Confirmation(BaseModel):
    """The form the client shows. Elicitation forms allow only simple fields."""

    confirm: bool = Field(description="Retire this application?")
    reason: str = Field(default="", description="Reason (optional)")


@mcp.tool()
def lookup_application(app_id: str) -> dict[str, str]:
    """Look up one synthetic application by its APP-NNN identifier."""
    record = RECORDS.get(app_id)
    if record is None:
        raise ToolError("NOT_FOUND: no matching application")
    return {"app_id": app_id, **record}


@mcp.tool()
async def retire_application(app_id: str, ctx: Context) -> str:
    """Retire an application, but only after the user confirms."""
    if not re.fullmatch(r"APP-[0-9]{3}", app_id) or app_id not in RECORDS:
        raise ToolError("NOT_FOUND: use an existing APP-NNN identifier")
    record = RECORDS[app_id]
    try:
        # The server asks the user through the client and waits for the answer.
        answer = await ctx.elicit(
            message=f"Retire {app_id} ({record['name']})? Other teams may depend on it.",
            schema=Confirmation,
        )
    except Exception as error:  # A client without elicitation support lands here.
        raise ToolError("CONFIRMATION_UNAVAILABLE: the client cannot ask the user") from error
    if answer.action != "accept":  # "decline" and "cancel" both mean no change.
        return f"Not retired: the user chose {answer.action}."
    if not answer.data.confirm:
        return "Not retired: the confirm box was not selected."
    record["status"] = "retired"
    return f"Retired {app_id}. Reason: {answer.data.reason or 'none given'}."


if __name__ == "__main__":
    mcp.run()
