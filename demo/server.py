"""Local demo server for the Secure Knowledge Assistant UI.

LOCAL DEMONSTRATION ONLY
------------------------
This server lets a person on THIS machine preview the product as different
roles (Administrator, HR Team, Finance Team, General Employee) without typing
API keys. That is a demo convenience, not an authentication system.
Anyone who can reach this server can choose any role, including
Administrator. A public or shared deployment must use real user sign-in and
must never let visitors pick their own role.

How it works
- The browser sends only a role name in the X-Demo-Role header.
- This process maps the role to a server-side environment variable
  (HR_API_KEY, FINANCE_API_KEY, GENERAL_API_KEY, ADMIN_API_KEY) and attaches
  the key when forwarding the request to the backend.
- Key values are never sent to the browser, never returned in a response and
  never logged. Any X-API-Key header sent by the browser is discarded.
- The backend still decides permissions from the key it receives.

Other protections
- Binds to loopback only (refuses other interfaces).
- Only the five documented REST endpoints are forwarded, to the backend given
  at startup (the browser cannot choose the destination).
- Host and Origin headers are validated; request size is limited.
- If demo roles are disabled or a role's credential is missing, the request
  fails with a clear error and nothing is forwarded.

Usage:
    python3 demo/server.py --port 3000 --backend http://localhost:8001
"""

import argparse
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

DEMO_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DEMO_DIR.parent

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/admin.js": ("admin.js", "text/javascript; charset=utf-8"),
    "/icons.js": ("icons.js", "text/javascript; charset=utf-8"),
}

# Demo role -> environment variable that holds its API key (server side only).
ROLE_ENV_VARS = {
    "admin": "ADMIN_API_KEY",
    "hr": "HR_API_KEY",
    "finance": "FINANCE_API_KEY",
    "general": "GENERAL_API_KEY",
}

# (method, backend path) pairs that may be forwarded.
ALLOWED_API = {
    ("GET", "/health"),
    ("POST", "/search"),
    ("POST", "/ask"),
    ("GET", "/sources"),
    ("POST", "/documents/section"),
}

# Endpoints that do not need a role credential.
PUBLIC_PATHS = {"/health"}

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
MAX_BODY_BYTES = 16 * 1024
BACKEND_TIMEOUT_SECONDS = 90

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'self'"
)


def normalize_backend(url: str) -> str | None:
    """Return a clean http(s) base URL, or None when invalid."""

    parsed = urlparse(url.strip())

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None

    if parsed.username or parsed.password:
        return None

    return f"{parsed.scheme}://{parsed.netloc}"


def parse_env_file(path: Path, wanted: set[str]) -> dict[str, str]:
    """Read only the wanted KEY=VALUE pairs from a .env file."""

    values: dict[str, str] = {}

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values

    for line in lines:
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()

        if name in wanted:
            values[name] = value.strip().strip("\"'")

    return values


def load_role_credentials(env_file: Path) -> dict[str, str]:
    """Map role -> API key from the environment, falling back to .env.

    Real environment variables take precedence over the .env file.
    Values stay inside this process.
    """

    wanted = set(ROLE_ENV_VARS.values())
    from_file = parse_env_file(env_file, wanted)
    credentials = {}

    for role, variable in ROLE_ENV_VARS.items():
        value = os.environ.get(variable) or from_file.get(variable)

        if value:
            credentials[role] = value

    return credentials


