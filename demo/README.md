# Secure Knowledge Assistant: demo UI

An employee-friendly interface for the Secure Knowledge Assistant backend. Plain HTML, CSS and JavaScript, served by a small Python server that also relays API calls.

> **LOCAL DEMO ONLY.** Role switching lets whoever opens the page choose any role, **including Administrator**, without signing in. That is intended for previewing the product on your own machine. A public or shared deployment must use real user authentication and must never let visitors pick their own role.

## Start

1. Create `.env` from the template and fill in your own keys (see below):

   ```bash
   cp .env.example .env
   ```

2. Start (or rebuild, after pulling this change) the backend:

   ```bash
   docker compose build api && docker compose up -d api
   curl http://localhost:8001/health
   ```

3. Start the demo server and open <http://localhost:3000>:

   ```bash
   python3 demo/server.py --port 3000 --backend http://localhost:8001
   ```

On start-up the server prints which roles are ready (names only, never key values).

## Configure `ADMIN_API_KEY`

Add one more line to `.env`, with a value that differs from every other key:

```env
ADMIN_API_KEY=<generate with: python3 -c "import secrets; print(secrets.token_urlsafe(32))">
```

- The backend (`src/api.py`, `src/mcp_server.py`) maps this key to the Administrator scope: HR + Finance + shared documents. This is decided on the server from the key; the browser cannot grant it.
- If `ADMIN_API_KEY` is missing, the Administrator role is unavailable and the demo says so. It never falls back to another role's key.
- If a key value is accidentally reused by two roles, the backend resolves it to the lower-privilege team.
- Rebuild the API image and restart after editing `.env` (`docker compose up -d api` re-reads it).

The demo server reads `HR_API_KEY`, `FINANCE_API_KEY`, `GENERAL_API_KEY` and `ADMIN_API_KEY` from its own environment first and from `.env` second (`--env-file` selects another file).

## Switch roles

Use **Your Workspace** on the right: pick Administrator, HR Team, Finance Team or General Employee. The workspace updates, the chat and any loaded documents are cleared, the document list is reloaded for the new role and a confirmation appears (for example, "You're now viewing as an HR Team member."). Nobody is asked for an API key.

Only the Administrator sees **Administration & Technical Details** (health, technical architecture, API and MCP reference, evaluation results and security testing).

## How the keys are protected

- The browser sends only a role name (`X-Demo-Role`). The demo server maps it to the environment variable and attaches the key when forwarding.
- Key values are never sent to JavaScript, never returned in a response, never logged and never stored in browser storage. A key sent by the browser is discarded.
- The backend still decides permissions from the key it receives, and still returns the same 404 for restricted and non-existent sections.
- The server binds to loopback only (`--host` must be `127.0.0.1` or `::1`), forwards only the five documented endpoints to the backend given at start-up, and validates `Host` and `Origin`.
- `--disable-demo-roles` turns role switching off; no key is attached and requests fail with a clear message. A missing key fails the same way for that role only.
- Pages use a strict Content-Security-Policy (no inline scripts or styles) and escape all backend text.

## Limitations of local demo mode

- Anyone with access to this machine's port (including other local users and any local malware) can choose Administrator. There is no sign-in.
- The keys sit in `.env` or environment variables on the machine running the demo server.
- Hiding the admin area from other roles is a convenience; real enforcement is the backend's key check.
- The demo server is plain HTTP, single-process and not hardened for production.
- Audit logging is by team, so every demo user of a role looks identical in the log.

## Tests

```bash
python3 demo/test_server.py          # proxy: role mapping, fail-safe behavior, host/origin checks
uv run python -m src.test_admin_access   # backend administrator permissions (REST, search and MCP helpers)
```
