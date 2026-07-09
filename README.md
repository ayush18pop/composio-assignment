# Researching 100 apps with an agent

Take-home for Composio's **AI Product Ops Intern** role.

An agent built on **Composio's own MCP server** researched 100 apps — auth method, self-serve vs.
gated access, API surface, whether an MCP server already exists, and buildability as an agent
toolkit — then a second pass and a human tried to prove it wrong.

**→ [Live case study](#) · [`index.html`](index.html)**  *(replace with the deployed URL)*

| | |
|---|---|
| Apps profiled unattended | **98 / 100** |
| Full 100-app pass | **125 s** |
| Self-serve | **64%** |
| Already ship an MCP server | **45%** |
| Verified accuracy | **63.3% → 88.3%** |

---

## The headline findings

1. **Auth is a two-horse race, and the horses run together.** OAuth2 (64) and API key (62) are
   effectively tied, and most apps offering one also offer the other. Build that pair first and you
   cover nearly the whole catalog.
2. **Two-thirds are self-serve.** The gated third clusters in Finance/Fintech and enterprise data
   (PitchBook, DealCloud, Amazon SP-API, Ahrefs). Those need partnerships, not engineering.
3. **REST is universal; GraphQL is a rounding error.** 86 of 98 are REST-only; the 11 with any
   GraphQL all ship REST too. A REST-first generator covers 100% of the set.
4. **Nearly half already ship their own MCP server** (44 of 98). The job is shifting from *building*
   integrations toward *wrapping and normalising* what vendors publish themselves.
5. **The most common blocker is commercial, not technical.** Almost nothing here lacks an API. What
   stops a toolkit is a paid plan, an approval queue, or a "contact sales" wall.

## What the verification loop actually taught us

This is the part worth reading. A 30-app sample — weighted toward every gated app, both pass-1
failures, the thin-doc obscurities, and the category disputes — was re-researched by a second pass
with a *different angle* (gating-focused query + a deliberately skeptical rubric), then graded
against a **hand-verified ground truth** built by reading the real docs.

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

## Honest failures

- **WhatsApp Business and Threads (Meta)** defeated pass 1 — `COMPOSIO_SEARCH_WEB` returns a
  reproducible HTTP 501 on Meta developer-doc queries. Pass 2 recovered both: WhatsApp by *bypassing
  search* and fetching curated docs directly, Threads simply by *reframing the query* (the 501 was
  triggered by phrasing, not the domain). Both are still shown as failures on the page.
- **Paygent Connect is wrong in both passes.** Thin, partly Japanese-language docs; both passes called
  a contact-sales payment gateway "self-serve, buildable today". It also got the category wrong
  (AI/Research — it's a payment gateway).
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
.venv/bin/python agent/research_agent.py     # pass 1  → data/pass1_results.json   (~125 s)
.venv/bin/python agent/verify_agent.py       # pass 2  → data/pass2_sample.json    (~70 s)
.venv/bin/python agent/score.py              # grade   → data/verification_report.json
python build_page.py                         # rebuild index.html from the JSON
```

Smoke-test the pipeline on 5 apps first with `agent/research_agent.py --limit 5`.

> On Arch and other PEP-668 distros, system-wide `pip install` is blocked — the venv above is the
> supported path.

## Layout

| Path | What it is |
|---|---|
| `agent/research_agent.py` | Pass 1 — MCP client, researches all 100 apps |
| `agent/verify_agent.py` | Pass 2 — skeptical re-check of a 30-app sample, with fallback chain |
| `agent/score.py` | Grades both passes vs. ground truth; emits the verification report |
| `agent/list_tools.py` | Debug helper — connects and lists the MCP server's tools |
| `build_page.py` | Renders `index.html` from the JSON, so the page can't drift from the data |
| `data/apps.json` | The 100-app input set |
| `data/verify_sample.json` | The 30-app verification sample + curated fallback doc URLs |
| `data/ground_truth.json` | Hand-verified truth for the sample (the human check) |
| `data/pass1_results.json` | Pass-1 output — all 100 apps |
| `data/pass2_sample.json` | Pass-2 output — the 30-app sample |
| `data/verification_report.json` | Per-field accuracy, agreement analysis, staged accuracy |
| `index.html` | The single self-contained deliverable page |
| `ASSIGNMENT.md` | The original brief |

## Deploying the page

`index.html` is fully self-contained — inline CSS, JS, and data, no external requests. Any static
host works:

```bash
npx vercel deploy --prod    # or drag index.html onto app.netlify.com/drop
```

## Notes and limitations

- **Scored fields** are `auth_primary`, `self_serve_or_gated`, `api_surface`, `existing_mcp`, and
  `buildability_verdict`. Category is deliberately *not* scored — 13 of 98 disagree with the brief's
  buckets, but most disagreements are defensible (Snowflake as data, Devin as dev-infra).
- Ground truth is one researcher's reading of the docs on 2026-07-09; APIs and MCP availability move.
- The extraction model is `llama-3.3-70b-versatile` at temperature 0.3 (pass 1) / 0.2 (pass 2).
- Rotate any API key that has been pasted into a terminal or chat.
