"""Tests for the demo proxy server (stdlib only, no real backend or real API keys).

All key values below are throwaway test strings.

Run:
    python3 demo/test_server.py
"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import server  # noqa: E402

TEST_KEYS = {
    "admin": "test-admin-key",
    "hr": "test-hr-key",
    "finance": "test-finance-key",
    "general": "test-general-key",
}
TEAM_BY_KEY = {key: role for role, key in TEST_KEYS.items()}


class StubBackend(BaseHTTPRequestHandler):
    """Tiny fake API: resolves the team from X-API-Key like the real one."""

    def log_message(self, format, *args):  # noqa: A002
        pass

    def respond(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            # Reports whether a key was (wrongly) attached to a public call.
            return self.respond(200, {"status": "healthy", "key_sent": "X-API-Key" in self.headers})

        team = TEAM_BY_KEY.get(self.headers.get("X-API-Key"))

        if team is None:
            return self.respond(401, {"detail": "Missing or invalid API key"})

        self.respond(200, {"user_team": team})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.respond(404, {"detail": "Document section not found"})


def serve(handler_server):
    threading.Thread(target=handler_server.serve_forever, daemon=True).start()
    return handler_server


class ProxyTestCase(unittest.TestCase):
    credentials = dict(TEST_KEYS)
    roles_enabled = True

    @classmethod
    def setUpClass(cls):
        cls.backend = serve(ThreadingHTTPServer(("127.0.0.1", 0), StubBackend))

        # A subclass keeps these settings from leaking between test classes.
        class Handler(server.DemoHandler):
            pass

        Handler.backend = cls.backend_url()
        Handler.credentials = dict(cls.credentials)
        Handler.demo_roles_enabled = cls.roles_enabled

        cls.demo = serve(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        cls.base = f"http://127.0.0.1:{cls.demo.server_port}"

    @classmethod
    def backend_url(cls):
        return f"http://127.0.0.1:{cls.backend.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.demo.shutdown()
        cls.backend.shutdown()
        cls.demo.server_close()
        cls.backend.server_close()

    def request(self, method, path, headers=None, body=None):
        request = urllib.request.Request(self.base + path, method=method, data=body, headers=headers or {})

        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read(), error.headers


class ProxyTests(ProxyTestCase):
    def test_serves_index_with_csp(self):
        status, body, headers = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Secure Knowledge Assistant", body)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])

    def test_serves_every_script_the_page_loads(self):
        for path in ("/app.js", "/admin.js", "/icons.js", "/styles.css"):
            status, _, _ = self.request("GET", path)
            self.assertEqual(status, 200, path)

    def test_does_not_serve_other_files(self):
        for path in ("/server.py", "/test_server.py", "/../.env", "/.env"):
            status, _, _ = self.request("GET", path)
            self.assertEqual(status, 404, path)

    def test_each_role_header_attaches_that_roles_key(self):
        for role in TEST_KEYS:
            status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": role})
            self.assertEqual((status, json.loads(body)["user_team"]), (200, role), role)

    def test_role_is_case_insensitive(self):
        status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": " HR "})
        self.assertEqual((status, json.loads(body)["user_team"]), (200, "hr"))

    def test_client_supplied_api_key_is_discarded(self):
        # A browser cannot smuggle its own key (for example an admin key) through the proxy.
        status, _, _ = self.request("GET", "/api/sources", {"X-API-Key": TEST_KEYS["admin"]})
        self.assertEqual(status, 401)

        status, body, _ = self.request(
            "GET", "/api/sources", {"X-API-Key": TEST_KEYS["admin"], "X-Demo-Role": "general"},
        )
        self.assertEqual((status, json.loads(body)["user_team"]), (200, "general"))

    def test_no_role_forwards_without_a_key(self):
        status, _, _ = self.request("GET", "/api/sources")
        self.assertEqual(status, 401)

    def test_unknown_role_is_rejected_before_forwarding(self):
        for role in ("superuser", "root", "../admin", "all"):
            status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": role})
            self.assertEqual((status, json.loads(body)["detail"]), (400, "unknown_role"), role)

    def test_health_is_public_and_gets_no_key(self):
        status, body, _ = self.request("GET", "/api/health", {"X-Demo-Role": "admin"})
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["key_sent"])

    def test_config_reports_availability_but_never_key_values(self):
        status, body, _ = self.request("GET", "/__demo/config")
        self.assertEqual(status, 200)

        data = json.loads(body)
        self.assertTrue(data["demo_roles_enabled"])
        self.assertEqual({r["id"]: r["available"] for r in data["roles"]}, {role: True for role in TEST_KEYS})

        for key in TEST_KEYS.values():
            self.assertNotIn(key, body.decode())

    def test_responses_never_contain_key_values(self):
        for path in ("/api/sources", "/api/health", "/__demo/config", "/"):
            _, body, headers = self.request("GET", path, {"X-Demo-Role": "admin"})
            blob = body.decode() + str(headers)

            for key in TEST_KEYS.values():
                self.assertNotIn(key, blob, path)

    def test_passes_through_backend_404(self):
        status, body, _ = self.request(
            "POST", "/api/documents/section",
            {"Content-Type": "application/json", "X-Demo-Role": "general"},
            b'{"doc_id":"x","section":"y"}',
        )
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["detail"], "Document section not found")

    def test_rejects_unlisted_endpoints_and_methods(self):
        for path in ("/api/docs", "/api/openapi.json", "/api/admin"):
            status, _, _ = self.request("GET", path, {"X-Demo-Role": "admin"})
            self.assertEqual(status, 404, path)

        status, _, _ = self.request("POST", "/api/sources", {"X-Demo-Role": "admin"}, b"{}")
        self.assertEqual(status, 404)

    def test_backend_cannot_be_chosen_by_the_browser(self):
        status, _, _ = self.request("GET", "/api/health", {"X-Backend-URL": "http://127.0.0.1:9"})
        self.assertEqual(status, 200)

    def test_rejects_cross_origin_post(self):
        status, _, _ = self.request(
            "POST", "/api/ask",
            {"Origin": "http://evil.example", "Content-Type": "application/json", "X-Demo-Role": "admin"}, b"{}",
        )
        self.assertEqual(status, 403)

    def test_rejects_cross_origin_get(self):
        status, _, _ = self.request("GET", "/api/sources", {"Origin": "http://evil.example", "X-Demo-Role": "admin"})
        self.assertEqual(status, 403)

    def test_rejects_unexpected_host_header(self):
        for path in ("/", "/__demo/config", "/api/sources"):
            status, _, _ = self.request("GET", path, {"Host": "evil.example", "X-Demo-Role": "admin"})
            self.assertEqual(status, 403, path)

    def test_rejects_oversized_body(self):
        status, _, _ = self.request(
            "POST", "/api/ask",
            {"Content-Type": "application/json", "X-Demo-Role": "general"}, b"x" * (server.MAX_BODY_BYTES + 1),
        )
        self.assertEqual(status, 413)


class MissingCredentialTests(ProxyTestCase):
    credentials = {"general": TEST_KEYS["general"], "hr": TEST_KEYS["hr"]}  # no admin, no finance

    def test_missing_role_credential_fails_safe_without_forwarding(self):
        for role in ("admin", "finance"):
            status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": role})
            self.assertEqual((status, json.loads(body)["detail"]), (503, "role_not_configured"), role)

    def test_missing_admin_never_falls_back_to_another_key(self):
        # Fail closed: an unavailable Administrator must not quietly become another role.
        status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": "admin"})
        self.assertEqual(status, 503)
        self.assertNotIn("user_team", json.loads(body))

    def test_configured_roles_still_work(self):
        status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": "general"})
        self.assertEqual((status, json.loads(body)["user_team"]), (200, "general"))

    def test_config_marks_missing_roles_unavailable(self):
        _, body, _ = self.request("GET", "/__demo/config")
        available = {r["id"]: r["available"] for r in json.loads(body)["roles"]}
        self.assertEqual(available, {"admin": False, "hr": True, "finance": False, "general": True})


class DemoRolesDisabledTests(ProxyTestCase):
    roles_enabled = False

    def test_requests_fail_safely_when_demo_roles_are_disabled(self):
        for role in TEST_KEYS:
            status, body, _ = self.request("GET", "/api/sources", {"X-Demo-Role": role})
            self.assertEqual((status, json.loads(body)["detail"]), (503, "demo_roles_disabled"), role)

    def test_config_reports_disabled_and_no_available_roles(self):
        _, body, _ = self.request("GET", "/__demo/config")
        data = json.loads(body)
        self.assertFalse(data["demo_roles_enabled"])
        self.assertFalse(any(r["available"] for r in data["roles"]))

    def test_health_still_works(self):
        status, _, _ = self.request("GET", "/api/health")
        self.assertEqual(status, 200)


class BackendUnavailableTests(ProxyTestCase):
    @classmethod
    def backend_url(cls):
        return "http://127.0.0.1:9"  # nothing listens on the discard port

    def test_unreachable_backend_returns_502(self):
        status, body, _ = self.request("GET", "/api/health")
        self.assertEqual(status, 502)
        self.assertEqual(json.loads(body)["detail"], "Backend unavailable")


class HelperTests(unittest.TestCase):
    def test_normalize_backend(self):
        self.assertEqual(server.normalize_backend("http://localhost:8001/"), "http://localhost:8001")
        self.assertIsNone(server.normalize_backend("ftp://localhost"))
        self.assertIsNone(server.normalize_backend("http://user:pw@localhost"))
        self.assertIsNone(server.normalize_backend("not a url"))

    def test_parse_env_file_reads_only_wanted_names(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text(
                "# comment\n"
                "HR_API_KEY=hr-value\n"
                "export ADMIN_API_KEY='admin-value'\n"
                "OPENAI_API_KEY=should-not-be-read\n"
                "\nBROKEN LINE\n",
                encoding="utf-8",
            )
            values = server.parse_env_file(path, {"HR_API_KEY", "ADMIN_API_KEY"})

        self.assertEqual(values, {"HR_API_KEY": "hr-value", "ADMIN_API_KEY": "admin-value"})

    def test_parse_env_file_missing_file_is_empty(self):
        self.assertEqual(server.parse_env_file(Path("/nonexistent/.env"), {"HR_API_KEY"}), {})

    def test_environment_takes_precedence_over_env_file(self):
        import os
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("HR_API_KEY=from-file\nFINANCE_API_KEY=file-finance\n", encoding="utf-8")

            clean = {name: "" for name in server.ROLE_ENV_VARS.values()}
            with mock.patch.dict(os.environ, {**clean, "HR_API_KEY": "from-env"}):
                credentials = server.load_role_credentials(path)

        self.assertEqual(credentials, {"hr": "from-env", "finance": "file-finance"})

    def test_every_demo_role_has_its_own_env_variable(self):
        self.assertEqual(
            server.ROLE_ENV_VARS,
            {"admin": "ADMIN_API_KEY", "hr": "HR_API_KEY", "finance": "FINANCE_API_KEY", "general": "GENERAL_API_KEY"},
        )


if __name__ == "__main__":
    unittest.main()
