"""Database access and the deliberately narrow SELECT policy for the MySQL lab."""
import fcntl
import json
import os
import re
import stat
from contextlib import contextmanager
from datetime import date, datetime, time, timezone
from decimal import Decimal

import mysql.connector
import sqlglot
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel
from sqlglot import ErrorLevel, exp
from sqlglot.errors import SqlglotError

DATABASE = "mcp_inventory"
TABLES = ("applications", "findings")
MAX_SQL_LENGTH = 2000
MAX_ROWS = 25
MAX_QUERY_MS = 2000
QUERY_LOG = f"/tmp/mcp-lab6-queries-{os.getuid()}.jsonl"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
SUPPORTED_NODES = {
    exp.Select, exp.From, exp.Table, exp.TableAlias, exp.Join, exp.Column, exp.Identifier,
    exp.Star, exp.Alias, exp.Distinct, exp.Where, exp.Group, exp.Having, exp.Order,
    exp.Ordered, exp.Limit, exp.Literal, exp.Null, exp.Boolean, exp.Paren,
    exp.And, exp.Or, exp.Not, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE,
    exp.Between, exp.In, exp.Is, exp.Like, exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max,
}


class DatabaseList(BaseModel):
    databases: list[str]


class ColumnInfo(BaseModel):
    name: str
    type: str
    nullable: bool
    key: str


class TableInfo(BaseModel):
    name: str
    columns: list[ColumnInfo]


class SchemaResult(BaseModel):
    database: str
    tables: list[TableInfo]


class QueryResult(BaseModel):
    executed_sql: str
    columns: list[str]
    rows: list[list[str | int | float | None]]
    row_count: int
    row_limit: int


def normalize_select(sql: str) -> str:
    """Validate the AST and generate the actual statement sent to MySQL."""
    source = sql.strip()
    if not source or len(source) > MAX_SQL_LENGTH:
        raise ToolError(f"Provide one SELECT of at most {MAX_SQL_LENGTH} characters.")
    if source.endswith(";"):
        source = source[:-1].rstrip()
    if any(marker in source for marker in (";", "/*", "--", "#", "\\", "\x00")):
        raise ToolError("The lab disallows multiple statements, comments and backslash escapes.")

    try:
        statements = sqlglot.parse(source, read="mysql")
    except (SqlglotError, RecursionError) as exc:
        raise ToolError("Invalid MySQL SELECT syntax.") from exc
    if len(statements) != 1 or type(statements[0]) is not exp.Select:
        raise ToolError("Only one SELECT statement is allowed.")
    statement = statements[0]

    validate_nodes(statement)
    if statement.args.get("from_") is None:
        raise ToolError("Read from an approved inventory table.")
    tables = list(statement.find_all(exp.Table))
    if not 1 <= len(tables) <= 2:
        raise ToolError("Read from one or two approved inventory tables.")
    for table in tables:
        if table.catalog or table.db not in ("", DATABASE) or table.name not in TABLES:
            raise ToolError("Only the lab inventory tables are allowed.")
        table.set("db", exp.to_identifier(DATABASE))

    requested_limit = statement.args.get("limit")
    limit = read_limit(requested_limit)
    statement.limit(limit, copy=False)
    try:
        return statement.sql(dialect="mysql", unsupported_level=ErrorLevel.RAISE)
    except SqlglotError as exc:
        raise ToolError("This SELECT form is outside the lab policy.") from exc


def validate_nodes(statement):
    for node in statement.walk():
        # Accept exact node types so derived function or statement classes do not slip in.
        nested_select = type(node) is exp.Select and node is not statement
        if type(node) not in SUPPORTED_NODES or nested_select:
            raise ToolError("This SELECT form is outside the lab policy.")
        if isinstance(node, exp.Identifier) and not IDENTIFIER.fullmatch(node.name):
            raise ToolError("Use ordinary inventory identifiers.")
        if isinstance(node, exp.Column) and (node.catalog or node.db not in ("", DATABASE)):
            raise ToolError("Only the lab inventory database is allowed.")


def read_limit(requested_limit):
    if requested_limit is None:
        return MAX_ROWS
    value = requested_limit.expression
    if not isinstance(value, exp.Literal) or not value.is_int:
        raise ToolError("LIMIT must be a non-negative integer.")
    limit = int(value.this)
    if limit < 0:
        raise ToolError("LIMIT must be a non-negative integer.")
    return min(limit, MAX_ROWS)


