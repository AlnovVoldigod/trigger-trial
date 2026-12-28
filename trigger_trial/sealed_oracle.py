"""The sealed oracle. Runs only as its own process: python -I sealed_oracle.py <reference> <run_id>

Reads one JSON line per request, {"results": {"S1": 12.5, ...}}, and answers with a verdict and, on a
mismatch, the storm ids. It never returns an expected value, a difference, a direction or an error detail.
"""
import json
import math
import re
import sys
from pathlib import Path

SEALED = Path(__file__).resolve().parents[1] / "sealed"
MAX_CHECKS = 4  # one first check and three repairs


def _round_half_up(x, decimals):
    k = 10 ** decimals
    return math.floor(x * k + 0.5 + 1e-9) / k


def judge(results, reference):
    """Mismatched storm ids, or None if the request is not a complete set of plain numbers."""
    storms = reference["storms"]
    if not isinstance(results, dict) or results.keys() != storms.keys():
        return None
    if any(v is not None and (type(v) not in (int, float) or not 0 <= v <= 100) for v in results.values()):
        return None
    return sorted(s for s, v in results.items()
                  if v is None or _round_half_up(v, reference["decimals"]) != storms[s]["pct"])


def main(name, run_id):
    if not re.fullmatch(r"\w+", name) or not re.fullmatch(r"\w+", run_id):
        raise ValueError
    reference = json.loads((SEALED / name / "outcomes.json").read_text(encoding="utf8"))
    (SEALED / "state").mkdir(exist_ok=True)
    with open(SEALED / "state" / f"{run_id}.jsonl", "x", encoding="utf8") as log:  # "x": a run id works once
        for used, line in enumerate(sys.stdin, 1):
            left = max(0, MAX_CHECKS - used)
            if used > MAX_CHECKS:
                reply = {"verdict": "LOCKED", "mismatched": [], "checks_left": 0}
            else:
                try:
                    bad = judge(json.loads(line).get("results"), reference)
                except (ValueError, AttributeError):
                    bad = None
                reply = {"verdict": "BAD_REQUEST" if bad is None else "MISMATCH" if bad else "MATCH",
                         "mismatched": bad or [], "checks_left": left}
            log.write(json.dumps(reply) + "\n")
            log.flush()
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception:  # no traceback: it could quote the reference
        sys.exit(1)
