# MCP training labs

The labs use a synthetic application inventory. You'll start by inspecting MCP messages,
then build a server and client, secure remote access, and verify that production-style controls
protect records and changes.

| Lab | What it demonstrates |
| --- | --- |
| [Lab 1 · MCP over stdio](lab1/) | Use MCP Inspector and a JSON-RPC trace to observe initialization, discover a tool, and match a successful call to its response. |
| [Lab 2 · Build an MCP server](lab2/) | Implement and test a lookup tool, an inventory resource, and an assessment prompt. |
| [Lab 3 · Streamable HTTP over TLS](lab3/) | Put the MCP server behind an nginx HTTPS proxy. Verify the certificate chain, hostname, and validity dates, then observe failures for an untrusted CA and a hostname mismatch. |
| [Lab 4 · OAuth and access scopes](lab4/README.md) | Start Keycloak with Docker Compose and sign in using the authorization code flow with PKCE. Verify that an authorized read succeeds, that an expired token returns HTTP 401, and that missing write scope returns HTTP 403. |
| [Lab 5 · Capstone and human review](lab5/) | Open one terminal tab per account: `reader-a`, `writer-b`, and `writer-a`. Test engagement isolation, approve or deny a request in `writer-a`'s tab, and verify the result in the requester's tab. |
| [Lab 6 · Natural-language MySQL queries](lab6/README.md) | Build MCP tools to discover a database and its table schemas and run SELECT queries. Ask questions with OpenAI or Claude Code, and verify the server and database independently enforce read-only access. |
| [Lab 7 · Deploy a multi-agent workflow](lab7/README.md) | Deploy a coordinator and two rule-based workers, trace the MCP lookup and HTTP handoff, and verify recovery after a worker outage. |

## How to work through the labs

- Open the [lab exercise workbook](../LabExecises.md) for setup, commands,
  expected results, and evidence worksheets.
- Run the workbook commands from the `labs/` directory. The labs use the same Python
  environment under `.venv/`. Labs 1 through 5 share the client and configuration in
  [common/](common/). Lab 6 uses its own MySQL container and client.
- Complete Labs 3 through 5 in order. Lab 4 uses the TLS setup from Lab 3, and Lab 5 uses the
  protected server and identity provider from Lab 4. These labs share local state under `.state/`.
- Lab 7 can follow Lab 2. It reuses the supplied server from Lab 1 and runs in its own
  Compose project.
