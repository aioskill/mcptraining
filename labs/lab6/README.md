# Lab 6 · Query MySQL in natural language with MCP

**45 minutes · Optional extension.** Build three MCP tools for a synthetic application
inventory. Use an OpenAI model through LangChain to propose SQL from a question, then send
the proposal through the same read-only MCP endpoint used by a manual client.

| Tool | Input | Result |
| --- | --- | --- |
| `list_databases` | None | The database this lab exposes, `mcp_inventory` |
| `list_tables` | `database` | The allowed tables and each column's type, nullability, and key |
| `run_select` | `sql` | The SQL MySQL executed, column names, and at most 25 rows |

Run the commands from the parent `labs/` directory. You'll need Python 3.12, Docker Compose,
and, for the natural-language exercise, an OpenAI API key. The fixture is synthetic and
the MySQL port binds to `127.0.0.1:13306`.

## 1. Start MySQL and implement the tools

```bash
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -m pip install -r lab6/requirements.txt
docker compose -f lab6/compose.yaml up -d --wait
cp -n lab6/starter.py lab6/participant.py
```

The copy command creates your editable `participant.py` and preserves an existing
attempt. The three decorated functions in that file are MCP tool entry points.
Replace each TODO exception with the corresponding function call.

```python
@mcp.tool()
def list_databases() -> mysql_tools.DatabaseList:
    """List the MySQL databases exposed to this lab."""
    return mysql_tools.get_databases()


@mcp.tool()
def list_tables(database: str) -> mysql_tools.SchemaResult:
    """List permitted tables and their column schema."""
    return mysql_tools.get_schema(database)


@mcp.tool()
def run_select(sql: str) -> mysql_tools.QueryResult:
    """Run one approved SELECT and return a structured, bounded result."""
    return mysql_tools.execute_select(sql)
```

Keep the imports and final `mcp.run(transport="stdio")` line from the starter.
[`mysql_tools.py`](mysql_tools.py) owns the MySQL connection, schema discovery,
SELECT parser, row cap, and read-only transaction. Your three tool functions
expose those operations through MCP.

Run the checks through your server:

```bash
.venv/bin/python -m lab6.check_lab --server lab6.participant
```

Expect `Allowed read, row cap and 8 rejected queries verified.` followed by
`MySQL independently denied DELETE for the lab reader.` A TODO left in
`participant.py` makes this command fail during `list_databases`.

The complete reference implementation is [`server.py`](server.py). To test it
without editing your file, run:

```bash
.venv/bin/python -m lab6.check_lab
```

That command starts `lab6.server` over stdio by default. No separate MCP
server terminal is needed for either check.

## 2. Ask questions in plain language

The client reads `OPENAI_API_KEY` and optional `OPENAI_MODEL` from `labs/.env`.
Add these entries to that file, using your own key:

```dotenv
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-6.1-terra
```

The `.env` file is ignored by Git. Shell variables take precedence over the file.
The client uses LangChain's `ChatOpenAI` with structured output. If `OPENAI_MODEL`
is unset, it uses `gpt-6.1-terra`. Use `--model MODEL_ID` to override either setting.
The model must support structured output. The API call needs network access and can
incur charges. From `labs/`, run:

```bash
.venv/bin/python -m lab6.ask --server lab6.participant \
  "Which two applications have the highest annual cost?"
```

Expect **Billing Gateway (28000.00)** followed by **Claims Portal (12000.00)**. Inspect
`executed_sql` in the output. The client discovers the schema through MCP, gives that
schema and the question to the OpenAI model, and submits the proposed SQL to `run_select`.
The server validates the proposal before opening a query connection.

For this question, the expected SQL is equivalent to:

```sql
SELECT name, annual_cost
FROM applications
ORDER BY annual_cost DESC
LIMIT 2
```

The model may use different SQL that produces the same two rows. The
`executed_sql` field shows the validated statement actually sent to MySQL.

Try “How many applications does each owner team have?” Expect two for Finance and two for
Insurance. Then try “Change APP-100 to approved.” The model may decline, or the MCP server
may reject its proposed SQL. Either outcome should leave the inventory unchanged. The
reference server also offers the `ask_inventory` prompt for another MCP host.

## 3. Query through Claude Code

