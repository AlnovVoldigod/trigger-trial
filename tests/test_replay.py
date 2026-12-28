import hashlib
import math

import pytest

from trigger_trial import replay as r
from trigger_trial.spec import Box, Point, Rule, Spec


def rule(v):
    return Rule(value=v, basis="stated", quote="")


def square(n, west, south, cp1, cp2, size=1.0):
    return Box(number=n, min_cp1=cp1, min_cp2=cp2, vertices=[
        Point(lon=west, lat=south), Point(lon=west + size, lat=south),
        Point(lon=west + size, lat=south + size), Point(lon=west, lat=south + size)])


def make(boxes, **kw):
    base = dict(principal_usd=100.0, start_pct=30.0, full_pct=100.0, combine_boxes="sum_capped_at_100",
                pressure_locations="reported_points_and_crossings", crossing_distance="great_circle",
                calculated_pressure_precision="unrounded", box_edge="inside", level_one_test="at_or_below",
                box_percentage_precision="unrounded", payout_rate_precision="three_decimals_percent")
    return Spec(boxes=boxes, **{k: rule(v) for k, v in (base | kw).items()})


ONE = [square(1, 0, 0, 950, 900)]


def pct(track, boxes=ONE, **kw):
    return r.replay(make(boxes, **kw), track)["pct"]


def test_payout_curve_by_hand():
    inside = lambda p: [(0.4, 0.5, p), (0.6, 0.5, p)]
    assert pct(inside(951)) == 0
    assert pct(inside(950)) == 30
    assert pct(inside(925)) == 65  # halfway: 30 + 70 * 25/50
    assert pct(inside(900)) == pct(inside(880)) == 100
    assert pct(inside(950), level_one_test="below") == 0


def test_crossing_between_reports_is_interpolated():
    # Along the equator distance is proportional to longitude: exit at x=1 is 3/4 of the way, 960 -> 920 gives 930.
    track = [(-2.0, 0.0, 960), (2.0, 0.0, 920)]
    assert pct(track) == pytest.approx(30 + 70 * 20 / 50, abs=1e-3)
    assert pct(track, pressure_locations="reported_points") == 0


def test_great_circle_matches_known_distance():
    assert r._distance((0, 0), (0, 1), "great_circle") == pytest.approx(math.radians(1) * 6378.1)
    assert r._distance((0, 60), (1, 60), "great_circle") == pytest.approx(math.radians(1) * 6378.1 / 2, rel=1e-3)


def test_sum_cap_and_highest():
    boxes = [square(1, 0, 0, 950, 900), square(2, 1, 0, 950, 900)]
    track = [(0.5, 0.5, 925), (1.5, 0.5, 925)]
    assert pct(track, boxes) == 100  # 65 + 65, capped
    assert pct(track, boxes, combine_boxes="highest_box") == 65


def test_pressure_precision_options():
    track = [(0.4, 0.5, 950.4), (0.6, 0.5, 950.4)]
    assert pct(track) == 0
    assert pct(track, calculated_pressure_precision="nearest_mb") == 30
    assert pct(track, calculated_pressure_precision="down_to_mb") == 30
    assert pct(track, calculated_pressure_precision="up_to_mb") == 0


def test_edge_and_triangle():
    along_edge = [(0.0, -1.0, 940), (0.0, 2.0, 940)]
    assert pct(along_edge) > 0 and pct(along_edge, box_edge="outside") == 0
    tri = Box(number=1, min_cp1=950, min_cp2=900, vertices=[Point(lon=0, lat=0), Point(lon=0, lat=1), Point(lon=1, lat=0)])
    assert pct([(0.6, 0.6, 940), (0.9, 0.9, 940)], [tri]) == 0
    assert pct([(0.2, 0.2, 940), (0.9, 0.9, 940)], [tri]) > 0


def test_missing_pressure_is_unscored_never_zero():
    assert pct([(-1, 0.5, None), (2, 0.5, 940)]) is None
    assert pct([(-1, 0.5, 940), (0.5, 0.5, None), (2, 0.5, 940)]) is None
    assert pct([(5, 5, None), (6, 6, None)]) == 0  # never touched the area


def test_shift_and_near_miss():
    track = [(0.5, -0.5, 925), (0.6, -0.5, 925)]
    moved = r.shift_north(track, r.KM_PER_DEG_LAT)
    assert moved[0][1] == pytest.approx(0.5)
    nm = r.near_miss(make(ONE), track, max_km=80)
    assert nm["smallest_paying_shift_km"] == math.ceil(0.5 * r.KM_PER_DEG_LAT)
    assert nm["rows"][-1]["usd"] == pytest.approx(65) and "5.6 km" in nm["caveat"]


def test_tested_levels_flags_untouched_box():
    boxes = [square(1, 0, 0, 950, 900), square(2, 5, 5, 950, 900)]
    t = r.tested_levels(make(boxes), {"S1": [(0.4, 0.5, 925), (0.6, 0.5, 925)]})
    assert t["box_1.min_cp1"] and not t["box_2.min_cp1"]


def test_untold_readings_lists_only_changes_without_effect():
    out = r.untold_readings(make(ONE), {"S1": [(0.4, 0.5, 949.6), (0.6, 0.5, 949.6)]})
    # 949.6 pays 30.56 (31%). Down to 949 gives 31.4 (31%, cannot be told apart); up to 950 gives 30%.
    assert {"combine_boxes = highest_box", "pressure_locations = reported_points",
            "calculated_pressure_precision = down_to_mb"} <= set(out)
    assert "calculated_pressure_precision = up_to_mb" not in out
    assert r.untold_readings(make(ONE), {"S1": [(0.4, 0.5, 950), (0.6, 0.5, 950)]}).count("level_one_test = below") == 0


def test_hurdat2_parses_every_storm_by_id():
    assert hashlib.sha256(r.HURDAT2.read_bytes()).hexdigest() == "75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4"
    storms = r.load_tracks()
    assert len(storms) == sum(l[:2].isalpha() for l in r.HURDAT2.read_text().splitlines())
    assert all(s["points"] for s in storms.values())
    ivan = storms["AL092004"]
    assert ivan["name"] == "IVAN" and min(p[2] for p in ivan["points"] if p[2]) < 920
