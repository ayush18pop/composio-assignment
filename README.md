# Researching 100 apps with an agent

Take-home for Composio's **AI Product Ops Intern** role.

An agent built on **Composio's own MCP server** researched 100 apps — auth method, self-serve vs.
gated access, API surface, whether an MCP server already exists, and buildability as an agent
toolkit — then two more independent loops and a human tried to prove it wrong.

### → **[Live case study](https://ayush18pop.github.io/composio-assignment/)**

The deliverable is [`index.html`](index.html): one self-contained file (~216 KB). It is deployed at the
link above, and it also opens straight from disk — no server, no build step, no network. The full
dataset and the downloadable CSV/JSON are embedded inside it.

| | |
|---|---|
| Apps with findings | **100 / 100** (98 unattended, 2 recovered) |
| Full 100-app pass | **125 s** |
| Self-serve | **64%** |
| Already ship an MCP server | **45%** |
| Verified accuracy | **63.3% → 88.3%** |

---

## The headline findings

1. **Auth is a two-horse race, and the horses run together.** OAuth2 (66) and API key (62) are
   effectively tied, and most apps offering one also offer the other. Build that pair first and you
   cover nearly the whole catalog.
2. **Two-thirds are self-serve** (63 of 100). The gated third clusters in Finance/Fintech and enterprise data
   (PitchBook, DealCloud, Amazon SP-API, Ahrefs). Those need partnerships, not engineering.
3. **REST is universal; GraphQL is a rounding error.** 88 of 100 are REST-only; the 11 with any
   GraphQL all ship REST too. A REST-first generator covers 100% of the set.
4. **Nearly half already ship their own MCP server** (45 of 100). The job is shifting from *building*
   integrations toward *wrapping and normalising* what vendors publish themselves.
5. **The most common blocker is commercial, not technical.** Almost nothing here lacks an API. What
   stops a toolkit is a paid plan, an approval queue, or a "contact sales" wall.

## What the verification loops actually taught us

This is the part worth reading. **Three independent loops, then a human.** A 30-app sample — weighted
toward every gated app, both pass-1 failures, the thin-doc obscurities, and the category disputes —
was re-researched by a second pass with a *different angle* (gating-focused query + a deliberately
skeptical rubric). The six apps that beat both scrapers then got a **third loop driving a real cloud
browser**. Everything is graded against a **hand-verified ground truth** built by reading the real docs.

**A blind second pass does not make the agent more accurate.** Skepticism just trades false optimism
for false pessimism: it correctly gated Amazon SP-API and PitchBook, and wrongly gated Salesforce and
Klaviyo, which are genuinely self-serve. Overall accuracy moved 68% → 66.7%. Re-running a model
against itself is not verification.

**Agreement is the trust signal.** Where the two passes agree they are 79.4% accurate. Where they
disagree, neither is reliably right (pass 1 wins 22, pass 2 wins 23) — the errors *concentrate* there.

So the loop's real payoff is telling you **where to look**:

| Stage | Accuracy |
|---|---|
| 1 · pass 1 alone | 63.3% |
| 2 · blind skeptical pass 2 | 64.2% |
| 3 · agreement + human arbitrates only the disagreements | **88.3%** |

The human reads 43% of the cells instead of 100%. The residual error is 14 cells where *both* passes
agreed and were both wrong — nothing flags those, so only spot-checking agreements catches them.
That is the honest ceiling of a two-pass automated approach.

### Loop 3 — browser-use, and why more loops is not more truth

Passes 1 and 2 both read whatever a fetcher could scrape, so they fail the same way on the same
pages. Loop 3 drives a **real cloud browser** (`BROWSER_TOOL_CREATE_TASK` → poll `WATCH_TASK`) over the
six hardest apps: it navigates, clicks and renders before reading. It discovered that `ipayx.ai/docs`
— a URL in the brief's own hint list — is a **404**, and recovered by opening the homepage and
clicking "Developers".

