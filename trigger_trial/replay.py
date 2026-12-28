"""Deterministic replay of a compiled payout rule on HURDAT2 tracks. No model is involved here."""
import math
from pathlib import Path

from .spec import CONVENTIONS, with_convention

HURDAT2 = Path(__file__).parents[1] / "data" / "hurdat2-1851-2025-092326.txt"
EARTH_KM = 6378.1  # the contract's own radius
KM_PER_DEG_LAT = math.radians(1) * EARTH_KM
PRECISION_NOTE = ("HURDAT2 positions sit on a 0.1 degree grid: about 11 km per step, so rounding alone moves "
                  "a point by up to about 5.6 km north-south. HURDAT2 is not the contract's reporting source.")


def load_tracks(path=HURDAT2):
    """{storm id: {"name", "year", "points": [(lon, lat, pressure or None)]}}"""
    storms, current = {}, None
    for line in Path(path).read_text(encoding="ascii").splitlines():
        f = [x.strip() for x in line.split(",")]
        if f[0][:2].isalpha():
            current = storms[f[0]] = {"name": f[1], "year": int(f[0][4:]), "points": []}
        elif len(f) > 7:
            lat = float(f[4][:-1]) * (1 if f[4][-1] == "N" else -1)
            lon = float(f[5][:-1]) * (1 if f[5][-1] == "E" else -1)
            current["points"].append((lon, lat, None if f[7] == "-999" else float(f[7])))
    return storms


def _distance(p, q, how):
    if how == "plain_degrees":
        return math.hypot(p[0] - q[0], p[1] - q[1])
    la1, la2 = math.radians(p[1]), math.radians(q[1])
    a = (math.sin((la1 - la2) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin(math.radians(p[0] - q[0]) / 2) ** 2)
    return EARTH_KM * 2 * math.asin(math.sqrt(a))


def _clip(p, q, vertices, edge_inside):
    """Part of segment p->q inside a convex outline, as (t_enter, t_exit), or None."""
    v = [(c.lon, c.lat) for c in vertices]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(v, v[1:] + v[:1])) < 0:
        v.reverse()  # counter-clockwise, so inside is to the left of every edge
    t0, t1 = 0.0, 1.0
    for a, b in zip(v, v[1:] + v[:1]):
        side = lambda s: (b[0] - a[0]) * (s[1] - a[1]) - (b[1] - a[1]) * (s[0] - a[0])
        sp, sq = side(p), side(q)
        sp, sq = (0.0 if abs(s) < 1e-12 else s for s in (sp, sq))
        if sp < 0 and sq < 0 or not edge_inside and sp <= 0 and sq <= 0:
            return None
        if sp < 0:
            t0 = max(t0, sp / (sp - sq))
        elif sq < 0:
            t1 = min(t1, sp / (sp - sq))
    return (t0, t1) if t0 < t1 or edge_inside and t0 == t1 else None


def _half_up(x, decimals=0):
    k = 10 ** decimals
    return math.floor(x * k + 0.5 + 1e-9) / k


ROUND_PRESSURE = {"unrounded": lambda x: x, "nearest_mb": _half_up,
                  "down_to_mb": lambda x: math.floor(x + 1e-9), "up_to_mb": lambda x: math.ceil(x - 1e-9)}


def box_pressure(spec, box, points):
    """None if the track misses the box, else (lowest calculated pressure or None, data missing?)."""
    edge, how = spec.box_edge.value == "inside", spec.crossing_distance.value
    crossed, found, missing = False, [], False
    for p, q in zip(points, points[1:]):
        if not (span := _clip(p, q, box.vertices, edge)):
            continue
        crossed = True
        ends = [(t, p if t == 0 else q) for t in span if t in (0.0, 1.0)]
        found += [pt[2] for _, pt in ends if pt[2] is not None]
        missing |= any(pt[2] is None for _, pt in ends)
        inner = [t for t in span if t not in (0.0, 1.0)]
        if inner and spec.pressure_locations.value == "reported_points_and_crossings":
            if p[2] is None or q[2] is None:
                missing = True
                continue
            total = _distance(p, q, how)
            for t in inner:
                at = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                found.append(p[2] + (q[2] - p[2]) * _distance(p, at, how) / total)
    return (min(found, default=None), missing) if crossed else None


