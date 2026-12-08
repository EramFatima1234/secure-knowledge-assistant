
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

TEAMS = {
    "hr": {
        "key": os.getenv("HR_API_KEY"),
        "allowed_teams": {"hr", "all"},
        "expected_count": 8,
    },
    "finance": {
        "key": os.getenv("FINANCE_API_KEY"),
        "allowed_teams": {"finance", "all"},
        "expected_count": 8,
    },
    "general": {
        "key": os.getenv("GENERAL_API_KEY"),
        "allowed_teams": {"all"},
        "expected_count": 5,
    },
}


def parse_tool_response(result):
    """Convert an MCP text response into a Python dictionary."""
    if result.isError:
        raise AssertionError("MCP tool returned an error")

    for item in result.content:
        if item.type == "text":
            return json.loads(item.text)

    raise AssertionError("No text response received from MCP tool")


async def test_team(team_name, config):
    print(f"\n{'=' * 55}")
    print(f"TESTING TEAM: {team_name.upper()}")
    print("=" * 55)

    api_key = config["key"]

    assert api_key, f"{team_name.upper()}_API_KEY is missing from .env"

    server_environment = os.environ.copy()
    server_environment["MCP_API_KEY"] = api_key

    server_parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.mcp_server"],
        env=server_environment,
        cwd=str(PROJECT_ROOT),
    )

    async with stdio_client(server_parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Test 1: List accessible documents
            print("\nTEST 1: List accessible documents")

            result = await session.call_tool("list_sources")
            response = parse_tool_response(result)

            documents = response["documents"]
            actual_count = len(documents)

            document_teams = {
                document["team"] for document in documents
            }

            print(f"Authenticated team: {response['user_team']}")
            print(f"Documents returned: {actual_count}")
            print(f"Document teams: {sorted(document_teams)}")

            assert response["user_team"] == team_name, (
                f"Expected {team_name}, got {response['user_team']}"
            )

            assert actual_count == config["expected_count"], (
                f"Expected {config['expected_count']} documents, "
                f"got {actual_count}"
            )

            assert document_teams.issubset(config["allowed_teams"]), (
                f"Unauthorized document team found: {document_teams}"
            )

            print("PASS: Document listing respects team permissions")

            # Test 2: Search accessible knowledge
            print("\nTEST 2: Search accessible knowledge")

            question = {
                "hr": "What is the annual leave entitlement?",
                "finance": "What is the international travel meal allowance?",
                "general": "What is the minimum password length?",
            }[team_name]

            result = await session.call_tool(
                "search_knowledge",
                {"question": question},
            )

            search_response = parse_tool_response(result)

            assert search_response["user_team"] == team_name

            results = search_response.get("results", [])

            for document in results:
                assert document["team"] in config["allowed_teams"], (
                    f"Unauthorized search result: {document['team']}"
                )

            print(f"Question: {question}")
            print(f"Search results: {len(results)}")
            print("PASS: Search results respect team permissions")

            return True


async def main():
    print("\nMCP TEAM ACCESS CONTROL TESTS")
    print("=" * 55)

    results = {}

    for team_name, config in TEAMS.items():
        try:
            results[team_name] = await test_team(team_name, config)
        except Exception as error:
            results[team_name] = False
            print(f"\nFAIL: {team_name.upper()} test")
            print(f"Reason: {type(error).__name__}: {error}")

    print("\n\nFINAL TEST SUMMARY")
    print("=" * 55)

    for team_name, passed in results.items():
        status = "PASS" if passed else "FAIL"
        print(f"{team_name.upper():10} : {status}")

    passed_count = sum(results.values())

    print(f"\nPassed: {passed_count}/{len(TEAMS)}")

    if passed_count != len(TEAMS):
        raise SystemExit(1)

    print("\nAll team access-control tests passed!")


if __name__ == "__main__":
    asyncio.run(main())