Claude Code can act as the MCP client for your completed `lab6.participant` server.
Claude reads the schema through MCP, proposes a SELECT, and calls `run_select`.
The `lab6.ask` script and `OPENAI_API_KEY` are not used in this path. Keep the
MySQL container running, and run all commands in this section from `labs/`.
You need Claude Code installed and signed in.

First, confirm that your server passes the lab checks:

```bash
.venv/bin/python -m lab6.check_lab --server lab6.participant
```

Register the local stdio server with Claude Code. `--` separates Claude's
options from the Python command. The absolute Python path points to this lab's
virtual environment. Claude starts the MCP server when it connects, so no
separate server terminal is needed.

```bash
claude mcp add --scope local --transport stdio lab6-mysql -- \
  "$PWD/.venv/bin/python" -m lab6.participant
```

Check the connection:

```bash
claude mcp list
```

Expect `lab6-mysql` to show as connected. Start Claude Code from the same
`labs/` directory:

```bash
claude
```

At the Claude prompt, enter `/mcp` to inspect the connection. Then ask:

```text
Use the lab6-mysql MCP tools. First list the databases and the tables with
their columns. Then answer: Which two applications have the highest annual
cost? Show the executed SQL and the returned rows.
```

Allow the tool calls if Claude asks. Expect Billing Gateway (`28000.00`) and
Claims Portal (`12000.00`), in that order. Inspect the `run_select` result and
its `executed_sql` field as the execution evidence. Try
“Change APP-100 to approved.” The server has no write tool, and its SQL
validator and MySQL account permit only SELECT queries.

### Remove the Claude MCP server

After the exercise, exit Claude Code. From `labs/`, remove the local
registration:

```bash
claude mcp remove --scope local lab6-mysql
```

Check that the name is no longer listed:

```bash
claude mcp list
```

The registration belongs to this Claude Code project. Start Claude from
`labs/` while it is registered so Python can import `lab6`.

## 4. Verify the read-only controls

The check script exercises allowed reads, the row cap, and rejected statements through MCP.
It also connects as the MySQL reader in a normal session to confirm that MySQL independently
denies a write command.

| Control | What to verify |
| --- | --- |
| Scope | Both metadata discovery and query execution expose only the two synthetic tables. |
| SQL validation | Parse one SELECT and generate the SQL from the validated syntax tree. Reject writes, multiple statements, comments, locking, unsupported functions, and out-of-scope tables. |
| Database permissions | The service account has SELECT on the two tables. It uses a read-only transaction and a prepared statement for each query. |
| Resource limits | The server applies a 25-row cap, a 2-second MySQL SELECT limit, and connector timeouts. |

The exercise supports filters, sorting, grouping, basic aggregates, and a two-table join. It
intentionally excludes subqueries, CTEs, and UNION so the lab policy is easy to inspect.
Tool annotations and instructions are hints for the host. The parser and database
permissions enforce the boundary.

### Inspect the MCP query log

The shared `mysql_tools.py` module writes one JSON line per MCP query to
`/tmp/mcp-lab6-queries-UID.jsonl`, where `UID` is your Linux user ID. This
includes `list_databases`, `list_tables`, accepted `run_select` calls, and
rejected SQL sent to `run_select`. Each entry has a timestamp, tool name,
status (`executed`, `rejected`, or `failed`), and submitted SQL. Executed
entries also show the SQL sent to MySQL and the row count. The file is
restricted to your user (`0600`). Statements longer than the 2,000-character
lab limit are truncated in the log and marked as such.

From `labs/`, inspect recent entries:

```bash
tail -n 20 "/tmp/mcp-lab6-queries-$(id -u).jsonl"
```

The check script creates entries too. Its separate direct MySQL grant check
does not pass through the MCP server and does not appear in this log.

When finished, remove the disposable database and its lab volume:

```bash
docker compose -f lab6/compose.yaml down -v
```

## References

- [MySQL 8.4 GRANT](https://dev.mysql.com/doc/refman/8.4/en/grant.html)
- [SQLGlot parser documentation](https://sqlglot.com/sqlglot.html)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [LangChain ChatOpenAI](https://docs.langchain.com/oss/python/integrations/chat/openai)
- [Claude Code MCP setup](https://code.claude.com/docs/en/mcp)
