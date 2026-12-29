"""Writes demo/data.js, the snapshot the page uses without a server: python eval/export_demo.py

Reads evidence/, HURDAT2 and GATE0_REPORT.md. It runs under the guard, so it cannot open sealed/.
"""
import itertools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT)]
from trigger_trial import demo, guard, reader, recorded, replay  # noqa: E402
from trigger_trial.spec import CONVENTIONS, Spec  # noqa: E402


def tested_by(box_index, level):
    """Reference storms whose whole-percent payout moves when this printed level moves by 1 mb."""
    found, points = [], {n: demo.storms()[i]["points"] for n, i in demo.reference_storms().items()}
    base = {n: replay.replay(demo.matched(), p)["pct"] for n, p in points.items()}
    for n, p in points.items():
        for step in (-1, 1):
            spec = demo.matched().model_copy(deep=True)
            setattr(spec.boxes[box_index], level, getattr(spec.boxes[box_index], level) + step)
            if replay._half_up(replay.replay(spec, p)["pct"]) != replay._half_up(base[n]) and n not in found:
                found.append(n)
    return [demo.storm_name(demo.storms()[demo.reference_storms()[n]]) for n in found]


def tamper1_readings_that_match():
    """Try every combination of readings on the altered map. The oracle said MATCH for the matched reading, so its
    whole-percent payouts stand in for the reference here."""
    points = [demo.storms()[i]["points"] for i in demo.reference_storms().values()]
    want = [replay._half_up(replay.replay(demo.matched(), p)["pct"]) for p in points]
    spec, tried, fits = Spec(**recorded.result("gate0_tamper1_1")["first_spec"]), 0, 0
    for values in itertools.product(*CONVENTIONS.values()):
        for name, value in zip(CONVENTIONS, values):
            getattr(spec, name).value = value
        tried += 1
        fits += all(replay._half_up(replay.replay(spec, p)["pct"]) == w for p, w in zip(points, want))
    return {"tried": tried, "match": fits}


def times():
    """UTC time of every track point the page keeps. The replay needs no clock; playing a track back in order does."""
    rows, out = {}, {}
    for line in replay.HURDAT2.read_text(encoding="ascii").splitlines():
        f = [x.strip() for x in line.split(",")]
        if f[0][:2].isalpha():
            rows[f[0]] = current = []
        elif len(f) > 7:
            current.append(f"{f[0][:4]}-{f[0][4:6]}-{f[0][6:]}T{f[1][:2]}:{f[1][2:]}Z")
    tracks = replay.load_tracks()
    for i, t in demo.storms().items():
        kept = demo._trim([(*p, at) for p, at in zip(tracks[i]["points"], rows[i], strict=True)])
        assert [p[:3] for p in kept] == t["points"], i
        out[i] = [p[3] for p in kept]
    return out


def atlantic():
    """Every track NOAA has on record, for the page's background only. One position in four and the last, in fifths of a
    degree, each written as the step from the one before."""
    tracks, storms = [], replay.load_tracks()
    for t in storms.values():
        kept = [(round(lon * 5), round(lat * 5)) for lon, lat, _ in (*t["points"][:-1:4], t["points"][-1])]
        tracks.append([v for a, b in zip([(0, 0), *kept], kept) for v in (b[0] - a[0], b[1] - a[1])])
    years = [t["year"] for t in storms.values()]
    return {"from": min(years), "to": max(years), "tracks": tracks}


def build():
    result = recorded.result("gate0_baseline_b_1")
    first, report = Spec(**result["first_spec"]), (ROOT / "GATE0_REPORT.md").read_text(encoding="utf8")
    find = lambda pattern: re.search(pattern, report).groups()
    kinds = dict(re.findall(r"^\| (S\d) \| .+ \| (actual|modelled) \|$", report, re.M))
    alias = {i: s for s, i in demo.reference_storms().items()}
    answers = [json.loads(p.read_text(encoding="utf8")) for p in sorted(recorded.EVIDENCE.glob("gate0_baseline_a_*/result.json"))]
    tested, clock = result["tested_levels"], times()
    return {
        "principal_usd": demo.matched().principal_usd.value,
        "readings": list(demo.readings()),
        "note": replay.PRECISION_NOTE,
        "km_per_degree": replay.KM_PER_DEG_LAT,
        "boxes": [{"number": b.number, "corners": [[v.lon, v.lat] for v in b.vertices],
                   "levels": [{"mb": getattr(b, lv), "tested_by": tested_by(i, lv) if tested[f"box_{b.number}.{lv}"] else []}
                              for lv in ("min_cp1", "min_cp2")]}
                  for i, b in enumerate(demo.matched().boxes)],
        "conventions": [{"name": n, "about": reader.GUIDE[n], "options": list(o), "value": getattr(first, n).value,
                         "basis": getattr(first, n).basis, "quote": getattr(first, n).quote} for n, o in CONVENTIONS.items()],
        "one_prompt": [{"run": a["run_id"], "status": a["status"],
                        "pct": next(s["payout_pct"] for s in a["answer"]["storms"] if s["storm"] == "S2")} for a in answers],
        "luck": find(r"(\d+) of (\d+) single changes match the reference\. Picking (\d+) at random would find one (\d+%)"),
        "arms": re.findall(r"^\| (Full|A|B): (.+?) \| (\d/\d) \| (\d+) \| ([\d.]+) \|$", report, re.M),
        "tamper1": tamper1_readings_that_match(),
        "runs": {n: demo.view(n, recorded.result(n)) for n in recorded.names()},
        "storms": {i: {"name": demo.storm_name(t), "reference": kinds.get(alias.get(i)), "points": t["points"], "times": clock[i]}
                   for i, t in demo.storms().items()},
        "atlantic": atlantic(),
        "max_km": demo.MAX_SHIFT_KM,
        "shifts": {i: [demo.shift(i, km) for km in range(-demo.MAX_SHIFT_KM, demo.MAX_SHIFT_KM + 1)] for i in demo.storms()},
    }


if __name__ == "__main__":
    guard.install()
    text = "const DATA = " + json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + ";\n"
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "demo" / "data.js"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf8", newline="\n")
    print(f"{out.name}: {len(text.encode()) / 1000:.0f} kB")