On those 6 apps (24 graded cells):

| Loop | Accuracy |
|---|---|
| 1 · scrape | 25.0% |
| 2 · skeptical | **79.2%** |
| 3 · browser-use | 58.3% |
| naive 3-way majority vote | 50.0% |

**Browser-use is a specialist, not a better oracle.** It fixed 2 cells both scrapers got wrong —
including re-classifying **Paygent Connect** as gated, which both scraping passes called "self-serve,
buildable today" — but it broke 7 cells a scraper had right, reading marketing copy as "self-serve"
and over-claiming MCP. And **naive majority voting across the three loops is worse than pass 2 alone.**

The lesson: use each loop where it is strong, never as a vote. Browser-use is the right tool when
scraped text is thin, dead, or non-English. Its output is *evidence*, not a verdict.

## Honest failures

- **WhatsApp Business and Threads (Meta)** defeated pass 1 — `COMPOSIO_SEARCH_WEB` returns a
  reproducible HTTP 501 on Meta developer-doc queries. Pass 2 recovered both: WhatsApp by *bypassing
  search* and fetching curated docs directly, Threads simply by *reframing the query* (the 501 was
  triggered by phrasing, not the domain). Both are still shown as failures on the page.
- **Paygent Connect** — wrong in both *scraping* passes (a contact-sales payment gateway called
  "self-serve, buildable today"), and it got the category wrong too (AI/Research). The browser loop
  fixed the gating call but *still* overrated buildability: "workaround" where the truth is
  **Blocked**. Not fully solved.
- **`existing_mcp` is the noisiest field.** "Has an MCP" blurs first-party vs. community servers.
- Pass 1 rated **100% of apps "Buildable today" at "High" confidence.** An LLM judging feasibility
  from marketing-adjacent docs is relentlessly optimistic. A human had to notice the uniformity.

---

## Architecture

A **real MCP client**, not a REST-SDK wrapper. It opens a Model Context Protocol session against
Composio's hosted server over streamable HTTP (`x-consumer-api-key` header) and calls tools it
discovers there at runtime.

The connected server exposes only Composio's **meta-tool layer** (verify with `agent/list_tools.py`):
`COMPOSIO_SEARCH_TOOLS`, `COMPOSIO_GET_TOOL_SCHEMAS`, `COMPOSIO_MULTI_EXECUTE_TOOL`,
`COMPOSIO_REMOTE_BASH_TOOL`, `COMPOSIO_REMOTE_WORKBENCH`, `COMPOSIO_MANAGE_CONNECTIONS`,
`COMPOSIO_WAIT_FOR_CONNECTIONS` — not the underlying app tools. So every call is routed through
`COMPOSIO_MULTI_EXECUTE_TOOL`.

Per app, three hops:

```
COMPOSIO_SEARCH_WEB  →  COMPOSIO_SEARCH_FETCH_URL_CONTENT  →  COMPOSIO_SEARCH_GROQ_CHAT
   (find docs)              (pull readable text)              (llama-3.3-70b → strict JSON)
```

100 apps × 3 hops, 6 pipelines in flight, 125 s end to end.

> **The bug that cost the most time.** Batching many apps into one `MULTI_EXECUTE_TOOL` call looks
> like the obvious optimisation. It silently truncates: the moment a batch carries more than one tool
> call, every response collapses to a `data_preview` stub instead of full `data`. The pipeline
> reports success and produces nothing. **Fix:** one tool call per request; get concurrency across
> apps, not inside the batch.

## Run it

