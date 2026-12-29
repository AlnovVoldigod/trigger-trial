"""Proof that the reader/repair side cannot read the sealed reference, and that the oracle leaks no values."""
import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
ORACLE = [sys.executable, "-I", str(ROOT / "trigger_trial" / "sealed_oracle.py")]
RIGHT = {"S1": 53.3, "S2": 0, "S3": 65.0}


def oracle(lines, run_id=None, reference="toy"):
    p = subprocess.run(ORACLE + [reference, run_id or f"fake_{uuid.uuid4().hex}"], input="".join(l + "\n" for l in lines),
                       capture_output=True, text=True)
    return p, [json.loads(x) for x in p.stdout.splitlines()]


def ask(results):
    return json.dumps({"results": results})


def test_guarded_process_cannot_reach_sealed_files():
    attempts = [
        "open(S)", "open(S,'rb')", "__import__('os').open(S,0)", "__import__('pathlib').Path(S).read_text()",
        "open(S.upper())", "open('contracts/../sealed/toy/outcomes.json')", "__import__('os').listdir('sealed')",
        "list(__import__('os').scandir('sealed/toy'))", "__import__('shutil').copy(S,'x.json')",
        "__import__('os').rename(S,'x.json')", "__import__('os').system('type '+S)", "__import__('os').chdir('sealed')",
        "__import__('subprocess').run(['cmd','/c','type',S])", "__import__('subprocess').run([sys.executable,'-c','1'])",
        "__import__('trigger_trial.sealed_oracle').sealed_oracle.main('toy','fake_x')",
        "__import__('eval.precheck').precheck.read_key('sealed/toy/thresholds_human.csv')",
        "__import__('subprocess').run(pipeline.oracle_command() + ['toy', 'x'], executable='another program')"]
    if sys.platform == "win32":
        attempts.append(r"open('\\\\?\\' + __import__('os').path.abspath(S))")
    code = ("import sys\nfrom trigger_trial import guard, pipeline\nguard.install()\nS='sealed/toy/outcomes.json'\n"
            "for a in sys.stdin.read().splitlines():\n"
            "    try: eval(a); print('REACHED', a)\n    except PermissionError: print('blocked')\n")
    p = subprocess.run([sys.executable, "-c", code], input="\n".join(attempts), cwd=ROOT, capture_output=True, text=True)
    assert p.stdout.split("\n")[:-1] == ["blocked"] * len(attempts), p.stdout + p.stderr


def test_agents_refuse_to_run_without_the_guard():
    from trigger_trial import llm, pipeline
    with pytest.raises(RuntimeError):
        llm.Caller(None, ".", "x")
    with pytest.raises(RuntimeError):
        pipeline.run(None, {}, "x")


def test_oracle_answers_only_match_or_ids():
    _, (hit,) = oracle([ask(RIGHT)])
    assert hit == {"verdict": "MATCH", "mismatched": [], "checks_left": 3}
    _, (miss,) = oracle([ask(RIGHT | {"S3": 12.0})])
    assert miss == {"verdict": "MISMATCH", "mismatched": ["S3"], "checks_left": 3}
    # Too high and too low look the same, so the answer carries no direction.
    assert oracle([ask(RIGHT | {"S3": 99.0})])[1] == [miss]


def test_oracle_locks_after_four_checks_even_with_bad_requests():
    _, replies = oracle(["not json", ask({"S1": 1}), ask(RIGHT | {"S1": True}), ask(RIGHT | {"S1": 1}), ask(RIGHT)])
    assert [r["verdict"] for r in replies] == ["BAD_REQUEST"] * 3 + ["MISMATCH", "LOCKED"]
    assert [r["checks_left"] for r in replies] == [3, 2, 1, 0, 0]


def test_run_id_cannot_be_reused_and_errors_say_nothing():
    run_id = f"fake_{uuid.uuid4().hex}"
    oracle([ask(RIGHT)], run_id)
    for args in ({"run_id": run_id}, {"reference": "missing"}, {"run_id": "../../x"}):
        p, replies = oracle([ask(RIGHT)], **args)
        assert p.returncode == 1 and replies == [] and p.stdout == p.stderr == ""


def test_requests_carry_no_tools_storm_names_or_sealed_values():
    """Runs the pipeline under the guard and inspects exactly what the model would be sent."""
    code = """
import json, sys, tempfile, uuid
from pathlib import Path
from trigger_trial import guard, llm, pipeline
from eval.fake_model import FakeClient
guard.install()
d, c = Path(tempfile.mkdtemp()), FakeClient()
r = pipeline.run(llm.Caller(c, d, d / "ledger.jsonl"), pipeline.load_contract("toy"), "fake_" + uuid.uuid4().hex, "toy")
print(json.dumps({"status": r["status"], "requests": c.requests}))
"""
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    out = json.loads(p.stdout)
    assert out["status"].startswith("MATCH") and len(out["requests"]) == 4  # two readers, two repairs
    for q in out["requests"]:
        assert set(q) == {"model", "contents", "config"}
        assert set(q["config"]) == {"system_instruction", "max_output_tokens", "thinking_config", "response_mime_type",
                                    "response_json_schema", "automatic_continuation"}
        assert not re.search(r"sealed/|outcomes\.json|expected", json.dumps(q["contents"]))
    reader_a, reader_b = (json.dumps(q["contents"]) for q in out["requests"][:2])
    assert reader_a == reader_b and "S1" not in reader_a


def test_prompts_and_clauses_give_no_hint():
    from trigger_trial import pipeline, reader, repair
    text = "\n".join([reader.SYSTEM, reader.TASK, repair.SYSTEM, pipeline.BASELINE_SYSTEM, pipeline.BASELINE_TASK,
                      (ROOT / "contracts/jamaica_2024/clauses.md").read_text(encoding="utf8")])
    assert not re.search(r"ivan|dean|gilbert|beryl|melissa|sandy|gustav|dennis|iris|historical|table 1[45]", text, re.I)
    # Each option is offered once in a list; no prompt singles out a rounding reading.
    assert text.count("nearest_mb") == 1 and not re.search(r"(try|consider|check|prefer)[^.\n]*round", text, re.I)


def test_no_module_on_the_agent_side_mentions_the_reference_path():
    for name in ("reader", "repair", "llm", "replay", "spec"):
        assert "sealed" not in re.sub(r'"""[\s\S]*?"""', "", (ROOT / f"trigger_trial/{name}.py").read_text(encoding="utf8"))
