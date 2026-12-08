
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")


async def main():

    # Use the General team's valid API key.
    general_key = os.getenv("GENERAL_API_KEY")

    if not general_key:
        raise RuntimeError("GENERAL_API_KEY is missing from .env")

    server_env = os.environ.copy()
    server_env["MCP_API_KEY"] = general_key

    server_params = StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "src.mcp_server"],
        cwd=str(PROJECT_ROOT),
        env=server_env,
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            print("\nMCP AUDIT LOGGING TESTS")
            print("=" * 50)

            # Test 1: List accessible sources
            print("\nTEST 1: List sources")

            result = await session.call_tool("list_sources")

            print("Tool error:", result.isError)

            for content in result.content:
                if hasattr(content, "text"):
                    print("Response:", content.text[:500])

            # Test 2: Search knowledge
            print("\nTEST 2: Search knowledge")

            result = await session.call_tool(
                "search_knowledge",
                arguments={
                    "question": "What is the minimum password length required?"
                },
            )

            print("Tool error:", result.isError)

            for content in result.content:
                if hasattr(content, "text"):
                    print("Response:", content.text[:500])

            # Test 3: Retrieve an accessible section
            print("\nTEST 3: Accessible document section")

            result = await session.call_tool(
                "get_document_section",
                arguments={
                    "doc_id": "all-it-security-handbook",
                    "section": "Passwords and Access",
                },
            )

            print("Tool error:", result.isError)

            for content in result.content:
                if hasattr(content, "text"):
                    print("Response:", content.text[:500])

            # Test 4: Attempt to access restricted HR document
            print("\nTEST 4: Restricted HR document")

            result = await session.call_tool(
                "get_document_section",
                arguments={
                    "doc_id": "hr-salary-bands",
                    "section": "Band Structure",
                },
            )

            print("Tool error:", result.isError)

            for content in result.content:
                if hasattr(content, "text"):
                    print("Response:", content.text)


if __name__ == "__main__":
    asyncio.run(main())