Requires Python 3.10+ and a Composio API key from [app.composio.dev](https://app.composio.dev).

```bash
git clone <this-repo> && cd composio-assignment
python -m venv .venv && .venv/bin/pip install -r requirements.txt
export COMPOSIO_MCP_API_KEY="ck_…"          # never commit this
# optional: export COMPOSIO_MCP_URL="https://connect.composio.dev/mcp"   (the default)

.venv/bin/python agent/list_tools.py         # sanity: connect + list the MCP server's tools
.venv/bin/python agent/research_agent.py     # loop 1  → data/pass1_results.json   (~125 s)
.venv/bin/python agent/verify_agent.py       # loop 2  → data/pass2_sample.json    (~70 s)
.venv/bin/python agent/browser_pass.py       # loop 3  → data/pass3_browser.json   (~275 s)
.venv/bin/python agent/score.py              # grade   → data/verification_report.json
python build_findings.py                     # merge   → data/findings.{csv,json} + llms.txt
python build_page.py                         # rebuild index.html from the JSON
```

Smoke-test the pipeline on 5 apps first with `agent/research_agent.py --limit 5`.

> On Arch and other PEP-668 distros, system-wide `pip install` is blocked — the venv above is the
> supported path.

## Layout

| Path | What it is |
|---|---|
| `agent/research_agent.py` | Pass 1 — MCP client, researches all 100 apps |
| `agent/verify_agent.py` | Loop 2 — skeptical re-check of a 30-app sample, with fallback chain |
| `agent/browser_pass.py` | Loop 3 — real browser-use over the 6 hardest apps |
| `agent/score.py` | Grades all loops vs. ground truth; emits the verification report |
| `agent/list_tools.py` | Debug helper — connects and lists the MCP server's tools |
| `build_findings.py` | Merges loops into `findings.{csv,json}` + `llms.txt` (agent-consumable) |
| `build_page.py` | Renders `index.html` from the JSON, so the page can't drift from the data |
| `data/apps.json` | The 100-app input set |
| `data/verify_sample.json` | The 30-app verification sample + curated fallback doc URLs |
| `data/ground_truth.json` | Hand-verified truth for the sample (the human check) |
| `data/pass1_results.json` | Pass-1 output — all 100 apps |
| `data/pass2_sample.json` | Loop-2 output — the 30-app sample |
| `data/pass3_browser.json` | Loop-3 output — browser-use over 6 apps |
| `data/findings.{csv,json}` | **Canonical merged findings, all 100 apps, with provenance** |
| `llms.txt` | Schema, provenance and trust caveats for an agent consumer |
| `data/verification_report.json` | Per-field accuracy, agreement analysis, staged accuracy |
| `index.html` | The single self-contained deliverable page |
| `ASSIGNMENT.md` | The original brief |

## The deliverable

`index.html` is the submission: inline CSS, JS and data, zero external requests, no relative paths.
It carries `findings.csv`, `findings.json` and `llms.txt` as embedded `data:` downloads, so the
machine-readable artifacts travel with the file. Rebuild it any time with:

```bash
python build_findings.py && python build_page.py
```

It is also deployable as-is to any static host, but nothing about it depends on being hosted.

## Consuming this as an agent

`data/findings.csv` / `data/findings.json` carry every row's provenance: `source`
(`pass1` | `recovered-pass2` | `recovered-browser`), `in_verification_sample`, `browser_checked`, and
crucially **`needs_human_review`** — set when the two independent passes disagreed on any core field.
24 of 100 rows carry that flag. Errors concentrate there. Trust the unflagged rows; escalate the rest.
`llms.txt` states the schema and the trust caveats.

## Notes and limitations

- **Scored fields** are `auth_primary`, `self_serve_or_gated`, `api_surface`, `existing_mcp`, and
  `buildability_verdict`. Category is deliberately *not* scored — 13 of 98 disagree with the brief's
  buckets, but most disagreements are defensible (Snowflake as data, Devin as dev-infra).
- Ground truth is one researcher's reading of the docs on 2026-07-09; APIs and MCP availability move.
- The extraction model is `llama-3.3-70b-versatile` at temperature 0.3 (pass 1) / 0.2 (pass 2).
- Rotate any API key that has been pasted into a terminal or chat.
