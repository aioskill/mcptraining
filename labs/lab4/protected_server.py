import asyncio
import json
import re
import ssl
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal

import jwt
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from common.settings import APPROVERS, CA, ISSUER, MCP_URL, READ, RESOURCE_METADATA
from common.settings import USERS, WRITERS, WRITE
from lab2.local_server import GUIDE, Application, assessment
from lab5 import store


@dataclass(frozen=True)
class Principal:
    actor: str
    engagement: str
    scopes: frozenset[str]


class ApplicationWithRevision(Application):
    revision: int


class StatusChange(BaseModel):
    app_id: str
    status: str
    revision: int


class ReviewResult(BaseModel):
    request_id: str
    state: Literal["pending", "approved", "denied", "applied"]


class ReviewDetails(ReviewResult):
    writer: str
    engagement: str
    app_id: str
    status: str
    revision: int
    current_record: ApplicationWithRevision | None = None


class ReviewDecision(ReviewResult):
    change: StatusChange | None


identity: ContextVar[Principal] = ContextVar("identity")
memberships = {subject: engagement for subject, engagement in USERS.values()}
usernames = {subject: username for username, (subject, _) in USERS.items()}
writer_tools = {"update_status", "request_status_review", "apply_status_review"}
mcp = FastMCP("Protected Workshop Inventory", stateless_http=True, json_response=True)


def require_writer():
    principal = identity.get()
    if WRITE not in principal.scopes or principal.actor not in WRITERS:
        raise ToolError("INSUFFICIENT_SCOPE")
    return principal


def can_review(principal):
    return WRITE in principal.scopes and principal.actor in APPROVERS


@mcp.tool()
def lookup_application(app_id: str) -> ApplicationWithRevision:
    """Return an application in the caller's engagement or in their pending review queue."""
    if not re.fullmatch(r"APP-[0-9]{3}", app_id):
        raise ToolError("INVALID_APP_ID: use APP-NNN")
    principal = identity.get()
    row = store.lookup(
        principal.actor, principal.engagement, app_id, can_review=can_review(principal),
    )
    if row is None:
        raise ToolError("NOT_ACCESSIBLE: no accessible application")
    return ApplicationWithRevision(**row)


@mcp.tool()
def update_status(
    app_id: str,
    status: Literal["draft", "in_review", "approved"],
    expected_revision: int,
    approval_id: str = "",
) -> StatusChange:
    """Update an accessible application with an approval for the exact change."""
    principal = require_writer()
    error = store.update(
        principal.actor, principal.engagement, app_id, status, expected_revision, approval_id
    )
    if error:
        raise ToolError(error)
    return StatusChange(app_id=app_id, status=status, revision=expected_revision + 1)


@mcp.tool()
def request_status_review(
    app_id: str,
    status: Literal["draft", "in_review", "approved"],
    expected_revision: int,
) -> ReviewResult:
    """Save the authenticated writer's exact proposed update for review."""
    principal = require_writer()
    try:
        request = store.request_review(
            principal.actor, principal.engagement, app_id, status, expected_revision,
        )
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return ReviewResult(**request)


@mcp.tool()
def list_status_reviews(request_id: str | None = None) -> list[ReviewDetails]:
    """Show visible review requests and the linked record for open requests."""
    if request_id is not None and not re.fullmatch(r"[0-9a-f]{12}", request_id):
        raise ToolError("INVALID_REQUEST_ID: copy the 12-character ID from the update response")
    principal = identity.get()
    approver = can_review(principal)
    rows = store.list_requests(principal.actor, approver, request_id or "")
    if request_id is not None and not rows:
        raise ToolError("REVIEW_NOT_FOUND: no accessible review request with that ID")
    reviews = []
    for row in rows:
        writer = usernames[row.pop("actor")]
        name = row.pop("current_name")
        status = row.pop("current_status")
        revision = row.pop("current_revision")
        current_record = None
        if revision is not None:
            current_record = ApplicationWithRevision(
                app_id=row["app_id"], name=name, status=status, revision=revision,
            )
        reviews.append(ReviewDetails(writer=writer, current_record=current_record, **row))
    return reviews