def replay(spec, points):
    """{"pct": payout rate in percent or None if it cannot be scored, "boxes": [...]}"""
    rows, pcts, unscored = [], [], False
    start, full = spec.start_pct.value, spec.full_pct.value
    for box in sorted(spec.boxes, key=lambda b: b.number):
        if not (hit := box_pressure(spec, box, points)):
            continue
        raw, missing = hit
        if missing:  # a gap could hide the true minimum, so a partly measured crossing is not scored
            unscored, pct = True, None
        elif raw is None:  # "reported_points" only: the track passed between two readings
            pct = 0.0
        else:
            cp = ROUND_PRESSURE[spec.calculated_pressure_precision.value](raw)
            reached = cp <= box.min_cp1 if spec.level_one_test.value == "at_or_below" else cp < box.min_cp1
            pct = (0.0 if not reached else full if cp <= box.min_cp2 else
                   start + (full - start) * (box.min_cp1 - cp) / (box.min_cp1 - box.min_cp2))
            if spec.box_percentage_precision.value == "nearest_whole_percent":
                pct = _half_up(pct)
        rows.append({"box": box.number, "calculated_pressure_mb": raw, "min_cp1": box.min_cp1,
                     "min_cp2": box.min_cp2, "pct": pct})
        pcts.append(pct)
    if unscored:
        return {"pct": None, "boxes": rows}
    total = min(100.0, sum(pcts)) if spec.combine_boxes.value == "sum_capped_at_100" else max(pcts, default=0.0)
    decimals = {"three_decimals_percent": 3, "whole_percent": 0}.get(spec.payout_rate_precision.value)
    return {"pct": total if decimals is None else _half_up(total, decimals), "boxes": rows}


def run_storms(spec, storms):
    return {sid: replay(spec, pts) for sid, pts in storms.items()}


def _whole_percents(spec, storms):
    return [None if r["pct"] is None else _half_up(r["pct"]) for r in run_storms(spec, storms).values()]


def untold_readings(spec, storms):
    """Single convention changes that give the same results on every storm, so a match cannot rule them out."""
    base = _whole_percents(spec, storms)
    return [f"{n} = {v}" for n, options in CONVENTIONS.items() for v in options
            if v != getattr(spec, n).value and _whole_percents(with_convention(spec, n, v), storms) == base]


def tested_levels(spec, storms, step=1.0):
    """Which printed levels the storm set pins down: moving one by a step changes a whole-percent result."""
    base, out = _whole_percents(spec, storms), {}
    for i, box in enumerate(spec.boxes):
        for level in ("min_cp1", "min_cp2"):
            moved = False
            for d in (-step, step):
                s = spec.model_copy(deep=True)
                setattr(s.boxes[i], level, getattr(box, level) + d)
                moved |= _whole_percents(s, storms) != base
            out[f"box_{box.number}.{level}"] = moved
    return out


def shift_north(points, km):
    return [(lon, lat + km / KM_PER_DEG_LAT, p) for lon, lat, p in points]


def near_miss(spec, points, max_km=50, step_km=1):
    """Payout in dollars when the whole track is moved north in even steps."""
    rows = []
    for i in range(int(max_km / step_km) + 1):
        pct = replay(spec, shift_north(points, i * step_km))["pct"]
        rows.append({"km_north": i * step_km, "pct": pct,
                     "usd": None if pct is None else pct / 100 * spec.principal_usd.value})
    return {"rows": rows, "caveat": PRECISION_NOTE,
            "smallest_paying_shift_km": next((r["km_north"] for r in rows if r["pct"]), None)}


def coverage(spec, storms):
    """How much of the record can be scored at all."""
    crossing = [r for s in storms.values() if (r := replay(spec, s["points"]))["boxes"]]
    return {"tracks_in_file": len(storms), "tracks_crossing_area": len(crossing),
            "crossing_with_any_pressure": sum(any(b["calculated_pressure_mb"] is not None for b in r["boxes"])
                                              for r in crossing),
            "crossing_fully_scorable": sum(r["pct"] is not None for r in crossing)}
