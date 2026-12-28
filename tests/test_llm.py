"""The real google-genai SDK against a local stand-in server: what is sent, retried, logged and refused."""
import base64
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from eval.fake_model import toy_spec
from trigger_trial import llm

ROOT = Path(__file__).parents[1]
KEY, IMAGE = "test-key-not-real", b"\xff\xd8 not a real map"
CALL = f"""
import sys, time
from pathlib import Path
from trigger_trial import guard, llm, pipeline, reader
guard.install()
sleeps = []
time.sleep = sleeps.append
llm.PACE_SECONDS = 12
d = Path(sys.argv[1])
call = llm.Caller(llm.client(), d, d / "ledger.jsonl")
for _ in range(int(sys.argv[2])):
    reader.read(call, pipeline.load_contract("toy")["clauses"], [{IMAGE!r}])
print([round(s) for s in sleeps])
"""


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def _reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.server.seen.append((self.path, self.headers["x-goog-api-key"], json.loads(body or "null")))
            status, answer = self.server.replies.pop(0)
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = _reply

        def log_message(self, *args):
            pass
    s = HTTPServer(("127.0.0.1", 0), Handler)
    s.seen, s.replies = [], []
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def run(server, *command):
    env = os.environ | {"GEMINI_API_KEY": KEY, "GOOGLE_API_KEY": "the-wrong-key", "GOOGLE_GENAI_USE_VERTEXAI": "true",
                        "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}"}
    return subprocess.run([sys.executable, *map(str, command)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def answer(model=llm.MODEL, stop="STOP"):
    return 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": toy_spec().model_dump_json()}]}, "finishReason": stop}],
                 "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200, "thoughtsTokenCount": 300}, "modelVersion": model}


def error(code):
    return code, {"error": {"code": code, "message": "try later", "status": "UNAVAILABLE"}}


def test_request_is_clean_and_429_and_503_are_retried(server, tmp_path):
    server.replies = [error(503), error(429), answer(), answer()]
    p = run(server, "-c", CALL, tmp_path, 2)
    assert p.returncode == 0, p.stderr
    first, second, pace = json.loads(p.stdout)[1:4]  # item 0 is the first call, which does not wait
    assert 5 <= first <= 6 and 10 <= second <= 11 and pace > 0
    assert len(server.seen) == 4 and len({json.dumps(s) for s in server.seen}) == 1
    path, key, body = server.seen[0]
    assert path.endswith(f"/models/{llm.MODEL}:generateContent") and key == KEY
    assert set(body) == {"contents", "systemInstruction", "generationConfig"}  # so no tools, search or code execution
    assert set(body["generationConfig"]) == {"maxOutputTokens", "thinkingConfig", "responseMimeType", "responseJsonSchema"}
    sent = [part["inlineData"]["data"] for part in body["contents"][0]["parts"] if "inlineData" in part]
    assert [base64.urlsafe_b64decode(s) for s in sent] == [IMAGE]

    trace = json.loads((tmp_path / "01_reader_a.json").read_text(encoding="utf8"))
    assert (trace["input_tokens"], trace["output_tokens"], trace["thinking_tokens"]) == (1000, 500, 300)
    usd = 1000 * llm.USD_PER_INPUT_TOKEN + 500 * llm.USD_PER_OUTPUT_TOKEN
    ledger = [json.loads(x)["usd"] for x in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert ledger == [pytest.approx(usd, abs=1e-6)] * 2
    logged = "".join(f.read_text(encoding="utf8") for f in tmp_path.iterdir())
    assert "image_sha256" in logged and not any(x in logged for x in (KEY, sent[0], base64.b64encode(IMAGE).decode()))


def test_an_answer_from_another_model_stops_the_run(server, tmp_path):
    server.replies = [answer(model=llm.MODEL + "-lite")]
    p = run(server, "-c", CALL, tmp_path, 1)
    assert p.returncode and "answered by" in p.stderr and len(server.seen) == 1


def test_a_cut_off_answer_is_rejected_after_one_retry(server, tmp_path):
    server.replies = [answer(stop="MAX_TOKENS")] * 2
    p = run(server, "-c", CALL, tmp_path, 1)
    assert p.returncode and "no usable output (MAX_TOKENS)" in p.stderr and len(server.seen) == 2


def test_model_list_and_locked_model(server):
    models = lambda *names: (200, {"models": [{"name": f"models/{n}", "inputTokenLimit": 1, "outputTokenLimit": 1,
                                               "supportedGenerationMethods": ["generateContent"]} for n in names]})
    server.replies = [models(llm.MODEL, "gemini-x-tts"), models("gemini-other")]
    good, bad = (run(server, "tools/check_gemini_models.py") for _ in range(2))
    assert good.returncode == 0 and f"* {llm.MODEL}" in good.stdout and "tts" not in good.stdout
    assert bad.returncode == 1 and "NOT AVAILABLE" in bad.stdout
    assert KEY not in good.stdout + good.stderr + bad.stdout + bad.stderr


def test_pass_rules_name_the_locked_model():
    assert f"`{llm.MODEL}`" in (ROOT / "PASS_RULES.md").read_text(encoding="utf8")
