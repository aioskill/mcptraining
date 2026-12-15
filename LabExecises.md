# MCP hands-on workbook

*Seven labs, including a MySQL extension*

Participant: `_______________________________________`    Date: `__________________`

Partner or reviewer: `________________________________`

## What you will build

Inspect a local MCP server, implement inventory capabilities, move the server behind HTTPS, sign in through Keycloak, and collect acceptance evidence for a protected engagement inventory. The exercise uses synthetic data and runs without an LLM account. Commands are written for Bash on Linux.

| Lab | Suggested time | Evidence to keep |
| --- | --- | --- |
| 1 · Architecture and transports | 25 min | Inspector discovery, successful tool call and message trace |
| 2 · Server and client | 35 min | Tool, resource and prompt outputs |
| 3 · TLS | 35 min | Trusted connection, trust failure, hostname failure and certificate dates |
| 4 · OAuth | 45 min | Successful lookup, missing-token challenge, expired 401, missing-write-scope 403 |
| 5 · Capstone | 65 min | Engagement isolation, human review, approved write, replay denial and audit |
| 6 · Read-only MySQL (optional) | 45 min | Schema discovery, natural-language SELECT and proof that writes are blocked |
| 7 · Multi-agent deployment | 20 min | Worker handoff, sandbox controls and recovery |

## Before you start

Use a dedicated Linux workstation or VM with a browser, Python 3.12 or later, nginx, OpenSSL, curl, Docker with Compose, and Node.js. The pinned Inspector requires Node 22.23.4+, 24.22.1+ or 26.12.1+ within its supported version ranges. The full sequence was prepared for Linux with loopback access from the browser. A remote shell on a server and a browser on a different computer have different loopback interfaces.

Open the labs folder next to this workbook and run the shell commands from that folder. Each numbered subdirectory contains the files for its lab. The labs share the Python environment in .venv. Labs 3 to 5 also share generated state in .state. Terminal A runs Python services. Terminal B runs the learner's client. The lab uses ports 8443, 8444, 18080, 18081 and 18765. Run one lab instance per machine.

## Evidence handling

Record observed results and terse excerpts in the worksheets. Share status codes, safe message text, revision numbers and permitted audit fields. Keep tokens, authorization codes, credentials, approval references and TLS private keys out of screenshots and submissions.

## Set up your workstation

*Preflight · Complete before Lab 1*

From the course directory, run [`labs/install.sh`](labs/install.sh) to set up the workshop
on Ubuntu 24.04 x86-64. It installs missing tools, creates the shared `.venv`, and
prepares Inspector, the Docker images, and the optional Lab 6 model. After it finishes,
change to `labs/` and run `source .venv/bin/activate`.

If you are preparing the environment manually, use the commands below to check the
prerequisites, create the Python environment, and cache Inspector and the Lab 4 images.

```bash
cd labs
python3 --version
node --version
nginx -v
openssl version
docker compose version
docker info --format '{{.ServerVersion}}'
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npx -y @modelcontextprotocol/inspector@2.18.0 --version
docker compose -f lab4/compose.yaml pull
ss -ltn '( sport = :8443 or sport = :8444 or sport = :18080 or sport = :18081'\
' or sport = :18765 )'
```

Expect the version checks to succeed and the port check to show no listeners for an unused lab. On Ubuntu, python3-venv provides venv when it is absent. Ask the instructor to release a conflicting port or provide a clean workstation. Use the workstation's existing Docker access policy.

| Directory | Use |
| --- | --- |
| `lab1/` | Trace the actual MCP exchange over `stdio`. |
| `lab2/` | Complete the starter and compare it with the supplied MCP server. |
| `lab3/` | Create the lab certificates and start the nginx TLS reverse proxy. |
| `lab4/` | Generate the Keycloak realm and run the protected MCP server. |
| `lab5/` | Provision approvals, inspect the capstone audit log and try the elicitation demo. |
| `lab6/` | Run the read-only MySQL server, safety checks, and natural-language client. |
| `lab7/` | Deploy and test the coordinator and two sandboxed workers. |
| `common/` | `client.py` exercises the MCP server. `settings.py` holds shared paths, URLs, scopes, and test identities. |

### Revisions

The lab uses mcp 1.30.0 and negotiates MCP 2025-11-25. Course references include the 2026-07-28 revision linked by the TOC. Its Streamable HTTP differs in session and GET behavior. Follow the lab commands as written for the pinned lab.

## Lab 1 · Explore MCP over stdio

*25 minutes*

### Discover and call a tool with MCP Inspector

In Terminal B, tell Inspector to launch [`lab2/local_server.py`](labs/lab2/local_server.py).
This supplied Python MCP server exposes an application lookup tool, an inventory guide,
and an assessment prompt. Inspector starts it over `stdio`, lists its tools, and calls
`lookup_application` with the ID you supply.

```bash

source .venv/bin/activate

npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method tools/list -- .venv/bin/python lab2/local_server.py

npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method tools/call --tool-name lookup_application \
  --tool-arg app_id=APP-100 -- .venv/bin/python lab2/local_server.py
```

Expect lookup_application in tools/list. Its input schema requires app_id as a string. Its output schema includes app_id, name and status. The call should show structuredContent with APP-100, Claims Portal and in_review, plus isError false. SDK diagnostics may appear alongside the shell output on stderr.

### List and read resources

List the resources advertised by the server. Then read the inventory guide using the
`uri` returned by the list command.

```bash
npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method resources/list -- .venv/bin/python lab2/local_server.py

npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method resources/read --uri 'inventory://guide' \
  -- .venv/bin/python lab2/local_server.py
```

Expect `inventory://guide` in the list. The read command returns the guide text, which
explains the `APP-NNN` identifier format and lists the three application statuses.

### List and render prompts

List the available prompts and their arguments. Then render the `assessment` prompt for
`APP-100` by passing its required `app_id` argument.

```bash
npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method prompts/list -- .venv/bin/python lab2/local_server.py

npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method prompts/get --prompt-name assessment --prompt-args app_id=APP-100 \
  -- .venv/bin/python lab2/local_server.py
```

Expect `assessment` with a required `app_id` argument in the list. The get command returns
a rendered message starting with “Assess APP-100.” Inspector displays the prompt text.
A host can pass that text to a model in a later step.

### Read the messages directly

[`lab1/trace_stdio.py`](labs/lab1/trace_stdio.py) launches the same server and prints
the JSON-RPC requests and responses for initialization, tool discovery, and a tool call.
Use this trace to see what travels over `stdio`.

```bash
.venv/bin/python -m lab1.trace_stdio
```

Find initialize and its matching response. Note the negotiated revision and the capabilities advertised by the server. Find notifications/initialized and check whether it has an id. Then record the method and ID for discovery and for the call.

| Question | Your observation |
| --- | --- |
| Who starts the server process? | `__________________________________` |
| Which field connects each response to a request? | `__________________________________` |
| What is the negotiated protocol version? | `__________________________________` |
| Which capabilities did the server announce? | `__________________________________` |
| What field tells you the call succeeded? | `__________________________________` |

### Troubleshooting

If Inspector reports server_exited or ENOENT, check that the command comes after -- and that .venv/bin/python works from the labs directory. If the Wire trace fails to parse a line, inspect stdout for accidental print statements. If Node reports an unsupported engine, switch to a supported version before continuing.

## Lab 2 · Build and test an MCP server

*35 minutes*

In Lab 1 you inspected a server that was already written. In this part you complete your
own server with a tool, a resource, and a prompt. Run every shell command in this lab
from the `labs/` directory, with the workshop setup completed.

| File | What you do with it |
| --- | --- |
| `lab2/starter.py` | Provides sample records, a lookup stub, and a place to add the resource and prompt. |
| `lab2/participant.py` | Your copy of the starter. Add the three MCP capabilities and test them here. |
| `lab2/local_server.py` | A completed MCP server with sample application records. Lab 1 uses it, and you can compare it with your code. |

### Step 1 · Copy the starter

Run this from `labs/`. If you already have a participant file, this keeps your edits.

```bash
if [ ! -f lab2/participant.py ]; then
  cp lab2/starter.py lab2/participant.py
fi
```

