# Lab 4 · Keycloak and OAuth

Complete the TLS setup in Lab 3 first and leave nginx running. Run these commands from
`labs/`.

```bash
docker compose -f lab4/compose.yaml up -d --wait
```

The one-shot `realm` service writes the workshop realm. Keycloak imports it and starts
on the loopback port that nginx already uses. The issuer is still
`https://localhost:8444/realms/mcp-training`.

The workshop realm allows up to 12 hours per sign-in. The normal client refreshes
its 10-minute access token during that session. The expiry exercise uses a
20-second access token with refresh disabled.

If your Keycloak container was already running before the session settings
changed, recreate the workshop identity provider to import the new fixture.
This ends existing Keycloak sign-ins. After it starts, sign in again in each tab.

```bash
# Reload the workshop Keycloak fixture and reset its sign-ins.
docker compose -f lab4/compose.yaml up -d --wait --force-recreate
```

The Lab 5 inventory, review requests, and audit log are stored separately in
SQLite. See [Reset Lab 5](../../LabExecises.md#reset-lab-5)
to start Lab 5 with fresh data.

Start the protected MCP server in a separate terminal from `labs/`.

```bash
.venv/bin/python -m lab4.protected_server
```

Use the [lab workbook](../../LabExecises.md) for the PKCE
sign-in and scope exercises. Keep Keycloak running for Lab 5. After the capstone, stop it
and remove the generated realm volume.

```bash
docker compose -f lab4/compose.yaml down -v
```
