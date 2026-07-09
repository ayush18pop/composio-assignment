"""
Debug helper: connect to the Composio MCP server and print available tool names.

Run this before research_agent.py to confirm the search/LLM tool slugs it
expects (COMPOSIO_SEARCH_WEB, COMPOSIO_SEARCH_FETCH_URL_CONTENT,
COMPOSIO_SEARCH_GROQ_CHAT) actually exist on your connected server -- the
exact toolset depends on what's enabled for your Composio project/API key.

Usage:
    export COMPOSIO_MCP_API_KEY=...
    python agent/list_tools.py
"""

import asyncio
import os
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    mcp_url = os.environ.get("COMPOSIO_MCP_URL", "https://connect.composio.dev/mcp")
    api_key = os.environ.get("COMPOSIO_MCP_API_KEY")
    if not api_key:
        sys.exit("Set COMPOSIO_MCP_API_KEY before running.")

    headers = {"x-consumer-api-key": api_key}
    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print(f"{len(tools.tools)} tools available on {mcp_url}:\n")
            for t in tools.tools:
                print(f"- {t.name}: {(t.description or '')[:100]}")


if __name__ == "__main__":
    asyncio.run(main())