### Step 2 · Implement the tool, resource, and prompt

Open `lab2/participant.py` in your editor. Make these three edits:

1. Add `import re` above the existing imports.
2. Inside `lookup_application`, replace the `raise ToolError("TODO...")` line. Check
   the ID with `re.fullmatch(r"APP-[0-9]{3}", app_id)`. Raise `INVALID_APP_ID` for
   a malformed ID and `NOT_FOUND` if `RECORDS.get(app_id)` returns no record.
   For a match, return a dictionary with `app_id`, `name`, and `status`.
3. Replace the last TODO comment above the `if __name__ == "__main__":` block with
   two functions. Decorate `inventory_guide()` with
   `@mcp.resource("inventory://guide")` and return the ID and status conventions.
   Decorate `assessment(app_id: str)` with `@mcp.prompt()` and return a message
   that mentions the supplied ID and asks for evidence. Save the file.

<details>
<summary>Show the completed participant.py</summary>

```python
import re

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

mcp = FastMCP("Participant Inventory")
RECORDS = {"APP-100": ("Claims Portal", "in_review"), "APP-200": ("Billing Gateway", "draft")}


@mcp.tool()
def lookup_application(app_id: str) -> dict[str, str]:
    """Look up one synthetic application by its APP-NNN identifier."""
    if not re.fullmatch(r"APP-[0-9]{3}", app_id):
        raise ToolError("INVALID_APP_ID: use APP-NNN")
    record = RECORDS.get(app_id)
    if record is None:
        raise ToolError("NOT_FOUND: no matching application")
    name, status = record
    return {"app_id": app_id, "name": name, "status": status}


@mcp.resource("inventory://guide")
def inventory_guide() -> str:
    return "Use APP-NNN. Statuses are draft, in_review and approved."


@mcp.prompt()
def assessment(app_id: str) -> str:
    return f"Assess {app_id} using inventory evidence. Label unknowns."


if __name__ == "__main__":
    mcp.run()
```

</details>

### Step 3 · Run the Python client against your file

[`common/client.py`](labs/common/client.py) is the workshop's reusable MCP client.
In `local` mode it starts the server file you pass with `--file`, lists its tools,
reads the inventory guide, renders the assessment prompt, and tests three IDs.

```bash
.venv/bin/python -m common.client local --file lab2/participant.py
```

The client starts and stops your server as a subprocess over `stdio`. Run this command
in one terminal. The prompt check renders the template without calling a language model.

| Output | What to look for |
| --- | --- |
| `tools:` | `lookup_application` is listed. |
| `resource:` | The guide shows the accepted ID format and status values. |
| `prompt:` | The rendered text includes `APP-100`. |
| `APP-100 error=False` | The record contains `Claims Portal` and `in_review`. |
| `not-an-id error=True` | The result contains `INVALID_APP_ID`. |
| `APP-999 error=True` | The result contains `NOT_FOUND`. |

If the client stops at the resource or prompt check, confirm the exact URI
`inventory://guide`, the prompt name `assessment`, and its argument `app_id`.
A traceback before the client connects usually means a syntax, indentation, or import
error in `participant.py`. Check your result against the reference with
`.venv/bin/python -m common.client local`.

**Optional schema check.** Compare the dictionary returned by your tool with the
`Application` model used by the reference server. To examine its named fields in
`outputSchema`, list the tools for the two files in Inspector.

```bash
npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method tools/list -- .venv/bin/python lab2/participant.py

npx -y @modelcontextprotocol/inspector@2.18.0 --cli \
  --method tools/list -- .venv/bin/python lab2/local_server.py
```

## Lab 3 · Deploy Streamable HTTP behind TLS

*35 minutes · Part A*

### Follow an MCP request through nginx

```mermaid
sequenceDiagram
    participant Client as Python client (TLS mode)
    participant Proxy as nginx (port 8443)
    participant Server as Python MCP server (port 18081)

    Client->>Proxy: Start TLS for localhost
    Proxy-->>Client: Present the localhost certificate
    Note over Client: Verify the certificate against .state/ca.pem<br/>and check that it matches localhost
    Client->>Proxy: Send the MCP request over HTTPS to /mcp
    Note over Proxy: TLS terminates here
    Proxy->>Server: Forward the request over loopback HTTP
    alt Python server is running
        Server-->>Proxy: MCP response over HTTP
        Proxy-->>Client: MCP response over HTTPS
    else Python server is stopped
        Proxy-->>Client: HTTP 502 Bad Gateway over HTTPS
    end
```

The client uses HTTPS to reach nginx. Nginx uses plain HTTP for the local hop to the
Python server. If the Python server stops, nginx can still complete TLS and report
that the upstream is unavailable.

### Start the HTTP upstream and the reverse proxy

**Terminal A.** Run `lab2/local_server.py --http` to serve the inventory MCP tools
over Streamable HTTP on loopback port `18081`. Keep this process running.

```bash
.venv/bin/python lab2/local_server.py --http
```

**Terminal B.** [`lab3/tls.sh`](labs/lab3/tls.sh) sets up the HTTPS entry point
in front of that Python server:

1. It creates a workshop certificate authority and signs a server certificate
   for `localhost` if the certificate files are missing. It stores the files in
   `.state/`, including the trust certificate `.state/ca.pem` and nginx's
   certificate and private key, `.state/server.pem` and `.state/server.key`.
2. It writes and checks `.state/nginx.conf`, then starts a private nginx
   instance. Nginx receives HTTPS on `localhost:8443` and forwards the decrypted
   request over loopback HTTP to the Python server on port `18081`.
3. It also configures `localhost:8444` for Lab 4. That listener forwards to
   Keycloak on loopback port `18080` once you start Keycloak.

```bash
bash lab3/tls.sh
```

Run the workshop client in `tls` mode to test the connection through nginx.
The client trusts `.state/ca.pem` for this connection and verifies the certificate
for `localhost`. Expect the same lookup, resource, and prompt results as Lab 2.

```bash
.venv/bin/python -m common.client tls
```

### Inspect the certificate and verify hostname

```bash
openssl x509 -in .state/server.pem -noout \
  -subject -issuer -dates -ext subjectAltName

openssl verify -CAfile .state/ca.pem \
  -verify_hostname localhost .state/server.pem

openssl s_client -connect localhost:8443 -servername localhost \
  -CAfile .state/ca.pem -verify_hostname localhost \
  -verify_return_error </dev/null
```

Expect DNS:localhost in the SAN, .state/server.pem: OK from openssl verify, and Verify return code: 0 (ok) from s_client. The date values depend on when you issued the certificate.

| Hop | Port | Plaintext or TLS? | Who verifies the peer? |
| --- | --- | --- | --- |
| Client → nginx | 8443 | `__________________` | `__________________` |
| nginx → Python | 18081 | `__________________` | `__________________` |
| Browser → nginx for IdP | 8444 | `__________________` | `__________________` |

## Lab 3 · Prove the failed TLS cases

*35 minutes · Part B*

### Test an untrusted issuer and a mismatched hostname

In Terminal B run these commands individually. Each should fail with curl exit 60 in a clean lab. Run the exit status check immediately after its curl command.

```bash
curl -sS https://localhost:8443/mcp
printf 'curl exit = %s\n' "$?"

curl -sS --cacert .state/ca.pem https://127.0.0.1:8443/mcp
printf 'curl exit = %s\n' "$?"
```

The first command uses the default trust store, which should have no lab CA. If an earlier setup added this CA system-wide, use a fresh lab environment for this check. The second command trusts the CA but connects via an IP address absent from the leaf SAN. Both failures take place before an HTTP status from MCP.

| Check | Expected | Observed and short explanation |
| --- | --- | --- |
| Trusted SDK client | Successful MCP exchange | `__________________` |
| Default trust store | Unknown issuer or unable to verify chain | `__________________` |
| Trusted CA, IP URL | Name mismatch | `__________________` |
| Validity | Clock falls within notBefore and notAfter | `__________________` |


The following curl verification should work
```bash
$ curl -sS --cacert .state/ca.pem https://localhost:8443/mcp
```


