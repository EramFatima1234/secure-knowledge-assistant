
import asyncio
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parent.parent


async def test_mcp(label: str, api_key: str, should_succeed: bool):
    print(f"\n{'=' * 60}")
    print(f"TEST: {label}")
    print("=" * 60)

    server_env = os.environ.copy()

    server_params = StdioServerParameters(
        command="docker",
        args=[
            "compose",
            "run",
            "--rm",
            "-T",
            "-e",
            f"MCP_API_KEY={api_key}",
            "mcp",
        ],
        cwd=str(PROJECT_ROOT),
        env=server_env,
    )

    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                result = await session.call_tool("list_sources")

                print("Tool error:", result.isError)

                for content in result.content:
                    if hasattr(content, "text"):
                        print("Response:", content.text)

                if should_succeed and not result.isError:
                    print("PASS: MCP authentication and tool execution succeeded.")
                elif not should_succeed and result.isError:
                    print("PASS: Access was correctly rejected.")
                else:
                    print("FAIL: Unexpected result.")

    except Exception as error:
        if not should_succeed:
            print("Request rejected:", str(error))
            print("PASS: Access was rejected.")
        else:
            print("FAIL:", str(error))


async def main():
    await test_mcp(
        label="Valid General API key",
        api_key="general_test_123456789",
        should_succeed=True,
    )

    await test_mcp(
        label="Missing API key",
        api_key="",
        should_succeed=False,
    )

    await test_mcp(
        label="Invalid API key",
        api_key="invalid_test_key_123",
        should_succeed=False,
    )


if __name__ == "__main__":
    asyncio.run(main())
