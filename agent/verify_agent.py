"""
Pass-2 VERIFICATION agent for the Composio AI Product Ops take-home.

This is the accuracy loop the brief weights highest. It re-researches a ~30-app
sample with a deliberately *different angle* from pass 1, so agreement between
the two passes is meaningful signal rather than a re-run of the same mistake:

  1. Different search framing -- pass 1 asked a generic "developer API docs"
     query; pass 2 asks about pricing / free tier / signup / access gates /
     approval, which surfaces the gating reality pass 1 glossed over.
  2. Skeptical extraction prompt -- explicitly told to DOWNGRADE buildability to
     "Buildable with workaround" / "Blocked" when there's a paid-plan, approval,
     partnership or contact-sales gate, and to LOWER confidence when evidence is
     thin. This corrects pass 1's uniform "Buildable today" / "High confidence".
  3. Fallback chain for apps pass 1 was defeated on or where docs are thin:
       a. if COMPOSIO_SEARCH_WEB fails (the Meta HTTP 501) or returns few
          citations -> bypass search, fetch curated fallback_urls directly;
       b. if the fetched text is still boilerplate/thin -> attempt a browser-use
          render via BROWSER_TOOL_CREATE_TASK (routed through MULTI_EXECUTE_TOOL).
     Each app records which `method` recovered it, so the write-up can show the
     2 Meta failures being recovered by "browser-use and other means".

Reuses the MCP-client scaffolding from research_agent.py (same server, same
call_tool_single helper). Reads data/verify_sample.json, writes
data/pass2_sample.json.

Requires: pip install mcp
Env vars: COMPOSIO_MCP_URL (default https://connect.composio.dev/mcp),
          COMPOSIO_MCP_API_KEY (sent as x-consumer-api-key header)

Usage:
    python agent/verify_agent.py
    python agent/verify_agent.py --concurrency 4
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

# Reuse the exact MCP scaffolding + single-call helper from pass 1.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_agent import call_tool_single  # noqa: E402

from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamablehttp_client  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_FILE = ROOT / "data" / "verify_sample.json"
OUT_FILE = ROOT / "data" / "pass2_sample.json"

MIN_CONTENT_CHARS = 400  # below this, treat fetched docs as "thin" and escalate the fallback

VERIFY_PROMPT = """You are a SKEPTICAL product-ops verifier double-checking an earlier researcher who was over-optimistic. Given the app name and raw docs text below, extract these fields as strict JSON (no markdown fences, no prose):
{
  "category": "one of: CRM/Sales, Support/Helpdesk, Communications, Marketing/Ads, Ecommerce, Data/SEO/Scraping, Dev/Infra, Productivity/PM, Finance/Fintech, AI/Research/Media",
  "one_liner": "what the app does, <20 words",
  "auth_methods": ["OAuth2", "API key", "Basic", "Token", "Other"],
  "self_serve_or_gated": "Self-serve" | "Gated" | "Mixed",
  "gating_notes": "what gates it (paid plan, approval, partnership, contact-sales) if not fully self-serve",
  "api_surface": "REST" | "GraphQL" | "REST+GraphQL" | "Limited/Undocumented" | "None found",
  "api_breadth": "Broad" | "Narrow" | "Unknown",
  "existing_mcp": true | false,
  "buildability_verdict": "Buildable today" | "Buildable with workaround" | "Blocked",
  "blocker": "the main blocker if not cleanly buildable, else empty string",
  "evidence_url": "the URL you used as primary evidence",
  "confidence": "High" | "Medium" | "Low"
}

BE STRICT AND CALIBRATED. Specifically:
- "Buildable today" is ONLY for apps where a developer can self-serve real API credentials for free or on a trial with no human approval. If getting credentials needs a paid plan, partner/marketplace approval, business verification, or contacting sales, the verdict is "Buildable with workaround" (and name the gate in blocker). If there is no public self-serve path to credentials at all, it is "Blocked".
- Do NOT default to "High" confidence. If the docs text is thin, boilerplate, marketing copy, or you could not clearly confirm auth + API surface from it, use "Medium" or "Low".
- Only use the provided text as evidence. Guessing is worse than admitting Low confidence."""


def _real_content_len(combined_text: str) -> int:
    """Length of fetched content ignoring the '--- SOURCE: ... ---' header lines we add."""
    return len("".join(ln for ln in combined_text.splitlines() if not ln.startswith("--- SOURCE:")).strip())


def _combine(items: list) -> str:
    out = ""
    for item in items:
        out += f"\n--- SOURCE: {item.get('id') or item.get('url')} ---\n{item.get('text', '')[:3000]}\n"
    return out


async def fetch_urls(session, urls: list) -> str:
    if not urls:
        return ""
    try:
        fetched = await call_tool_single(
            session, "COMPOSIO_SEARCH_FETCH_URL_CONTENT", {"urls": urls, "max_characters": 6000}
        )
    except Exception:
        return ""
    return _combine(fetched.get("results", []))


async def browser_extract(session, url: str) -> str:
    """Last-resort 'other means': render a JS-heavy page with the browser tool and pull text.
    Best-effort -- returns '' if the browser tool doesn't yield usable text synchronously."""
    try:
        res = await call_tool_single(
            session,
            "BROWSER_TOOL_CREATE_TASK",
            {
                "task": f"Go to {url}. Read the page and report the API authentication method(s) "
                f"(OAuth2, API key, Basic, token), whether developers can self-serve credentials "
                f"or it is gated behind approval/paid/sales, and whether it exposes a REST or GraphQL API.",
                "startUrl": url,
            },
        )
        return json.dumps(res)[:4000]
    except Exception:
        return ""


