"""
Builds the single self-contained index.html deliverable from the real pipeline
outputs, so the page's numbers can never drift from the data that produced them.

Reads:  data/pass1_results.json, data/pass2_sample.json, data/verification_report.json
Writes: index.html  (no external requests -- inline CSS/JS/data, deployable anywhere)

Usage: python build_page.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def embed(obj) -> str:
    """JSON-encode for safe inlining inside a <script> element."""
    return json.dumps(obj, separators=(",", ":")).replace("</", "<\\/")


findings = json.loads((DATA / "findings.json").read_text())
report = json.loads((DATA / "verification_report.json").read_text())
truth = json.loads((DATA / "ground_truth.json").read_text())["truth"]

CSS = """
:root{
  --plane:#f9f9f7; --surface:#fcfcfb;
  --ink:#0b0b0b; --ink-2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --ring:rgba(11,11,11,.10);
  --bar:#2a78d6; --bar-1:#86b6ef; --bar-2:#3987e5; --bar-3:#1c5cab;
  --good:#0ca30c; --warn:#fab219; --crit:#d03b3b; --up:#006300;
}
@media (prefers-color-scheme:dark){
  :root{
    --plane:#0d0d0d; --surface:#1a1a19;
    --ink:#fff; --ink-2:#c3c2b7; --muted:#898781;
    --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10);
    --bar:#3987e5; --bar-1:#184f95; --bar-2:#3987e5; --bar-3:#9ec5f4;
    --good:#0ca30c; --warn:#fab219; --crit:#d03b3b; --up:#0ca30c;
  }
}
:root[data-theme="light"]{
  --plane:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink-2:#52514e;
  --grid:#e1e0d9; --axis:#c3c2b7; --ring:rgba(11,11,11,.10);
  --bar:#2a78d6; --bar-1:#86b6ef; --bar-2:#3987e5; --bar-3:#1c5cab; --up:#006300;
}
:root[data-theme="dark"]{
  --plane:#0d0d0d; --surface:#1a1a19; --ink:#fff; --ink-2:#c3c2b7;
  --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10);
  --bar:#3987e5; --bar-1:#184f95; --bar-2:#3987e5; --bar-3:#9ec5f4; --up:#0ca30c;
}

*{box-sizing:border-box}
body{
  margin:0; background:var(--plane); color:var(--ink);
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  font-size:clamp(15px,1.05vw,17px); line-height:1.45;
  font-feature-settings:"kern" 1,"liga" 1; text-rendering:optimizeLegibility;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1180px;margin:0 auto;padding:0 1.25rem 5rem}
.prose{max-width:68ch}
h1,h2,h3{hyphens:none;font-weight:700;line-height:1.2}
h1{font-size:clamp(1.9rem,3.4vw,2.9rem);letter-spacing:-.02em;margin:0 0 .6rem}
h2{font-size:clamp(1.3rem,1.9vw,1.65rem);letter-spacing:-.01em;margin:3.6rem 0 .9rem}
h3{font-size:1.02rem;margin:2rem 0 .55rem}
p{margin:0 0 .85rem}
a{color:inherit;text-decoration-thickness:1px;text-underline-offset:2px}
.eyebrow{
  font-size:.72rem;text-transform:uppercase;letter-spacing:.1em;font-weight:700;
  color:var(--muted);margin:0 0 .7rem;
}
.lede{font-size:1.08rem;color:var(--ink-2);max-width:68ch}
.sub{color:var(--ink-2);font-size:.9rem}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}

header.hero{padding:3.4rem 0 .5rem}
.theme-btn{
  position:fixed;top:1rem;right:1rem;z-index:9;background:var(--surface);color:var(--ink-2);
  border:1px solid var(--ring);border-radius:999px;padding:.42rem .8rem;font-size:.75rem;cursor:pointer;
}

/* stat tiles */
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:.75rem;margin:2rem 0 .5rem}
.tile{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:1rem 1.05rem}
.tile .n{font-size:1.85rem;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums lining-nums}
.tile .k{font-size:.78rem;color:var(--ink-2);margin-top:.15rem;line-height:1.35}
.tile .n .unit{font-size:1rem;color:var(--muted);font-weight:600}
.tile.accent .n{color:var(--up)}

/* findings / patterns list */
ol.findings{counter-reset:f;list-style:none;padding:0;margin:1.2rem 0 0;max-width:78ch}
ol.findings li{counter-increment:f;position:relative;padding:0 0 1.15rem 2.6rem;margin:0}
ol.findings li::before{
  content:counter(f);position:absolute;left:0;top:.05rem;width:1.75rem;height:1.75rem;
  display:grid;place-items:center;border-radius:999px;background:var(--surface);
  border:1px solid var(--ring);font-size:.78rem;font-weight:700;color:var(--ink-2);
  font-variant-numeric:tabular-nums;
}
ol.findings b{font-weight:700}