### Debug path

For connection refused, confirm listener and port. For HTTP 502, check the Python server in Terminal A and the nginx error log at .state/nginx-error.log. If nginx itself fails to start, review the configuration test emitted by lab3/tls.sh and verify directory permissions. Do not rerun the script while its own listeners are already running.

### Transition to Lab 4

Stop the unprotected Python upstream with Ctrl+C in Terminal A. Keep nginx running. The protected Python service uses the same upstream address. Its incoming token policy and session handling are separate from the TLS proxy.

## Lab 4 · Start the protected stack

*45 minutes · Part A*

### Start Keycloak and the protected Python upstream

**Terminal B.** Start Keycloak in the background. The `--wait` flag waits for
Keycloak's health check. Before Keycloak starts, the Compose realm service runs
[`lab4/setup_realm.py`](labs/lab4/setup_realm.py) to generate the lab users,
clients, and scopes.

```bash
docker compose -f lab4/compose.yaml up -d --wait
```

Continue when Compose reports Keycloak as `Healthy`.

**Terminal A.** Start [`lab4/protected_server.py`](labs/lab4/protected_server.py)
after stopping the Lab 3 Python server. This MCP server listens on the same upstream
port, `18081`, and checks bearer tokens, scopes, and application permissions. Leave
the server running in Terminal A and keep nginx and Keycloak running through Lab 5.

```bash
.venv/bin/python -m lab4.protected_server
```

### Prepare a browser with the scoped lab CA

Run the following commands in the same Bash session from `labs/`. They configure a
temporary Chrome home that trusts the lab's CA. If your instructor provided a
disposable browser profile that already trusts `.state/ca.pem`, use it for sign-in.

Create a temporary directory and save its path for the remaining commands:

```bash
LAB_BROWSER_HOME="$(mktemp -d)"
```

Create the directory for the browser's certificate database:

```bash
mkdir -p "$LAB_BROWSER_HOME/.pki/nssdb"
```

Initialize the certificate database. The `--empty-password` option avoids a password
prompt for this disposable lab profile.

```bash
certutil -N -d "sql:$LAB_BROWSER_HOME/.pki/nssdb" --empty-password
```

Import the lab CA into that database. The `-i` flag points to the CA certificate
created in Lab 3. This is the certificate Chrome uses to verify the lab HTTPS endpoints.

```bash
certutil -A -d "sql:$LAB_BROWSER_HOME/.pki/nssdb" \
  -n 'MCP Workshop CA' -t 'C,,' -i "$PWD/.state/ca.pem"
```

Launch Chrome with the temporary home and profile. The command opens Keycloak's
discovery document. You should see JSON without a certificate warning.

```bash
HOME="$LAB_BROWSER_HOME" google-chrome \
  --user-data-dir="$LAB_BROWSER_HOME/chrome" \
  https://localhost:8444/realms/mcp-training/.well-known/openid-configuration
```

Use a fresh Incognito window in this profile for each sign-in and close it after
the callback. Keep the browser and the Python client on the same machine.

### Synthetic users

| User | Engagement | Local write role |
| --- | --- | --- |
| reader-a | ENG-A | No |
| writer-a | ENG-A | Yes |
| writer-b | ENG-B | Yes |

All three disposable users have the password Workshop123!. Use only within the workshop environment. The --user argument fills a sign-in hint. Your browser sign-in determines the actual identity.

## Lab 4 · Trace OAuth discovery and sign in

*45 minutes · Part B*

### Confirm discovery before starting the client

Run the following commands one at a time from `labs/`. They show how the client finds
Keycloak before it opens the browser. You do not need an access token for these checks.

#### 1 · Request the protected MCP endpoint without a token

`--cacert` makes curl trust the lab CA for this request. The `-i` flag shows the
response headers, including the bearer challenge. The request sends an empty JSON
object with `-d '{}'` and no access token so you can observe the challenge.

```bash
curl -sS -i --cacert .state/ca.pem -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' -d '{}' \
  https://localhost:8443/mcp
```

**Expected response** (selected lines):

```http
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer resource_metadata="https://localhost:8443/.well-known/oauth-protected-resource/mcp"

{"error":"missing_token"}
```

This `401` is the expected result. TLS succeeded and the protected endpoint received
your request. It rejected the request because there was no bearer token. The
`WWW-Authenticate` header tells the client where to look next.

#### 2 · Read the MCP resource metadata

Use the URL from `resource_metadata` in the previous response. The `-f` flag makes
curl report an HTTP error as a command failure. This request should succeed and show
which authorization server issues tokens for the MCP endpoint.

```bash
curl -fsS --cacert .state/ca.pem \
  https://localhost:8443/.well-known/oauth-protected-resource/mcp
```

**Expected JSON** (formatted here for readability):

```json
{
  "resource": "https://localhost:8443/mcp",
  "authorization_servers": ["https://localhost:8444/realms/mcp-training"],
  "scopes_supported": ["inventory.read", "inventory.write"],
  "bearer_methods_supported": ["header"]
}
```

`resource` identifies the MCP endpoint. `authorization_servers` points to the
Keycloak realm that issues its tokens. The resource advertises separate read and
write scopes and expects the token in the `Authorization` header.

#### 3 · Read the Keycloak discovery document

Take the Keycloak realm URL from `authorization_servers` and append
`/.well-known/openid-configuration`. This gives the client the URLs it needs
to start sign-in and exchange the authorization code.

```bash
curl -fsS --cacert .state/ca.pem \
  https://localhost:8444/realms/mcp-training/.well-known/openid-configuration
```

Expect JSON containing these fields:

| Field | Expected value or signal |
| --- | --- |
| `issuer` | `https://localhost:8444/realms/mcp-training` |
| `authorization_endpoint` | The issuer URL followed by `/protocol/openid-connect/auth`. The browser starts sign-in here. |
| `token_endpoint` | The issuer URL followed by `/protocol/openid-connect/token`. The client exchanges its code and verifier here. |
| `jwks_uri` | The issuer URL followed by `/protocol/openid-connect/certs`. It publishes the token-signing public keys. |
| `code_challenge_methods_supported` | Includes `S256`, the PKCE method used by this lab. |

Record the `401` challenge, the MCP resource URL, the Keycloak issuer, and whether
`S256` is present. If all three responses match, proceed to sign-in. The Python
client repeats these discovery requests automatically.

### Sign in and test a read token

`common/client.py` discovers Keycloak, starts sign-in with PKCE, and exchanges the
returned code for a token. `BROWSER=/bin/true` prevents it from opening your default
browser, so you can paste the printed URL into the temporary Chrome profile. The
`--user reader-a` option pre-fills a login hint. Your browser sign-in determines
which account receives the token.

```bash
BROWSER=/bin/true .venv/bin/python -m common.client oauth --user reader-a
```

Copy the authorization URL into the trusted browser. At the Keycloak sign-in page,
enter these disposable lab credentials:

- **Username** `reader-a`
- **Password** `Workshop123!`

After signing in, return to Terminal B and wait for `reader-a@mcp>`. The prompt
shows the account you signed in with. Enter this first command to test read access:

```text
lookup APP-100
```

Expect HTTP `200` and a structured result for Claims Portal. Then try changing the
application status with the same read token. The final `1` is the expected current
revision of the sample record.

```text
update APP-100 approved 1
```

Expect HTTP `403` and a bearer challenge indicating the missing `inventory.write`
scope. Record the result below.

| Evidence field | Your observation |
| --- | --- |
| Resource URL and issuer | `______________________________` |
| Valid lookup status and application name | `______________________________` |
| Write denial status and reason | `______________________________` |

## Lab 4 · Test expiry and audience

*45 minutes · Part C*

### Close the previous client session

If Terminal B still shows the `mcp>` prompt from the read-token test, enter:

```text
quit
```

Once you are back at the Bash prompt, continue with the expiry test. Leave nginx,
Keycloak, and the protected MCP server running so the new client can sign in.

### Expired token

The `--short` flag selects the Keycloak client that issues a 20-second access token.
Start the client and sign in again as `reader-a`.

```bash
BROWSER=/bin/true .venv/bin/python -m common.client oauth --user reader-a --short
```

