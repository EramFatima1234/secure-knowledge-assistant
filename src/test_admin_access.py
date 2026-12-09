"""Tests for the Administrator role and team-based access.

Uses throwaway keys set below (never real credentials) and the local
ChromaDB data. No OpenAI call and no network access are needed.

Run:
    uv run python -m src.test_admin_access
"""

import os
import unittest

# Throwaway keys. They are set BEFORE the application modules are imported
# so they override anything loaded from a developer's .env file.
TEST_KEYS = {
    "HR_API_KEY": "test-hr-key",
    "FINANCE_API_KEY": "test-finance-key",
    "GENERAL_API_KEY": "test-general-key",
    "ADMIN_API_KEY": "test-admin-key",
}
os.environ.update(TEST_KEYS)
os.environ.setdefault("OPENAI_API_KEY", "not-a-real-key-for-tests")

from fastapi import HTTPException  # noqa: E402

from src import api, mcp_server  # noqa: E402
from src.search_knowledge import get_allowed_teams  # noqa: E402

EXPECTED_DOCUMENT_COUNTS = {"hr": 8, "finance": 8, "general": 5, "admin": 11}
EXPECTED_SCOPES = {
    "hr": ["hr", "all"],
    "finance": ["finance", "all"],
    "general": ["all"],
    "admin": ["hr", "finance", "all"],
}


def section_request(doc_id, section):
    return api.DocumentSectionRequest(doc_id=doc_id, section=section)


class AuthenticationTests(unittest.TestCase):
    def test_each_key_maps_to_its_team(self):
        expected = {
            "test-hr-key": "hr",
            "test-finance-key": "finance",
            "test-general-key": "general",
            "test-admin-key": "admin",
        }
        for key, team in expected.items():
            self.assertEqual(api.get_authenticated_team(key), team)

    def test_unknown_or_missing_key_is_rejected(self):
        for key in (None, "", "wrong-key", "test-admin-key "):
            with self.assertRaises(HTTPException) as caught:
                api.get_authenticated_team(key)
            self.assertEqual(caught.exception.status_code, 401)

    def test_unset_admin_key_grants_nothing(self):
        original = api.API_KEYS
        try:
            api.API_KEYS = [(None, "admin"), ("", "admin")] + [
                item for item in original if item[1] != "admin"
            ]
            for key in ("", "None", "test-admin-key"):
                with self.assertRaises(HTTPException):
                    api.get_authenticated_team(key)
        finally:
            api.API_KEYS = original

    def test_duplicated_key_resolves_to_lower_privilege(self):
        original = api.API_KEYS
        try:
            api.API_KEYS = [("same-key", "general"), ("same-key", "admin")]
            self.assertEqual(api.get_authenticated_team("same-key"), "general")
        finally:
            api.API_KEYS = original

    def test_admin_is_listed_last_in_both_services(self):
        self.assertEqual(api.API_KEYS[-1][1], "admin")
        self.assertEqual(mcp_server.API_KEYS[-1][1], "admin")


class PermissionMappingTests(unittest.TestCase):
    def test_scopes_are_identical_in_every_module(self):
        self.assertEqual(api.ALLOWED_TEAMS, EXPECTED_SCOPES)
        self.assertEqual(mcp_server.ALLOWED_TEAMS, EXPECTED_SCOPES)
        for team, scope in EXPECTED_SCOPES.items():
            self.assertEqual(get_allowed_teams(team), scope)

    def test_unknown_team_is_not_allowed(self):
        with self.assertRaises(ValueError):
            get_allowed_teams("superuser")


