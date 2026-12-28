"""Quote checks, limits on repairs, and the whole harness on the toy contract."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from eval.fake_model import RATE, toy_spec
from trigger_trial.spec import CONVENTIONS, Invalid, Repair, apply_repair, disagreements, validate

ROOT = Path(__file__).parents[1]
CLAUSES = (ROOT / "contracts/toy/clauses.md").read_text(encoding="utf8")


def fix(**kw):
    return Repair(**({"action": "change_convention", "target": "combine_boxes", "new_value": "highest_box",
                      "basis": "silent", "quote": RATE, "reasoning": ""} | kw))


def test_reading_needs_verbatim_quotes_and_sound_boxes():
    validate(toy_spec(), CLAUSES)
    for damage in (lambda s: setattr(s.box_edge, "quote", "on or inside the zone"),
                   lambda s: setattr(s.box_edge, "quote", ""),
                   lambda s: s.boxes[0].vertices.reverse() or s.boxes[0].vertices.insert(1, s.boxes[0].vertices.pop(2)),
                   lambda s: setattr(s.boxes[0], "min_cp1", 800),
                   lambda s: s.boxes.append(s.boxes[0])):
        spec = toy_spec()
        damage(spec)
        with pytest.raises(Invalid):
            validate(spec, CLAUSES)


def test_repair_cannot_add_numbers_or_invent_wording():
    spec, other = toy_spec(), toy_spec((950, 960, 935))
    open_items = disagreements(spec, other)
    assert list(open_items) == ["box_3.min_cp1"]
    assert apply_repair(spec, other, open_items, fix(), CLAUSES, []).combine_boxes.value == "highest_box"
    taken = apply_repair(spec, other, open_items, fix(action="use_other_reading", target="box_3.min_cp1"), CLAUSES, [])
    assert taken.boxes[2].min_cp1 == 935 and spec.boxes[2].min_cp1 == 940
    for bad in (fix(target="box_1.min_cp1", new_value="926"), fix(target="start_pct", new_value="60"),
                fix(new_value="average"), fix(new_value="sum_capped_at_100"), fix(quote="boxes never combine at all"),
                fix(action="use_other_reading", target="box_1.min_cp1")):
        with pytest.raises(Invalid):
            apply_repair(spec, other, open_items, bad, CLAUSES, [])
    with pytest.raises(Invalid):
        apply_repair(spec, other, open_items, fix(), CLAUSES, [("combine_boxes", "highest_box")])


def test_small_corner_differences_are_not_disputes():
    a, b = toy_spec(), toy_spec()
    b.boxes[0].vertices[0].lon += 0.02
    assert disagreements(a, b) == {}
    b.boxes[0].vertices[0].lon += 0.05
    assert list(disagreements(a, b)) == ["box_1.vertices"]


def test_schema_lists_every_convention():
    assert len(CONVENTIONS) == 8 and all(len(o) >= 2 for o in CONVENTIONS.values())


@pytest.fixture(scope="module")
def fake_batch():
    p = subprocess.run([sys.executable, "eval/run_gate0.py", "--fake"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return ROOT / p.stdout.split("traces in ")[1].strip()


def test_every_arm_ends_as_designed(fake_batch):
    runs = {p.parent.name.split("_", 2)[2]: json.loads(p.read_text(encoding="utf8")) for p in fake_batch.glob("*/result.json")}
    assert len(runs) == 21
    assert runs["full_1"]["status"].startswith("MATCH") and list(runs["full_1"]["open_disputes"]) == ["box_3.min_cp1"]
    assert [c["verdict"] for c in runs["full_1"]["checks"]] == ["MISMATCH", "MISMATCH", "MATCH"]
    for i in (1, 2, 3):
        assert runs[f"tamper1_{i}"]["status"].startswith("ABSTAIN") and len(runs[f"tamper1_{i}"]["checks"]) == 4
        assert runs[f"tamper2_{i}"]["status"].startswith("MATCH")
        assert runs[f"tamper2_{i}"]["tested_levels"]["box_3.min_cp1"] is False


def test_report_is_rebuilt_from_traces(fake_batch):
    p = subprocess.run([sys.executable, "eval/score.py", str(fake_batch), "toy"], cwd=ROOT, capture_output=True, text=True, encoding="utf8")
    assert p.returncode == 0, p.stderr
    assert "**Verdict: GO.**" in p.stdout and "5/5" in p.stdout and "one-reader" in p.stdout


def test_new_contract_without_reference_is_unconfirmed():
    code = ("import json,tempfile\nfrom pathlib import Path\nfrom trigger_trial import guard, llm, pipeline\n"
            "from eval.fake_model import FakeClient\nguard.install()\nd=Path(tempfile.mkdtemp())\n"
            "r=pipeline.run(llm.Caller(FakeClient(),d,d/'l.jsonl'),pipeline.load_contract('toy'),'new')\nprint(json.dumps(r))")
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    r = json.loads(p.stdout)
    assert r["status"] == "UNCONFIRMED (No sealed reference table)" and r["checks"] == [] and r["near_miss"]["S2"]["rows"]
