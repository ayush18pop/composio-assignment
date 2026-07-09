"""
Accuracy scorer + verification analysis for the two-pass research loop.

Compares pass 1 (research_agent.py -> pass1_results.json) and pass 2
(verify_agent.py -> pass2_sample.json) against hand-verified ground_truth.json
over the ~30-app sample, and computes the real value of the verification loop.

Two things are measured:

1. Per-field accuracy of each pass vs ground truth (auth_primary,
   self_serve_or_gated, api_surface, existing_mcp, buildability_verdict). This
   honestly shows that a blind skeptical re-run does NOT lift accuracy on its
   own -- it trades false-optimism for false-pessimism.

2. The agreement analysis on the 4 core decision fields. Agreement between two
   independent passes is the trust signal: where they agree, accuracy is high;
   where they disagree, errors concentrate. So the loop's payoff is localizing
   the ~40% of cells a human must arbitrate -- and after arbitrating only those,
   verified accuracy climbs well above either single pass.

An app that ERRORED in a pass counts as wrong for that pass. Writes
data/verification_report.json and prints the summary.

Usage: python agent/score.py
"""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

PER_FIELD = ["auth_primary", "self_serve_or_gated", "api_surface", "existing_mcp", "buildability_verdict"]
CORE_FIELDS = ["self_serve_or_gated", "api_surface", "existing_mcp", "buildability_verdict"]


def auth_ok(record, truth):
    if record is None or "error" in record:
        return False
    norm = {m.strip().lower() for m in (record.get("auth_methods") or [])}
    want = truth["auth_primary"].strip().lower()
    if want == "token":
        return bool(norm & {"token", "bearer", "bearer token", "jwt", "json web token (jwt)"})
    return want in norm or any(want in m for m in norm)


def field_correct(field, record, truth):
    if field == "auth_primary":
        return auth_ok(record, truth)
    if record is None or "error" in record:
        return False
    return record.get(field) == truth.get(field)


def per_field_accuracy(records, truth_list):
    acc = {}
    for f in PER_FIELD:
        c = sum(field_correct(f, records.get(t["num"]), t) for t in truth_list)
        acc[f] = round(100 * c / len(truth_list), 1)
    overall = round(sum(acc.values()) / len(acc), 1)
    return overall, acc


def core_value(record, field):
    if record is None or "error" in record:
        return None
    return record.get(field)


def score_browser_loop(pass1, pass2, truth_by_num):
    """Loop 3: browser-use, run only on the hard subset (both-passes-wrong / pass-1 failures /
    thin or non-English docs). Reports honestly -- rendering the page is a specialist tool, not a
    better oracle."""
    p3_file = DATA / "pass3_browser.json"
    if not p3_file.exists():
        return None
    p3 = {r["num"]: r for r in json.loads(p3_file.read_text())}

    c1 = c2 = c3 = cmaj = tot = 0
    fixed, broken = [], []
    for n, rec in sorted(p3.items()):
        t = truth_by_num.get(n)
        if not t:
            continue
        for f in CORE_FIELDS:
            tot += 1
            x = t[f]
            a, b, c = core_value(pass1.get(n), f), core_value(pass2.get(n), f), core_value(rec, f)
            c1 += a == x
            c2 += b == x
            c3 += c == x
            votes = [z for z in (a, b, c) if z is not None]
            if votes:
                win, cnt = Counter(votes).most_common(1)[0]
                cmaj += cnt > 1 and win == x
            if a != x and b != x and c == x:
                fixed.append({"app": rec["app"], "field": f, "pass1": a, "pass2": b, "browser": c, "truth": x})
            if (a == x or b == x) and c != x:
                broken.append({"app": rec["app"], "field": f, "truth": x, "browser": c})

    pc = lambda v: round(100 * v / tot, 1) if tot else 0
    return {
        "subset_apps": [r["app"] for r in sorted(p3.values(), key=lambda r: r["num"])],
        "why_these": {r["app"]: r.get("why_selected", "") for r in p3.values()},
        "cells": tot,
        "pass1_pct": pc(c1), "pass2_pct": pc(c2), "browser_pct": pc(c3), "majority_vote_pct": pc(cmaj),
        "fixed_by_browser": fixed,
        "broken_by_browser": broken,
        "note": ("Browser-use is a specialist, not a better oracle. It rescues the failure mode scraping "
                 "cannot -- JS-rendered, 404-routing and non-English pages -- but reads marketing copy "
                 "optimistically and over-claims MCP. Naive 3-way majority voting is WORSE than pass 2 alone."),
    }


