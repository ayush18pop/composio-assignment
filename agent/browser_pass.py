"""
Pass-3 BROWSER-USE agent -- the third verification loop.

Passes 1 and 2 both read whatever text a fetcher could scrape. That fails the same
way on the same apps: JS-rendered docs portals, marketing shells with no readable
text, and non-English sites. Those are exactly the apps both passes got wrong.

This loop drives a real cloud browser (BROWSER_TOOL_CREATE_TASK -> poll
BROWSER_TOOL_WATCH_TASK), so the page is *rendered* before it is read, then feeds
the browser agent's report through the same skeptical rubric used in pass 2.

It runs on a deliberately small, hard subset -- the apps where pass 1 and pass 2
were both wrong, both failed, or had visibly thin evidence -- because a browser
task costs ~30-90 s each. The point is not coverage, it is to test whether
rendering the page rescues the cases scraping could not.

Everything still routes through the MCP server via COMPOSIO_MULTI_EXECUTE_TOOL.

Requires: pip install mcp
Env vars: COMPOSIO_MCP_URL (default https://connect.composio.dev/mcp),
          COMPOSIO_MCP_API_KEY (x-consumer-api-key header)

Usage:
    python agent/browser_pass.py
    python agent/browser_pass.py --concurrency 2 --timeout 240
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_agent import call_tool_single  # noqa: E402
from verify_agent import VERIFY_PROMPT  # noqa: E402

from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamablehttp_client  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "data" / "pass3_browser.json"

# The hard subset: both-passes-wrong, pass-1 failures, and thin/non-English docs.
TARGETS = [
    {"num": 84, "app": "Paygent Connect", "url": "https://www.paygent.co.jp/en/",
     "why": "wrong in BOTH passes -- thin, partly Japanese docs"},
    {"num": 50, "app": "fanbasis", "url": "https://fanbasis.com/",
     "why": "thin docs, JS marketing shell"},
    {"num": 85, "app": "iPayX", "url": "https://ipayx.ai/docs",
     "why": "thin docs"},
    {"num": 90, "app": "PitchBook", "url": "https://pitchbook.com/products/api",
     "why": "hard gate -- enterprise only"},
    {"num": 28, "app": "WhatsApp Business", "url": "https://developers.facebook.com/docs/whatsapp/cloud-api/get-started",
     "why": "defeated pass 1 (search HTTP 501)"},
    {"num": 39, "app": "Threads (Meta)", "url": "https://developers.facebook.com/docs/threads/get-started",
     "why": "defeated pass 1 (search HTTP 501)"},
]

BROWSER_TASK = (
    "You are researching this product's developer API. Read this page, and if there are obvious "
    "links to API docs, pricing, or developer/getting-started pages, open them too (at most 3 pages). "
    "Then report, in plain text:\n"
    "1. What the product does, in one line.\n"
    "2. The API authentication method(s) named (OAuth2, API key, Basic auth, bearer token, other).\n"
    "3. Whether a developer can sign up and get API credentials themselves for free or on a trial, "
    "OR whether it requires a paid plan, an approval/review process, business verification, a "
    "partnership, or contacting sales. Quote the exact wording you saw.\n"
    "4. Whether it documents a REST API, a GraphQL API, both, or neither.\n"
    "5. Whether it mentions an MCP server.\n"
    "If the page shows no developer API at all, say so explicitly."
)


async def run_browser_task(session, url: str, timeout_s: int, poll_s: int = 8) -> dict:
    """Create a browser task, poll to terminal state, return {ok, output, steps, status}."""
    try:
        created = await call_tool_single(
            session, "BROWSER_TOOL_CREATE_TASK", {"task": BROWSER_TASK, "startUrl": url}
        )
    except Exception as e:
        return {"ok": False, "status": "create_failed", "output": "", "error": str(e)}

    task_id = created.get("taskId") or created.get("id") or created.get("watch_task_id")
    if not task_id:
        return {"ok": False, "status": "no_task_id", "output": "", "error": json.dumps(created)[:300]}

    deadline = time.time() + timeout_s
    last = {}
    while time.time() < deadline:
        await asyncio.sleep(poll_s)
        try:
            last = await call_tool_single(session, "BROWSER_TOOL_WATCH_TASK", {"taskId": task_id})
        except Exception as e:
            return {"ok": False, "status": "watch_failed", "output": "", "error": str(e), "taskId": task_id}
        status = (last.get("status") or "").lower()
        if status in ("finished", "failed", "stopped"):
            return {
                "ok": bool(last.get("isSuccess")) and bool(last.get("output")),
                "status": status,
                "output": last.get("output") or "",
                "steps": len(last.get("steps") or []),
                "taskId": task_id,
            }
    # timed out -- try to stop the runaway session, keep whatever partial output exists
    try:
        await call_tool_single(session, "BROWSER_TOOL_STOP_TASK", {"taskId": task_id})
    except Exception:
        pass
    return {"ok": False, "status": "timeout", "output": last.get("output") or "", "taskId": task_id}


async def browse_app(session, t: dict, timeout_s: int) -> dict:
    res = await run_browser_task(session, t["url"], timeout_s)
    rec = {"num": t["num"], "app": t["app"], "why_selected": t["why"], "url": t["url"],
           "browser_status": res["status"], "browser_steps": res.get("steps", 0),
           "method": "browser"}

    if not res["output"].strip():
        rec["error"] = f"browser_no_output: {res.get('error') or res['status']}"
        return rec

    rec["browser_report"] = res["output"][:2500]

    # Same skeptical rubric as pass 2, but reading a RENDERED page instead of scraped text.
    try:
        llm = await call_tool_single(
            session,
            "COMPOSIO_SEARCH_GROQ_CHAT",
            {
                "model": "llama-3.3-70b-versatile",
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": VERIFY_PROMPT},
                    {"role": "user",
                     "content": f"App: {t['app']}\n\nA browser agent rendered {t['url']} and reported:\n\n{res['output'][:6000]}"},
                ],
            },
        )
    except Exception as e:
        rec["error"] = f"llm_error: {e}"
        return rec

    content = llm["choices"][0]["message"]["content"].strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    try:
        parsed = json.loads(content)
    except Exception as e:
        rec["error"] = f"json_parse_error: {e}"
        return rec

    parsed.update(rec)
    return parsed


async def run_all(mcp_url, api_key, concurrency, timeout_s):
    results, sem = [], asyncio.Semaphore(concurrency)
    headers = {"x-consumer-api-key": api_key}
    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def bound(t):
                async with sem:
                    print(f"  browsing {t['app']} → {t['url']}")
                    return await browse_app(session, t, timeout_s)

            tasks = [asyncio.create_task(bound(t)) for t in TARGETS]
            for done, coro in enumerate(asyncio.as_completed(tasks), 1):
                r = await coro
                tag = "OK" if "error" not in r else f"ERROR: {r['error']}"
                print(f"[{done}/{len(TARGETS)}] {r['app']} ({r['browser_status']}, {r.get('browser_steps',0)} steps): {tag}")
                results.append(r)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=240, help="seconds per browser task")
    args = ap.parse_args()

    api_key = os.environ.get("COMPOSIO_MCP_API_KEY")
    if not api_key:
        sys.exit("Set COMPOSIO_MCP_API_KEY before running (see README.md).")
    mcp_url = os.environ.get("COMPOSIO_MCP_URL", "https://connect.composio.dev/mcp")

    start = time.time()
    results = asyncio.run(run_all(mcp_url, api_key, args.concurrency, args.timeout))
    results.sort(key=lambda r: r["num"])
    OUT_FILE.write_text(json.dumps(results, indent=2))
    errs = sum(1 for r in results if "error" in r)
    print(f"\nDone in {time.time()-start:.0f}s. {len(results)-errs}/{len(results)} produced findings. Wrote {OUT_FILE}")


if __name__ == "__main__":
    main()
