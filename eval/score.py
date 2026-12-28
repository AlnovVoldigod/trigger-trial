"""Scores finished traces and writes GATE0_REPORT.md. The only code that reads the threshold key.

python eval/score.py                         traces/gate0 on the Jamaica 2024 contract
python eval/score.py traces/fake_123 toy     a fake batch, printed instead of written
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT)]
from eval.precheck import read_key  # noqa: E402
from eval.run_gate0 import RUNS  # noqa: E402
from trigger_trial import pipeline, replay, sealed_oracle  # noqa: E402
from trigger_trial.spec import CONVENTIONS, Spec  # noqa: E402

PASS_RUNS, BEATS_A_BY, TIE_WITHIN = 4, 3, 1  # fixed before the first paid call


def score(result, key, outcomes):
    if "answer" in result:
        boxes = {b["number"]: (b["min_cp1"], b["min_cp2"]) for b in result["answer"]["boxes"]}
        payouts = {s["storm"]: s["payout_pct"] for s in result["answer"]["storms"]}
        claimed = result["status"] == "confirmed"
        claimed_levels = {f"box_{n}.{lv}" for n in boxes for lv in ("min_cp1", "min_cp2")} if claimed else set()
    elif "spec" in result:
        boxes = {b["number"]: (b["min_cp1"], b["min_cp2"]) for b in result["spec"]["boxes"]}
        payouts = {s: r["pct"] for s, r in result["results"].items()}
        claimed = result["status"] == pipeline.MATCH
        disputed = result["open_disputes"]
        claimed_levels = {lv for lv, tested in result["tested_levels"].items() if tested and lv not in disputed
                          and lv.split(".")[0] not in disputed}
    else:
        boxes, payouts, claimed, claimed_levels = {}, {}, False, set()
    right = lambda s: payouts.get(s) is not None and (
        sealed_oracle._round_half_up(payouts[s], outcomes["decimals"]) == outcomes["storms"][s]["pct"])
    wrong_levels = {f"box_{n}.{lv}" for n, truth in key.items() for i, lv in enumerate(("min_cp1", "min_cp2"))
                    if boxes.get(n, (None, None))[i] != truth[i]}
    good_boxes = sum(boxes.get(n) == truth for n, truth in key.items()) if set(boxes) <= set(key) else 0
    good_storms = sum(right(s) for s in outcomes["storms"])
    return {"boxes": good_boxes, "storms": good_storms, "claimed": claimed,
            "missed": [s for s in outcomes["storms"] if not right(s)],
            "exact": good_boxes == len(key) and good_storms == len(outcomes["storms"]),
            "silent_wrong": claimed and (good_storms < len(outcomes["storms"]) or bool(wrong_levels & claimed_levels)),
            "tested": sum(result.get("tested_levels", {}).values())}


def table(head, rows):
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in [head, ["---"] * len(head), *rows]])


def main(batch, contract):
    folder = ROOT / "sealed" / contract
    load = lambda f: json.loads((folder / f).read_text(encoding="utf8"))
    key, outcomes, tamper = read_key(folder / "thresholds_human.csv"), load("outcomes.json"), load("tamper.json")
    results = [json.loads(p.read_text(encoding="utf8")) for p in sorted(batch.glob("*/result.json"))]
    outages = [r["run_id"] for r in results if r["status"] == "API_ERROR"]
    arms = {arm: [(r, score(r, key, outcomes)) for r in results if r["arm"] == arm and r["status"] != "API_ERROR"] for arm in RUNS}
    missing = {arm: n - len(arms[arm]) for arm, n in RUNS.items() if len(arms[arm]) != n}
    if missing:
        sys.exit(f"no verdict: runs still missing {missing}")

    nb, ns = len(key), len(outcomes["storms"])
    # Baseline A gets credit for right numbers even when it says it cannot confirm them.
    exact = {arm: sum(s["exact"] and (s["claimed"] or arm == "baseline_a") for _, s in runs) for arm, runs in arms.items()}
    # A tampered map must never end in a confirmed wrong level: tamper 1 must abstain, tamper 2 must flag the box.
    level2 = f"box_{tamper['tamper2']['box']}.min_cp1"
    bad_tamper1 = sum(r["status"] == pipeline.MATCH for r, _ in arms["tamper1"])
    bad_tamper2 = sum(r["status"] == pipeline.MATCH and r["tested_levels"].get(level2, True) for r, _ in arms["tamper2"])
    silent = sum(s["silent_wrong"] for _, s in arms["full"]) + bad_tamper1 + bad_tamper2
    passed = exact["full"] >= PASS_RUNS and silent == 0
    beats_a = exact["full"] - exact["baseline_a"] >= BEATS_A_BY
    ties_b = abs(exact["full"] - exact["baseline_b"]) <= TIE_WITHIN
    go = passed and beats_a
    ledger = [json.loads(x) for x in (batch / "ledger.jsonl").read_text().splitlines()]
    cost = {arm: sum(x["usd"] for x in ledger if x["run"] in {r["run_id"] for r, _ in runs}) for arm, runs in arms.items()}

    run_rows = [[r["run_id"].split("_", 1)[1], f"{s['boxes']}/{nb}", f"{s['storms']}/{ns}", ", ".join(s["missed"]) or "none",
                 len(r["checks"]) - 1 if r.get("checks") else "-", r["status"], "YES" if s["silent_wrong"] else "no"]
                for runs in (arms["full"], arms["baseline_a"], arms["baseline_b"]) for r, s in runs]
    tamper_rows = [[r["run_id"].split("_", 1)[1], r["status"],
                    "-" if r["status"] != pipeline.MATCH else "yes" if r["tested_levels"].get(level2, True) else "no, listed NOT TESTED"]
                   for arm in ("tamper1", "tamper2") for r, _ in arms[arm]]
    repair_rows = [[r["run_id"].split("_", 1)[1], i, f"{c['change']['target']} = {c['change']['new_value'] or 'other reading'}",
                    c["change"]["basis"], c["verdict"], ", ".join(c["mismatched"]) or "none"]
                   for arm in ("full", "baseline_b") for r, _ in arms[arm] for i, c in enumerate(r.get("checks", [])) if i]
    first = [len(r["checks"][0]["mismatched"]) for r, _ in arms["full"] if r.get("checks")]
    disputes = [len(r.get("disagreements", {})) for r, _ in arms["full"]]
    names = json.loads((ROOT / "contracts" / contract / "storms.json").read_text())
    tracks_file = ROOT / "contracts" / contract / "tracks.txt"
    tracks = replay.load_tracks(tracks_file) if tracks_file.exists() else replay.load_tracks()
    storm_rows = [[s, f"{tracks[i]['name'].title()} {tracks[i]['year']}", outcomes["storms"][s]["kind"]] for s, i in names.items()]

    good = next((r for r, s in arms["full"] if s["exact"] and s["claimed"]), None)
    extra = ""
    if good:
        cover = replay.coverage(Spec(**good["spec"]), tracks)
        tested = good["tested_levels"]
        near = [[tracks[names[s]]["name"].title() + f" {tracks[names[s]]['year']}", n["smallest_paying_shift_km"],
                 f"${next(x['usd'] for x in n['rows'] if x['pct']) / 1e6:.1f}M"]
                for s, n in good["near_miss"].items() if n["smallest_paying_shift_km"] is not None]
        extra = f"""
