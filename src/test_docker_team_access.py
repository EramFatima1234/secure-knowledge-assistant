
import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parent.parent

TEAM_TESTS = [
    ("HR", "hr_test_123456789", 8),
    ("Finance", "finance_test_123456789", 8),
    ("General", "general_test_123456789", 5),
]


async def test_team_access(team, api_key, expected_count):
    print(f"\n{'=' * 55}")
    print(f"TEST: {team} team access")
    print("=" * 55)

    server_params = StdioServerParameters(
        command="docker",
        args=[
            "compose", "run", "--rm", "-T",
            "-e", f"MCP_API_KEY={api_key}",
            "mcp",
        ],
        cwd=str(PROJECT_ROOT),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("list_sources")

            if result.isError:
                print("FAIL: Tool returned an error.")
                return

            response_text = next(
                (item.text for item in result.content if hasattr(item, "text")),
                None,
            )

            if not response_text:
                print("FAIL: Empty response.")
                return

            data = json.loads(response_text)
            actual_count = data.get("total_documents")

            print("Team:", data.get("user_team"))
            print("Documents visible:", actual_count)
            print("Expected:", expected_count)

            if data.get("user_team") == team.lower() and actual_count == expected_count:
                print("PASS")
            else:
                print("FAIL")


async def main():
    for team, api_key, expected_count in TEAM_TESTS:
        await test_team_access(team, api_key, expected_count)


if __name__ == "__main__":
    asyncio.run(main())