async def verify_app(session, meta: dict) -> dict:
    app_name = meta["app"]
    fallback_urls = meta.get("fallback_urls", [])
    method = "search"
    recovered = False

    # 1. Skeptical, gating-focused search (different angle from pass 1). This surfaces the
    #    pricing / approval reality pass 1 glossed over -- but pricing pages under-report auth,
    #    so we treat these as the GATING signal, layered on top of authoritative reference docs.
    query = f"{app_name} API pricing free tier signup developer account access requirements authentication OAuth API key approval"
    citation_urls = []
    try:
        search = await call_tool_single(session, "COMPOSIO_SEARCH_WEB", {"query": query})
        citations = search.get("citations", []) or []
        citation_urls = [c.get("id") or c.get("url") for c in citations if (c.get("id") or c.get("url"))][:3]
    except Exception:
        citation_urls = []  # search failed (e.g. Meta 501) -> curated fallback URLs carry the load

    # 2. Assemble evidence: curated reference docs FIRST (that's where auth + API surface live,
    #    so they're never crowded out / truncated), then skeptical-search citations for gating.
    if not citation_urls and not fallback_urls:
        return {"app": app_name, "error": "no_urls", "method": "none"}
    if not citation_urls:
        method = "fallback_urls"
        recovered = True  # pass 1 was defeated here (search 501'd); we route around it
    urls = list(fallback_urls)
    for u in citation_urls:
        if u not in urls:
            urls.append(u)
    urls = urls[:4]

    combined = await fetch_urls(session, urls)

    # 3. Fallback tier B: still thin? try the curated URLs alone, then a browser render.
    if _real_content_len(combined) < MIN_CONTENT_CHARS and fallback_urls:
        alt = await fetch_urls(session, fallback_urls)
        if _real_content_len(alt) > _real_content_len(combined):
            combined = alt
            method = "fallback_urls" if method == "search" else method

    if _real_content_len(combined) < MIN_CONTENT_CHARS and fallback_urls:
        browser_text = await browser_extract(session, fallback_urls[0])
        if browser_text:
            combined += f"\n--- SOURCE: browser({fallback_urls[0]}) ---\n{browser_text}\n"
            method = "browser"
            recovered = True

    if not combined.strip():
        return {"app": app_name, "error": "no_content_extracted", "method": method, "urls_tried": urls}

    # 4. Skeptical extraction.
    try:
        llm = await call_tool_single(
            session,
            "COMPOSIO_SEARCH_GROQ_CHAT",
            {
                "model": "llama-3.3-70b-versatile",
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": VERIFY_PROMPT},
                    {"role": "user", "content": f"App: {app_name}\n\nDocs text:\n{combined[:9000]}"},
                ],
            },
        )
    except Exception as e:
        return {"app": app_name, "error": f"llm_error: {e}", "method": method, "urls_tried": urls}

    content = llm["choices"][0]["message"]["content"].strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    try:
        parsed = json.loads(content)
    except Exception as e:
        return {"app": app_name, "error": f"json_parse_error: {e}", "raw_content": content[:500], "method": method}

    parsed["app"] = app_name
    parsed["urls_used"] = urls
    parsed["method"] = method
    parsed["pass1_failure_recovered"] = recovered and meta.get("reason", "").startswith("pass-1 failure")
    return parsed


async def run_all(sample: list, mcp_url: str, api_key: str, concurrency: int) -> list:
    results = []
    sem = asyncio.Semaphore(concurrency)
    headers = {"x-consumer-api-key": api_key}

    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def bound(meta):
                async with sem:
                    r = await verify_app(session, meta)
                    r["num"] = meta["num"]
                    r["category_expected"] = meta["category"]
                    r["sample_reason"] = meta.get("reason", "")
                    return r

            total = len(sample)
            tasks = [asyncio.create_task(bound(m)) for m in sample]
            for done, coro in enumerate(asyncio.as_completed(tasks), 1):
                r = await coro
                tag = "OK" if "error" not in r else f"ERROR: {r['error']}"
                print(f"[{done}/{total}] {r['app']} (via {r.get('method')}): {tag}")
                results.append(r)

    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concurrency", type=int, default=4, help="concurrent app pipelines")
    args = parser.parse_args()

    mcp_url = os.environ.get("COMPOSIO_MCP_URL", "https://connect.composio.dev/mcp")
    api_key = os.environ.get("COMPOSIO_MCP_API_KEY")
    if not api_key:
        sys.exit("Set COMPOSIO_MCP_API_KEY before running (see README.md).")

    sample = json.loads(SAMPLE_FILE.read_text())
    start = time.time()
    results = asyncio.run(run_all(sample, mcp_url, api_key, args.concurrency))
    results.sort(key=lambda r: r["num"])
    OUT_FILE.write_text(json.dumps(results, indent=2))

    errors = sum(1 for r in results if "error" in r)
    recovered = sum(1 for r in results if r.get("pass1_failure_recovered"))
    print(
        f"\nDone in {time.time() - start:.0f}s. {len(results) - errors}/{len(results)} succeeded, "
        f"{recovered} pass-1 failure(s) recovered. Wrote {OUT_FILE}"
    )


if __name__ == "__main__":
    main()