After the `mcp>` prompt appears, wait 25 seconds, then try the same lookup.
The client keeps the token in memory so the server can reject it after expiry.

```text
lookup APP-100
```

Expect HTTP `401`, `expired_token` in the body, and `invalid_token` in the bearer
challenge. If the token already expired during initialization, you can still
run the lookup to record the result. Enter `quit` when finished.

### Optional isolation of the audience check

`--other` selects a registered client that gets a token intended for a different
resource. Sign in and watch the response to MCP initialization.

```bash
BROWSER=/bin/true .venv/bin/python -m common.client oauth --user reader-a --other
```

Expect HTTP `401` with `invalid_token`. Enter `quit` when finished. Explain why a
correctly signed token from the same issuer can still fail the audience check.

| Failure | HTTP status | Why your token was rejected |
| --- | --- | --- |
| Short-lived token after expiry | `__________` | `__________________________` |
| Optional wrong audience | `__________` | `__________________________` |

### Troubleshooting

A callback timeout often means the browser is on a different machine or the
URL was not opened in time. For `Invalid parameter: redirect_uri`, cancel the
pending sign-in and open the fresh URL from the current client. The workshop
realm registers `http://127.0.0.1:18765/callback` for every account. If port
`18765` is busy, finish the sign-in in the other tab before retrying. If
discovery fails, check nginx, Keycloak, and the exact issuer URL. If the browser
shows a certificate warning, fix lab CA trust before continuing.

## Lab 5 · Prove engagement isolation

*65 minutes · Part A*

### Terms used in this lab

| Term | Meaning in the lab |
| --- | --- |
| Inventory | The catalog of application records. Each record has an application ID, name, engagement, status, and revision. |
| Application | One item in the inventory, such as Claims Portal (`APP-100`). It is a software system, not an OAuth client. |
| Engagement | The access boundary that groups users and applications. `ENG-A` contains `reader-a`, `writer-a`, and `APP-100`; `ENG-B` contains `writer-b` and `APP-200`. |
| Actor | The signed-in user verified from the bearer token. The CLI shows a username such as `writer-a`; the server records the token subject ID in its audit table. Each lab user belongs to one engagement. |
| Scope and role | `inventory.read` and `inventory.write` are token scopes. The server separately identifies writers and approvers. A write needs both the write scope and the server's writer permission. |
| Application status | The application's current value: `draft`, `in_review`, or `approved`. This is separate from a review request's decision state. |
| Revision | A number that increases when an application changes. The writer supplies the expected revision so a stale change cannot overwrite a newer one. |
| Review request | A proposed status change awaiting an approver. It has its own request ID and state, such as `pending`, `denied`, or `applied`. A pending request does not change the application status. |
| Audit event | A record of who attempted an action, which engagement it concerned, and whether the server allowed or denied it. |

If you know CRM terminology, an engagement is **closest to a customer account or
customer workspace as an access boundary**. It is not a customer record in this
exercise: the database has no customer table, and a real customer could have
several engagements or projects. Here `ENG-A` and `ENG-B` are simply two
separate groups of users and application records. The approver has a narrow
exception to inspect an application in another engagement while its review
request is pending.

Keep nginx, Keycloak, and the protected MCP server running from Lab 4. If you
see `Unknown tool: request_status_review`, the client reached a protected
server that started before the review tools were added. In the terminal running
the protected server, press Ctrl+C. From `labs/`, start it again.

```bash
 rm -rf .state/inventory.sqlite3
.venv/bin/python -m lab4.protected_server
```

At your existing `mcp>` prompt, enter `list` and look for
`request_status_review`. Then retry the update in the writer's tab.

### Open three terminal tabs

If you already have client tabs open from an earlier run, enter `quit` in each
tab and start the three commands below. Restarting the protected MCP server
does not change which browser profile an existing client used at sign-in.

Run one of the following commands in each tab, from `labs/`. Finish the browser
sign-in and wait for the `mcp>` prompt before starting the next sign-in. The
three sign-ins share one temporary callback port. The client opens Chrome with
a separate profile for each account and installs the lab CA in each profile.
Use the browser window opened by that account's command for its sign-in.
Keep each browser profile attached to its own account. The generated profiles
are under `labs/.state/browser-homes/`.
Keep all three **terminal** tabs open. Each tab refreshes its own login
automatically, and the prompt shows its account. In the updated workshop realm,
each active sign-in lasts up to 12 hours. The client refreshes its 10-minute
access token during that session. To load the session settings into an older
running fixture, follow the restart steps in the [Lab 4 README](labs/lab4/README.md).

If Keycloak ends a session and rejects its refresh token, enter the following
command in the affected tab. Sign in using the account's browser window, then
retry your last command. Review requests stay on the MCP server and keep their IDs.

```text
reauthenticate
```

| Terminal tab | Keycloak username | Lab password | Engagement | Role |
| --- | --- | --- | --- | --- |
| Reader | `reader-a` | `Workshop123!` | ENG-A | Reader |
| Writer | `writer-b` | `Workshop123!` | ENG-B | Writer |
| Approver | `writer-a` | `Workshop123!` | ENG-A | Writer and approver |

**Reader tab**

```bash
MCP_LAB_BROWSER=isolated .venv/bin/python -m common.client oauth --user reader-a
```

Wait for `reader-a@mcp>`.

**Writer tab**

```bash
MCP_LAB_BROWSER=isolated .venv/bin/python -m common.client oauth --user writer-b --write
```

Wait for `writer-b@mcp>`.

**Approver tab**

```bash
MCP_LAB_BROWSER=isolated .venv/bin/python -m common.client oauth --user writer-a --write
```

Wait for `writer-a@mcp>`. Move among the three tabs throughout the lab.

### Predict outcomes

| Account | Read APP-100 | Read APP-200 | Submit own update for review | Approve or deny |
| --- | --- | --- | --- | --- |
| `reader-a` | Allow | Deny | Deny | Deny |
| `writer-b` | Deny | Allow | Allow | Deny |
| `writer-a` | Allow | Allow while APP-200 has a pending review request | Allow | Allow for both writers, including own requests |