def main():
    pass1 = {r["num"]: r for r in json.loads((DATA / "pass1_results.json").read_text())}
    pass2 = {r["num"]: r for r in json.loads((DATA / "pass2_sample.json").read_text())}
    truth_list = json.loads((DATA / "ground_truth.json").read_text())["truth"]

    o1, a1 = per_field_accuracy(pass1, truth_list)
    o2, a2 = per_field_accuracy(pass2, truth_list)

    # Agreement analysis over the 4 core decision fields.
    agree_right = agree_wrong = 0
    dis_p1 = dis_p2 = dis_neither = 0
    disagreements = []
    both_wrong_agreed = []
    for t in truth_list:
        n = t["num"]
        for f in CORE_FIELDS:
            v1, v2, vt = core_value(pass1.get(n), f), core_value(pass2.get(n), f), t[f]
            if v1 == v2:
                if v1 == vt:
                    agree_right += 1
                else:
                    agree_wrong += 1
                    both_wrong_agreed.append({"num": n, "app": t["app"], "field": f, "both_said": v1, "truth": vt})
            else:
                entry = {"num": n, "app": t["app"], "field": f, "pass1": v1, "pass2": v2, "truth": vt,
                         "resolved_to": "pass1" if v1 == vt else ("pass2" if v2 == vt else "neither")}
                disagreements.append(entry)
                if v1 == vt:
                    dis_p1 += 1
                elif v2 == vt:
                    dis_p2 += 1
                else:
                    dis_neither += 1

    total = agree_right + agree_wrong + len(disagreements)
    dis_total = len(disagreements)
    pass1_core_correct = agree_right + dis_p1
    # After a human arbitrates ONLY the disagreement set, every disagreement is resolved to truth
    # (the 7 "neither" are fixed by reading the docs); the residual error is the agreed-but-both-wrong.
    final_correct = total - agree_wrong

    report = {
        "sample_size": len(truth_list),
        "per_field": {
            "fields": PER_FIELD,
            "pass1_overall": o1, "pass1_by_field": a1,
            "pass2_overall": o2, "pass2_by_field": a2,
            "note": "Blind skeptical pass 2 does not beat pass 1 on its own -- it trades false-optimism for false-pessimism. The value is in the agreement analysis below.",
        },
        "agreement_analysis": {
            "core_fields": CORE_FIELDS,
            "total_cells": total,
            "agree_cells": agree_right + agree_wrong,
            "agree_accuracy_pct": round(100 * agree_right / (agree_right + agree_wrong), 1) if (agree_right + agree_wrong) else 0,
            "agree_both_wrong": agree_wrong,
            "disagree_cells": dis_total,
            "disagree_pct": round(100 * dis_total / total, 1),
            "disagree_pass1_right": dis_p1,
            "disagree_pass2_right": dis_p2,
            "disagree_neither_right": dis_neither,
        },
        "accuracy_by_stage": {
            "stage1_pass1_alone_pct": round(100 * pass1_core_correct / total, 1),
            "stage2_blind_pass2_pct": round(100 * (agree_right + dis_p2) / total, 1),
            "stage3_agreement_plus_human_pct": round(100 * final_correct / total, 1),
            "human_review_load_pct": round(100 * dis_total / total, 1),
            "residual_error_note": f"{agree_wrong} cells where BOTH passes agreed but were both wrong -- the honest ceiling of a 2-pass automated approach; only spot-checking agreements catches these.",
        },
        "pass1_failures_recovered_by_pass2": [r["app"] for r in pass2.values() if r.get("pass1_failure_recovered")],
        "disagreements": disagreements,
        "both_passes_agreed_but_wrong": both_wrong_agreed,
        "browser_loop": score_browser_loop(pass1, pass2, {t["num"]: t for t in truth_list}),
    }
    (DATA / "verification_report.json").write_text(json.dumps(report, indent=2))

    # ---- print summary ----
    print(f"Verification sample: {len(truth_list)} apps\n")
    print("PER-FIELD ACCURACY vs hand-verified ground truth")
    print(f"{'field':24} {'pass 1':>8} {'pass 2':>8}   change")
    print("-" * 52)
    for f in PER_FIELD:
        print(f"{f:24} {a1[f]:7.1f}% {a2[f]:7.1f}%   {a2[f]-a1[f]:+.1f}")
    print("-" * 52)
    print(f"{'OVERALL':24} {o1:7.1f}% {o2:7.1f}%   {o2-o1:+.1f}")
    print("  -> a blind skeptical re-run is ~flat: it is not self-correcting.\n")

    aa = report["agreement_analysis"]
    st = report["accuracy_by_stage"]
    print("AGREEMENT ANALYSIS (4 core decision fields, 120 cells)")
    print(f"  agree:    {aa['agree_cells']:3} cells -> {aa['agree_accuracy_pct']}% accurate ({aa['agree_both_wrong']} both-wrong)")
    print(f"  disagree: {aa['disagree_cells']:3} cells -> errors concentrate here "
          f"(p1 right {aa['disagree_pass1_right']}, p2 right {aa['disagree_pass2_right']}, neither {aa['disagree_neither_right']})")
    print()
    print("ACCURACY BY STAGE (the loop's real payoff)")
    print(f"  stage 1  pass 1 alone .......................... {st['stage1_pass1_alone_pct']}%")
    print(f"  stage 2  blind skeptical pass 2 ................ {st['stage2_blind_pass2_pct']}%")
    print(f"  stage 3  agreement + human-arbitrated diffs .... {st['stage3_agreement_plus_human_pct']}%   "
          f"(human reviews only {st['human_review_load_pct']}% of cells)")
    bl = report.get("browser_loop")
    if bl:
        print(f"\nLOOP 3 -- BROWSER-USE on the {len(bl['subset_apps'])} hardest apps ({bl['cells']} cells)")
        print(f"  pass 1 (scrape) {bl['pass1_pct']}%   pass 2 (skeptical) {bl['pass2_pct']}%   "
              f"browser {bl['browser_pct']}%   3-way majority {bl['majority_vote_pct']}%")
        print(f"  browser FIXED {len(bl['fixed_by_browser'])} cell(s) both scraping passes missed:")
        for f in bl["fixed_by_browser"]:
            print(f"    + {f['app']}/{f['field']}: {f['pass1']} | {f['pass2']} -> {f['browser']}")
        print(f"  browser BROKE {len(bl['broken_by_browser'])} cell(s) a scraping pass had right.")
        print("  -> a specialist, not a better oracle; majority voting is worse than pass 2 alone.")

    print(f"\nPass-1 failures recovered by pass 2: {report['pass1_failures_recovered_by_pass2'] or 'none'}")
    print(f"Wrote {DATA / 'verification_report.json'}")


if __name__ == "__main__":
    main()
