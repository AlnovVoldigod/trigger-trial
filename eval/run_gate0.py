"""Gate 0 runs. Writes raw traces only; eval/score.py scores them afterwards, in another process.

python eval/run_gate0.py --fake     whole harness on the toy contract with a scripted model, no cost
python eval/run_gate0.py --smoke    one real reader call, logged and excluded from the results
python eval/run_gate0.py            the counted runs (paid); run again to continue after an API outage
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT)]
from trigger_trial import guard, llm, pipeline, reader  # noqa: E402

RUNS = {"full": 5, "baseline_a": 5, "baseline_b": 5, "tamper1": 3, "tamper2": 3}


def schedule():
    """Interleave the arms, so a slow or bad hour does not hit one arm alone."""
    return [(arm, i) for i in range(1, max(RUNS.values()) + 1) for arm, n in RUNS.items() if i <= n]


def one_run(client, arm, name, folder, contract_name, reference):
    contract = pipeline.load_contract(contract_name, arm if arm.startswith("tamper") else "original")
    if contract_name != "toy" and len(contract["images"]) != 3:
        sys.exit(f"maps for {arm} are missing: run tools/prep_inputs.py --tamper")
    folder.mkdir(parents=True)
    call = llm.Caller(client, folder, folder.parent / "ledger.jsonl")
    if arm == "baseline_a":
        return pipeline.baseline_single_prompt(call, contract, name)
    return pipeline.run(call, contract, name, reference, readers=1 if arm == "baseline_b" else 2)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--fake", action="store_true")
    args.add_argument("--smoke", action="store_true")
    args.add_argument("--pace", type=float, default=12, help="least seconds between two call starts")
    args = args.parse_args()
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    commit, changed = git("rev-parse", "HEAD"), git("status", "--porcelain", "--", ".", ":!traces", ":!sealed/state")
    batch = f"fake_{int(time.time())}" if args.fake else "smoke" if args.smoke else "gate0"
    if not args.fake and changed:
        sys.exit("commit the code and pass rules before paid runs:\n" + changed)
    if not args.fake:  # its own process: this one must never hold the key
        check = subprocess.run([sys.executable, "eval/precheck.py"], cwd=ROOT, capture_output=True, text=True)
        if check.returncode:
            sys.exit("precheck did not pass: run python eval/precheck.py")
    out = ROOT / "traces" / batch
    out.mkdir(parents=True, exist_ok=True)
    guard.install()  # from here on this process cannot open sealed/

    if args.fake:
        from eval.fake_model import FakeClient
        name, make = "toy", FakeClient
    else:
        if not os.environ.get("GEMINI_API_KEY"):
            sys.exit("set GEMINI_API_KEY in this terminal first")
        llm.PACE_SECONDS = args.pace
        shared = llm.client()
        name, make = "jamaica_2024", lambda arm: shared
    if args.smoke:
        contract = pipeline.load_contract(name)
        folder = out / str(int(time.time()))
        folder.mkdir()
        (out.parent / "gate0").mkdir(exist_ok=True)
        spec = reader.read(llm.Caller(make("full"), folder, out.parent / "gate0" / "ledger.jsonl"), contract["clauses"], contract["images"])
        print("smoke call worked:", len(spec.boxes), "boxes read. Not counted in the results.")
        return
    for arm, i in schedule():
        # An API outage voids a run; it is kept, reported and repeated under a new id. Nothing else is repeated.
        for attempt in range(1, 10):
            run_id = f"{batch}_{arm}_{i}" + (f"_retry{attempt}" if attempt > 1 else "")
            folder = out / run_id
            if not folder.exists() or not (folder / "result.json").exists():
                break
            if json.loads((folder / "result.json").read_text(encoding="utf8"))["status"] != "API_ERROR":
                break
        if (folder / "result.json").exists():
            continue
        if folder.exists():  # the process died mid-run: count it, do not hide it
            result = {"run_id": run_id, "status": pipeline.ABSTAIN, "failure": "run was interrupted"}
        else:
            start = time.time()
            try:
                result = one_run(make(arm), arm, run_id, folder, name, name)
            except llm.BudgetExceeded as e:
                result = {"run_id": run_id, "status": pipeline.ABSTAIN, "failure": f"budget: {e}"}
            except Exception as e:
                if not type(e).__module__.startswith(("google.", "httpx", "httpcore")):
                    raise
                result = {"run_id": run_id, "status": "API_ERROR", "failure": f"{type(e).__name__}: {e}"[:300]}
            result["seconds"] = round(time.time() - start, 1)
        result |= {"arm": arm, "commit": commit, "model": "scripted" if args.fake else llm.MODEL, "effort": llm.EFFORT}
        (folder / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf8")
        print(f"{run_id}: {result['status']}", flush=True)
        if result["status"] == "API_ERROR":
            sys.exit(f"{result['failure']}\nFix access, then run this command again to continue.")
    print("traces in", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
