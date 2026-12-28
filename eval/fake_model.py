"""A scripted stand-in for the model, so the whole harness can run for free on the toy contract."""
from types import SimpleNamespace

from google.genai.types import FinishReason

from trigger_trial import llm
from trigger_trial.pipeline import DirectAnswer
from trigger_trial.spec import Box, Point, Repair, Rule, Spec

RATE = "the lesser of 100% and the combined payout percentages of the zones crossed"
ZONE = "A zone pays 30% at Level One rising in a straight line to 100% at Level Two."
PRESSURE = "interpolated by distance where the track enters or leaves"


def _box(n, west, south, cp1):
    corners = [(west, south), (west + 1, south), (west + 1, south + 1), (west, south + 1)]
    return Box(number=n, vertices=[Point(lon=x, lat=y) for x, y in corners], min_cp1=cp1, min_cp2=900)


def toy_spec(cp1=(950, 960, 940)):
    r = lambda v, q: Rule(value=v, basis="stated", quote=q)
    return Spec(principal_usd=r(100, "The amount is US$100."), start_pct=r(30, ZONE), full_pct=r(100, ZONE),
                combine_boxes=r("sum_capped_at_100", RATE),
                pressure_locations=r("reported_points_and_crossings", PRESSURE),
                crossing_distance=r("great_circle", PRESSURE),
                calculated_pressure_precision=r("unrounded", PRESSURE), box_edge=r("inside", "on or within the zone"),
                level_one_test=r("at_or_below", ZONE), box_percentage_precision=r("unrounded", ZONE),
                payout_rate_precision=r("three_decimals_percent", RATE),
                boxes=[_box(1, -78, 17, cp1[0]), _box(2, -77, 17, cp1[1]), _box(3, -78, 18, cp1[2])])


class FakeClient:
    """Exposes models.generate_content like the SDK and keeps every request for inspection."""

    def __init__(self, arm="full"):
        self.arm, self.requests, self.models = arm, [], self
        self.repairs = iter([("box_edge", "outside"), ("combine_boxes", "highest_box"), ("level_one_test", "below")])

    def _answer(self, schema):
        if schema == "Spec":
            second_reader = sum(r["config"]["response_json_schema"]["title"] == "Spec" for r in self.requests) == 2
            cp1 = {"tamper1": (950, 935, 940), "tamper2": (950, 960, 930)}.get(self.arm, (950, 960, 940))
            return toy_spec((*cp1[:2], cp1[2] - 5) if second_reader and self.arm == "full" else cp1)
        if schema == "Repair":
            target, value = next(self.repairs)
            return Repair(action="change_convention", target=target, new_value=value, basis="silent", quote=RATE, reasoning="scripted")
        return DirectAnswer(boxes=[{"number": n, "min_cp1": c, "min_cp2": 900} for n, c in ((1, 950), (2, 960), (3, 940))],
                            storms=[{"storm": s, "payout_pct": p} for s, p in (("S1", 97), ("S2", 0), ("S3", 65))], verdict="confirmed")

    def generate_content(self, **request):
        self.requests.append(request)
        text = self._answer(request["config"]["response_json_schema"]["title"]).model_dump_json()
        return SimpleNamespace(text=text, model_version=llm.MODEL, candidates=[SimpleNamespace(finish_reason=FinishReason.STOP)],
                               usage_metadata=SimpleNamespace(prompt_token_count=0, candidates_token_count=0, thoughts_token_count=0))
