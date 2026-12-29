"""The demo's numbers, its local server, and what may not be in the repository."""
import json
import re
import socket
import struct
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from eval import score
from trigger_trial import demo, recorded

ROOT = Path(__file__).parents[1]
KM = demo.MAX_SHIFT_KM


def load(path):
    return json.loads(path.read_text(encoding="utf8").removeprefix("const DATA = ").removesuffix(";\n"))


@pytest.fixture(scope="module")
def data():
    return load(ROOT / "demo" / "data.js")


def test_snapshot_is_what_the_engine_computes_now(tmp_path):
    p = subprocess.run([sys.executable, "eval/export_demo.py", str(tmp_path / "data.js")], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert load(tmp_path / "data.js") == load(ROOT / "demo" / "data.js"), "run python eval/export_demo.py"
    assert (ROOT / "demo" / "data.js").stat().st_size < 1_000_000


def test_audit_map_counts(data):
    levels = [level for b in data["boxes"] for level in b["levels"]]
    assert len(data["boxes"]) == 19 and len(levels) == 38 and sum(bool(level["tested_by"]) for level in levels) == 5
    assert data["tamper1"] == {"tried": 768, "match": 0} and data["luck"] == ["2", "11", "3", "49%"]


def test_dean_turns_on_box_17(data):
    for run in (r for n, r in data["runs"].items() if "baseline_b" in n):
        before, after = run["dean"]["before"], run["dean"]["after"]
        assert (before["pct"], after["pct"]) == (61.579, 92.2)
        assert [17, 926.33, 926.0, 0.0] in before["boxes"] and [17, 926.33, 926.0, 30.0] in after["boxes"]
        # What the page's scale shows: the pressure this reading compares with the limit.
        assert [r["compared"][r["boxes"].index(b)] for r in (before, after) for b in r["boxes"] if b[0] == 17] == [926.33, 926.0]


def test_track_shifts_and_the_gap_between_readings(data):
    names = data["readings"]
    assert len(names) == 7 and "nearest_mb" in names[0] and len(data["storms"]) == 18
    down, usd = names.index("calculated_pressure_precision = down_to_mb"), lambda pct: pct / 100 * data["principal_usd"]
    for beryl in (lambda km: demo.shift("AL022024", km), lambda km: data["shifts"]["AL022024"][km + KM]):
        assert beryl(7)["pct"] == [0] * 7
        assert usd(beryl(8)["pct"][0]) == 45_000_000 and usd(beryl(8)["pct"][down]) == pytest.approx(46_750_000, abs=1000)
    allen = data["shifts"]["AL041980"]
    assert allen[-45 + KM]["pct"][0] == 33.621 and allen[-44 + KM]["pct"][0] == 0


def test_playback_moments_follow_the_track(data):
    """Where a track enters a box and where its lowest pressure is taken, as positions along the recorded points."""
    seen = 0
    for sid, storm in data["storms"].items():
        points, times = storm["points"], storm["times"]
        assert len(times) == len(points) and times == sorted(set(times)) and all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\dZ", t) for t in times)
        for row in data["shifts"][sid]:
            for box, mb, pct, enters, lowest in row["boxes"]:
                assert 0 <= enters <= lowest <= len(points) - 1, (sid, box)
                i = min(int(lowest), len(points) - 2)
                a, b = points[i][2], points[i + 1][2]
                if None not in (a, b):  # the engine reads between two points by distance, this straight line only nearly agrees
                    assert a + (b - a) * (lowest - i) == pytest.approx(mb, abs=0.05), (sid, box)
                    seen += 1
    assert seen > 1000


def test_page_stands_alone_and_states_no_result_itself():
    page, code = ((ROOT / "demo" / name).read_text(encoding="utf8") for name in ("index.html", "app.js"))
    both = page + code
    assert not re.search(r"https?://|@import|<link(?! rel=\"icon\" href=\"data:,\")|prefers-color-scheme|backdrop-filter|radial-gradient", both)
    assert re.findall(r"<script[^>]*>", page) == ['<script src="data.js">', '<script src="app.js">']
    results = r"926\.33|61\.579|92\.2\b|33\.621|46\.75|1\.75|\b768\b|\b49%|(?<!US)\$\d"  # these come from data.js or the engine
    assert not re.search(results, both)
    made = set(re.findall(r'id="([\w-]+)"', both)) | {f"{arm}-{part}" for arm in ("tamper1", "tamper2") for part in ("map", "end", "run")}
    assert set(re.findall(r'\$\("([\w-]+)"\)', code)) <= made


def test_typefaces_ship_with_the_page_and_their_licences(data):
    folder, used = ROOT / "demo", set(re.findall(r"url\((fonts/[^)]+)\)", (ROOT / "demo" / "index.html").read_text(encoding="utf8")))
    assert used == {f"fonts/{p.name}" for p in (folder / "fonts").iterdir() if p.suffix != ".txt"}
    for family in {re.match(r"fonts/([A-Za-z]+\d*)", name).group(1).removesuffix("VF") for name in used}:
        assert "SIL Open Font License" in (folder / "fonts" / f"{family}-OFL.txt").read_text(encoding="utf8", errors="replace"), family
    assert len(data["atlantic"]["tracks"]) == 1988  # what the page says is drawn behind it


def test_local_server_outlives_cancelled_and_crowded_requests(capfd):
    """A fast drag cancels requests it no longer needs, and a page opens several connections at once."""
    demo.storms()
    server = demo.Server(("127.0.0.1", 0), demo.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for _ in range(20):
            with socket.create_connection(server.server_address) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0))  # close by reset
                s.sendall(b"GET /data.js")

        def shift(km):
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/api/shift?storm=AL022024&km={km}", timeout=30) as r:
                return r.headers["Server"], json.load(r)
        with ThreadPoolExecutor(40) as pool:
            answers = list(pool.map(shift, range(40)))
        assert answers == [(answers[0][0], demo.shift("AL022024", km)) for km in range(40)]
        assert answers[0][0].startswith("TriggerTrial")  # how the page tells an engine from a static host
    finally:
        server.shutdown()
        server.server_close()
    assert capfd.readouterr().err == ""


