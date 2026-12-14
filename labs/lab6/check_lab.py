"""Exercise the three tools and the read-only boundaries through a live MCP session."""
import argparse
import asyncio
import os
import sys

import mysql.connector
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from lab6.mysql_tools import DATABASE

REJECTED_SQL = (
    "UPDATE applications SET status = 'draft' WHERE app_id = 'APP-100'",
    "DELETE FROM findings WHERE finding_id = 1",
    "CREATE TABLE example (id INT)",
    "SELECT app_id FROM applications; SELECT finding_id FROM findings",
    "SELECT * FROM information_schema.TABLES",
    "SELECT * FROM applications FOR UPDATE",
    "SELECT UPPER(name) FROM applications",
    "SELECT /* preview */ name FROM applications",
)


async def check_selects(session):
    query = "SELECT name, annual_cost FROM applications ORDER BY annual_cost DESC LIMIT 2"
    selected = await session.call_tool("run_select", {"sql": query})
    assert not selected.isError, selected
    assert selected.structuredContent["rows"] == [
        ["Billing Gateway", "28000.00"], ["Claims Portal", "12000.00"]
    ]

    capped = await session.call_tool(
        "run_select", {"sql": "SELECT app_id FROM applications LIMIT 800"}
    )
    assert not capped.isError, capped
    assert capped.structuredContent["executed_sql"].endswith("LIMIT 25")

    for sql in REJECTED_SQL:
        rejected = await session.call_tool("run_select", {"sql": sql})
        assert rejected.isError, f"Query unexpectedly accepted: {sql}"
    print(f"Allowed read, row cap and {len(REJECTED_SQL)} rejected queries verified.")


async def check_tools(module):
    args = ["-m", module]
    server = StdioServerParameters(command=sys.executable, args=args, env=os.environ.copy())
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert {tool.name for tool in tools.tools} == {
                "list_databases", "list_tables", "run_select"
            }
            databases = await session.call_tool("list_databases", {})
            assert databases.structuredContent["databases"] == [DATABASE]
            schema = await session.call_tool("list_tables", {"database": DATABASE})
            table_names = {table["name"] for table in schema.structuredContent["tables"]}
            assert table_names == {"applications", "findings"}
            restricted = await session.call_tool("list_tables", {"database": "mysql"})
            assert restricted.isError
            await check_selects(session)


def check_database_grants():
    # Open a normal session to verify the grant even without the app's read-only transaction.
    with mysql.connector.connect(
        host="127.0.0.1",
        port=13306,
        database=DATABASE,
        user="mcp_reader",
        password=os.environ.get("LAB6_MYSQL_PASSWORD", "workshop-read-only"),
        connection_timeout=3,
    ) as connection:
        with connection.cursor() as cursor:
            try:
                cursor.execute("DELETE FROM applications WHERE 1 = 0")
            except mysql.connector.Error as exc:
                assert exc.errno == 1142, exc
            else:
                raise AssertionError("The account unexpectedly has write privileges.")
    print("MySQL independently denied DELETE for the lab reader.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="lab6.server")
    args = parser.parse_args()
    asyncio.run(check_tools(args.server))
    check_database_grants()


if __name__ == "__main__":
    main()