class DemoHandler(BaseHTTPRequestHandler):
    server_version = "SKADemo/2.0"
    backend = "http://localhost:8001"
    demo_roles_enabled = True
    credentials: dict[str, str] = {}
    own_hosts = set(LOOPBACK_HOSTS)

    # ----- helpers ---------------------------------------------------

    def log_message(self, format, *args):  # noqa: A002
        # Method, path and status only. Never headers, bodies or keys.
        print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else ''}")

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def host_is_ours(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in self.own_hosts

    def origin_is_ours(self) -> bool:
        origin = self.headers.get("Origin")

        if not origin:
            return True

        hostname = urlparse(origin).hostname or ""
        return hostname in self.own_hosts or f"[{hostname}]" in self.own_hosts

    def role_summary(self) -> list[dict]:
        """Which roles can be used. Reports availability, never key values."""

        return [
            {
                "id": role,
                "available": self.demo_roles_enabled and role in self.credentials,
            }
            for role in ROLE_ENV_VARS
        ]

    def credential_for_request(self) -> tuple[str | None, tuple[int, str] | None]:
        """Return (api_key, None) or (None, (status, error_code))."""

        if not self.demo_roles_enabled:
            return None, (503, "demo_roles_disabled")

        role = (self.headers.get("X-Demo-Role") or "").strip().lower()

        if not role:
            # No role selected: forward without a key so the backend answers 401.
            return None, None

        if role not in ROLE_ENV_VARS:
            return None, (400, "unknown_role")

        api_key = self.credentials.get(role)

        if not api_key:
            return None, (503, "role_not_configured")

        return api_key, None

    # ----- static files and config -----------------------------------

    def do_GET(self):
        if not self.host_is_ours() or not self.origin_is_ours():
            return self.send_json(403, {"detail": "Unexpected Host or Origin"})

        path = urlparse(self.path).path

        if path == "/__demo/config":
            return self.send_json(200, {
                "proxy": True,
                "demo_roles_enabled": self.demo_roles_enabled,
                "roles": self.role_summary(),
                "backend": self.backend,
            })

        if path.startswith("/api/"):
            return self.forward("GET", path[len("/api"):])

        entry = STATIC_FILES.get(path)

        if entry is None:
            return self.send_json(404, {"detail": "Not found"})

        filename, content_type = entry
        body = (DEMO_DIR / filename).read_bytes()

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.host_is_ours() or not self.origin_is_ours():
            return self.send_json(403, {"detail": "Cross-origin request rejected"})

        path = urlparse(self.path).path

        if path.startswith("/api/"):
            return self.forward("POST", path[len("/api"):])

        self.send_json(404, {"detail": "Not found"})

    # ----- API forwarding --------------------------------------------

    def forward(self, method: str, backend_path: str) -> None:
        if (method, backend_path) not in ALLOWED_API:
            return self.send_json(404, {"detail": "Endpoint not available through the demo proxy"})

        headers = {"Content-Type": "application/json"}

        if backend_path not in PUBLIC_PATHS:
            api_key, failure = self.credential_for_request()

            if failure:
                status, code = failure
                return self.send_json(status, {"detail": code})

            if api_key:
                headers["X-API-Key"] = api_key

        body = None

        if method == "POST":
            length = int(self.headers.get("Content-Length") or 0)

            if length > MAX_BODY_BYTES:
                return self.send_json(413, {"detail": "Request body too large"})

            body = self.rfile.read(length)

        request = urllib.request.Request(
            self.backend + backend_path,
            data=body,
            method=method,
            headers=headers,
        )

        try:
            with urllib.request.urlopen(request, timeout=BACKEND_TIMEOUT_SECONDS) as response:
                status = response.status
                payload = response.read()

        except urllib.error.HTTPError as error:
            status = error.code
            payload = error.read()

        except (urllib.error.URLError, TimeoutError, OSError):
            return self.send_json(502, {"detail": "Backend unavailable"})

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Secure Knowledge Assistant local demo server")
    parser.add_argument("--host", default="127.0.0.1", help="Loopback interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=3000, help="Port to serve the UI on (default: 3000)")
    parser.add_argument("--backend", default="http://localhost:8001", help="Backend base URL (default: http://localhost:8001)")
    parser.add_argument("--env-file", default=str(PROJECT_ROOT / ".env"), help="Where to read role keys if not in the environment")
    parser.add_argument("--disable-demo-roles", action="store_true", help="Turn off role switching; no credentials will be attached")
    args = parser.parse_args()

    if args.host not in LOOPBACK_HOSTS:
        parser.error("Demo role switching is local-only; --host must be a loopback address (127.0.0.1 or ::1).")

    backend = normalize_backend(args.backend)

    if backend is None:
        parser.error("--backend must be an http(s) URL such as http://localhost:8001")

    DemoHandler.backend = backend
    DemoHandler.demo_roles_enabled = not args.disable_demo_roles
    DemoHandler.credentials = load_role_credentials(Path(args.env_file)) if DemoHandler.demo_roles_enabled else {}

    server = ThreadingHTTPServer((args.host, args.port), DemoHandler)

    print(f"Secure Knowledge Assistant demo: http://{args.host}:{args.port}")
    print(f"Forwarding API calls to:         {backend}")
    print("LOCAL DEMO MODE: anyone who can open this page can choose any role, including Administrator.")

    if not DemoHandler.demo_roles_enabled:
        print("Demo roles are DISABLED: no credentials will be attached.")
    else:
        # Role names only. Key values are never printed.
        for role, variable in ROLE_ENV_VARS.items():
            state = "ready" if role in DemoHandler.credentials else f"NOT SET ({variable} missing)"
            print(f"  role {role:<8} {state}")

        values = list(DemoHandler.credentials.values())

        if len(values) != len(set(values)):
            print("WARNING: two roles share the same key value. The backend will resolve it to the lower-privilege team.")

    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
