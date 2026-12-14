from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL_SERVER = ROOT / "lab2" / "local_server.py"
STATE = ROOT / ".state"
CA = STATE / "ca.pem"
MCP_URL = "https://localhost:8443/mcp"
ISSUER = "https://localhost:8444/realms/mcp-training"
RESOURCE_METADATA = "https://localhost:8443/.well-known/oauth-protected-resource/mcp"
ISSUER_METADATA = ISSUER + "/.well-known/openid-configuration"
READ = "inventory.read"
WRITE = "inventory.write"
REDIRECT = "http://127.0.0.1:18765/callback"
USERS = {
    "reader-a": ("11111111-1111-4111-8111-111111111111", "ENG-A"),
    "writer-a": ("22222222-2222-4222-8222-222222222222", "ENG-A"),
    "writer-b": ("33333333-3333-4333-8333-333333333333", "ENG-B"),
}
WRITERS = frozenset(USERS[user][0] for user in ("writer-a", "writer-b"))
APPROVERS = frozenset({USERS["writer-a"][0]})