class DocumentAccessTests(unittest.TestCase):
    def test_document_counts_per_team(self):
        for team, expected in EXPECTED_DOCUMENT_COUNTS.items():
            result = api.list_sources(user_team=team)
            self.assertEqual(result["user_team"], team)
            self.assertEqual(result["total_documents"], expected, team)

    def test_visible_document_teams(self):
        for team, scope in EXPECTED_SCOPES.items():
            documents = api.list_sources(user_team=team)["documents"]
            self.assertEqual({d["team"] for d in documents}, set(scope), team)

    def test_sources_include_a_date(self):
        for document in api.list_sources(user_team="admin")["documents"]:
            self.assertTrue(document["date"])

    def test_salary_section_visibility(self):
        request = section_request("hr-salary-bands", "Band Structure")
        for team in ("hr", "admin"):
            self.assertEqual(
                api.get_document_section(request, user_team=team)["doc_id"],
                "hr-salary-bands",
            )
        for team in ("finance", "general"):
            with self.assertRaises(HTTPException) as caught:
                api.get_document_section(request, user_team=team)
            self.assertEqual(caught.exception.status_code, 404)

    def test_finance_section_visibility(self):
        request = section_request("finance-expense-policy", "Meal Allowance")
        for team in ("finance", "admin"):
            self.assertEqual(
                api.get_document_section(request, user_team=team)["doc_id"],
                "finance-expense-policy",
            )
        for team in ("hr", "general"):
            with self.assertRaises(HTTPException) as caught:
                api.get_document_section(request, user_team=team)
            self.assertEqual(caught.exception.status_code, 404)

    def test_restricted_and_missing_sections_look_identical(self):
        restricted = section_request("hr-salary-bands", "Band Structure")
        missing = section_request("no-such-document", "Band Structure")
        details = []
        for request in (restricted, missing):
            with self.assertRaises(HTTPException) as caught:
                api.get_document_section(request, user_team="general")
            details.append((caught.exception.status_code, caught.exception.detail))
        self.assertEqual(details[0], details[1])

    def test_shared_section_visible_to_everyone(self):
        request = section_request("all-code-of-conduct", "Gifts and Hospitality")
        for team in EXPECTED_SCOPES:
            self.assertEqual(
                api.get_document_section(request, user_team=team)["team"], "all"
            )

    def test_retrieval_honours_team_scope(self):
        general = api.retrieve_documents("salary band", "general")
        self.assertTrue(general)
        self.assertEqual({d["team"] for d in general}, {"all"})

        admin = api.retrieve_documents("salary band", "admin")
        self.assertIn("hr", {d["team"] for d in admin})


class McpAuthenticationTests(unittest.TestCase):
    """MCP authenticates independently, using MCP_API_KEY."""

    def setUp(self):
        self.saved = os.environ.get("MCP_API_KEY")

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("MCP_API_KEY", None)
        else:
            os.environ["MCP_API_KEY"] = self.saved

    def test_mcp_key_maps_to_team(self):
        for key, team in (
            ("test-hr-key", "hr"),
            ("test-finance-key", "finance"),
            ("test-general-key", "general"),
            ("test-admin-key", "admin"),
        ):
            os.environ["MCP_API_KEY"] = key
            self.assertEqual(mcp_server.get_authenticated_team(), team)

    def test_mcp_rejects_missing_or_invalid_key(self):
        os.environ.pop("MCP_API_KEY", None)
        with self.assertRaises(PermissionError):
            mcp_server.get_authenticated_team()

        os.environ["MCP_API_KEY"] = "wrong-key"
        with self.assertRaises(PermissionError):
            mcp_server.get_authenticated_team()

    def test_mcp_tools_respect_team_scope(self):
        expected = {"general": 5, "hr": 8, "finance": 8, "admin": 11}
        keys = {
            "general": "test-general-key", "hr": "test-hr-key",
            "finance": "test-finance-key", "admin": "test-admin-key",
        }
        for team, count in expected.items():
            os.environ["MCP_API_KEY"] = keys[team]
            result = mcp_server.list_sources()
            self.assertEqual(result["user_team"], team)
            self.assertEqual(result["total_documents"], count)

        os.environ["MCP_API_KEY"] = "test-general-key"
        self.assertEqual(
            mcp_server.get_document_section("hr-salary-bands", "Band Structure"),
            {"detail": "Document section not found"},
        )
        os.environ["MCP_API_KEY"] = "test-admin-key"
        self.assertEqual(
            mcp_server.get_document_section("hr-salary-bands", "Band Structure")["doc_id"],
            "hr-salary-bands",
        )


if __name__ == "__main__":
    unittest.main()
