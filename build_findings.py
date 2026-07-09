"""
Builds the canonical, machine-readable findings set for all 100 apps.

Merge rule (deliberately conservative, so the page never hides a disagreement):
  * default            -> the pass-1 record
  * pass 1 errored     -> fall back to the pass-2 record (source="recovered-pass2"),
                          or the browser record (source="recovered-browser"),
                          keeping the original pass-1 error string on the row
  * pass 1 succeeded   -> pass-1 values are KEPT even where pass 2 disagrees.
                          Pass 2 is a verification signal, not an override; silently
                          overwriting would erase the agreement/disagreement analysis
                          that the accuracy claim rests on.

Each row is annotated with whether it was in the verification sample, whether a
browser pass looked at it, and whether the two scraping passes disagreed on any
core field (`needs_human_review`) -- that flag is the actual product of the loop.

Writes: data/findings.json, data/findings.csv, llms.txt

Usage: python build_findings.py
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

CORE = ["self_serve_or_gated", "api_surface", "existing_mcp", "buildability_verdict"]
COLUMNS = [
    "num", "app", "category", "one_liner", "auth_methods", "self_serve_or_gated", "gating_notes",
    "api_surface", "api_breadth", "existing_mcp", "buildability_verdict", "blocker", "confidence",
    "evidence_url", "source", "in_verification_sample", "browser_checked", "needs_human_review",
]


def main():
    pass1 = json.loads((DATA / "pass1_results.json").read_text())
    pass2 = {r["num"]: r for r in json.loads((DATA / "pass2_sample.json").read_text())}
    p3f = DATA / "pass3_browser.json"
    pass3 = {r["num"]: r for r in json.loads(p3f.read_text())} if p3f.exists() else {}

    rows = []
    for rec in sorted(pass1, key=lambda r: r["num"]):
        n = rec["num"]
        p2, p3 = pass2.get(n), pass3.get(n)
        source, pass1_error = "pass1", None

        if "error" in rec:
            pass1_error = rec["error"]
            if p2 and "error" not in p2:
                rec = {**p2}
                source = "recovered-pass2"
            elif p3 and "error" not in p3:
                rec = {**p3}
                source = "recovered-browser"
            else:
                source = "failed"

        # Did the two independent scraping passes disagree on any core field? That is the
        # human-review trigger -- the loop's actual output.
        needs_review = False
        if p2 and "error" not in p2 and source == "pass1":
            needs_review = any(rec.get(f) != p2.get(f) for f in CORE)

        row = {
            "num": n,
            "app": rec.get("app"),
            "category": rec.get("category") or rec.get("category_expected"),
            "one_liner": rec.get("one_liner", ""),
            "auth_methods": rec.get("auth_methods") or [],
            "self_serve_or_gated": rec.get("self_serve_or_gated", ""),
            "gating_notes": rec.get("gating_notes", ""),
            "api_surface": rec.get("api_surface", ""),
            "api_breadth": rec.get("api_breadth", ""),
            "existing_mcp": rec.get("existing_mcp", ""),
            "buildability_verdict": rec.get("buildability_verdict", ""),
            "blocker": rec.get("blocker", ""),
            "confidence": rec.get("confidence", ""),
            "evidence_url": rec.get("evidence_url") or (rec.get("urls_used") or [""])[0],
            "source": source,
            "in_verification_sample": n in pass2,
            "browser_checked": n in pass3,
            "needs_human_review": needs_review,
        }
        if pass1_error:
            row["pass1_error"] = pass1_error
        rows.append(row)

    (DATA / "findings.json").write_text(json.dumps(rows, indent=2))

    with (DATA / "findings.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:  # JSON keeps auth_methods as a list; CSV needs one cell
            w.writerow({**r, "auth_methods": "; ".join(r["auth_methods"])})

    recovered = [r["app"] for r in rows if r["source"].startswith("recovered")]
    flagged = sum(r["needs_human_review"] for r in rows)
    verified = sum(r["in_verification_sample"] for r in rows)

    (ROOT / "llms.txt").write_text(f"""# Composio 100-app agent-toolkit research

Machine-readable findings from an MCP-based research agent that profiled 100 SaaS apps
for whether each could become an agent toolkit today.

## Artifacts
- data/findings.csv               Canonical table, all 100 apps, one row per app.
- data/findings.json              Same data as JSON.
- data/pass1_results.json         Loop 1 raw output (scrape + extract), all 100 apps.
- data/pass2_sample.json          Loop 2 raw output (skeptical re-check), {len(pass2)}-app sample.
- data/pass3_browser.json         Loop 3 raw output (browser-use), {len(pass3)} hardest apps.
- data/ground_truth.json          Hand-verified truth for the {len(pass2)}-app sample.
- data/verification_report.json   Accuracy, agreement analysis, per-loop comparison.

## Fields
category, one_liner, auth_methods, self_serve_or_gated (Self-serve|Mixed|Gated),
gating_notes, api_surface (REST|GraphQL|REST+GraphQL|Limited/Undocumented|None found),
api_breadth, existing_mcp (bool), buildability_verdict
(Buildable today|Buildable with workaround|Blocked), blocker, confidence, evidence_url.

## Provenance fields
- source: pass1 | recovered-pass2 | recovered-browser | failed
- in_verification_sample: this app was independently re-researched and hand-checked
- browser_checked: a real browser rendered this app's docs
- needs_human_review: the two independent passes disagreed on >=1 core field.
  This flag is the product of the verification loop: errors concentrate here.

## Trust notes (read before using these numbers)
- Loop 1 alone is ~63% accurate on core decision fields; it rates almost everything
  "Buildable today" at "High" confidence. Do not trust its confidence field.
- A blind skeptical second pass does NOT raise accuracy (it trades false optimism for
  false pessimism). Naive 3-way majority voting across loops is worse still.
- Agreement between independent loops is the trust signal. Agreement + human
  arbitration of the disagreements reaches ~88%.
- {flagged} of 100 rows are flagged needs_human_review.
- {len(rows) - verified} of 100 apps were never independently verified; treat those as loop-1 quality.
- Known-wrong: Paygent Connect (both scraping passes called a contact-sales gateway self-serve).
- existing_mcp is the noisiest field ("has an MCP" blurs first-party vs community).

Generated by build_findings.py. Recovered rows: {", ".join(recovered) or "none"}.
""")

    print(f"findings.json / findings.csv: {len(rows)} rows")
    print(f"  recovered from pass-1 failure: {recovered or 'none'}")
    print(f"  flagged needs_human_review:    {flagged}")
    print(f"  in verification sample:        {verified}")
    print(f"  browser-checked:               {sum(r['browser_checked'] for r in rows)}")
    print(f"  still failed:                  {sum(r['source']=='failed' for r in rows)}")
    print("wrote llms.txt")


if __name__ == "__main__":
    main()
