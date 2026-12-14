import argparse
import asyncio
import base64
import errno
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import ssl
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from pydantic import AnyUrl

from common.settings import CA, ISSUER, ISSUER_METADATA, MCP_URL, READ, REDIRECT
from common.settings import LOCAL_SERVER, RESOURCE_METADATA, ROOT, USERS, WRITE
from lab5 import store

ACCEPT = "application/json, text/event-stream"
VERSION = "2025-11-25"
WORKSHOP_CLIENT = "workshop-cli"


@dataclass
class Login:
    client_id: str
    token_url: str
    access_token: str = ""
    refresh_token: str | None = None
    expires_at: float = 0

    def save_tokens(self, token):
        self.access_token = token["access_token"]
        self.refresh_token = token.get("refresh_token", self.refresh_token)
        self.expires_at = time.monotonic() + token["expires_in"]

    def token_for_request(self, http):
        if self.client_id != WORKSHOP_CLIENT or time.monotonic() < self.expires_at - 10:
            return self.access_token
        if not self.refresh_token:
            return self.access_token
        form = {
            "grant_type": "refresh_token",
            "client_id": self.client_id,
            "refresh_token": self.refresh_token,
        }
        response = http.post(self.token_url, data=form)
        response.raise_for_status()
        self.save_tokens(response.json())
        return self.access_token


async def exercise(session):
    hello = await session.initialize()
    print("negotiated:", hello.protocolVersion)
    print("tools:", ", ".join(tool.name for tool in (await session.list_tools()).tools))
    resource = await session.read_resource(AnyUrl("inventory://guide"))
    print("resource:", resource.contents[0].text)
    prompt = await session.get_prompt("assessment", {"app_id": "APP-100"})
    print("prompt:", prompt.messages[0].content.text)
    for app_id in ("APP-100", "not-an-id", "APP-999"):
        result = await session.call_tool("lookup_application", {"app_id": app_id})
        data = result.structuredContent or result.content[0].text
        print(f"{app_id} error={result.isError}: {data}")


async def local(file):
    parameters = StdioServerParameters(command=sys.executable, args=[str(ROOT / file)])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await exercise(session)


def trust():
    return ssl.create_default_context(cafile=str(CA))


def open_isolated_browser(url, user):
    browser = shutil.which("google-chrome") or shutil.which("chromium")
    certutil = shutil.which("certutil")
    if browser is None or certutil is None:
        raise SystemExit("Lab 5 sign-in needs Chrome or Chromium and certutil.")

    profile_home = ROOT / ".state" / "browser-homes" / user
    certificate_db = profile_home / ".pki" / "nssdb"
    certificate_db.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not (certificate_db / "cert9.db").exists():
        subprocess.run(
            [certutil, "-N", "-d", f"sql:{certificate_db}", "--empty-password"],
            check=True,
        )
    subprocess.run(
        [
            certutil, "-A", "-d", f"sql:{certificate_db}", "-n", "MCP Workshop CA",
            "-t", "C,,", "-i", str(CA),
        ],
        check=True,
    )
    environment = dict(os.environ, HOME=str(profile_home))
    subprocess.Popen(
        [browser, f"--user-data-dir={profile_home / 'chrome'}", "--new-window", url],
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def tls():
    async with httpx.AsyncClient(verify=trust(), trust_env=False) as http:
        async with streamable_http_client(MCP_URL, http_client=http) as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await exercise(session)


def open_authorization(url, state, user):
    callback = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # The redirect URI contains an authorization code.

        def do_GET(self):
            parsed = urlsplit(self.path)
            params = parse_qs(parsed.query)
            valid = parsed.path == "/callback" and params.get("state") == [state]
            if valid and params.get("code"):
                callback["code"] = params["code"][0]
            elif valid and params.get("error"):
                callback["error"] = params["error"][0]
            self.send_response(200 if valid else 400)
            self.end_headers()
            self.wfile.write(b"Workshop callback received. Return to your terminal.")

    address = urlsplit(REDIRECT)
    try:
        server = HTTPServer((address.hostname, address.port), Handler)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            raise SystemExit(
                f"OAuth callback port {address.port} is busy. "
                "Finish the other tab's browser sign-in, then retry this command."
            ) from exc
        raise
    with server:
        server.timeout = 1
        print("Open the lab sign-in in your browser if it does not open automatically:", flush=True)
        print(url, flush=True)
        if os.environ.get("MCP_LAB_BROWSER") == "isolated":
            open_isolated_browser(url, user)
        else:
            webbrowser.open(url)
        deadline = time.monotonic() + 180
        while not callback and time.monotonic() < deadline:
            server.handle_request()
    if "code" not in callback:
        raise SystemExit("OAuth callback failed or timed out")
    return callback["code"]


def discover_oauth(http):
    response = http.post(MCP_URL, headers={"Accept": ACCEPT}, json={})
    if response.status_code != 401:
        raise SystemExit("Expected a protected server returning HTTP 401")
    challenge = response.headers["WWW-Authenticate"]
    match = re.search(r'resource_metadata="([^"]+)"', challenge)
    if match is None or match.group(1) != RESOURCE_METADATA:
        raise SystemExit("Unexpected protected-resource metadata URL")
    metadata = http.get(match.group(1))
    metadata.raise_for_status()
    resource = metadata.json()
    if resource["resource"] != MCP_URL or resource["authorization_servers"] != [ISSUER]:
        raise SystemExit("Unexpected resource or issuer")
    discovery = http.get(ISSUER_METADATA)
    discovery.raise_for_status()
    provider = discovery.json()
    authorization_url = ISSUER + "/protocol/openid-connect/auth"
    token_url = ISSUER + "/protocol/openid-connect/token"
    if (
        provider["issuer"] != ISSUER
        or provider["authorization_endpoint"] != authorization_url
        or provider["token_endpoint"] != token_url
        or "S256" not in provider.get("code_challenge_methods_supported", [])
    ):
        raise SystemExit("Unexpected issuer metadata")

    return authorization_url, token_url


def sign_in(http, user, client_id, write):
    authorization_url, token_url = discover_oauth(http)
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    scope = f"{READ} {WRITE}" if write else READ
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "scope": scope,
        "resource": MCP_URL,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "login",
        "login_hint": user,
    }
    url = authorization_url + "?" + urlencode(params)
    code = open_authorization(url, state, user)
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": client_id,
        "code_verifier": verifier,
        "resource": MCP_URL,
    }
    response = http.post(token_url, data=form)
    response.raise_for_status()
    token = response.json()
    print(f"Token received for {scope}; expires in {token['expires_in']} seconds.", flush=True)
    login = Login(client_id, token_url)
    login.save_tokens(token)
    if token_username(login.access_token) != user:
        raise SystemExit(f"Expected {user}. Reopen this sign-in in a fresh browser session.")
    return login


