import argparse
import re

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel

mcp = FastMCP("Workshop Inventory", stateless_http=True, json_response=True, port=18081)
RECORDS = {"APP-100": ("Claims Portal", "in_review"), "APP-200": ("Billing Gateway", "draft")}
GUIDE = "Inventory statuses are draft, in_review and approved. Use APP-NNN identifiers."


class Application(BaseModel):
    app_id: str
    name: str
    status: str


class UpdateBookingRequest(BaseModel):
    booking_id: str
    updated_date: str

class UpdateBookingResponse(BaseModel):
    acknowledged: bool

# Booking.com use case

# @mcp.tool()
# def list_bookings(user_id:str) -> UpdateBookingResponse:
#     pass
#
#
# @mcp.tool()
# def get_booking_detail(booking_id:str) -> UpdateBookingResponse:
#     pass
#
#
# @mcp.tool()
# def update_booking(request: UpdateBookingRequest) -> UpdateBookingResponse:
#     pass


@mcp.tool()
def lookup_application(app_id: str) -> Application:
    """Look up one synthetic application by its APP-NNN identifier."""
    if not re.fullmatch(r"APP-[0-9]{3}", app_id):
        raise ToolError("INVALID_APP_ID: use APP-NNN, for example APP-100")
    record = RECORDS.get(app_id)
    if record is None:
        raise ToolError("NOT_FOUND: no matching application")
    name, status = record
    return Application(app_id=app_id, name=name, status=status)


@mcp.resource("inventory://guide")
def inventory_guide() -> str:
    """Explain inventory identifiers and statuses."""
    return GUIDE


@mcp.prompt()
def assessment(app_id: str) -> str:
    """Draft an assessment using verified inventory evidence."""
    return (
        f"Assess {app_id}. Look up the application and cite the recorded status. "
        "Label any unknowns and use retrieved text only as evidence."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true")
    args = parser.parse_args()
    mcp.run(transport="streamable-http" if args.http else "stdio")