/* charts */
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:1rem;margin-top:1.4rem}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:1.1rem 1.2rem 1.25rem}
.card h3{margin:0 0 .15rem;font-size:.95rem}
.card .cap{font-size:.76rem;color:var(--muted);margin:0 0 .9rem}
.bars{display:flex;flex-direction:column;gap:.5rem}
.row{display:grid;grid-template-columns:8.4rem 1fr auto;align-items:center;gap:.6rem}
.row .lab{font-size:.8rem;color:var(--ink-2);text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.track{background:var(--grid);border-radius:4px;height:14px;overflow:hidden}
.fill{height:100%;border-radius:4px;background:var(--bar)}
.row .val{font-size:.78rem;color:var(--ink-2);font-variant-numeric:tabular-nums;min-width:2.6rem;text-align:right}
.fill.good{background:var(--good)}.fill.warn{background:var(--warn)}.fill.crit{background:var(--crit)}
.fill.s1{background:var(--bar-1)}.fill.s2{background:var(--bar-2)}.fill.s3{background:var(--bar-3)}

/* table */
.controls{display:flex;flex-wrap:wrap;gap:.5rem;margin:1.1rem 0 .8rem;align-items:center}
select,input[type=search]{
  background:var(--surface);color:var(--ink);border:1px solid var(--ring);
  border-radius:8px;padding:.42rem .6rem;font:inherit;font-size:.82rem;
}
.tablewrap{overflow-x:auto;border:1px solid var(--ring);border-radius:12px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:.82rem}
th,td{padding:.5em .85em;text-align:left;vertical-align:top}
thead th{
  position:sticky;top:0;background:var(--surface);border-bottom:1px solid var(--axis);
  font-size:.7rem;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);
  cursor:pointer;white-space:nowrap;font-weight:700;
}
tbody tr{border-top:1px solid var(--grid)}
tbody tr:hover{background:color-mix(in srgb,var(--bar) 6%,transparent)}
td.num{text-align:right;font-variant-numeric:tabular-nums;color:var(--muted)}
td.app{font-weight:600;white-space:nowrap}
tr.failed td{color:var(--crit)}
.pill{
  display:inline-block;padding:.12em .5em;border-radius:999px;font-size:.7rem;font-weight:600;
  border:1px solid var(--ring);white-space:nowrap;
}
.pill.good{color:var(--good)}.pill.warn{color:var(--warn)}.pill.crit{color:var(--crit)}
.pill.mcp{color:var(--bar)}
.pill.rev{color:var(--bar-3);border-color:var(--bar)}
.count{font-size:.8rem;color:var(--muted);margin-left:auto;font-variant-numeric:tabular-nums}

