"""Trigger Trial from the command line.

python -m trigger_trial                          replay a recorded run through the real pipeline; no key, no cost
python -m trigger_trial --run gate0_tamper1_1    replay another recorded run (--list shows them)
python -m trigger_trial --serve                  the demo page with this engine behind it
python -m trigger_trial --live                   ask the model now; needs GEMINI_API_KEY and the prepared maps
"""
import argparse
import os
import sys
import tempfile
import time

from . import demo, guard, llm, pipeline, recorded


def describe(result):
    title = lambda s: demo.storm_name(demo.storms()[demo.reference_storms()[s]])
    spec = result.get("first_spec")
    if spec:
        rules = [r for r in spec.values() if isinstance(r, dict)]
        print(f"Reader: {len(spec['boxes'])} boxes and {len(rules)} rules read, {sum(r['basis'] == 'silent' for r in rules)} of them left open by the text.")
    for i, c in enumerate(result.get("checks", [])):
        what = f"Repair {i}: {c['change']['target']} = {c['change']['new_value']}, basis {c['change']['basis']}" if i else "Replay"
        print(f"{what}. Sealed oracle: {c['verdict']}" + (f" on {', '.join(map(title, c['mismatched']))}." if c["mismatched"] else "."))
    print(f"\n{result['status']}" + (f"\n{result['failure']}" if result.get("failure") else ""))
    if tested := result.get("tested_levels"):
        print(f"The storms test {sum(tested.values())} of {len(tested)} printed levels. The other {len(tested) - sum(tested.values())} are NOT TESTED.")
        print("Readings these storms cannot tell apart from this one: " + (", ".join(result["untold_readings"]) or "none"))


def live():
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("set GEMINI_API_KEY in this terminal first")
    contract = pipeline.load_contract("jamaica_2024")
    if len(contract["images"]) != 3:
        sys.exit("the maps are missing: see 'Live mode' in README.md")
    name = f"live_{int(time.time())}"
    folder = pipeline.ROOT / "traces" / "live" / name
    folder.mkdir(parents=True)
    llm.PACE_SECONDS = 12  # the same pacing as the Gate 0 runs
    call = llm.Caller(llm.client(), folder, folder.parent / "ledger.jsonl")
    describe(pipeline.run(call, contract, name, "jamaica_2024", readers=1))
    print(f"\nRequests and answers: {folder.relative_to(pipeline.ROOT)}")


def main():
    args = argparse.ArgumentParser(prog="python -m trigger_trial", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = args.add_mutually_exclusive_group()
    mode.add_argument("--run", default="gate0_baseline_b_1", choices=recorded.names(), metavar="NAME")
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--serve", action="store_true")
    mode.add_argument("--live", action="store_true")
    args.add_argument("--port", type=int, default=8765, help="for --serve")
    args = args.parse_args()
    if args.list:
        return print("\n".join(recorded.names()))
    guard.install()  # from here on this process cannot open sealed/
    if args.serve:
        return demo.serve(args.port)
    if args.live:
        return live()
    print(f"Recorded run {args.run}: the model's answers are played back, everything else runs now.\n")
    old, start = recorded.result(args.run), time.perf_counter()
    if old["readers"] == 2:
        print("This run was recorded with two readers. It is replayed with one: the second reader's answer is left out.\n")
    with tempfile.TemporaryDirectory() as folder:
        result = recorded.run(args.run, folder)
    seconds = time.perf_counter() - start
    describe(result)
    same = all(result[k] == old[k] for k in demo.SAME)
    print(f"\n{'Same result as' if same else 'DIFFERENT RESULT FROM'} the recording, in {seconds:.1f} s.")
    sys.exit(not same)


if __name__ == "__main__":
    main()
