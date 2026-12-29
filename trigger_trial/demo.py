"""What the demo page shows, computed by the engine, and the local server for it.

eval/export_demo.py writes the page's snapshot with these same functions, so the two modes cannot drift apart.
"""
import json
import sys
import tempfile
import time
from functools import cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

from . import recorded, replay
from .pipeline import ROOT
from .spec import Spec, with_convention

MAX_SHIFT_KM = 50
# What a one-reader replay must share with its recording. A two-reader recording also logs its readers' disputes.
SAME = ("status", "checks", "first_spec", "spec", "results", "tested_levels", "untold_readings", "near_miss")
_one_replay_at_a_time = Lock()


@cache
def matched():
    return Spec(**recorded.result("gate0_baseline_b_1")["spec"])


@cache
def readings():
    """The matched reading, then every single change the nine reference storms cannot tell apart from it."""
    now = f"calculated_pressure_precision = {matched().calculated_pressure_precision.value}"
    others = recorded.result("gate0_baseline_b_1")["untold_readings"]
    return {now: matched()} | {name: with_convention(matched(), *name.split(" = ")) for name in others}


def _trim(points):
    """Drop the two ends of a track that stay clear of the area at every shift offered. The middle is kept whole."""
    lon, lat = zip(*((v.lon, v.lat) for b in matched().boxes for v in b.vertices))
    room = 1.5 * MAX_SHIFT_KM / replay.KM_PER_DEG_LAT
    near = [i for i, (p, q) in enumerate(zip(points, points[1:]))
            if max(p[0], q[0]) >= min(lon) and min(p[0], q[0]) <= max(lon)
            and max(p[1], q[1]) >= min(lat) - room and min(p[1], q[1]) <= max(lat) + room]
    return points[near[0]:near[-1] + 2] if near else []


@cache
def storms():
    """HURDAT2 tracks that cross the covered area and have every pressure reading needed to score them."""
    found = {i: t | {"points": _trim(t["points"])} for i, t in replay.load_tracks().items()}
    return {i: t for i, t in found.items()
            if (r := replay.replay(matched(), t["points"]))["boxes"] and r["pct"] is not None}


def storm_name(track):
    return f"{track['name'].title()} {track['year']}"


@cache
def reference_storms():
    """The nine storms the oracle checks, {"S1": HURDAT2 id, ...}."""
    return json.loads((ROOT / "contracts" / "jamaica_2024" / "storms.json").read_text())


def _moments(number, points):
    """Where the track first enters a box, and where the box's lowest pressure is taken: segment number plus fraction."""
    box, spans = next(b for b in matched().boxes if b.number == number), []
    for i, (p, q) in enumerate(zip(points, points[1:])):
        if span := replay._clip(p, q, box.vertices, matched().box_edge.value == "inside"):
            # Pressure runs evenly along a segment, so its lowest value in the box is at one end of the part inside.
            spans.append((replay.box_pressure(matched(), box, [p, q])[0], i + span[q[2] < p[2]], i + span[0]))
    return [round(spans[0][2], 3), round(min(spans)[1], 3)]


def shift(storm, km):
    """One storm moved km north (negative: south). "pct" follows the order of readings(), the matched one leading.
    Each box: number, lowest pressure, percentage, and the two positions _moments() gives."""
    points = replay.shift_north(storms()[storm]["points"], km)
    rows = [replay.replay(spec, points) for spec in readings().values()]
    return {"pct": [round(r["pct"], 3) for r in rows],
            "boxes": [[b["box"], round(b["calculated_pressure_mb"], 2), round(b["pct"], 3), *_moments(b["box"], points)]
                      for b in rows[0]["boxes"]]}


def view(name, result):
    """One run as the page shows it, from a recording or from a replay that just finished."""
    title = lambda s: storm_name(storms()[reference_storms()[s]])
    before, after = Spec(**result["first_spec"]), Spec(**result["spec"])
    dean = storms()[reference_storms()["S2"]]["points"]
    boxes = lambda spec: [[b["box"], round(b["calculated_pressure_mb"], 2), b["min_cp1"], round(b["pct"], 3)]
                          for b in replay.replay(spec, dean)["boxes"]]
    # The pressure as this reading compares it with the levels, in the same order as the boxes.
    compared = lambda spec: [round(replay.ROUND_PRESSURE[spec.calculated_pressure_precision.value](b["calculated_pressure_mb"]), 2)
                             for b in replay.replay(spec, dean)["boxes"]]
    printed = {b.number: b for b in matched().boxes}
    return {
        "run": name, "status": result["status"], "failure": result.get("failure"),
        "steps": [{"verdict": c["verdict"], "mismatched": [title(s) for s in c["mismatched"]],
                   "change": c["change"] and {k: c["change"][k] for k in ("target", "new_value", "basis", "quote", "reasoning")}}
                  for c in result["checks"]],
        "dean": {"before": {"pct": replay.replay(before, dean)["pct"], "boxes": boxes(before), "compared": compared(before)},
                 "after": {"pct": result["results"]["S2"]["pct"], "boxes": boxes(after), "compared": compared(after)}},
        "altered": [{"box": b.number, "level": level, "printed": getattr(printed[b.number], level), "read": getattr(b, level),
                     "tested": result["tested_levels"].get(f"box_{b.number}.{level}")}
                    for b in after.boxes for level in ("min_cp1", "min_cp2")
                    if getattr(b, level) != getattr(printed[b.number], level)],
    }


def rerun(name):
    """Replay a recorded run now, and say whether it ends as the recording did."""
    start = time.perf_counter()
    with _one_replay_at_a_time, tempfile.TemporaryDirectory() as folder:
        result = recorded.run(name, folder)
    old = recorded.result(name)
    return view(name, result) | {"seconds": round(time.perf_counter() - start, 1),
                                 "same_as_recording": all(result[k] == old[k] for k in SAME)}


class Handler(SimpleHTTPRequestHandler):
    server_version = "TriggerTrial"  # tells the page that an engine is behind it, not a static host

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT / "demo", **kwargs)

    def do_GET(self):
        url = urlsplit(self.path)
        if not url.path.startswith("/api/"):
            return super().do_GET()
        q = dict(parse_qsl(url.query))
        if url.path == "/api/status":
            return self._json({"engine": "live"})
        if url.path == "/api/run" and q.get("name") in recorded.names():
            return self._json(rerun(q["name"]))
        if url.path == "/api/shift" and q.get("storm") in storms():
            try:
                km = float(q["km"])
            except (KeyError, ValueError):
                km = None
            if km is not None and abs(km) <= MAX_SHIFT_KM:  # also false for "nan"
                return self._json(shift(q["storm"], km))
        self.send_error(400, "unknown request or value out of range")

    def _json(self, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"  # Windows would let a second server take the same port, and either could answer
    request_queue_size = 64  # with the default of 5, a page that opens several connections at once can be refused

    def handle_error(self, request, client_address):
        # The page cancels a request as soon as a newer one replaces it, which closes the connection mid-answer.
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


def serve(port):
    storms()  # read the tracks before the page can ask for them
    try:
        server = Server(("127.0.0.1", port), Handler)
    except (OSError, OverflowError):
        sys.exit(f"port {port} cannot be used, perhaps because another program has it: choose one with --port")
    print(f"Live local engine: http://localhost:{server.server_port}  (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
