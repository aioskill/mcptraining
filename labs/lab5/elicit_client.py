"""Lab 5 Part E: a client that answers the server's confirmation request."""
import argparse
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ElicitResult

SERVER = Path(__file__).with_name("elicit_server.py")


def make_callback(choice):
    async def ask_user(context, params):
        """Runs when the server asks a question in the middle of a tool call."""
        print("\nSERVER ASKS:", params.message)
        print("Form fields:", ", ".join(params.requestedSchema["properties"]))
        if choice == "ask":  # Interactive: the person at the keyboard decides.
            reply = input("Type yes to confirm, no to decline, or Enter to cancel: ").strip()
            choice_now = {"yes": "accept", "no": "decline"}.get(reply, "cancel")
        else:
            choice_now = choice
        if choice_now != "accept":
            return ElicitResult(action=choice_now)
        reason = input("Reason (optional): ") if choice == "ask" else "lab demo"
        return ElicitResult(action="accept", content={"confirm": True, "reason": reason})

    return ask_user


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--answer", choices=["ask", "accept", "decline", "cancel"], default="ask")
    parser.add_argument("--no-elicitation", action="store_true",
                        help="connect without declaring elicitation support")
    args = parser.parse_args()
    callback = None if args.no_elicitation else make_callback(args.answer)
    parameters = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer, elicitation_callback=callback) as session:
            await session.initialize()
            for tool, label in (("retire_application", "retire"), ("lookup_application", "lookup")):
                result = await session.call_tool(tool, {"app_id": "APP-100"})
                print(f"{label}: isError={result.isError}:", result.content[0].text)


asyncio.run(main())
