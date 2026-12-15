# MCP training

This repository contains the editable [lab exercise workbook](LabExecises.md)
and the [lab overview and source files](#mcp-training-labs).
Start with the lab overview, then follow the workbook from the `labs/` directory.

On an Ubuntu 24.04 x86-64 workstation or VM, run the one-shot setup script:

```bash
bash labs/install.sh
cd labs
source .venv/bin/activate
```

Each lab explains its own commands and expected results. The setup script installs
the Python dependencies and prepares the tools and container images used by the
exercises. Labs 1–5 use the synthetic application inventory. Lab 6 uses a separate
MySQL fixture, and Lab 7 deploys two rule-based workers.

The lab creates its virtual environment, local state, learner `participant.py`
files, and optional `labs/.env` on each student's machine. These local files are
excluded from Git. Lab 6's OpenAI exercise needs each student to provide an API
key; its Claude Code exercise uses the student's Claude Code sign-in.

## Reset the lab environment

Stop foreground MCP servers and client REPLs first. Preview the targets from the
repository root, then run the reset:

```bash
bash reset-env.sh --dry-run
bash reset-env.sh
```

The reset removes the three lab Docker Compose projects and their volumes, the
lab nginx proxy, generated state and archived state, the virtual environment,
learner `participant.py` files, `labs/.env`, Python caches, and the Lab 6 query
log under `/tmp/`. Back up learner code and API settings first if you need them.
It leaves the source files and downloaded Docker images in place.



# MCP training labs

The labs use a synthetic application inventory. You'll start by inspecting MCP messages,
then build a server and client, secure remote access, and verify that production-style controls
protect records and changes.

| Lab | What it demonstrates |
| --- | --- |
| [Lab 1 · MCP over stdio](labs/lab1/) | Use MCP Inspector and a JSON-RPC trace to observe initialization, discover a tool, and match a successful call to its response. |
| [Lab 2 · Build an MCP server](labs/lab2/) | Implement and test a lookup tool, an inventory resource, and an assessment prompt. |
| [Lab 3 · Streamable HTTP over TLS](labs/lab3/) | Put the MCP server behind an nginx HTTPS proxy. Verify the certificate chain, hostname, and validity dates, then observe failures for an untrusted CA and a hostname mismatch. |
| [Lab 4 · OAuth and access scopes](labs/lab4/README.md) | Start Keycloak with Docker Compose and sign in using the authorization code flow with PKCE. Verify that an authorized read succeeds, that an expired token returns HTTP 401, and that missing write scope returns HTTP 403. |
| [Lab 5 · Capstone and human review](labs/lab5/) | Open one terminal tab per account: `reader-a`, `writer-b`, and `writer-a`. Test engagement isolation, approve or deny a request in `writer-a`'s tab, and verify the result in the requester's tab. |
| [Lab 6 · Natural-language MySQL queries](labs/lab6/README.md) | Build MCP tools to discover a database and its table schemas and run SELECT queries. Ask questions with OpenAI or Claude Code, and verify the server and database independently enforce read-only access. |
| [Lab 7 · Deploy a multi-agent workflow](labs/lab7/README.md) | Deploy a coordinator and two rule-based workers, trace the MCP lookup and HTTP handoff, and verify recovery after a worker outage. |

## How to work through the labs

- Open the [lab exercise workbook](LabExecises.md) for setup, commands,
  expected results, and evidence worksheets.
- Run the workbook commands from the `labs/` directory. The labs use the same Python
  environment under `.venv/`. Labs 1 through 5 share the client and configuration in
  [common/](labs/common/). Lab 6 uses its own MySQL container and client.
- Complete Labs 3 through 5 in order. Lab 4 uses the TLS setup from Lab 3, and Lab 5 uses the
  protected server and identity provider from Lab 4. These labs share local state under `.state/`.
- Lab 7 can follow Lab 2. It reuses the supplied server from Lab 1 and runs in its own
  Compose project.