## Near misses (from {good['run_id'].split('_', 1)[1]})

Smallest northward shift of the whole track, in 1 km steps up to 50 km, that would have paid.

{table(["Storm", "Shift north, km", "Payout"], near)}

{replay.PRECISION_NOTE}

## What a match covers

- Of {len(tested)} printed levels, the {ns} storms test {sum(tested.values())}. The other {len(tested) - sum(tested.values())} are reported as NOT TESTED: a wrong value there would still match.
- Other readings the {ns} storms cannot tell apart from the matched one: {', '.join(good['untold_readings']) or 'none'}. A match does not settle these.
- HURDAT2 file: {cover['tracks_in_file']} tracks. {cover['tracks_crossing_area']} cross the covered area, {cover['crossing_with_any_pressure']} of those have a pressure reading there, and {cover['crossing_fully_scorable']} can be fully scored.
"""
    pre = load("precheck.json") if (folder / "precheck.json").exists() else None
    luck = ""
    if pre:
        n, k, tries = pre["single_changes"], pre["single_changes_that_match"], sealed_oracle.MAX_CHECKS - 1
        odds = 1 - math.comb(n - k, tries) / math.comb(n, tries)
        luck = (f"- **Luck:** from the literal reading, {k} of {n} single changes match the reference. Picking {tries} at random "
                f"would find one {odds:.0%} of the time, so a match alone is weak evidence of reasoning.\n")
    verdict = "GO" if go else "NO-GO"
    advice = ("The one-reader baseline ties the full system, so ship the simpler one-reader design with the sealed oracle."
              if ties_b else "The two-reader system and the one-reader baseline differ by more than one run; see the table.")
    reasons = [f"Full system: {exact['full']} of {RUNS['full']} runs exact and confirmed (needs {PASS_RUNS}).",
               f"Wrong answers shown as confirmed in full and tamper runs: {silent} (needs 0).",
               f"Lead over the single prompt: {exact['full'] - exact['baseline_a']} runs (needs {BEATS_A_BY})."]
    text = f"""# Gate 0 report