@contextmanager
def read_cursor():
    try:
        with mysql.connector.connect(
            host="127.0.0.1",
            port=13306,
            database=DATABASE,
            user="mcp_reader",
            password=os.environ.get("LAB6_MYSQL_PASSWORD", "workshop-read-only"),
            connection_timeout=3,
            read_timeout=4,
            write_timeout=4,
            allow_local_infile=False,
            init_command=f"SET SESSION MAX_EXECUTION_TIME = {MAX_QUERY_MS}",
        ) as connection:
            connection.start_transaction(readonly=True)
            with connection.cursor(prepared=True) as cursor:
                yield cursor
    except mysql.connector.Error as exc:
        message = "MySQL could not complete the read. Check the schema and lab service."
        raise ToolError(message) from exc


def append_query_log(event):
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fd = os.open(QUERY_LOG, flags, 0o600)
        try:
            details = os.fstat(fd)
            if not stat.S_ISREG(details.st_mode) or details.st_uid != os.getuid():
                raise OSError("Query log must be a regular file owned by this user.")
            if details.st_nlink != 1:
                raise OSError("Query log must not have hard links.")
            os.fchmod(fd, 0o600)
            line = (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
            fcntl.flock(fd, fcntl.LOCK_EX)
            while line:
                written = os.write(fd, line)
                if written == 0:
                    raise OSError("Query log write made no progress.")
                line = line[written:]
        finally:
            os.close(fd)
    except OSError as exc:
        raise ToolError(f"Cannot write the Lab 6 query log at {QUERY_LOG}.") from exc


def log_query(tool, submitted_sql, status, *, executed_sql=None, parameters=None,
              row_count=None, reason=None):
    event = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": tool,
        "status": status,
        "submitted_sql": submitted_sql[:MAX_SQL_LENGTH],
        "submitted_sql_truncated": len(submitted_sql) > MAX_SQL_LENGTH,
    }
    if executed_sql is not None:
        event["executed_sql"] = executed_sql
    if parameters is not None:
        event["parameters"] = parameters
    if row_count is not None:
        event["row_count"] = row_count
    if reason is not None:
        event["reason"] = reason
    append_query_log(event)


def fetch_query(tool, statement, parameters=None, *, submitted_sql=None):
    submitted = submitted_sql if submitted_sql is not None else statement
    try:
        with read_cursor() as cursor:
            cursor.execute(statement, parameters)
            columns = list(cursor.column_names)
            rows = cursor.fetchall()
    except Exception as exc:
        reason = str(exc) if isinstance(exc, ToolError) else type(exc).__name__
        log_query(tool, submitted, "failed", executed_sql=statement,
                  parameters=parameters, reason=reason)
        raise
    log_query(tool, submitted, "executed", executed_sql=statement,
              parameters=parameters, row_count=len(rows))
    return columns, rows


def get_databases() -> DatabaseList:
    statement = "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s"
    _, rows = fetch_query("list_databases", statement, (DATABASE,))
    return DatabaseList(databases=[row[0] for row in rows])


def get_schema(database: str) -> SchemaResult:
    if database != DATABASE:
        raise ToolError("Choose the database returned by list_databases.")
    statement = (
        "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY "
        "FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME IN (%s, %s) "
        "ORDER BY TABLE_NAME, ORDINAL_POSITION"
    )
    _, rows = fetch_query("list_tables", statement, (DATABASE, *TABLES))

    by_table = {}
    for table, name, column_type, nullable, key in rows:
        column = ColumnInfo(name=name, type=column_type, nullable=nullable == "YES", key=key)
        by_table.setdefault(table, []).append(column)
    tables = [TableInfo(name=name, columns=columns) for name, columns in by_table.items()]
    return SchemaResult(database=database, tables=tables)


def json_cell(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return value


def execute_select(sql: str) -> QueryResult:
    try:
        statement = normalize_select(sql)
    except ToolError as exc:
        log_query("run_select", sql, "rejected", reason=str(exc))
        raise
    columns, raw_rows = fetch_query("run_select", statement, submitted_sql=sql)
    rows = [[json_cell(value) for value in row] for row in raw_rows]
    return QueryResult(
        executed_sql=statement, columns=columns, rows=rows, row_count=len(rows), row_limit=MAX_ROWS
    )
