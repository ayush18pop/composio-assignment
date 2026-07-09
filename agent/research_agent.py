"""
Pass-1 research agent for the Composio AI Product Ops take-home.

This is a real MCP client: it connects to Composio's hosted MCP server over
the Model Context Protocol (streamable HTTP transport) and drives the
research entirely through tools discovered live on that server.

The connected server only exposes Composio's meta-tool layer (confirmed via
agent/list_tools.py): COMPOSIO_SEARCH_TOOLS, COMPOSIO_GET_TOOL_SCHEMAS,
COMPOSIO_MULTI_EXECUTE_TOOL, COMPOSIO_REMOTE_BASH_TOOL,
COMPOSIO_REMOTE_WORKBENCH, COMPOSIO_MANAGE_CONNECTIONS,
COMPOSIO_WAIT_FOR_CONNECTIONS -- not the underlying app tools directly. So
every call below goes through COMPOSIO_MULTI_EXECUTE_TOOL.

Note: batching multiple apps' calls into a single COMPOSIO_MULTI_EXECUTE_TOOL
request was tried first, but the server collapses each item's response to a
truncated `data_preview` once a batch carries more than one tool call --
only single-item batches return the full `data` payload. So this script
issues one MULTI_EXECUTE_TOOL call per tool invocation, and gets concurrency
by running multiple apps' pipelines in parallel (bounded by --concurrency)
instead of batching apps together.

Per app:
  1. COMPOSIO_SEARCH_WEB               -> find candidate docs pages (Exa search)
  2. COMPOSIO_SEARCH_FETCH_URL_CONTENT  -> pull readable text from top sources
  3. COMPOSIO_SEARCH_GROQ_CHAT          -> extract the 6 required research fields as strict JSON

Requires: pip install mcp
Env vars:
    COMPOSIO_MCP_URL      MCP server endpoint (defaults to https://connect.composio.dev/mcp)
    COMPOSIO_MCP_API_KEY  Composio API key, sent as the x-consumer-api-key header

Usage:
    python agent/research_agent.py                    # run all 100 apps
    python agent/research_agent.py --limit 5            # smoke test on first 5
    python agent/research_agent.py --concurrency 8      # concurrent app pipelines
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parent.parent
APPS_FILE = ROOT / "data" / "apps.json"
OUT_FILE = ROOT / "data" / "pass1_results.json"

SCHEMA_PROMPT = """You are a product-ops researcher. Given the app name and raw docs text below, extract these fields as strict JSON (no markdown fences, no prose):
{
  "category": "string, one of: CRM/Sales, Support/Helpdesk, Communications, Marketing/Ads, Ecommerce, Data/SEO/Scraping, Dev/Infra, Productivity/PM, Finance/Fintech, AI/Research/Media",
  "one_liner": "what the app does, <20 words",
  "auth_methods": ["OAuth2", "API key", "Basic", "Token", "Other"],
  "self_serve_or_gated": "Self-serve" | "Gated" | "Mixed",
  "gating_notes": "short note on what gates it if gated (paid plan, approval, contact-sales)",
  "api_surface": "REST" | "GraphQL" | "REST+GraphQL" | "Limited/Undocumented" | "None found",
  "api_breadth": "Broad" | "Narrow" | "Unknown",
  "existing_mcp": true | false,
  "buildability_verdict": "Buildable today" | "Buildable with workaround" | "Blocked",
  "blocker": "main blocker if not cleanly buildable, else empty string",
  "evidence_url": "the URL you used as primary evidence",
  "confidence": "High" | "Medium" | "Low"
}
Only use the provided text as evidence. If something is unclear, say so with Low confidence rather than guessing."""


def _content_json(result) -> dict:
    text = "".join(getattr(block, "text", "") for block in result.content)
    return json.loads(text)


async def call_tool_single(session: ClientSession, tool_slug: str, arguments: dict) -> dict:
    """Execute exactly one tool via COMPOSIO_MULTI_EXECUTE_TOOL (batches of >1 truncate to data_preview
    on this server, so single-item calls are used to guarantee full `data` back)."""
    result = await session.call_tool(
        "COMPOSIO_MULTI_EXECUTE_TOOL",
        {
            "tools": [{"tool_slug": tool_slug, "arguments": arguments}],
            "sync_response_to_workbench": False,
            "current_step": tool_slug,
            "current_step_metric": "1/1",
            "thought": f"research pipeline: {tool_slug}",
        },
    )
    if result.isError:
        text = "".join(getattr(b, "text", "") for b in result.content)
        raise RuntimeError(text or f"{tool_slug} returned an error with no message")
    payload = _content_json(result)
    items = payload.get("data", {}).get("results", [])
    if not items:
        raise RuntimeError("MULTI_EXECUTE_TOOL returned no results")
    resp = items[0].get("response", {})
    if not resp.get("successful"):
        raise RuntimeError(resp.get("error") or "tool call unsuccessful")
    data = resp.get("data")
    if not data:
        raise RuntimeError(f"empty data in response: {json.dumps(resp)[:300]}")
    return data


async def research_app(session: ClientSession, app_name: str, hint_url: str) -> dict:
    query = f"{app_name} developer API documentation authentication OAuth API key REST GraphQL MCP"
    try:
        search = await call_tool_single(session, "COMPOSIO_SEARCH_WEB", {"query": query})
    except Exception as e:
        return {"app": app_name, "error": f"search_error: {e}"}

    citations = search.get("citations", []) or []
    urls = [c.get("id") or c.get("url") for c in citations if (c.get("id") or c.get("url"))][:3]
    if hint_url and hint_url not in urls:
        urls = [hint_url] + urls
    urls = urls[:3]

    try:
        fetched = await call_tool_single(
            session, "COMPOSIO_SEARCH_FETCH_URL_CONTENT", {"urls": urls, "max_characters": 6000}
        )
    except Exception as e:
        return {"app": app_name, "error": f"fetch_error: {e}", "urls_tried": urls}

    items = fetched.get("results", [])
    combined_text = ""
    for item in items:
        combined_text += f"\n--- SOURCE: {item.get('id') or item.get('url')} ---\n{item.get('text', '')[:3000]}\n"
    if not combined_text.strip():
        return {"app": app_name, "error": "no_content_extracted", "urls_tried": urls}

    try:
        llm = await call_tool_single(
            session,
            "COMPOSIO_SEARCH_GROQ_CHAT",
            {
                "model": "llama-3.3-70b-versatile",
                "temperature": 0.3,
                "messages": [
                    {"role": "system", "content": SCHEMA_PROMPT},
                    {"role": "user", "content": f"App: {app_name}\n\nDocs text:\n{combined_text[:9000]}"},
                ],
            },
        )
    except Exception as e:
        return {"app": app_name, "error": f"llm_error: {e}", "urls_tried": urls}

    content = llm["choices"][0]["message"]["content"].strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    try:
        parsed = json.loads(content)
    except Exception as e:
        return {"app": app_name, "error": f"json_parse_error: {e}", "raw_content": content[:500], "urls_tried": urls}

    parsed["app"] = app_name
    parsed["urls_used"] = urls
    return parsed


async def run_all(apps: list, mcp_url: str, api_key: str, concurrency: int) -> list:
    results = []
    sem = asyncio.Semaphore(concurrency)
    headers = {"x-consumer-api-key": api_key}

    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def bound_research(app_meta):
                async with sem:
                    r = await research_app(session, app_meta["app"], app_meta["hint_url"])
                    r["num"] = app_meta["num"]
                    r["category_expected"] = app_meta["category"]
                    return r

            total = len(apps)
            tasks = [asyncio.create_task(bound_research(a)) for a in apps]
            for done, coro in enumerate(asyncio.as_completed(tasks), 1):
                r = await coro
                status = "OK" if "error" not in r else f"ERROR: {r['error']}"
                print(f"[{done}/{total}] {r['app']}: {status}")
                results.append(r)

    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only research the first N apps")
    parser.add_argument("--concurrency", type=int, default=4, help="concurrent app pipelines")
    args = parser.parse_args()

    mcp_url = os.environ.get("COMPOSIO_MCP_URL", "https://connect.composio.dev/mcp")
    api_key = os.environ.get("COMPOSIO_MCP_API_KEY")
    if not api_key:
        sys.exit("Set COMPOSIO_MCP_API_KEY before running (see README.md).")

    apps = json.loads(APPS_FILE.read_text())
    if args.limit:
        apps = apps[: args.limit]

    start = time.time()
    results = asyncio.run(run_all(apps, mcp_url, api_key, args.concurrency))
    results.sort(key=lambda r: r["num"])
    OUT_FILE.write_text(json.dumps(results, indent=2))

    errors = sum(1 for r in results if "error" in r)
    print(f"\nDone in {time.time() - start:.0f}s. {len(results) - errors}/{len(results)} succeeded. Wrote {OUT_FILE}")


if __name__ == "__main__":
    main()
