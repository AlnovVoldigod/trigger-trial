"""Connects readers, replay, oracle and repair. Never opens sealed/: it can only ask the oracle process."""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from . import guard, reader, repair
from .replay import load_tracks, near_miss, run_storms, tested_levels, untold_readings
from .spec import Invalid

ROOT = Path(__file__).parents[1]
MATCH = "MATCH (tested storms only)"
ABSTAIN = "ABSTAIN / CANNOT BE CONFIRMED"
UNCONFIRMED = "UNCONFIRMED (No sealed reference table)"


def oracle_command():
    return [sys.executable, "-I", str(ROOT / "trigger_trial" / "sealed_oracle.py")]


class Oracle:
    def __init__(self, reference, run_id):
        # The child gets no API credentials, and its errors are discarded instead of shown.
        env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH")}
        self.process = subprocess.Popen(oracle_command() + [reference, run_id], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)

    def check(self, results):
        try:
            self.process.stdin.write(json.dumps({"results": results}) + "\n")
            self.process.stdin.flush()
        except OSError:
            pass  # a refused run id ends the child; the empty reply below reports it
        if not (line := self.process.stdout.readline()):
            raise RuntimeError("the oracle refused this run")
        return json.loads(line)

    def close(self):
        self.process.communicate()


def load_contract(name, variant="original"):
    folder = ROOT / "contracts" / name
    tracks = load_tracks(folder / "tracks.txt") if (folder / "tracks.txt").exists() else load_tracks()
    ids = json.loads((folder / "storms.json").read_text())
    images = sorted((ROOT / "private" / name / variant).glob("map*.jpeg"))
    return {"clauses": (folder / "clauses.md").read_text(encoding="utf8"),
            "images": [base64.standard_b64encode(p.read_bytes()).decode() for p in images],
            "storms": {alias: tracks[sid]["points"] for alias, sid in ids.items()}}


def run(call, contract, run_id, reference=None, readers=2):
    """reference=None is a new contract with nothing to check against."""
    guard.require()
    clauses, storms = contract["clauses"], contract["storms"]
    log = {"run_id": run_id, "readers": readers, "checks": [], "disagreements": {}}
    try:
        if readers == 2:
            spec, other, log["disagreements"] = reader.read_twice(call, clauses, contract["images"])
        else:
            spec, other = reader.read(call, clauses, contract["images"]), None
    except Invalid as e:
        return log | {"status": ABSTAIN, "failure": f"reading rejected: {e}"}
    open_items, tried = dict(log["disagreements"]), []
    results = run_storms(spec, storms)
    log["first_spec"], status = spec.model_dump(), UNCONFIRMED
    if reference:
        oracle = Oracle(reference, run_id)
        try:
            answer = oracle.check({s: r["pct"] for s, r in results.items()})
            log["checks"].append({"change": None, **answer})
            while answer["verdict"] == "MISMATCH" and answer["checks_left"]:
                fix, new = repair.propose(call, clauses, spec, other, open_items, results, answer["mismatched"], tried)
                if new is None:
                    log["failure"] = "repair found no alternative the wording supports"
                    break
                tried.append((fix.target, fix.new_value))
                new_results = run_storms(new, storms)
                new_answer = oracle.check({s: r["pct"] for s, r in new_results.items()})
                log["checks"].append({"change": fix.model_dump(), **new_answer})
                # Keep a change only if it fixes something and breaks nothing; otherwise go back.
                if new_answer["verdict"] == "MATCH" or set(new_answer["mismatched"]) < set(answer["mismatched"]):
                    spec, results = new, new_results
                    if fix.action == "use_other_reading":
                        del open_items[fix.target]
                    answer = new_answer
                else:
                    answer = answer | {"checks_left": new_answer["checks_left"]}
            status = MATCH if answer["verdict"] == "MATCH" else ABSTAIN
        except Invalid as e:
            status, log["failure"] = ABSTAIN, f"repair rejected: {e}"
        finally:
            oracle.close()
        if status == ABSTAIN:
            log.setdefault("failure", "no reading matched within the allowed checks")
    return log | {"status": status, "spec": spec.model_dump(), "results": results, "open_disputes": open_items,
                  "tested_levels": tested_levels(spec, storms) if status == MATCH else {},
                  "untold_readings": untold_readings(spec, storms) if status == MATCH else [],
                  "near_miss": {s: near_miss(spec, storms[s]) for s, r in results.items() if r["pct"] == 0}}


class LevelRead(BaseModel):
    number: int
    min_cp1: float
    min_cp2: float


class StormPayout(BaseModel):
    storm: str
    payout_pct: float


class DirectAnswer(BaseModel):
    boxes: list[LevelRead]
    storms: list[StormPayout]
    verdict: Literal["confirmed", "cannot_confirm"]


BASELINE_SYSTEM = """You are an expert in parametric catastrophe bonds. Read the contract excerpts and maps, \
then work out each storm's Payout Rate under the contract. Be exact, and check your work before answering."""

BASELINE_TASK = """Give:
- boxes: every Named Storm Sub-Area with its number (Map 1), Min CP1 (Map 2) and Min CP2 (Map 3)
- storms: the Payout Rate of each storm below, in percent
- verdict: "confirmed" if you stand behind every number, otherwise "cannot_confirm"

Storm tracks, in time order, as [longitude, latitude, central pressure in mb]:
"""


def nearby(points, margin=6.0):
    """Track points around the mapped area, so the one-prompt baseline is not buried in ocean positions."""
    return [p for p in points if -78 - margin <= p[0] <= -76 + margin and 18 - margin <= p[1] <= 18 + margin]


def baseline_single_prompt(call, contract, run_id):
    guard.require()
    tracks = {s: nearby(p) for s, p in contract["storms"].items()}
    content = reader.document(contract["clauses"], contract["images"]) + [
        {"type": "text", "text": BASELINE_TASK + json.dumps(tracks)}]
    try:
        answer = call("single_prompt", BASELINE_SYSTEM, content, DirectAnswer)
    except Invalid as e:
        return {"run_id": run_id, "status": ABSTAIN, "failure": str(e)}
    return {"run_id": run_id, "status": answer.verdict, "answer": answer.model_dump()}