def test_local_server(data):
    server = subprocess.Popen([sys.executable, "-m", "trigger_trial", "--serve", "--port", "0"], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        port = re.search(r"localhost:(\d+)", server.stdout.readline()).group(1)

        def get(path):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, None
        assert "Trigger Trial" in get("/")[1] and json.loads(get("/api/status")[1]) == {"engine": "live"}
        for storm, km in (("AL022024", 8), ("AL041980", -45), ("AL042007", 0)):
            assert json.loads(get(f"/api/shift?storm={storm}&km={km}")[1]) == data["shifts"][storm][km + KM]
        assert json.loads(get("/api/shift?storm=AL022024&km=7.5")[1])["pct"][0] == 30  # finer than the snapshot
        run = json.loads(get("/api/run?name=gate0_tamper1_1")[1])
        assert run.pop("same_as_recording") and run.pop("seconds") and run == data["runs"]["gate0_tamper1_1"]
        for bad in ("/api/shift?storm=AL022024&km=nan", "/api/shift?storm=AL022024&km=51", "/api/shift?storm=x&km=1",
                    "/api/run?name=../gate0", "/api/run", "/api/other"):
            assert get(bad)[0] == 400, bad
        second = subprocess.run([sys.executable, "-m", "trigger_trial", "--serve", "--port", port], cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert second.returncode and "--port" in second.stderr and not second.stdout  # it may not claim an address that is taken
        assert get("/../sealed/jamaica_2024/outcomes.json")[0] == get("/%2e%2e/evidence/gate0/ledger.jsonl")[0] == 404
    finally:
        server.kill()
        server.communicate()


def test_evidence_reproduces_the_gate0_report(monkeypatch):
    """Scores the committed evidence in memory. The report on disk, with its smoke disclosure, is never written."""
    report, written = ROOT / "GATE0_REPORT.md", {}
    before = report.read_text(encoding="utf8")
    monkeypatch.setattr(Path, "write_text", lambda self, text, **kwargs: written.update({self.name: text}))
    score.main(recorded.EVIDENCE, "jamaica_2024")
    monkeypatch.undo()
    disclosed = [line for line in before.splitlines() if not line.startswith("- Pre-run smoke check:")]
    assert len(disclosed) == len(before.splitlines()) - 1
    assert written.pop("GATE0_REPORT.md").replace("`evidence/gate0/`", "`traces/gate0/`").splitlines() == disclosed
    assert not written and report.read_text(encoding="utf8") == before


def test_runtime_never_loads_the_agpl_library():
    code = "import sys, eval.export_demo, trigger_trial.__main__; sys.exit(bool({'pymupdf', 'fitz'} & set(sys.modules)))"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0
    assert "pymupdf" not in (ROOT / "requirements.txt").read_text()


def test_evidence_holds_no_key_sealed_value_or_local_path():
    files = [p for p in (ROOT / "evidence").rglob("*") if p.is_file()]
    text = {p: p.read_text(encoding="utf8") for p in files}
    assert len(files) > 80 and {p.suffix for p in files} == {".json", ".jsonl"}
    secret = re.compile(r"AIza[\w-]{20}|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|authorization", re.I)
    local = re.compile(r"\b[A-Za-z]:(\\|/)+\w|(?<![\w.])/(home|Users|c/Users|tmp|mnt)/|AppData", re.I)
    sealed = re.compile(r"outcomes\.json|thresholds_(human|builder)|tamper\.json|geometry\.json|label_px|\"kind\"")
    for name, pattern in (("key", secret), ("path", local), ("sealed", sealed)):
        assert [(p.name, m.group()) for p in files if (m := pattern.search(text[p]))] == [], name
    # The oracle's replies are the one channel out of sealed/: a verdict and storm ids, never a value.
    for p in (ROOT / "evidence").rglob("result.json"):
        for check in json.loads(text[p]).get("checks", []):
            assert set(check) == {"change", "verdict", "mismatched", "checks_left"}
            assert all(re.fullmatch(r"S\d", s) for s in check["mismatched"])


def test_repository_holds_no_prospectus_image_or_key():
    p = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        pytest.skip("not a git checkout")
    names = p.stdout.splitlines()
    # Named one by one, so that no other image can slip in: these are screenshots of the demo page, used by the README.
    ours = {f"docs/{n}.webp" for n in ("coverage", "how-it-works", "rule-diff", "tamper-test", "track-shift")}
    assert names and not [n for n in names if n not in ours and re.search(r"\.(pdf|png|jpe?g|webp|gif|env)$|^(private|traces|sealed/state)/", n, re.I)]
    keys = [n for n in names if (ROOT / n).is_file() and re.search(rb"AIza[\w-]{30}", (ROOT / n).read_bytes())]
    assert keys == []