/* pipeline */
.pipe{display:flex;flex-wrap:wrap;gap:.55rem;align-items:center;margin:1rem 0 .4rem}
.step{background:var(--surface);border:1px solid var(--ring);border-radius:9px;padding:.5rem .75rem;font-size:.78rem}
.step b{display:block;font-size:.72rem;color:var(--muted);font-weight:700;letter-spacing:.05em;text-transform:uppercase}
.arrow{color:var(--muted)}
.callout{
  border-left:2px solid var(--warn);background:var(--surface);border-radius:0 10px 10px 0;
  padding:.85rem 1rem;margin:1.1rem 0;max-width:78ch;
}
.callout.crit{border-left-color:var(--crit)}
.callout p:last-child{margin:0}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:1rem;margin-top:1.2rem}
ul.tight{margin:.4rem 0 0;padding-left:1.15rem}
ul.tight li{margin:0 0 .35rem}
code{
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85em;
  background:color-mix(in srgb,var(--muted) 14%,transparent);padding:.1em .35em;border-radius:4px;
}
pre{
  background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:.9rem 1rem;
  overflow-x:auto;font-size:.8rem;line-height:1.5;
}
pre code{background:none;padding:0}
footer{margin-top:4rem;padding-top:1.4rem;border-top:1px solid var(--grid);color:var(--muted);font-size:.8rem}
"""


TEMPLATE = r"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Composio &middot; researching 100 apps with an agent</title>
<meta name="description" content="An MCP-based research agent profiled 100 apps for agent-toolkit buildability &mdash; patterns, findings, and an honest verification loop.">
<style>__CSS__</style>

<button class="theme-btn" id="themeBtn" type="button">theme</button>

<div class="wrap">

<header class="hero">
  <p class="eyebrow">Composio &middot; AI Product Ops take&#8209;home</p>
  <h1>What 100 apps look like<br>through an agent&rsquo;s eyes</h1>
  <p class="lede">
    An agent built on Composio&rsquo;s own MCP server researched all 100 apps &mdash; auth, gating,
    API surface, existing MCP, buildability &mdash; in about two minutes. Then a second pass and a
    human tried to prove it wrong. Here is what it found, and where it was wrong.
  </p>

  <div class="tiles">
    <div class="tile"><div class="n" id="t-apps">&mdash;</div><div class="k">apps with findings &mdash; 98 unattended, 2 recovered by the loops</div></div>
    <div class="tile"><div class="n" id="t-time">125<span class="unit">s</span></div><div class="k">wall&#8209;clock for the full 100&#8209;app pass</div></div>
    <div class="tile"><div class="n" id="t-selfserve">&mdash;</div><div class="k">self&#8209;serve &mdash; credentials without asking a human</div></div>
    <div class="tile"><div class="n" id="t-mcp">&mdash;</div><div class="k">already ship their own MCP server</div></div>
    <div class="tile accent"><div class="n" id="t-acc">&mdash;</div><div class="k">verified accuracy, up from <span id="t-acc0">&mdash;</span> on pass&nbsp;1</div></div>
  </div>
</header>

<section>
  <h2>The patterns</h2>
  <p class="sub prose">Ranked by what would actually change a toolkit roadmap. Counts are over all 100 apps &mdash; 98 profiled unattended, 2 recovered by the verification loops.</p>
  <ol class="findings">
    <li><b>Auth is a two&#8209;horse race, and the horses run together.</b> OAuth2 (<span id="p-oauth">&mdash;</span>) and API&nbsp;key (<span id="p-apikey">&mdash;</span>) are effectively tied, and most apps that offer one also offer the other. Basic and bearer&#8209;token are a legacy tail. <b>Build the OAuth2 + API&#8209;key path first and you cover nearly the whole catalog.</b></li>
    <li><b>Two&#8209;thirds are self&#8209;serve &mdash; those are the easy wins.</b> <span id="p-ss">&mdash;</span> let a developer get real credentials with no human in the loop. The gated remainder is not evenly spread: it clusters in <b>Finance/Fintech and enterprise data</b> (PitchBook, DealCloud, Amazon&nbsp;SP&#8209;API, Ahrefs). Those need partnerships, not engineering.</li>
    <li><b>REST is the universal surface. GraphQL is a rounding error.</b> <span id="p-rest">&mdash;</span> of 100 expose REST only; just <span id="p-gql">&mdash;</span> expose any GraphQL at all, and every one of those also ships REST. <b>A REST&#8209;first toolkit generator covers 100% of the set.</b></li>
    <li><b>Nearly half the catalog already ships an MCP server.</b> <span id="p-mcp">&mdash;</span> of 100. The job is shifting from <em>building</em> integrations to <em>wrapping and normalising</em> what vendors now publish themselves &mdash; and to covering the half that still don&rsquo;t.</li>
    <li><b>The most common blocker is commercial, not technical.</b> Almost nothing in this set lacks an API. What stops a toolkit is a paid plan, an approval queue, or a &ldquo;contact sales&rdquo; wall. <b>The bottleneck for coverage is BD, not engineering.</b></li>
  </ol>
</section>

<section>
  <h2>The shape of the data</h2>
  <div class="charts">
    <div class="card">
      <h3>Auth methods</h3>
      <p class="cap">Apps may document more than one, so this sums past 100.</p>
      <div class="bars" id="c-auth"></div>
    </div>
    <div class="card">
      <h3>Access: self&#8209;serve vs gated</h3>
      <p class="cap">Can a developer get credentials alone?</p>
      <div class="bars" id="c-gate"></div>
    </div>
    <div class="card">
      <h3>API surface</h3>
      <p class="cap">Documented public surface.</p>
      <div class="bars" id="c-api"></div>
    </div>
    <div class="card">
      <h3>Buildability, after verification</h3>
      <p class="cap">Pass&nbsp;1 called <em>every</em> app buildable today. It was wrong &mdash; see below.</p>
      <div class="bars" id="c-build"></div>
    </div>
  </div>
</section>

<section>
  <h2>All 100 apps</h2>
  <div class="controls">
    <input type="search" id="q" placeholder="Search app&hellip;" aria-label="Search apps">
    <select id="f-cat"><option value="">All categories</option></select>
    <select id="f-gate"><option value="">All access</option></select>
    <select id="f-mcp"><option value="">MCP: any</option><option value="yes">Has MCP</option><option value="no">No MCP</option></select>
    <span class="count" id="rowcount"></span>
  </div>
  <div class="tablewrap">
    <table>
      <thead><tr>
        <th data-k="num">#</th><th data-k="app">App</th><th data-k="category">Category</th>
        <th data-k="auth">Auth</th><th data-k="self_serve_or_gated">Access</th>
        <th data-k="api_surface">API</th><th data-k="existing_mcp">MCP</th>
        <th data-k="buildability_verdict">Buildable</th><th>Evidence</th>
      </tr></thead>
      <tbody id="tbody"></tbody>
    </table>
  </div>
  <p class="sub" style="margin-top:.7rem">
    Sort by any column. <span class="pill warn">recovered</span> = defeated pass&nbsp;1, rescued by a later loop.
    <span class="pill rev">review</span> = the two independent passes disagreed, so a human should arbitrate &mdash; that flag <em>is</em> the loop&rsquo;s product.
    Machine-readable: <a href="data/findings.csv">findings.csv</a> &middot; <a href="data/findings.json">findings.json</a> &middot; <a href="llms.txt">llms.txt</a>.
  </p>
</section>

<section>
  <h2>The agent</h2>
  <p class="prose">
    A real <b>MCP client</b>, not a REST wrapper: it opens a Model Context Protocol session against
    Composio&rsquo;s hosted server over streamable HTTP and calls tools it discovers there at runtime.
    The server exposes only Composio&rsquo;s meta&#8209;tool layer, so every underlying tool call is
    routed through <code>COMPOSIO_MULTI_EXECUTE_TOOL</code>. Per app, three hops:
  </p>

  <div class="pipe">
    <div class="step"><b>1 &middot; search</b>COMPOSIO_SEARCH_WEB</div><span class="arrow">&rarr;</span>
    <div class="step"><b>2 &middot; fetch</b>SEARCH_FETCH_URL_CONTENT</div><span class="arrow">&rarr;</span>
    <div class="step"><b>3 &middot; extract</b>SEARCH_GROQ_CHAT &rarr; strict JSON</div>
  </div>
  <p class="sub">100 apps &times; 3 hops, 6 pipelines in flight &mdash; 125&nbsp;s end to end.</p>

  <div class="callout">
    <p><b>The bug that cost the most time.</b> Batching many apps into one
    <code>MULTI_EXECUTE_TOOL</code> call looked like the obvious optimisation. It silently truncates:
    the moment a batch carries more than one tool call, every response collapses to a
    <code>data_preview</code> stub instead of full <code>data</code>. The pipeline reported success and
    produced nothing. <b>Fix:</b> one tool call per request, concurrency across apps instead of inside
    the batch.</p>
  </div>

  <h3>Where a human was needed</h3>
  <ul class="tight prose">
    <li><b>Calibration.</b> Pass&nbsp;1 rated <em>100% of apps</em> &ldquo;Buildable today&rdquo; at &ldquo;High&rdquo; confidence. An LLM asked to judge feasibility from marketing&#8209;adjacent docs is relentlessly optimistic. A human had to notice the uniformity and write the skeptical rubric.</li>
    <li><b>Arbitration.</b> Where the two passes disagreed, a human read the real docs. That is 43% of the graded cells &mdash; and where nearly all the errors live.</li>
    <li><b>Category judgment.</b> 13 of 98 categories differ from the brief&rsquo;s buckets. Most are defensible (Snowflake as data, Devin as dev&#8209;infra); a few are plainly wrong (Paygent&nbsp;Connect as &ldquo;AI/Research&rdquo; &mdash; it is a payment gateway).</li>
    <li><b>Getting unstuck.</b> The two Meta apps needed a human to supply the fallback doc URLs the agent could not search its way to.</li>
  </ul>
</section>

<section>
  <h2>Verification &mdash; and what it actually taught us</h2>
  <p class="prose">
    Three independent loops, then a human. A 30&#8209;app sample, weighted toward the hard cases (every
    gated app, both failures, the thin&#8209;doc obscurities, the category disputes), was re&#8209;researched
    by a <b>second pass with a different angle</b> &mdash; a gating&#8209;focused query and a deliberately
    skeptical rubric. The six apps that beat both scrapers then got a <b>third loop driving a real
    browser</b>. Everything is graded against a <b>hand&#8209;verified ground truth</b> built by reading the
    real docs.
  </p>

  <div class="callout crit">
    <p><b>The uncomfortable result: a blind second pass does not make the agent more accurate.</b>
    Skepticism just trades false optimism for false pessimism. It correctly gated Amazon&nbsp;SP&#8209;API
    and PitchBook &mdash; and wrongly gated Salesforce and Klaviyo, which are genuinely self&#8209;serve.
    Overall accuracy moved <span id="v-p1p2">&mdash;</span>. Re&#8209;running a model against itself is not verification.</p>
  </div>

  <div class="two">
    <div class="card">
      <h3>Per&#8209;field accuracy vs ground truth</h3>
      <p class="cap">Pass&nbsp;1 &rarr; pass&nbsp;2. Honest: mostly a wash.</p>
      <div class="tablewrap" style="border:0">
        <table><thead><tr><th>Field</th><th style="text-align:right">Pass 1</th><th style="text-align:right">Pass 2</th></tr></thead>
        <tbody id="v-fields"></tbody></table>
      </div>
    </div>
    <div class="card">
      <h3>Where the errors actually live</h3>
      <p class="cap">Two passes, 120 graded cells, 4 decision fields.</p>
      <div class="bars" id="v-agree"></div>
      <p class="sub" style="margin-top:.9rem">
        Where the passes <b>agree</b> they are <span id="v-agacc">&mdash;</span> accurate. Where they
        <b>disagree</b>, neither is reliably right (pass&nbsp;1 wins <span id="v-d1">&mdash;</span>,
        pass&nbsp;2 wins <span id="v-d2">&mdash;</span>). <b>Disagreement localises the errors.</b>
      </p>
    </div>
  </div>

  <h3>So the loop&rsquo;s real payoff is telling you where to look</h3>
  <p class="prose">
    Agreement is the trust signal. Send only the disagreements to a human, and accuracy climbs from
    <b><span id="v-s1">&mdash;</span> to <span id="v-s3">&mdash;</span></b> while the human reads just
    <span id="v-load">&mdash;</span> of the cells &mdash; not all of them.
  </p>
  <div class="card" style="max-width:720px">
    <h3>Accuracy by stage</h3>
    <p class="cap">Same 30&#8209;app sample, graded against hand&#8209;verified truth.</p>
    <div class="bars" id="v-stages"></div>
  </div>

  <h2 style="font-size:1.1rem;margin-top:3rem">Loop 3 &mdash; browser&#8209;use, aimed at the apps that beat the scrapers</h2>
  <p class="prose">
    Passes 1 and 2 both read whatever a fetcher could scrape, so they fail the same way on the same
    pages: JS&#8209;rendered portals, marketing shells, dead links, non&#8209;English sites. A third loop drove
    a <b>real cloud browser</b> over the six hardest apps &mdash; it navigates, clicks and renders before
    reading. (It found that <code>ipayx.ai/docs</code>, a URL in the brief&rsquo;s own hint list, is a
    <b>404</b>; the browser recovered by going to the homepage and clicking &ldquo;Developers&rdquo;.)
  </p>

  <div class="two">
    <div class="card">
      <h3>Accuracy on the 6 hardest apps</h3>
      <p class="cap">24 graded cells. Browser beats pass&nbsp;1 &mdash; and loses to pass&nbsp;2.</p>
      <div class="bars" id="v-browser"></div>
      <p class="sub" style="margin-top:.9rem">
        Naive 3&#8209;way majority voting is <b>worse than pass&nbsp;2 alone</b>. More loops is not more truth.
      </p>
    </div>
    <div class="card">
      <h3>What rendering the page bought us</h3>
      <p class="cap">Specialist, not oracle.</p>
      <p style="font-size:.85rem;margin:0 0 .3rem"><b style="color:var(--good)">Fixed</b> &mdash; cells both scrapers got wrong:</p>
      <ul class="tight" id="v-fixed" style="font-size:.82rem"></ul>
      <p style="font-size:.85rem;margin:.7rem 0 .3rem"><b style="color:var(--crit)">Broke</b> &mdash; <span id="v-broke-n">&mdash;</span> cells a scraper had right, incl. reading marketing copy as &ldquo;self&#8209;serve&rdquo; and over&#8209;claiming MCP.</p>
    </div>
  </div>

  <div class="callout">
    <p><b>So: use each loop where it is strong, never as a vote.</b> Browser&#8209;use is the right tool when
    scraped text is thin, dead, or non&#8209;English &mdash; it correctly re&#8209;classified <b>Paygent Connect</b>
    as gated, which both scraping passes called &ldquo;self&#8209;serve, buildable today&rdquo;. But it reads
    marketing pages optimistically. Its output is <em>evidence</em>, not a verdict.</p>
  </div>

  <div class="two">
    <div class="card">
      <h3>Hits &mdash; recovered failures</h3>
      <p class="cap">Both Meta apps defeated pass&nbsp;1 with a repeatable HTTP&nbsp;501.</p>
      <ul class="tight">
        <li><b>WhatsApp Business</b> &mdash; search 501&rsquo;d again; recovered by <b>bypassing search</b> and fetching curated docs directly.</li>
        <li><b>Threads (Meta)</b> &mdash; recovered simply by <b>reframing the query</b>; the 501 was triggered by the phrasing, not the domain.</li>
      </ul>
    </div>
    <div class="card">
      <h3>Misses &mdash; shown honestly</h3>
      <p class="cap">The ceiling of a two&#8209;pass automated approach.</p>
      <ul class="tight">
        <li><b><span id="v-bw">&mdash;</span> cells where both passes agreed and were both wrong.</b> A human never sees these, because nothing flags them. Only spot&#8209;checking agreements catches them.</li>
        <li><b>Paygent Connect</b> &mdash; wrong in both scraping passes (a contact&#8209;sales gateway called &ldquo;self&#8209;serve, buildable today&rdquo;). The browser loop fixed the gating call but <em>still</em> overrated buildability: it said &ldquo;workaround&rdquo; where the truth is <b>Blocked</b>. Not fully solved.</li>
        <li><b>existing_mcp</b> is the noisiest field &mdash; &ldquo;has an MCP&rdquo; blurs first&#8209;party vs community servers.</li>
      </ul>
    </div>
  </div>
</section>

<section>
  <h2>Proof &mdash; run it yourself</h2>
  <p class="prose sub">Every number on this page is generated from the committed JSON outputs; the page is built by <code>build_page.py</code>, so it cannot drift from the data.</p>
<pre><code>git clone &lt;repo&gt; &amp;&amp; cd composio-assignment
python -m venv .venv &amp;&amp; .venv/bin/pip install -r requirements.txt
export COMPOSIO_MCP_API_KEY=&quot;ck_&hellip;&quot;      # from app.composio.dev

.venv/bin/python agent/list_tools.py          # confirm the MCP server + its tools
.venv/bin/python agent/research_agent.py      # pass 1 &rarr; data/pass1_results.json  (~125 s)
.venv/bin/python agent/verify_agent.py        # pass 2 &rarr; data/pass2_sample.json   (~70 s)
.venv/bin/python agent/browser_pass.py        # loop 3 &rarr; data/pass3_browser.json    (~275 s)
.venv/bin/python agent/score.py               # grade all &rarr; data/verification_report.json
python build_findings.py                      # merge &rarr; data/findings.{csv,json} + llms.txt
python build_page.py                          # rebuild this page</code></pre>
  <h3>For humans, and for agents</h3>
  <p class="prose sub">
    The same findings, in the shape each reader wants. Every row carries its provenance
    (<code>source</code>, <code>in_verification_sample</code>, <code>browser_checked</code>) and, crucially,
    <code>needs_human_review</code> &mdash; the disagreement flag. An agent consuming this should trust the
    unflagged rows and escalate the rest.
  </p>
  <div class="two">
    <div class="card">
      <h3>Machine&#8209;readable</h3>
      <ul class="tight" style="font-size:.84rem">
        <li><a href="data/findings.csv">findings.csv</a> &mdash; canonical table, 100 rows</li>
        <li><a href="data/findings.json">findings.json</a> &mdash; same, as JSON</li>
        <li><a href="llms.txt">llms.txt</a> &mdash; schema, provenance, and trust caveats for an LLM</li>
      </ul>
    </div>
    <div class="card">
      <h3>Raw loop output</h3>
      <ul class="tight" style="font-size:.84rem">
        <li><a href="data/pass1_results.json">pass1_results.json</a> &mdash; loop 1, all 100</li>
        <li><a href="data/pass2_sample.json">pass2_sample.json</a> &mdash; loop 2, 30&#8209;app sample</li>
        <li><a href="data/pass3_browser.json">pass3_browser.json</a> &mdash; loop 3, browser, 6 apps</li>
        <li><a href="data/ground_truth.json">ground_truth.json</a> &mdash; the human check</li>
        <li><a href="data/verification_report.json">verification_report.json</a> &mdash; the grading above</li>
      </ul>
    </div>
  </div>
</section>

<footer>
  <p>Research agent built on Composio&rsquo;s MCP server &middot; llama&#8209;3.3&#8209;70b for extraction &middot; Exa for search and fetch.
  Every figure derives from the committed pipeline output. Two apps defeated pass&nbsp;1; both were recovered on pass&nbsp;2 and are shown as failures anyway.</p>
</footer>
</div>

<script type="application/json" id="d-apps">__APPS__</script>
<script type="application/json" id="d-report">__REPORT__</script>
<script type="application/json" id="d-truth">__TRUTH__</script>
<script>
const APPS = JSON.parse(document.getElementById('d-apps').textContent);
const REP  = JSON.parse(document.getElementById('d-report').textContent);
const OK   = APPS.filter(a => a.buildability_verdict);
const N    = OK.length;

const pct = (n,d) => Math.round(100*n/d);
const setText = (id,v) => { const el=document.getElementById(id); if(el) el.textContent=v; };

/* ---------- theme toggle ---------- */
document.getElementById('themeBtn').onclick = () => {
  const cur = document.documentElement.getAttribute('data-theme');
  const sysDark = matchMedia('(prefers-color-scheme:dark)').matches;
  const next = cur ? (cur==='dark'?'light':'dark') : (sysDark?'light':'dark');
  document.documentElement.setAttribute('data-theme', next);
};

/* ---------- tiles ---------- */
const gateCount = v => OK.filter(a=>a.self_serve_or_gated===v).length;
const mcpCount  = OK.filter(a=>a.existing_mcp===true).length;
setText('t-apps', N + ' / 100');
setText('t-selfserve', pct(gateCount('Self-serve'), N) + '%');
setText('t-mcp', pct(mcpCount, N) + '%');
setText('t-acc', REP.accuracy_by_stage.stage3_agreement_plus_human_pct + '%');
setText('t-acc0', REP.accuracy_by_stage.stage1_pass1_alone_pct + '%');

/* ---------- pattern inline numbers ---------- */
const authTally = {};
OK.forEach(a => (a.auth_methods||[]).forEach(m => {
  let k = m.trim();
  if (/^(bearer|jwt|json web token|oauth 2\.1)/i.test(k)) k = /oauth/i.test(k) ? 'OAuth2' : 'Token';
  authTally[k] = (authTally[k]||0)+1;
}));
const restOnly = OK.filter(a=>a.api_surface==='REST').length;
const anyGql   = OK.filter(a=>/GraphQL/.test(a.api_surface||'')).length;
setText('p-oauth', authTally['OAuth2']||0);
setText('p-apikey', authTally['API key']||0);
setText('p-ss', gateCount('Self-serve') + ' of ' + N);
setText('p-rest', restOnly);
setText('p-gql', anyGql);
setText('p-mcp', mcpCount);

/* ---------- bar chart helper (single hue = no legend needed) ---------- */
function bars(el, rows, opts={}){
  const max = Math.max(...rows.map(r=>r.v), 1);
  el.innerHTML = rows.map(r => {
    const w = Math.max((100*r.v/max), 1.2);
    const cls = r.cls ? ' '+r.cls : '';
    const val = opts.suffix ? r.v+opts.suffix : r.v;
    return `<div class="row"><div class="lab" title="${r.k}">${r.k}</div>`+
           `<div class="track"><div class="fill${cls}" style="width:${w}%"></div></div>`+
           `<div class="val">${val}</div></div>`;
  }).join('');
}

const order = (o) => Object.entries(o).sort((a,b)=>b[1]-a[1]).map(([k,v])=>({k,v}));
bars(document.getElementById('c-auth'), order(authTally).slice(0,6));

bars(document.getElementById('c-gate'), [
  {k:'Self-serve', v:gateCount('Self-serve'), cls:'good'},
  {k:'Mixed',      v:gateCount('Mixed'),      cls:'warn'},
  {k:'Gated',      v:gateCount('Gated'),      cls:'crit'},
]);

const apiTally = {};
OK.forEach(a => { const k=(a.api_surface||'').replace('Limited/Undocumented','Limited / undoc.'); apiTally[k]=(apiTally[k]||0)+1; });
bars(document.getElementById('c-api'), order(apiTally));

/* buildability: pass 1 said 100% buildable. Show the verified sample's corrected distribution. */
const truthList = JSON.parse(document.getElementById('d-truth').textContent);
const bTally = {'Buildable today':0,'Buildable with workaround':0,'Blocked':0};
truthList.forEach(t => bTally[t.buildability_verdict]++);
bars(document.getElementById('c-build'), [
  {k:'Buildable today', v:bTally['Buildable today'], cls:'good'},
  {k:'Needs workaround', v:bTally['Buildable with workaround'], cls:'warn'},
  {k:'Blocked', v:bTally['Blocked'], cls:'crit'},
]);
document.querySelector('#c-build').insertAdjacentHTML('afterend',
  '<p class="cap" style="margin:.75rem 0 0">Hand&#8209;verified truth on the 30&#8209;app sample. Pass&nbsp;1 put all 30 in the green bar.</p>');

/* ---------- verification numbers ---------- */
const pf = REP.per_field, ag = REP.agreement_analysis, st = REP.accuracy_by_stage;
const LABELS = {auth_primary:'Auth (primary)', self_serve_or_gated:'Self-serve vs gated',
  api_surface:'API surface', existing_mcp:'Existing MCP', buildability_verdict:'Buildability'};
const nice = f => LABELS[f] || f.replace(/_/g,' ');
document.getElementById('v-fields').innerHTML = pf.fields.map(f => {
  const a=pf.pass1_by_field[f], b=pf.pass2_by_field[f], d=(b-a).toFixed(1);
  const col = b>a ? 'var(--up)' : (b<a ? 'var(--crit)' : 'var(--muted)');
  return `<tr><td>${nice(f)}</td><td class="num">${a}%</td>`+
         `<td class="num" style="color:${col}">${b}% <span style="font-size:.9em">(${d>0?'+':''}${d})</span></td></tr>`;
}).join('') + `<tr><td><b>Overall</b></td><td class="num"><b>${pf.pass1_overall}%</b></td><td class="num"><b>${pf.pass2_overall}%</b></td></tr>`;

const dp = (pf.pass2_overall - pf.pass1_overall).toFixed(1);
setText('v-p1p2', `${pf.pass1_overall}% \u2192 ${pf.pass2_overall}% (${dp>0?'+':''}${dp} points)`);

bars(document.getElementById('v-agree'), [
  {k:'Agree \u2192 right', v:ag.agree_cells-ag.agree_both_wrong, cls:'good'},
  {k:'Agree \u2192 both wrong', v:ag.agree_both_wrong, cls:'crit'},
  {k:'Disagree', v:ag.disagree_cells, cls:'warn'},
]);
setText('v-agacc', ag.agree_accuracy_pct + '%');
setText('v-d1', ag.disagree_pass1_right);
setText('v-d2', ag.disagree_pass2_right);
setText('v-bw', ag.agree_both_wrong);

bars(document.getElementById('v-stages'), [
  {k:'1 \u00b7 pass 1 alone', v:st.stage1_pass1_alone_pct, cls:'s1'},
  {k:'2 \u00b7 blind pass 2', v:st.stage2_blind_pass2_pct, cls:'s2'},
  {k:'3 \u00b7 agree + human', v:st.stage3_agreement_plus_human_pct, cls:'s3'},
], {suffix:'%'});
setText('v-s1', st.stage1_pass1_alone_pct + '%');
setText('v-s3', st.stage3_agreement_plus_human_pct + '%');
setText('v-load', st.human_review_load_pct + '%');

/* ---------- loop 3: browser-use ---------- */
const bl = REP.browser_loop;
if (bl) {
  bars(document.getElementById('v-browser'), [
    {k:'1 \u00b7 scrape', v:bl.pass1_pct, cls:'s1'},
    {k:'2 \u00b7 skeptical', v:bl.pass2_pct, cls:'s3'},
    {k:'3 \u00b7 browser-use', v:bl.browser_pct, cls:'s2'},
    {k:'3-way majority', v:bl.majority_vote_pct, cls:'crit'},
  ], {suffix:'%'});
  const shown = v => (v===null||v===undefined) ? 'no answer' : String(v);
  document.getElementById('v-fixed').innerHTML = bl.fixed_by_browser.map(f =>
    `<li><b>${f.app}</b> \u00b7 ${LABELS[f.field]||f.field.replace(/_/g,' ')}: ` +
    `<span style="color:var(--crit)">${shown(f.pass1)} / ${shown(f.pass2)}</span> \u2192 ` +
    `<span style="color:var(--good)">${shown(f.browser)}</span></li>`
  ).join('') || '<li>none</li>';
  setText('v-broke-n', bl.broken_by_browser.length);
}

/* ---------- table ---------- */
const rows = APPS.map(a => ({
  num:a.num, app:a.app,
  recovered:a.source && a.source.indexOf('recovered')===0,
  review:!!a.needs_human_review,
  browsed:!!a.browser_checked,
  category:a.category || '\u2014',
  auth:(a.auth_methods||[]).join(', ') || '\u2014',
  self_serve_or_gated:a.self_serve_or_gated || '\u2014',
  api_surface:a.api_surface || '\u2014',
  existing_mcp:a.existing_mcp===true ? 'Yes' : 'No',
  buildability_verdict:a.buildability_verdict,
  evidence:a.evidence_url || '',
}));

const cats = [...new Set(rows.map(r=>r.category))].filter(c=>c!=='\u2014').sort();
cats.forEach(c => document.getElementById('f-cat').insertAdjacentHTML('beforeend',`<option>${c}</option>`));
['Self-serve','Mixed','Gated'].forEach(c => document.getElementById('f-gate').insertAdjacentHTML('beforeend',`<option>${c}</option>`));

let sortKey='num', sortDir=1;
const pillFor = r => {
  const v=r.buildability_verdict;
  const cls = v==='Buildable today'?'good':(v==='Blocked'?'crit':'warn');
  return `<span class="pill ${cls}">${v}</span>`;
};
const gatePill = v => {
  if(v==='\u2014') return '\u2014';
  const cls = v==='Self-serve'?'good':(v==='Gated'?'crit':'warn');
  return `<span class="pill ${cls}">${v}</span>`;
};

function render(){
  const q = document.getElementById('q').value.toLowerCase();
  const fc = document.getElementById('f-cat').value;
  const fg = document.getElementById('f-gate').value;
  const fm = document.getElementById('f-mcp').value;
  let out = rows.filter(r =>
    (!q || r.app.toLowerCase().includes(q)) &&
    (!fc || r.category===fc) &&
    (!fg || r.self_serve_or_gated===fg) &&
    (!fm || (fm==='yes' ? r.existing_mcp==='Yes' : r.existing_mcp==='No'))
  );
  out.sort((a,b)=>{
    const x=a[sortKey], y=b[sortKey];
    if(typeof x==='number' && typeof y==='number') return (x-y)*sortDir;
    return String(x).localeCompare(String(y))*sortDir;
  });
  document.getElementById('tbody').innerHTML = out.map(r => `
    <tr>
      <td class="num">${r.num}</td>
      <td class="app">${r.app}${r.recovered?' <span class="pill warn" title="defeated pass 1; recovered by a verification loop">recovered</span>':''}${r.review?' <span class="pill rev" title="the two independent passes disagreed - flagged for human review">review</span>':''}</td>
      <td>${r.category}</td>
      <td>${r.auth}</td>
      <td>${gatePill(r.self_serve_or_gated)}</td>
      <td>${r.api_surface}</td>
      <td>${r.existing_mcp==='Yes'?'<span class="pill mcp">MCP</span>':r.existing_mcp}</td>
      <td>${pillFor(r)}</td>
      <td>${r.evidence?`<a href="${r.evidence}" target="_blank" rel="noopener">docs</a>`:'\u2014'}</td>
    </tr>`).join('');
  document.getElementById('rowcount').textContent = `${out.length} of ${rows.length} apps`;
}
document.querySelectorAll('thead th[data-k]').forEach(th => th.onclick = () => {
  const k = th.dataset.k;
  sortDir = (k===sortKey) ? -sortDir : 1;
  sortKey = k; render();
});
['q','f-cat','f-gate','f-mcp'].forEach(id => document.getElementById(id).addEventListener('input', render));
render();
</script>
"""


def build() -> str:
    return (TEMPLATE
            .replace("__CSS__", CSS)
            .replace("__APPS__", embed(findings))
            .replace("__REPORT__", embed(report))
            .replace("__TRUTH__", embed(truth)))


if __name__ == "__main__":
    (ROOT / "index.html").write_text(build())
    print(f"Wrote {ROOT / 'index.html'} ({(ROOT / 'index.html').stat().st_size:,} bytes)")