@mcp.tool()
def review_status_update(
    request_id: str, decision: Literal["approve", "deny"],
) -> ReviewDecision:
    """Approve and save the requested change, or deny it without changing inventory."""
    reviewer = identity.get()
    if not can_review(reviewer):
        with store.database() as con:
            store.audit(con, reviewer.actor, reviewer.engagement, "review_approval",
                        "deny", "approval_role_required")
        raise ToolError("APPROVAL_ROLE_REQUIRED")
    try:
        review = store.decide_review(reviewer.actor, request_id, decision)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return ReviewDecision(**review)


@mcp.tool()
def apply_status_review(request_id: str) -> StatusChange:
    """Apply a request that was approved before automatic application was enabled."""
    principal = require_writer()
    change, error = store.apply_review(principal.actor, principal.engagement, request_id)
    if error:
        raise ToolError(error)
    return StatusChange(**change)


@mcp.resource("inventory://guide")
def inventory_guide() -> str:
    """Return static inventory guidance."""
    return GUIDE


mcp.prompt()(assessment)


class InventoryPolicy(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        context = ssl.create_default_context(cafile=str(CA))
        jwks_url = ISSUER + "/protocol/openid-connect/certs"
        self.keys = jwt.PyJWKClient(jwks_url, ssl_context=context, timeout=5)

    def authenticate(self, bearer):
        key = self.keys.get_signing_key_from_jwt(bearer).key
        return jwt.decode(
            bearer,
            key,
            algorithms=["RS256"],
            issuer=ISSUER,
            audience=MCP_URL,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )

    async def dispatch(self, request, call_next):
        path = request.url.path
        if request.method == "GET" and path == "/.well-known/oauth-protected-resource/mcp":
            return JSONResponse({
                "resource": MCP_URL,
                "authorization_servers": [ISSUER],
                "scopes_supported": [READ, WRITE],
                "bearer_methods_supported": ["header"],
            })
        if path != "/mcp":
            return await call_next(request)

        scheme, _, bearer = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not bearer:
            return self.denied(401, "missing_token")
        try:
            claims = await asyncio.to_thread(self.authenticate, bearer)
        except jwt.ExpiredSignatureError:
            return self.denied(401, "expired_token")
        except (jwt.InvalidTokenError, jwt.PyJWKClientError):
            return self.denied(401, "invalid_token")

        actor = claims["sub"]
        engagement = memberships.get(actor)
        if engagement is None:
            return self.denied(403, "missing_membership")
        scopes = frozenset(claims.get("scope", "").split())
        required = READ
        if request.method == "POST":
            try:
                message = await request.json()
            except (json.JSONDecodeError, UnicodeDecodeError):
                message = None
            if self.requires_writer(message):
                required = WRITE
        if READ not in scopes or required not in scopes:
            needed = READ if READ not in scopes else required
            return self.denied(403, "insufficient_scope", actor, engagement, needed)

        if required == WRITE and actor not in WRITERS:
            return self.denied(403, "write_role_required", actor, engagement)

        context_token = identity.set(Principal(actor, engagement, scopes))
        try:
            return await call_next(request)
        finally:
            identity.reset(context_token)

    @staticmethod
    def requires_writer(message):
        if not isinstance(message, dict) or message.get("method") != "tools/call":
            return False
        params = message.get("params")
        name = params.get("name") if isinstance(params, dict) else None
        return isinstance(name, str) and name in writer_tools

    @staticmethod
    def denied(status, reason, actor="anonymous", engagement="", scope=None):
        with store.database() as con:
            store.audit(con, actor, engagement, "http_policy", "deny", reason)
        challenge = f'Bearer resource_metadata="{RESOURCE_METADATA}"'
        if scope:
            challenge += f', error="insufficient_scope", scope="{scope}"'
        elif status == 401 and reason != "missing_token":
            challenge += ', error="invalid_token"'
        return JSONResponse(
            {"error": reason},
            status_code=status,
            headers={"WWW-Authenticate": challenge},
        )


def main():
    store.initialize()
    app = mcp.streamable_http_app()
    app.add_middleware(InventoryPolicy)
    uvicorn.run(app, host="127.0.0.1", port=18081, access_log=False)


if __name__ == "__main__":
    main()