def rpc(http, token, method, params, request_id=2):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": ACCEPT,
        "MCP-Protocol-Version": VERSION,
    }
    payload = {"jsonrpc": "2.0", "method": method, "params": params}
    if request_id is not None:
        payload["id"] = request_id
    return http.post(MCP_URL, headers=headers, json=payload)


def show(response):
    print(f"HTTP {response.status_code}")
    if response.headers.get("WWW-Authenticate"):
        print("WWW-Authenticate:", response.headers["WWW-Authenticate"])
    if response.content:
        print(json.dumps(response.json(), indent=2))


def call_tool(http, token, name, arguments):
    return rpc(http, token, "tools/call", {"name": name, "arguments": arguments})


def update_arguments(parts):
    return {"app_id": parts[1], "status": parts[2], "expected_revision": int(parts[3])}


def command_response(http, token, parts):
    if parts == ["list"]:
        return rpc(http, token, "tools/list", {})
    if parts[0] == "lookup" and len(parts) == 2:
        return call_tool(http, token, "lookup_application", {"app_id": parts[1]})
    if parts[0] == "update" and len(parts) in (4, 5):
        args = update_arguments(parts)
        if len(parts) == 5:
            args["approval_id"] = parts[4]
        return call_tool(http, token, "update_status", args)
    if parts in (["list-pending"], ["reviews"]):
        return call_tool(http, token, "list_status_reviews", {})
    if parts[0] in ("show-request", "reviews") and len(parts) == 2:
        return call_tool(http, token, "list_status_reviews", {"request_id": parts[1]})
    if parts[0] in ("approve", "deny") and len(parts) == 2:
        args = {"request_id": parts[1], "decision": parts[0]}
        return call_tool(http, token, "review_status_update", args)
    if parts[0] == "apply" and len(parts) == 2:
        return call_tool(http, token, "apply_status_review", {"request_id": parts[1]})
    return None


def token_username(token):
    # Use the subject returned by Keycloak for display. The MCP server verifies the token.
    try:
        claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.InvalidTokenError:
        return None

    subject = claims.get("sub")
    for username, (user_subject, _) in USERS.items():
        if user_subject == subject:
            return username
    return None