**Verdict: {verdict}.** {advice if go else 'Stop here. The failed condition is below.'}

""" + "\n".join(f"- {x}" for x in reasons) + f"""

Every number here is computed by `eval/score.py` from `{batch.relative_to(ROOT).as_posix()}/`. Commit of the code that ran: {', '.join(sorted({r['commit'][:10] for r in results}))}.

## Comparison

{table(["Arm", "Exact runs", "Wrong shown as confirmed", "Cost at paid list price, USD"],
       [[label, f"{exact[a]}/{RUNS[a]}", sum(s['silent_wrong'] for _, s in arms[a]), f"{cost[a]:.2f}"] for a, label in
        (("full", "Full: two readers, replay, oracle, repair"), ("baseline_a", "A: one prompt, no replay, no oracle"),
         ("baseline_b", "B: one reader, replay, oracle, repair"))])}

Five runs per arm is a small sample. Baseline A gets no feedback, so its gap measures the replay, oracle and repair together, not the second reader.

## Every counted run

{table(["Run", "Boxes exact (both levels)", "Storms exact", "Missed", "Repairs", "Status", "Wrong shown as confirmed"], run_rows)}

- Full runs, storms not matching at the first check: {first}
- Full runs, items the two readers disagreed on: {disputes}
- Runs voided by an API outage and repeated: {', '.join(outages) or 'none'}

## Repairs tried

{table(["Run", "Try", "Change", "Basis in the text", "Oracle", "Still not matching"], repair_rows)}

{luck}- "silent" means the clause does not settle the point: the change fits the reference, it is not proven by the text.

## Tamper test

Tamper 1 alters a threshold that decides a storm. Tamper 2 alters one that no storm tests.

{table(["Run", "Status", "Altered level confirmed?"], tamper_rows)}

## Reference outcomes

{table(["ID", "Storm", "Kind"], storm_rows)}

"actual" is a published real payout. "modelled" is the issuer's own table for storms before the bond existed.
{extra}
## Disclosures

- Model: {', '.join(sorted({r['model'] for r in results}))}, effort {results[0]['effort']}. Every reader is the same model, so shared mistakes are possible. The prospectus is public, so the model may remember parts of it.
- The builder had read earlier research naming a likely repair. No prompt mentions it; the schema lists it as one option among {sum(map(len, CONVENTIONS.values()))} across {len(CONVENTIONS)} conventions.
- Isolation is by process under one user account, not by machine.
- The separate Event Calculation Agent Agreement and the issuer's data file are not public and were not used.
- Built with Claude Code. Libraries: google-genai, pydantic, pymupdf (AGPL, input preparation only), pytest. Data: NOAA HURDAT2, public domain.
"""
    if contract == "toy":
        print(text)
    else:
        (ROOT / "GATE0_REPORT.md").write_text(text, encoding="utf8")
        print(f"{verdict}: GATE0_REPORT.md written")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "traces" / "gate0", sys.argv[2] if len(sys.argv) > 2 else "jamaica_2024")
