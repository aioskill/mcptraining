"""Translate a natural-language question with OpenAI, then query through MCP."""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from langchain_openai import ChatOpenAI
from openai import OpenAIError
from pydantic import BaseModel, ConfigDict

SYSTEM_PROMPT = (
    "Translate a read-only inventory question into one MySQL SELECT using the provided schema. "
    "Use real column names and existing tables. No CTEs, subqueries, UNION or comments. "
    "Select only columns needed to answer the question. Join tables only when needed. "
    "Use ordinary filters, grouping, ordering and basic aggregates when appropriate. "
    "Use these application status values: draft, in_review, approved. "
    "For a request to change data or a question the schema cannot answer, return null for sql "
    "and briefly explain why in message."
)


class ProposedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sql: str | None
    message: str


async def propose(question, schema, model):
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Set OPENAI_API_KEY in labs/.env or your shell.")

    prompt = f"Inventory schema:\n{json.dumps(schema)}\n\nQuestion: {question}"
    try:
        client = ChatOpenAI(model=model, timeout=90, use_responses_api=True)
        structured_client = client.with_structured_output(
            ProposedQuery, method="json_schema"
        )
        proposal = await structured_client.ainvoke(
            [("system", SYSTEM_PROMPT), ("human", prompt)]
        )
    except OpenAIError as exc:
        raise ValueError(f"OpenAI request failed: {exc}") from exc

    if proposal is None:
        raise ValueError("The OpenAI model did not return a SQL proposal.")
    return proposal


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments)
    if result.isError:
        raise ValueError(f"{name} rejected the request: {result.content[0].text}")
    if result.structuredContent is None:
        raise ValueError(f"{name} did not return structured data.")
    return result.structuredContent


async def query(session, question, model):
    result = await call(session, "list_databases", {})
    if not result["databases"]:
        raise ValueError("The lab database is not available.")
    database = result["databases"][0]
    schema = await call(session, "list_tables", {"database": database})
    proposal = await propose(question, schema, model)
    if proposal.sql is None:
        raise ValueError(proposal.message)
    return await call(session, "run_select", {"sql": proposal.sql})


async def ask(question, model, module):
    parameters = StdioServerParameters(
        command=sys.executable, args=["-m", module], env=os.environ.copy()
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            try:
                result = await query(session, question, model)
            except ValueError as exc:
                print(f"No query result: {exc}", file=sys.stderr)
                return 1
    print(json.dumps(result, indent=2))
    return 0


def main():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(env_path, override=False)

    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--model", default=os.environ.get("OPENAI_MODEL", "gpt-6.1-terra"))
    parser.add_argument("--server", default="lab6.server")
    args = parser.parse_args()
    if not 1 <= len(args.question.strip()) <= 1000:
        parser.error("Enter a question of at most 1000 characters.")
    return asyncio.run(ask(args.question, args.model, args.server))


if __name__ == "__main__":
    raise SystemExit(main())