def initialize(http, token):
    hello = {
        "protocolVersion": VERSION,
        "capabilities": {},
        "clientInfo": {"name": WORKSHOP_CLIENT, "version": "1.0"},
    }
    response = rpc(http, token, "initialize", hello, request_id=1)
    show(response)
    if response.status_code == 200:
        rpc(http, token, "notifications/initialized", {}, request_id=None)
    return response.status_code == 200


def needs_approval(response):
    if response.status_code != 200:
        return False
    result = response.json().get("result", {})
    return result.get("isError") and any(
        item.get("text", "").endswith(": APPROVAL_REQUIRED")
        for item in result.get("content", [])
    )


def submit_for_review(http, token, parts):
    arguments = update_arguments(parts)
    tool = "request_status_review"
    response = call_tool(http, token, tool, arguments)
    show(response)
    if response.status_code != 200:
        return
    result = response.json().get("result", {})
    request = result.get("structuredContent")
    if request:
        print(f"Review {request['request_id']} is {request['state']}.")
    elif result.get("isError") and any(
        item.get("text") == f"Unknown tool: {tool}" for item in result.get("content", [])
    ):
        print("Restart the protected MCP server from labs/ to load the Lab 5 review tools.")
        print("Then retry the update in this tab.")


def refresh_was_rejected(response):
    if response.status_code != 400:
        return False
    try:
        payload = response.json()
    except ValueError:
        return False
    return isinstance(payload, dict) and payload.get("error") == "invalid_grant"


def reauthenticate(http, login, username, write):
    try:
        replacement = sign_in(http, username, login.client_id, write)
    except KeyboardInterrupt:
        print("\nSign-in canceled.")
        return login
    except (SystemExit, httpx.HTTPError) as exc:
        print(f"Sign-in failed: {exc}")
        return login
    initialize(http, replacement.access_token)
    return replacement


def shell(http, login, write):
    if sys.stdin.isatty():
        try:
            import readline
        except ImportError:
            pass
        else:
            # Keep arrow-key editing and command history in this session.
            readline.set_auto_history(True)

    initialize(http, login.access_token)
    username = token_username(login.access_token)
    prompt = f"{username}@mcp> " if username else "mcp> "
    print("Commands: lookup ID | update ID STATUS REVISION [APPROVAL] | list | quit")
    print("Read review requests: list-pending | show-request REQUEST_ID")
    print("Decide a request: approve REQUEST_ID (saves change) | deny REQUEST_ID")
    print("Audit: audit (local)")
    while True:
        try:
            parts = shlex.split(input(prompt))
            if not parts:
                continue
            if parts == ["quit"]:
                return
            if parts == ["reauthenticate"] and login.client_id == WORKSHOP_CLIENT:
                login = reauthenticate(http, login, username, write)
                continue
            if parts == ["audit"]:
                store.read_audit()
                continue
            token = login.token_for_request(http)
            response = command_response(http, token, parts)
            if response is None:
                print("Enter a valid workshop command.")
                continue
            show(response)
            if login.client_id != WORKSHOP_CLIENT or parts[0] != "update" or len(parts) != 4:
                continue
            if needs_approval(response):
                submit_for_review(http, token, parts)
        except ValueError:
            print("Check the command arguments. Revision must be an integer.")
        except httpx.HTTPStatusError as exc:
            if refresh_was_rejected(exc.response):
                print(f"Keycloak ended the session for {username}.")
                print("Enter reauthenticate, then open the new URL in a fresh private session.")
            else:
                print(f"Unable to refresh this account (HTTP {exc.response.status_code}).")
        except httpx.RequestError as exc:
            print(f"Request failed: {exc}")
        except (EOFError, KeyboardInterrupt):
            return


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    local_mode = modes.add_parser("local")
    local_mode.add_argument("--file", default=LOCAL_SERVER)
    modes.add_parser("tls")
    remote = modes.add_parser("oauth")
    remote.add_argument("--user", required=True, choices=USERS)
    remote.add_argument("--write", action="store_true")
    kind = remote.add_mutually_exclusive_group()
    kind.add_argument("--short", action="store_true")
    kind.add_argument("--other", action="store_true")
    args = parser.parse_args()
    if args.mode == "local":
        asyncio.run(local(args.file))
    elif args.mode == "tls":
        asyncio.run(tls())
    else:
        client_id = "workshop-short" if args.short else WORKSHOP_CLIENT
        if args.other:
            client_id = "workshop-other"
        with httpx.Client(verify=trust(), trust_env=False) as http:
            login = sign_in(http, args.user, client_id, args.write)
            shell(http, login, args.write)


if __name__ == "__main__":
    main()
