# Lab 5 · Engagement isolation and human review

This lab demonstrates how a protected MCP server limits inventory reads and
writes to the signed-in user's engagement, and how an approver reviews a proposed
status change. Follow the commands and expected results in the
[Lab 5 workbook section](../../LabExecises.md#lab-5--prove-engagement-isolation).

## Terminology

| Term | Meaning in this lab |
| --- | --- |
| Inventory | The application catalog stored in SQLite. |
| Application | A software system in the catalog, identified by an `APP-` ID. |
| Engagement | A group of users and application records that forms an access boundary. `ENG-A` has `APP-100`; `ENG-B` has `APP-200`. |
| Actor | The signed-in user verified from the bearer token. The CLI shows a username; the audit table records the subject ID. |
| Scope | A token permission, such as `inventory.read` or `inventory.write`. |
| Role | A local server permission to write or approve; the token's scope is also checked. |
| Application status | The application's current `draft`, `in_review`, or `approved` value. |
| Revision | The record version checked before a status update is applied. |
| Review request | A proposed update with its own ID and decision state. `pending` means the application has not changed yet. |
| Audit event | A record of an allowed or denied action and its verified actor. |

In CRM terms, an engagement resembles a customer account or customer workspace
**for access control**. It is not a customer entity in this fixture: there is no
customer table, and a real customer might have several engagements. The lab
uses `ENG-A` and `ENG-B` to make record isolation visible. The approver can
inspect a cross-engagement application while its review request is pending.

The implementation is in [`store.py`](store.py) and
[`../lab4/protected_server.py`](../lab4/protected_server.py).

## Optional: ask the user to confirm

[`elicit_server.py`](elicit_server.py) and [`elicit_client.py`](elicit_client.py) show
MCP elicitation, where a tool pauses and asks the user to confirm. They run on their own
with `.venv/bin/python lab5/elicit_client.py` from `labs/`. See Part E in the workbook.
