"""The one-reader design that ships: recorded answers go through the real pipeline and sealed oracle again, offline."""
import itertools
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from trigger_trial import demo, recorded, replay, sealed_oracle
from trigger_trial.spec import CONVENTIONS, Spec

ROOT = Path(__file__).parents[1]
RUNS = recorded.names()
# The guard cannot be removed once installed, so each replay gets its own process. Any use of the network fails there.
REPLAY = """
import json, socket, sys
def no_network(*args, **kwargs): raise OSError("the network is off in this test")
socket.socket.connect = socket.create_connection = socket.getaddrinfo = no_network
from trigger_trial import guard, recorded
guard.install()
print(json.dumps(recorded.run(*sys.argv[1:])))
"""


@pytest.fixture(scope="module")
def replays(tmp_path_factory):
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}

    def one(name, folder):
        p = subprocess.run([sys.executable, "-c", REPLAY, name, str(folder)], cwd=ROOT, env=env, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        return folder, json.loads(p.stdout)
    folders = [tmp_path_factory.mktemp(name) for name in RUNS]  # not in the threads: pytest's factory is not thread-safe
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(RUNS, pool.map(one, RUNS, folders)))


def test_every_finished_run_is_replayed():
    assert [sum(arm in n for n in RUNS) for arm in ("baseline_b", "tamper1", "tamper2")] == [5, 3, 3]


@pytest.mark.parametrize("name", RUNS)
def test_replay_ends_exactly_as_recorded(replays, name):
    _, new = replays[name]
    old = recorded.result(name)
    assert new["readers"] == 1 and {k: new[k] for k in demo.SAME} == {k: old[k] for k in demo.SAME}


@pytest.mark.parametrize("name", [n for n in RUNS if "baseline_b" in n])
def test_recorded_answers_belong_to_the_questions_asked_now(replays, name):
    """Same prompts, same answers, same cost: the recording was not edited and the prompts have not moved."""
    # The maps are not in the repository, so a fresh checkout sends neither them nor their "Map 1" captions.
    texts = lambda t: [b["text"] for b in t["content"] if "text" in b and not re.fullmatch(r"Map \d", b["text"])]
    old, new = (sorted(d.glob("[0-9]*.json")) for d in (recorded.EVIDENCE / name, replays[name][0]))
    assert [p.name for p in old] == [p.name for p in new]
    for a, b in zip(old, new):
        a, b = (json.loads(p.read_text(encoding="utf8")) for p in (a, b))
        assert texts(a) == texts(b) and {k: v for k, v in a.items() if k != "content"} == {k: v for k, v in b.items() if k != "content"}


def test_tamper1_always_abstains(replays):
    for name in RUNS:
        if "tamper1" in name:
            _, r = replays[name]
            assert r["status"] == "ABSTAIN / CANNOT BE CONFIRMED" and r["tested_levels"] == {} and r["checks"][-1]["mismatched"]


def test_tamper2_never_shows_the_altered_level_as_tested(replays):
    for name in RUNS:
        if "tamper2" in name:
            _, r = replays[name]
            [altered] = demo.view(name, r)["altered"]
            assert r["status"].startswith("MATCH") and altered["tested"] is False
            assert r["tested_levels"][f"box_{altered['box']}.{altered['level']}"] is False


def test_no_combination_of_readings_rescues_tamper1():
    """One reader can only be repaired by changing a convention, so this covers every proposal the model could make."""
    reference = json.loads((ROOT / "sealed" / "jamaica_2024" / "outcomes.json").read_text(encoding="utf8"))
    storms = {s: demo.storms()[i]["points"] for s, i in demo.reference_storms().items()}
    for name in (n for n in RUNS if "tamper1" in n):
        spec, tried = Spec(**recorded.result(name)["first_spec"]), 0
        base = {s: r["pct"] for s, r in replay.run_storms(spec, storms).items()}
        for values in itertools.product(*CONVENTIONS.values()):
            for convention, value in zip(CONVENTIONS, values):
                getattr(spec, convention).value = value
            # Gilbert alone fails every time, so the other storms need no replay.
            assert "S5" in sealed_oracle.judge(base | {"S5": replay.replay(spec, storms["S5"])["pct"]}, reference)
            tried += 1
        assert tried == 768
