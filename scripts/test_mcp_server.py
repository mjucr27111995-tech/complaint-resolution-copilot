"""
Test the deployed MCP server like an agent would: connect, list tools, call one.

Usage:
    .venv\\Scripts\\python scripts/test_mcp_server.py
"""

import asyncio
import json
import os

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(ROOT, ".env"))

URL = os.environ["MCP_SERVER_URL"]
HEADERS = {"x-functions-key": os.environ["MCP_SERVER_KEY"]}


async def main():
    http_client = create_mcp_http_client(headers=HEADERS)
    async with streamable_http_client(URL, http_client=http_client) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # 1. Which tools does the server offer?
            tools = await session.list_tools()
            print("Tools on the MCP server:")
            for t in tools.tools:
                print("  -", t.name, ":", t.description.splitlines()[0])
                print("    inputs:", list(t.input_schema.get("properties", {}).keys()))
            print()

            # 2. Call it with the example from the brief (Mon 2 Mar, not a new account)
            result = await session.call_tool(
                "calculate_deadline_tool",
                {"rule": "Reg E", "error_reported_date": "2026-03-02", "new_account": False},
            )
            answer = json.loads(result.content[0].text)
            print("Call: Reg E, 2026-03-02, new_account=False")
            print("  due_date:", answer["due_date"], "| paragraph:", answer["paragraph"])
            print("  weekend days skipped:", len(answer["weekend_days_skipped"]), "| holidays skipped:", answer["holidays_skipped"])
            print()

            # 3. A case with a holiday (Presidents' Day, 16 Feb 2026)
            result = await session.call_tool(
                "calculate_deadline_tool",
                {"rule": "Reg E", "error_reported_date": "2026-02-09", "new_account": False},
            )
            answer = json.loads(result.content[0].text)
            print("Call: Reg E, 2026-02-09, new_account=False")
            print("  due_date:", answer["due_date"], "| holidays skipped:", answer["holidays_skipped"])


if __name__ == "__main__":
    asyncio.run(main())
