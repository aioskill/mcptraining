import argparse
import json
from pathlib import Path

from common.settings import MCP_URL, READ, REDIRECT, STATE, USERS, WRITE


SESSION_TTL_SECONDS = 12 * 60 * 60


def scope(name):
    return {
        "name": name,
        "protocol": "openid-connect",
        "attributes": {"include.in.token.scope": "true", "display.on.consent.screen": "false"},
    }


def client(name, audience, lifespan):
    audience_mapper = {
        "name": "inventory audience",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-audience-mapper",
        "config": {"included.custom.audience": audience, "access.token.claim": "true"},
    }
    subject_mapper = {
        "name": "workshop subject",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-sub-mapper",
        "config": {"access.token.claim": "true"},
    }
    return {
        "clientId": name,
        "publicClient": True,
        "standardFlowEnabled": True,
        "directAccessGrantsEnabled": False,
        "redirectUris": [REDIRECT],
        "attributes": {"pkce.code.challenge.method": "S256", "access.token.lifespan": lifespan},
        "defaultClientScopes": [READ],
        "optionalClientScopes": [WRITE],
        "protocolMappers": [audience_mapper, subject_mapper],
    }


def user(name, subject):
    return {
        "id": subject,
        "username": name,
        "firstName": "Training",
        "lastName": name,
        "email": f"{name}@example.invalid",
        "enabled": True,
        "credentials": [{"type": "password", "value": "Workshop123!", "temporary": False}],
    }


realm = {
    "realm": "mcp-training",
    "enabled": True,
    "ssoSessionIdleTimeout": SESSION_TTL_SECONDS,
    "ssoSessionMaxLifespan": SESSION_TTL_SECONDS,
    "clientSessionIdleTimeout": SESSION_TTL_SECONDS,
    "clientSessionMaxLifespan": SESSION_TTL_SECONDS,
    "clients": [
        client("workshop-cli", MCP_URL, "600"),
        client("workshop-short", MCP_URL, "20"),
        client("workshop-other", "https://other.example.invalid/mcp", "600"),
    ],
    "clientScopes": [scope(READ), scope(WRITE)],
    "users": [user(name, subject) for name, (subject, _) in USERS.items()],
}


def main():
    parser = argparse.ArgumentParser(description="Generate the synthetic Keycloak realm.")
    parser.add_argument(
        "output", nargs="?", type=Path, default=STATE / "mcp-training-realm.json"
    )
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(realm, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