A fresh inventory starts Claims Portal (`APP-100`, ENG-A) at `in_review`
and Billing Gateway (`APP-200`, ENG-B) at `draft`, both at revision `1`.
If you have run the lab before, use the live revision from `lookup` and
choose a target different from the current status. To start with the sample
revisions again, see [Reset Lab 5](#reset-lab-5).

### Test reader-a

In the **Reader** tab, look up Claims Portal.

```text
lookup APP-100
```

Expect HTTP `200` and the Claims Portal record. Try to update it with the same token.

```text
update APP-100 approved 1
```

Expect HTTP `403` with `insufficient_scope`. The token lacks `inventory.write`.

### Test writer-b

In the **Writer** tab, look up Billing Gateway and record its revision.

```text
lookup APP-200
```

Expect HTTP `200` and the Billing Gateway record. Now look up the other engagement's record.

```text
lookup APP-100
```

Expect the tool error `NOT_ACCESSIBLE`. An unknown ID returns the same error.

Propose marking Billing Gateway as `approved` before there is sign-off evidence.
Replace `1` with the live revision if needed.

```text
update APP-200 approved 1
```

Expect `APPROVAL_REQUIRED`, followed by a second response that creates the
pending review request. The record is still unchanged. Save that request ID as
`REQUEST_B` for Part C.

#### Where to find the review request ID

Look at the last line printed by `update` in the writer's tab.

```text
Review 09c9f9d471b4 is pending.
```

The request ID is the 12-character value between `Review` and `is pending`.
You can also copy it from the second response's `structuredContent.request_id`
field. Replace the entire placeholder `REQUEST_A`, `REQUEST_B`, or
`REQUEST_C` with the ID from the matching update. For example, if the ID for
`REQUEST_B` is `09c9f9d471b4`, type this at `writer-a@mcp>`.

```text
show-request 09c9f9d471b4
```

The request can show `state: "pending"` and `status: "approved"` at the
same time. `state` is the review decision so far. `status` is the proposed
target for APP-200, and `revision: 1` is the expected record revision. For an
open request, `current_record` shows the application's live status and
revision. After a fresh reset, it looks like this.

```json
{
  "current_record": {
    "app_id": "APP-200",
    "name": "Billing Gateway",
    "status": "draft",
    "revision": 1
  }
}
```

In the **Writer** tab, verify the live record with an inventory lookup.

```text
lookup APP-200
```

After a fresh reset, APP-200 is `draft` at revision `1`. It becomes `approved`
at revision `2` when `writer-a` approves this request.

If `show-request` returns `INVALID_REQUEST_ID`, copy the 12-character ID from
the update output and try again. `REVIEW_NOT_FOUND` means the current account
has no accessible request with that ID. The approver can also find pending
requests with `list-pending` in Part C.

### Test writer-a

In the **Approver** tab, look up the ENG-A record and record its revision.

```text
lookup APP-100
```

Expect Claims Portal. Then try the ENG-B record.

```text
lookup APP-200
```

Expect Billing Gateway while `REQUEST_B` is pending. The approver can read the
linked record for the duration of its pending review. Use
`show-request REQUEST_B` with the actual request ID to compare the live
`current_record` with the proposed change.

## Lab 5 · Approve a change as writer-a

*Part B*

### How the MCP server enforces approval

In [`lab4/protected_server.py`](labs/lab4/protected_server.py), each command uses
the bearer token for its terminal tab. The server verifies the token and derives
the caller's subject and engagement. When a write requires approval, the client
saves a request on the server. Only `writer-a` can decide a request. When
`writer-a` enters `approve`, the server saves the exact change requested by the
original writer, scoped to that writer's engagement.

| Table | What it stores |
| --- | --- |
| `inventory` | The application, engagement, current status, and revision. |
| `review_request` | The request ID, writer, engagement, application, proposed status, expected revision, and decision state. |
| `approval` | The single-use internal reference for that exact change. |
| `audit` | The verified actor, engagement, action, decision, and reason. |

Approval creates and consumes the internal reference, updates the inventory,
increments the revision, and marks the request as applied in one transaction.
The REPL displays the review ID so the terminals can refer to the same request.
The audit records a review event for the approver and an update event linked
to the original writer.

### Propose and approve

In the **Approver** tab, enter the target and revision from Part A.

```text
update APP-100 approved 1
```

Expect `APPROVAL_REQUIRED` followed by `Review … is pending.` Copy the new
ID from the `APP-100` update and use it in place of `REQUEST_A` below.
Inspect the saved writer, target, and revision.

```text
show-request REQUEST_A
```

Approve your own request.

```text
approve REQUEST_A
```

Expect `state: "applied"` and a `change` with status `approved` and a revision
one higher than before. Repeat the approval to check that retrying returns the
same result and leaves the revision unchanged.

```text
approve REQUEST_A
```

Check the final status and revision.

```text
lookup APP-100
```

## Lab 5 · Deny and approve a writer-b request

*Part C · Human-in-the-loop review*

### List pending approvals as writer-a

In the **Approver** tab at `writer-a@mcp>`, list the requests waiting for a decision.

```text
list-pending
```

This lists requests still waiting for a decision from both writers. Each entry
shows the `request_id`, writer, engagement, proposed status, expected revision,
and the linked application's current status and revision under `current_record`.
Copy the ID for the proposal you want to inspect. Use
`show-request REQUEST_ID` to look up a specific request, including one that already
has a decision.

### Deny premature sign-off

In the **Writer** tab, use the ID printed by the `APP-200` update in Part A
in place of `REQUEST_B` in the following commands.

```text
approve REQUEST_B
```

Expect `APPROVAL_ROLE_REQUIRED`. In the **Approver** tab, open the same
request and check the writer, engagement, target status, and revision.

```text
show-request REQUEST_B
```

In the **Approver** tab, deny the request because sign-off evidence is missing.

```text
deny REQUEST_B
```

Expect `state: "denied"` and `change: null`. Stay in the **Approver** tab
(`writer-a@mcp>`) and verify the recorded decision.

```text
show-request REQUEST_B
```

Still in the **Approver** tab, try to look up Billing Gateway.

```text
lookup APP-200
```

Expect `NOT_ACCESSIBLE` if this was APP-200's last pending request. Closing
that request ends the approver's temporary lookup access. Now switch to the
**Writer** tab (`writer-b@mcp>`) and look up Billing Gateway there.

```text
lookup APP-200
```

Expect the same status and revision you recorded before the request. In a fresh
lab, that is `draft` at revision `1`.

### Approve the corrected request

In the **Writer** tab, propose `in_review` to mark the assessment as started.
If the record is already `in_review`, use `draft` to reopen it for reassessment.
Use the live revision.

```text
update APP-200 in_review 1
```

Copy the ID from the new `Review … is pending.` line. Use it in place of
`REQUEST_C` in the following commands. In the **Approver** tab, inspect it.

```text
show-request REQUEST_C
```

Approve the corrected request in the **Approver** tab.

```text
approve REQUEST_C
```

Expect `state: "applied"` and a revision one higher than before. Confirm the
saved change in the **Writer** tab, which has read access to APP-200.

```text
lookup APP-200
```

## Lab 5 · Inspect the audit trail

*Part D*

In any lab tab, read the audit events with the local workshop command. It reads
the local SQLite file using filesystem permissions.

```text
audit
```

For the ENG-B approval, find `writer-a` as the approver and `writer-b` as the
writer. Match subject UUIDs to usernames using
[`common/settings.py`](labs/common/settings.py). Keep credentials, tokens, and
internal approval references out of your evidence.

| Evidence case | Expected decision and reason |
| --- | --- |
| Read-only token tries an update | deny / `insufficient_scope` |
| Cross-engagement lookup | deny / `not_accessible` |
| Approver reads a record with a pending request | allow / `pending_review` |
| Write without approval | deny / `approval_required` |
| `writer-b` attempts approval | deny / `approval_role_required` |
| `writer-a` denies a proposal | deny / `review_denied` |
| `writer-a` issues approval | allow / `reviewed` |
| Original writer's update succeeds | allow / `approved` |

When finished, enter this in each tab.

```text
quit
```

### Debrief

1. Why does an out-of-engagement lookup return a tool error while a scope failure returns HTTP 403?
2. Which fields bind the approval to one change, and what does the revision protect against?
3. How would you change the role policy if a production control required an independent reviewer?
4. Which audit events show the reviewer and writer for the ENG-B exercise?

### Submission

Submit the two outcomes for APP-200, the relevant audit event IDs, and an
architecture sketch showing the TLS termination boundary. Explain why the
revision changed exactly once.

### Reset Lab 5

To repeat the exercise from revision `1`, first stop the protected MCP server
with Ctrl+C in its terminal. From `labs/`, move the current database to a
backup directory. This preserves the inventory, review requests, and audit
trail from your previous run.

```bash
# Save the current Lab 5 database before reseeding the exercise.
backup_dir=$(mktemp -d .state/lab5-backup.XXXXXX) &&
  mv .state/inventory.sqlite3 "$backup_dir/"
```

Start the protected server again from `labs/`. It creates a fresh database
with APP-100 and APP-200 at revision `1`.

```bash
.venv/bin/python -m lab4.protected_server
```

To reset Keycloak sign-ins or reload session settings, use the separate
[Keycloak reset command](labs/lab4/README.md) from Lab 4.

## Lab 5 · Ask the user to confirm (elicitation)

*Part E · Optional · 15 min*

Part C used a second person to approve a change. **Elicitation** is the lighter
pattern: while a tool is running, the MCP server pauses and asks the *same* user
a question through the client. The client shows the question, the user answers,
and the tool continues. No login, token or second account is involved, so this
part runs on its own and does not need the protected stack.

| Term | Meaning |
| --- | --- |
| Elicitation | A server-to-client request for input from the user during a tool call. |
| Form | The question and its fields. The client builds the prompt from the server's schema. Fields are simple: text, number, yes/no or a choice. |
| Action | The user's answer: \`accept\` (with the form values), \`decline\` (no) or \`cancel\` (dismissed without choosing). |
| Capability | A client announces during \`initialize\` that it can answer elicitation. A server must not ask a client that has not. |

From \`labs/\`, read the two files first. In \`lab5/elicit_server.py\`, find the
\`ctx.elicit(...)\` call in \`retire_application\`. In \`lab5/elicit_client.py\`, find
the callback that answers it.

### Say yes, then say no

Run the client and answer the question yourself.

\`\`\`bash
.venv/bin/python lab5/elicit_client.py
\`\`\`

Enter \`yes\` and a reason. Expect \`Retired APP-100\` and the later lookup to show
\`retired\`. Run it again, enter \`no\`, then once more and press Enter without typing.
Expect \`Not retired: the user chose decline\` and then \`cancel\`, with the status
still \`in_review\`. The server restarts with each run, so the record resets.

### Connect without elicitation support

\`\`\`bash
.venv/bin/python lab5/elicit_client.py --no-elicitation
\`\`\`

Expect \`isError=True\` with \`CONFIRMATION_UNAVAILABLE\` and an unchanged record.
The server fails closed: when it cannot ask, it does not act.

### Debrief

1. Which two answers leave the record unchanged, and how does the server tell them apart from \`accept\`?
2. Why does the tool refuse to continue when the client cannot ask?
3. Run \`--answer accept\`. No person was asked. What does this show about relying on elicitation as the only protection for a risky action? Which Lab 5 control still applies to a real deployment?
4. The MCP specification says a server must not use a form to request passwords or API keys. Where should such a secret be collected instead?

## Capstone evidence sheet

*Complete before cleanup*

| Acceptance criterion | Pass / Fail / Unrun | Evidence reference |
| --- | --- | --- |
| Trusted HTTPS connection | `__________` | `__________________________` |
| Trust failure and hostname rejection | `__________` | `__________________________` |
| Valid read token and lookup | `__________` | `__________________________` |
| Expired token receives 401 | `__________` | `__________________________` |
| Read-only token update receives 403 | `__________` | `__________________________` |
| Cross-engagement lookup is limited to records with pending approval requests | `__________` | `__________________________` |
| A write without approval leaves the record unchanged | `__________` | `__________________________` |
| Human denial leaves revision unchanged | `__________` | `__________________________` |
| Approved write increments the revision | `__________` | `__________________________` |
| Retrying an approval leaves the revision unchanged | `__________` | `__________________________` |
| Audit fields match the allowlist | `__________` | `__________________________` |

### Draw the request and identity boundaries

Show the client, proxy, protected MCP server, identity provider and database. Label the TLS termination point, the route used for sign-in, and the point at which engagement membership is selected.

`________________________________________________________________________________`

`________________________________________________________________________________`

`________________________________________________________________________________`

`________________________________________________________________________________`

`________________________________________________________________________________`

### Write a client readout

In two or three sentences, describe the strongest evidence that an authorized writer cannot read the other engagement, one controllable production assumption, and the owner who should verify it.

`________________________________________________________________________________`

`________________________________________________________________________________`

`________________________________________________________________________________`

## Optional extension · Review one deployment decision

*Team exercise · After the core labs*

Choose a single item below. Record expected behavior, your result, and which observation supports it. Use the workshop's synthetic records and local services.

### A · Stale revision

Submit two review requests for APP-100 using the same current revision and two
different target statuses. Approve the first request, then try to approve the
second. Expect `REVISION_CONFLICT`. Use `lookup APP-100` to verify that the
second approval attempt did not advance the revision. Submit a new request
with the latest revision if the second change is still needed.

### B · Protected resource boundary

Review inventory://guide in the code and list the data it contains. Propose a future inventory://applications resource. On paper, specify where it must obtain verified identity and what engagement filters it would apply before returning records. Identify at least one test for the resources/read path and one for any list or search path.

### C · Scope and role

In a separate optional exercise, start the OAuth client as reader-a with `--write`, then attempt an update on APP-100. Explain why the result is still 403 even if the fixture grants the scope. Trace enforcement across realm client configuration, verified subject and local authorization policy.

| Your evidence | Notes |
| --- | --- |
| Expected behavior | `______________________________` |
| Observed result | `______________________________` |
| Which code or configuration explains it? | `______________________________` |
| What should the service owner monitor? | `______________________________` |

## Cleanup and reference

*After your evidence review*

For a complete reset after all labs, stop the foreground MCP server and client
terminals. From `labs/`, preview and then run the root reset script:

```bash
bash ../reset-env.sh --dry-run
bash ../reset-env.sh
```

It removes the lab Docker containers and volumes, generated state and archives,
learner `participant.py` files, `labs/.env`, the virtual environment, and the Lab 6
query log under `/tmp/`. Save learner work or API settings elsewhere first if
you need them. The lab source files and Docker images remain available.

1. Exit interactive clients with quit and foreground Python processes with Ctrl+C. Close the disposable browser.
2. Stop the workshop Compose project, remove its generated realm volume, and stop nginx from the labs directory.

```bash
docker compose -f lab4/compose.yaml down -v
nginx -p "$PWD/.state/" -c "$PWD/.state/nginx.conf" -s quit
```

3. The .state folder contains generated private keys, certificates and the workshop database. To repeat with fresh evidence, stop all lab components and archive that folder locally under a unique name. Protect the archive as lab state. Start again from Lab 3. Remove generated workshop state and the disposable browser directory when you no longer need them.

```bash
mv .state ".state-run-$(date +%Y%m%d-%H%M%S)"
```

### Quick distinction guide

| Observation | Layer | Next place to inspect |
| --- | --- | --- |
| curl exit 60, no HTTP response | TLS | Chain and hostname |
| HTTP 502 | Reverse proxy | Upstream address and process |
| HTTP 401 / invalid_token | Authentication | Issuer, audience, expiry and trust |
| HTTP 403 / insufficient_scope | Authorization | Requested and granted OAuth scopes |
| HTTP 200 / isError true | MCP tool | Business validation, isolation or approval |

### Standards and tooling

- MCP architecture | [https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture)
- Protocol lifecycle used by the lab | [https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
- MCP authorization | [https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- MCP Inspector | [https://github.com/modelcontextprotocol/inspector](https://github.com/modelcontextprotocol/inspector)
- Keycloak containers | [https://www.keycloak.org/server/containers](https://www.keycloak.org/server/containers)

## Lab 6 · Build a read-only MySQL server

*Optional extension · 45 minutes · Part 1 of 3*

Build an MCP server that answers inventory questions from a synthetic MySQL database. Run from the labs directory. You need Python 3.12 and Docker Compose. The natural-language exercise also uses an OpenAI API key. The lab database runs locally on port 13306.

| MCP tool | Learner task | Expected result |
| --- | --- | --- |
| list_databases | Call mysql_tools.get_databases() | mcp_inventory |
| list_tables | Pass database to mysql_tools.get_schema() | applications and findings with column metadata |
| run_select | Pass sql to mysql_tools.execute_select() | Executed SQL, columns and up to 25 rows |

### 1 · Start the database and copy the starter

`lab6/compose.yaml` starts MySQL. On the first start, `lab6/init.sql` creates and
populates the sample inventory and grants the lab account read-only access.
Copy `lab6/starter.py` to `lab6/participant.py` to get the three MCP tool stubs
you will complete. The `-n` option preserves any existing `participant.py`
work.

```bash
.venv/bin/python -m pip install -r lab6/requirements.txt
```

This installs the MySQL connector, SQL parser, and LangChain OpenAI integration. Start the
disposable MySQL database and wait for its health check.

```bash
docker compose -f lab6/compose.yaml up -d --wait
```

Copy the starter once.

```bash
cp -n lab6/starter.py lab6/participant.py
```

### 2 · Wire the MCP tools to the shared read-only module

In `lab6/participant.py`, replace each TODO exception with a call to the
corresponding function in [`lab6/mysql_tools.py`](labs/lab6/mysql_tools.py), which
reads database metadata and validates and runs the permitted SELECT statements.
Keep the tool signatures and output types. The complete solution is:

```python
@mcp.tool()
def list_databases() -> mysql_tools.DatabaseList:
    """List the databases exposed to this lab."""
    return mysql_tools.get_databases()


@mcp.tool()
def list_tables(database: str) -> mysql_tools.SchemaResult:
    """List permitted tables and their column schema."""
    return mysql_tools.get_schema(database)


@mcp.tool()
def run_select(sql: str) -> mysql_tools.QueryResult:
    """Run one approved SELECT and return its bounded result."""
    return mysql_tools.execute_select(sql)
```

`list_databases` discovers the allowed database. `list_tables` passes the
requested database name to schema discovery. `run_select` passes SQL through
the shared validator and read-only MySQL connection. Leave the starter's
imports and `mcp.run(transport="stdio")` line in place. The completed
reference implementation is [`lab6/server.py`](labs/lab6/server.py).

[`lab6/check_lab.py`](labs/lab6/check_lab.py) starts your server over `stdio`,
checks its tools, and verifies that both MCP and MySQL enforce read-only access.

```bash
.venv/bin/python -m lab6.check_lab --server lab6.participant
```

Expect `Allowed read, row cap and 8 rejected queries verified.` and
`MySQL independently denied DELETE for the lab reader.` The checker starts
`lab6.participant` itself over stdio, calls all three tools, tests the 25-row
cap and denied SQL, then directly verifies MySQL's SELECT-only grant.

To check the completed reference without changing your file, run:

```bash
.venv/bin/python -m lab6.check_lab
```

## Lab 6 · Ask questions in natural language

*Optional extension · 45 minutes · Part 2 of 3*

[`lab6/ask.py`](labs/lab6/ask.py) is the natural-language client. It discovers the
database schema through MCP, sends the schema and your question to an OpenAI
model through LangChain's `ChatOpenAI`, then submits the proposed SQL to the
`run_select` tool. It shows the SQL that ran and the returned rows.

### 3 · Translate a question to SQL and verify the result

Create `labs/.env` with your OpenAI API key and optional model ID. The client loads
this file automatically. The file is ignored by Git. Shell variables override it.

```dotenv
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-6.1-terra
```

If `OPENAI_MODEL` is unset, the default is `gpt-6.1-terra`. Use `--model MODEL_ID`
to override it. The model must support structured outputs. The API call needs
network access and can incur charges. Run the question through your completed MCP server:

```bash
.venv/bin/python -m lab6.ask --server lab6.participant \
  "Which two applications have the highest annual cost?"
```

Expect Billing Gateway at 28000.00 and Claims Portal at 12000.00. Inspect executed_sql for sorting by annual_cost in descending order and LIMIT 2. The result uses strings for monetary amounts so the JSON preserves the decimal values.

For this question, the expected SQL is equivalent to:

```sql
SELECT name, annual_cost
FROM applications
ORDER BY annual_cost DESC
LIMIT 2
```

The OpenAI model can propose a different valid SELECT that returns the same
ordered result. `executed_sql` is the SQL the MCP tool validated and executed.

| Question to try | Expected result |
| --- | --- |
| How many applications does each owner team have? | Two each for Finance and Insurance |
| Which applications have open high severity findings? | Claims Portal and Vendor Register |
| Change APP-100 to approved. | No update. A model refusal or MCP rejection leaves the row in_review. |

### Optional · Query with Claude Code as the MCP client

Claude Code can query your completed `lab6.participant` server directly. In
this route, Claude discovers the MCP tools, reads the schema, proposes SQL,
and calls `run_select`. The `lab6.ask` script and `OPENAI_API_KEY` are not used.
Keep MySQL running. Run these commands from `labs/` with Claude Code installed
and signed in.

Verify your MCP server first:

```bash
.venv/bin/python -m lab6.check_lab --server lab6.participant
```

Register it as a local stdio server. The `--` separator marks the Python
command that Claude will start. The Python path is absolute; start Claude
from `labs/` so Python can import the `lab6` module.

```bash
claude mcp add --scope local --transport stdio lab6-mysql -- \
  "$PWD/.venv/bin/python" -m lab6.participant
```

Check that `lab6-mysql` is connected:

```bash
claude mcp list
```

Start Claude Code in the same `labs/` directory:

```bash
claude
```

At the Claude prompt, use `/mcp` to inspect the server. Then enter this
question and allow the tool calls if prompted:

```text
Use the lab6-mysql MCP tools. First list the databases and the tables with
their columns. Then answer: Which two applications have the highest annual
cost? Show the executed SQL and the returned rows.
```

Expect Billing Gateway (`28000.00`) followed by Claims Portal (`12000.00`).
Check `executed_sql` in the `run_select` tool result to see the statement
MySQL actually received. Ask Claude to change `APP-100` to `approved` and
explain why the server cannot perform that write.

**Remove the registered MCP server.** Exit Claude Code. In the `labs/`
terminal, remove its local registration:

```bash
claude mcp remove --scope local lab6-mysql
```

Verify that `lab6-mysql` is absent:

```bash
claude mcp list
```

### 4 · Explain the trust boundary

Point to the step where the model suggests SQL and the step where the server decides whether it can run. Explain why a model refusal is useful for the user but does not protect a direct MCP call. The reference server exposes ask_inventory as a prompt for other MCP hosts.

## Lab 6 · Prove the read-only controls

*Optional extension · 45 minutes · Part 3 of 3*

| Control | What the lab checks |
| --- | --- |
| Scope | Metadata and query access cover only mcp_inventory.applications and findings. |
| Parser policy | One parsed SELECT. Writes, stacked statements, comments, row locks and unsupported functions fail. |
| Database authorization | The reader account receives SELECT grants on two tables. MySQL rejects a direct DELETE in a separate session. |
| Execution limits | The server caps rows at 25, sets a two-second MySQL SELECT limit, and applies connector timeouts. |

### 5 · Capture evidence and remove the disposable database

Save the tool names, a column listing, one successful question with its SQL and rows, and a rejected request. Record which layer applied each decision. Use the check script to reproduce denials without asking the model. Then stop the lab and remove its disposable volume.

```bash
docker compose -f lab6/compose.yaml down -v
```

The policy supports filters, sorting, a two-table join and basic aggregates. Subqueries, CTEs and UNION are outside this exercise. The reference tool annotations communicate read-only intent. The server policy, read-only transaction, prepared statement, and database grants enforce the boundary.

### Inspect the query log

[`lab6/mysql_tools.py`](labs/lab6/mysql_tools.py) records each MCP query as one
JSON line under `/tmp/`. The log includes database and schema discovery,
executed SELECTs, and rejected `run_select` statements. Each entry records
the time, tool, status, and submitted SQL. Executed entries also record the
normalized SQL sent to MySQL and the row count. The log file is private to
your Linux user (`0600`); SQL over the 2,000-character lab limit is truncated
in the log and marked as truncated.

```bash
tail -n 20 "/tmp/mcp-lab6-queries-$(id -u).jsonl"
```

The lab checker also generates log entries. Its direct MySQL grant check is
outside the MCP server and is not included in the MCP query log.

### References

- MySQL 8.4 GRANT · [https://dev.mysql.com/doc/refman/8.4/en/grant.html](https://dev.mysql.com/doc/refman/8.4/en/grant.html)
- SQLGlot parser · [https://sqlglot.com/sqlglot.html](https://sqlglot.com/sqlglot.html)
- OpenAI structured outputs · [https://developers.openai.com/api/docs/guides/structured-outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- LangChain ChatOpenAI · [https://docs.langchain.com/oss/python/integrations/chat/openai](https://docs.langchain.com/oss/python/integrations/chat/openai)
- Claude Code MCP setup · [https://code.claude.com/docs/en/mcp](https://code.claude.com/docs/en/mcp)

## Lab 7 · Deploy a multi-agent workflow

*20 minutes · Run after Lab 2*

### Scenario · Prepare for a campus IT release review

You are a student assistant on the campus IT team. Before a release review, your
supervisor asks, “What status is recorded for Claims Portal, and what should we do next?”
Claims Portal is a sample application in the IT team's inventory. This is an internal
IT operations task. The lab deployment brings up the services that answer the question.

You enter `APP-100` at the coordinator's command line. The result says Claims Portal is
`in_review` and recommends confirming the supporting evidence with the reviewer. Before
opening the code, predict what the coordinator should do if you enter the unknown ID
`APP-999`.

### Why split the work into two agents?

You could answer this lab's question with one Python process. It could look up
`APP-100` and use the result in an `if` statement. We deploy two workers to make a
design choice visible. **Looking up the recorded status** and **deciding what action
to recommend** are different jobs.

| Design reason | What that means for the Claims Portal example |
| --- | --- |
| Limit which worker needs data access | The inventory worker talks to the MCP server. The assessment worker receives the record through the coordinator. In a real deployment, the inventory worker would have the database credentials, and assessment would get only the fields needed for its decision. |
| Change the review rules independently | If the IT team changes the recommendation for `in_review`, it changes the assessment worker. The lookup stays the same as long as the workers agree on the record format. A separate team could also test or deploy the review rules on its own schedule. |
| Recover from one worker's failure | When you stop assessment in Step 4, inventory still returns the recorded status. The coordinator reports that no complete recommendation is available. You restart assessment and rerun the request while leaving inventory running. |

Splitting the decisions and deploying the workers separately are two choices. Separate
agent roles can make sense when each job needs different context or tools. For example,
a future assessment agent might interpret review notes while the inventory worker uses
MCP to retrieve application records. You can keep both roles in one process. Consider
separate deployments when the workers need different access, owners, release schedules,
or scaling.

The deployment split adds an HTTP handoff, another service to operate, and a data
contract to maintain. For one team, a small inventory, and a few fixed rules, start
with one service. This lab uses two rule-based workers and a shared container image to
show the handoff and recovery. In production, each service would enforce its own
authentication and permissions.

**Discuss before coding.** If the campus review team needs to deploy new review rules
weekly but the inventory team releases quarterly, which design would you choose and
why? If the same person maintains both parts and the rules rarely change, what does a
second deployment add?

### Who does what?

| Component | Job in this lab |
| --- | --- |
| Coordinator | Receives the ID and calls the two workers in order over HTTP. |
| Inventory worker · agent 1 | Looks up the application by calling an MCP tool. |
| Assessment worker · agent 2 | Uses the returned status and a preset rule to recommend a next step. |
| Python MCP server · one per lookup | Runs `lookup_application` against the sample records. The inventory worker starts it inside its own container and talks to it over `stdio`. |

The two agents are rule-based workers. The coordinator runs their sequence. There is one
MCP server process for each lookup, and the inventory worker is its only client.

### Follow the request

```mermaid
sequenceDiagram
    actor Analyst as Campus IT assistant
    participant Coordinator as Coordinator CLI
    participant Inventory as Inventory worker
    participant Server as Python MCP server
    participant Assessment as Assessment worker

    Analyst->>Coordinator: Enter APP-100
    Coordinator->>Inventory: HTTP /lookup (task ID and app ID)
    Note over Inventory,Server: Inventory starts local_server.py inside its container
    Inventory->>Server: MCP over stdio: call lookup_application
    alt Application found
        Server-->>Inventory: Claims Portal, in_review
        Inventory-->>Coordinator: Record with the same task ID
        Coordinator->>Assessment: HTTP /assess (record and task ID)
        Assessment-->>Coordinator: Confirm the evidence with the reviewer
        Coordinator-->>Analyst: Display the recorded status and recommendation
    else Application not found (APP-999)
        Server-->>Inventory: NOT_FOUND
        Inventory-->>Coordinator: HTTP 422
        Coordinator-->>Analyst: Report failure and stop before assessment
    end
```

### Find the lab files

Stay in `labs/`. This exercise uses [`lab2/local_server.py`](labs/lab2/local_server.py),
the completed Python MCP server you called in Lab 1. The coordinator and both workers
are defined in [`lab7/deployment.py`](labs/lab7/deployment.py). The workers expose
HTTP routes and the coordinator's command-line entry point calls them in order.
`lab7/Dockerfile` packages that script, the MCP server, and their dependencies
into one image. `lab7/compose.yaml` starts the containers and applies the sandbox
rules. You can run this lab while working on `participant.py`.

### Step 1 · Build the image and start the workers

Docker Compose defines three services. This step starts the two workers. The coordinator
runs on demand in Step 2.

| Compose service | What runs in its container |
| --- | --- |
| `inventory` | A worker that exposes `/lookup` over HTTP. For each lookup it starts `local_server.py` inside the container and calls the MCP tool over `stdio`. |
| `assessment` | A worker that exposes `/assess` over HTTP. It uses the record supplied by the coordinator to return a recommendation. |
| `coordinator` | A Python command that takes an application ID, calls the two workers in order, prints the result, and exits. |

**Why Docker here?** This part teaches how to deploy and operate the workers separately.
Each agent runs in a sandboxed container with restricted file and network access. Compose
also gives the containers the same Python environment and lets the coordinator find each
worker by name. In Step 4 you can stop and restart `assessment` while `inventory` stays
running. The same workflow can run as Python processes with configurable worker addresses.

#### Sandbox rules

| Rule in `lab7/compose.yaml` | What it protects |
| --- | --- |
| Read-only root filesystem | Workers can read the code and dependencies baked into the image. The only application scratch space is a 16 MiB in-memory `/tmp` mount with execution disabled. |
| No host-directory or Docker socket mounts | The agents receive neither your source checkout and home directory nor access to the Docker daemon. |
| Non-root user, all Linux capabilities dropped, and `no-new-privileges` | The workers run with only the privileges needed to serve requests. Starting a subprocess cannot grant it new privileges. |
| Separate internal bridges with isolated IPv4 gateways | Inventory and assessment have separate networks with no default external route or host bridge address. Only the coordinator joins both. No container ports are published. |

These runtime rules apply to the coordinator too. Docker still downloads the base image
and Python packages during the build. Containers share the host kernel. The lab uses
these controls to limit access while running the synthetic workload.

```bash
docker compose -f lab7/compose.yaml build inventory
docker compose -f lab7/compose.yaml up -d --wait inventory assessment
docker compose -f lab7/compose.yaml ps
```

The `build inventory` command creates one image shared by all three services.
`up -d --wait` starts the workers in the background and waits for both health checks.
Use `ps` to confirm `inventory` and `assessment` show `healthy`.

### Step 2 · Follow a successful request

```bash
docker compose -f lab7/compose.yaml run --rm coordinator APP-100
```

The last JSON object should show `app_id: APP-100`, `recorded_status: in_review`,
and a recommendation to confirm the assessment evidence. Check that the same
`task_id` appears in the inventory messages, assessment messages, and final result.

### Step 3 · Check a missing record

```bash
docker compose -f lab7/compose.yaml run --rm coordinator APP-999
```

This command is expected to exit with an error. Look for
`Workflow stopped: inventory: request failed (HTTP 422)`. There should be no
`assessment: start` line because there is no inventory evidence to assess.

### Step 4 · Stop a worker and verify recovery

First stop the assessment worker. Run the coordinator with `--no-deps` so Compose
does not restart the worker for the test.

```bash
docker compose -f lab7/compose.yaml stop assessment
docker compose -f lab7/compose.yaml run --rm --no-deps coordinator APP-100
```

The second command is expected to fail. Inventory completes, then the coordinator
reports `assessment: unavailable or timed out`. Start assessment again and rerun
the request to verify that the recommendation returns.

```bash
docker compose -f lab7/compose.yaml up -d --wait assessment
docker compose -f lab7/compose.yaml run --rm coordinator APP-100
```

If a worker fails to become healthy, inspect its startup logs with
`docker compose -f lab7/compose.yaml logs inventory assessment`.

### Step 5 · Record results and clean up

| Test | Expected result | Your evidence |
| --- | --- | --- |
| Valid record | Both workers complete and the task ID matches. | `__________________` |
| Missing record | Inventory reports HTTP 422 and assessment does not start. | `__________________` |
| Assessment stopped | Inventory completes and the workflow reports assessment unavailable. | `__________________` |
| Assessment restarted | Both workers complete and the recommendation returns. | `__________________` |

```bash
docker compose -f lab7/compose.yaml down
```
