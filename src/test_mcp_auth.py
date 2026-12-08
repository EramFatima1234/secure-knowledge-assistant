
import asyncio
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parent.parent


async def test_authentication(label: str, api_key: str):
    print(f"\n{'=' * 55}")
    print(f"TEST: {label}")
    print("=" * 55)

    # Pass the key to the MCP server process.
    # An empty value simulates a missing API key.
    server_env = os.environ.copy()
    server_env["MCP_API_KEY"] = api_key

    server_params = StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "src.mcp_server"],
        cwd=str(PROJECT_ROOT),
        env=server_env,
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            try:
                result = await session.call_tool("list_sources")

                print("Tool error:", result.isError)

                for content in result.content:
                    if hasattr(content, "text"):
                        print("Response:", content.text)

                if result.isError:
                    print("PASS: Access was rejected.")
                else:
                    print("FAIL: Access was not rejected.")

            except Exception as error:
                print("Request rejected:", str(error))
                print("PASS: Access was rejected.")


async def main():
    # Test 1: Missing API key
    await test_authentication(
        label="Missing API key",
        api_key="",
    )

    # Test 2: Invalid API key
    await test_authentication(
        label="Invalid API key",
        api_key="invalid_test_key_123",
    )


if __name__ == "__main__":
    asyncio.run(main())
