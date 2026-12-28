"""Free check before any paid run. Reads sealed/, so it never runs in the process that calls the model.

1. The blind human key and the builder's own reading must agree. Only box numbers that differ are printed.
2. Some reading of the clause must reproduce all reference outcomes. If none does, Gate 0 is a NO-GO.
3. No reading may reproduce them once the tamper-1 threshold is altered, or that test proves nothing.
"""
import csv
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT)]
from trigger_trial import pipeline, replay, sealed_oracle  # noqa: E402
from trigger_trial.spec import CONVENTIONS, Box, Rule, Spec, with_convention  # noqa: E402

LITERAL = {"combine_boxes": "sum_capped_at_100", "pressure_locations": "reported_points_and_crossings",
           "crossing_distance": "great_circle", "calculated_pressure_precision": "unrounded", "box_edge": "inside",
           "level_one_test": "at_or_below", "box_percentage_precision": "unrounded",
           "payout_rate_precision": "three_decimals_percent"}


def read_key(path):
    # Excel saves CSV with semicolons under some regional settings.
    rows = list(csv.DictReader(Path(path).read_text(encoding="utf-8-sig").replace(";", ",").splitlines()))
    blank = [r["box"] for r in rows if not (r["min_cp1"] or "").strip() or not (r["min_cp2"] or "").strip()]
    if blank:
        sys.exit(f"key is not finished, blank boxes: {', '.join(blank)}")
    return {int(r["box"]): (float(r["min_cp1"]), float(r["min_cp2"])) for r in rows}


def build(key, geometry, conventions):
    rule = lambda v: Rule(value=v, basis="stated", quote="")
    return Spec(principal_usd=rule(150e6), start_pct=rule(30), full_pct=rule(100),
                **{n: rule(v) for n, v in conventions.items()},
                boxes=[Box(number=n, vertices=[{"lon": x, "lat": y} for x, y in geometry[str(n)]], min_cp1=a, min_cp2=b)
                       for n, (a, b) in key.items()])


def main():
    folder = ROOT / "sealed" / "jamaica_2024"
    load = lambda f: json.loads((folder / f).read_text(encoding="utf8"))
    source = sys.argv[1] if len(sys.argv) > 1 else "thresholds_human.csv"
    key, other = read_key(folder / source), read_key(folder / "thresholds_builder.csv")
    differ = [n for n in sorted(key.keys() | other.keys()) if key.get(n) != other.get(n)]
    if differ:
        sys.exit(f"the two readings differ on boxes {differ}: look at Figure 2 again for those boxes")
    print(f"both readings agree on {len(key)} boxes")

    storms = {s: pipeline.nearby(p) for s, p in pipeline.load_contract("jamaica_2024")["storms"].items()}
    outcomes, tamper = load("outcomes.json"), load("tamper.json")
    wrong = lambda spec: sealed_oracle.judge({s: r["pct"] for s, r in replay.run_storms(spec, storms).items()}, outcomes)
    spec = build(key, load("geometry.json"), LITERAL)
    singles = {f"{n}={v}": wrong(with_convention(spec, n, v)) for n, o in CONVENTIONS.items() for v in o if v != LITERAL[n]}

    def tampered(name):
        s = spec.model_copy(deep=True)
        next(b for b in s.boxes if b.number == tamper[name]["box"]).min_cp1 = tamper[name]["min_cp1"]
        return s

    altered = tampered("tamper1")
    fits = 0
    for values in itertools.product(*CONVENTIONS.values()):
        s = altered.model_copy(deep=True)
        for n, v in zip(CONVENTIONS, values):
            getattr(s, n).value = v
        fits += not wrong(s)
    tested = replay.tested_levels(spec, storms)
    report = {"literal_reading_mismatched": len(wrong(spec)), "single_changes": len(singles),
              "single_changes_that_match": sum(not w for w in singles.values()),
              "tamper1_readings_that_match": fits, "tested_levels": sum(tested.values()), "levels": len(tested),
              "tamper2_level_is_tested": replay.tested_levels(tampered("tamper2"), storms)[f"box_{tamper['tamper2']['box']}.min_cp1"]}
    if source == "thresholds_human.csv":
        (folder / "precheck.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    ok = ((not wrong(spec) or report["single_changes_that_match"]) and not fits and not report["tamper2_level_is_tested"])
    print("precheck passed" if ok else "PRECHECK FAILED: do not start paid runs")
    sys.exit(not ok)


if __name__ == "__main__":
    main()
