import argparse
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from common.settings import STATE, USERS, WRITERS

STATUSES = ("draft", "in_review", "approved")
SEED = [
    ("ENG-A", "APP-100", "Claims Portal", "in_review", 1),
    ("ENG-B", "APP-200", "Billing Gateway", "draft", 1),
]


@contextmanager
def database():
    STATE.mkdir(mode=0o700, exist_ok=True)
    con = sqlite3.connect(STATE / "inventory.sqlite3")
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def initialize():
    with database() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS inventory (
                engagement TEXT, app_id TEXT, name TEXT, status TEXT, revision INTEGER,
                PRIMARY KEY (engagement, app_id)
            );
            CREATE TABLE IF NOT EXISTS approval (
                approval_id TEXT PRIMARY KEY, actor TEXT, engagement TEXT, app_id TEXT,
                status TEXT, revision INTEGER, expires INTEGER
            );
            CREATE TABLE IF NOT EXISTS review_request (
                request_id TEXT PRIMARY KEY, actor TEXT NOT NULL, engagement TEXT NOT NULL,
                app_id TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL,
                state TEXT NOT NULL, approval_id TEXT
            );
            CREATE TABLE IF NOT EXISTS audit (
                event_id INTEGER PRIMARY KEY, at TEXT, actor TEXT, engagement TEXT,
                action TEXT, decision TEXT, reason TEXT
            );
        """)
        con.executemany("INSERT OR IGNORE INTO inventory VALUES (?, ?, ?, ?, ?)", SEED)


def audit(con, actor, engagement, action, decision, reason):
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con.execute(
        "INSERT INTO audit (at, actor, engagement, action, decision, reason) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (at, actor, engagement, action, decision, reason),
    )


def lookup(actor, engagement, app_id, *, can_review=False):
    with database() as con:
        row = con.execute(
            "SELECT app_id, name, status, revision FROM inventory "
            "WHERE engagement = ? AND app_id = ?",
            (engagement, app_id),
        ).fetchone()
        if row is not None:
            audit(con, actor, engagement, "lookup", "allow", "match")
            return dict(row)
        if can_review:
            row = lookup_under_review(con, app_id)
            if row is not None:
                record = dict(row)
                target_engagement = record.pop("engagement")
                audit(con, actor, target_engagement, "lookup", "allow", "pending_review")
                return record
        audit(con, actor, engagement, "lookup", "deny", "not_accessible")
        return None


def lookup_under_review(con, app_id):
    rows = con.execute(
        "SELECT i.engagement, i.app_id, i.name, i.status, i.revision FROM inventory i "
        "WHERE i.app_id = ? AND EXISTS ("
        "SELECT 1 FROM review_request r WHERE r.engagement = i.engagement "
        "AND r.app_id = i.app_id AND r.state = 'pending') LIMIT 2",
        (app_id,),
    ).fetchall()
    # A request ID disambiguates an app ID shared by several engagements.
    return rows[0] if len(rows) == 1 else None


def check_revision(con, engagement, app_id, revision):
    row = con.execute(
        "SELECT revision FROM inventory WHERE engagement = ? AND app_id = ?",
        (engagement, app_id),
    ).fetchone()
    if row is None:
        raise ValueError("NOT_ACCESSIBLE")
    if row["revision"] != revision:
        raise ValueError("REVISION_CONFLICT")


def request_review(actor, engagement, app_id, status, revision):
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        check_revision(con, engagement, app_id, revision)
        change = (actor, engagement, app_id, status, revision)
        row = con.execute(
            "SELECT r.request_id, r.state FROM review_request r "
            "LEFT JOIN approval a ON a.approval_id = r.approval_id "
            "WHERE r.actor = ? AND r.engagement = ? AND r.app_id = ? "
            "AND r.status = ? AND r.revision = ? "
            "AND (r.state = 'pending' OR (r.state = 'approved' AND a.expires > ?))",
            (*change, int(time.time())),
        ).fetchone()
        if row is not None:
            return dict(row)
        request_id = secrets.token_hex(6)
        con.execute(
            "INSERT INTO review_request VALUES (?, ?, ?, ?, ?, ?, 'pending', NULL)",
            (request_id, *change),
        )
    return {"request_id": request_id, "state": "pending"}


def list_requests(actor, approver, request_id):
    with database() as con:
        rows = con.execute(
            "SELECT r.request_id, r.actor, r.engagement, r.app_id, r.status, r.revision, r.state, "
            "i.name AS current_name, i.status AS current_status, i.revision AS current_revision "
            "FROM review_request r LEFT JOIN inventory i "
            "ON i.engagement = r.engagement AND i.app_id = r.app_id "
            "AND r.state IN ('pending', 'approved') "
            "WHERE (r.actor = ? OR ?) "
            "AND ((? = '' AND r.state = 'pending') OR r.request_id = ?) ORDER BY r.rowid",
            (actor, approver, request_id, request_id),
        ).fetchall()
    return [dict(row) for row in rows]


def issue_approval(con, reviewer, actor, engagement, app_id, status, revision):
    check_revision(con, engagement, app_id, revision)
    approval_id = secrets.token_urlsafe(18)
    expires = int(time.time()) + 300
    con.execute(
        "INSERT INTO approval VALUES (?, ?, ?, ?, ?, ?, ?)",
        (approval_id, actor, engagement, app_id, status, revision, expires),
    )
    audit(con, reviewer, engagement, "provision_approval", "allow", "reviewed")
    return approval_id


def decide_review(reviewer, request_id, decision):
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT * FROM review_request WHERE request_id = ?", (request_id,),
        ).fetchone()
        if row is None:
            raise ValueError("REVIEW_NOT_FOUND")
        if decision == "approve":
            change = approve_and_apply(con, reviewer, row)
            return {"request_id": request_id, "state": "applied", "change": change}
        if row["state"] != "pending":
            raise ValueError("REVIEW_ALREADY_DECIDED")
        audit(con, reviewer, row["engagement"], "review_approval", "deny", "review_denied")
        con.execute(
            "UPDATE review_request SET state = 'denied' WHERE request_id = ?", (request_id,),
        )
    return {"request_id": request_id, "state": "denied", "change": None}


def approve_and_apply(con, reviewer, row):
    if row["state"] == "applied":
        return applied_change(row)
    if row["state"] not in ("pending", "approved"):
        raise ValueError("REVIEW_ALREADY_DECIDED")

    # An explicit approval can finish a request left approved by the earlier workflow.
    if row["approval_id"] is not None:
        con.execute("DELETE FROM approval WHERE approval_id = ?", (row["approval_id"],))
    approval_id = issue_approval(
        con, reviewer, row["actor"], row["engagement"], row["app_id"], row["status"],
        row["revision"],
    )
    change, error = apply_approved_request(con, row, approval_id)
    if error:
        raise ValueError(error)
    return change


def update_inventory(con, actor, engagement, app_id, status, revision, approval_id):
    approval = con.execute(
        "SELECT 1 FROM approval WHERE approval_id = ? AND actor = ? AND engagement = ? "
        "AND app_id = ? AND status = ? AND revision = ? AND expires > ?",
        (approval_id, actor, engagement, app_id, status, revision, int(time.time())),
    ).fetchone()
    if approval is None:
        audit(con, actor, engagement, "update", "deny", "approval_required")
        return "APPROVAL_REQUIRED"
    changed = con.execute(
        "UPDATE inventory SET status = ?, revision = revision + 1 "
        "WHERE engagement = ? AND app_id = ? AND revision = ?",
        (status, engagement, app_id, revision),
    ).rowcount
    if changed != 1:
        audit(con, actor, engagement, "update", "deny", "revision_conflict")
        return "REVISION_CONFLICT"
    con.execute("DELETE FROM approval WHERE approval_id = ?", (approval_id,))
    audit(con, actor, engagement, "update", "allow", "approved")
    return None


def update(actor, engagement, app_id, status, revision, approval_id):
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        return update_inventory(con, actor, engagement, app_id, status, revision, approval_id)


def applied_change(row):
    return {"app_id": row["app_id"], "status": row["status"], "revision": row["revision"] + 1}


def apply_approved_request(con, row, approval_id):
    error = update_inventory(
        con, row["actor"], row["engagement"], row["app_id"], row["status"],
        row["revision"], approval_id,
    )
    if error:
        return None, error
    con.execute(
        "UPDATE review_request SET state = 'applied', approval_id = NULL WHERE request_id = ?",
        (row["request_id"],),
    )
    return applied_change(row), None


def apply_review(actor, engagement, request_id):
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT * FROM review_request WHERE request_id = ? AND actor = ? AND engagement = ?",
            (request_id, actor, engagement),
        ).fetchone()
        if row is None or row["state"] != "approved":
            audit(con, actor, engagement, "update", "deny", "approval_required")
            return None, "APPROVAL_REQUIRED"
        return apply_approved_request(con, row, row["approval_id"])


def read_audit():
    with database() as con:
        rows = con.execute("SELECT * FROM audit ORDER BY event_id").fetchall()
        for row in rows:
            print(json.dumps(dict(row)))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("audit")
    approve = commands.add_parser("approve")
    approve.add_argument("user", choices=USERS)
    approve.add_argument("app_id")
    approve.add_argument("status", choices=STATUSES)
    approve.add_argument("revision", type=int)
    args = parser.parse_args()
    initialize()
    if args.command == "audit":
        read_audit()
        return
    subject, engagement = USERS[args.user]
    if subject not in WRITERS:
        raise SystemExit("Approval refused: actor has no write role")
    try:
        with database() as con:
            con.execute("BEGIN IMMEDIATE")
            approval_id = issue_approval(
                con, "local-operator", subject, engagement, args.app_id, args.status, args.revision,
            )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(approval_id)


if __name__ == "__main__":
    main()
