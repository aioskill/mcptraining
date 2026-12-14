"""A deterministic, read-only example of a deployed multi-agent workflow."""
import argparse
import json
import sys
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

SERVER = Path(__file__).with_name("local_server.py")


class LookupJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    app_id: str


class InventoryEvidence(LookupJob):
    name: str
    status: Literal["draft", "in_review", "approved"]


async def health(request):
    return JSONResponse({"status": "ready"})


async def lookup(request):
    try:
        job = LookupJob.model_validate_json(await request.body())
    except ValidationError:
        return JSONResponse({"error": "INVALID_JOB"}, status_code=422)

    parameters = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool("lookup_application", {"app_id": job.app_id})

    if result.isError:
        return JSONResponse({"error": "LOOKUP_REJECTED"}, status_code=422)
    evidence = InventoryEvidence(task_id=job.task_id, **result.structuredContent)
    return JSONResponse(evidence.model_dump(mode="json"))


async def assess(request):
    try:
        evidence = InventoryEvidence.model_validate_json(await request.body())
    except ValidationError:
        return JSONResponse({"error": "INVALID_EVIDENCE"}, status_code=422)

    recommendation = {
        "draft": "Collect assessment evidence before proposing a status change.",
        "in_review": "Confirm assessment evidence with the engagement reviewer.",
        "approved": "Preserve the approval evidence for the engagement record.",
    }
    return JSONResponse({
        "task_id": str(evidence.task_id),
        "app_id": evidence.app_id,
        "recorded_status": evidence.status,
        "recommendation": recommendation[evidence.status],
    })


inventory = Starlette(routes=[Route("/health", health), Route("/lookup", lookup, methods=["POST"])])
assessment = Starlette(routes=[
    Route("/health", health),
    Route("/assess", assess, methods=["POST"]),
])


def call_worker(client, worker, endpoint, payload):
    task_id = payload["task_id"]
    print(f"{task_id} {worker}: start", file=sys.stderr)
    try:
        response = client.post(f"http://{worker}:8000/{endpoint}", json=payload)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        raise ValueError(f"{worker}: request failed (HTTP {status})") from exc
    except httpx.RequestError as exc:
        raise ValueError(f"{worker}: unavailable or timed out") from exc

    result = response.json()
    if not isinstance(result, dict) or result.get("task_id") != task_id:
        raise ValueError(f"{worker}: invalid or mismatched response")
    print(f"{task_id} {worker}: complete", file=sys.stderr)
    return result


def coordinate(app_id):
    job = LookupJob(task_id=uuid4(), app_id=app_id)
    with httpx.Client(timeout=8, trust_env=False) as client:
        evidence = call_worker(client, "inventory", "lookup", job.model_dump(mode="json"))
        return call_worker(client, "assessment", "assess", evidence)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app_id")
    args = parser.parse_args()
    try:
        result = coordinate(args.app_id)
    except ValueError as exc:
        print(f"Workflow stopped: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
