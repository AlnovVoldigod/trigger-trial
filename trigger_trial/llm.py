"""The single place that calls the model. Requests never carry tools, so a model can only return JSON."""
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from . import guard
from .spec import Invalid

MODEL = "gemini-3.8-flash"  # every arm uses this one model; PASS_RULES.md must name the same one
EFFORT = "high"
MAX_TOKENS = 65536  # the model's own limit; thinking counts towards it
USD_PER_INPUT_TOKEN, USD_PER_OUTPUT_TOKEN = 0.75 / 1e6, 3.75 / 1e6  # paid list price until 31 Dec 2026; doubles after
PACE_SECONDS = 0  # least time between two call starts, set by run_gate0.py --pace
BUDGET_USD = 25.0
WORST_CALL_USD = MAX_TOKENS * USD_PER_OUTPUT_TOKEN + 20000 * USD_PER_INPUT_TOKEN


class BudgetExceeded(RuntimeError):
    pass


def client():
    from google import genai
    # shortcut: the SDK also repeats a call that timed out, and the ledger counts it once; log each try if timeouts appear.
    # Explicit arguments: the SDK would otherwise prefer GOOGLE_API_KEY, or Vertex if its variable is set.
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"], vertexai=False, http_options={
        "timeout": 600_000,
        "retry_options": {"attempts": 8, "initial_delay": 5, "max_delay": 60, "http_status_codes": [429, 503]}})


class Caller:
    """Logs every request and answer of one run, and shares one spending ledger across all runs."""
    _lock = threading.Lock()
    _next_start = 0.0

    def __init__(self, client, run_dir, ledger):
        guard.require()
        self.client, self.run_dir, self.ledger, self.count = client, Path(run_dir), Path(ledger), 0

    def spent(self):
        lines = self.ledger.read_text().splitlines() if self.ledger.exists() else []
        return sum(json.loads(x)["usd"] for x in lines)

    def _reserve(self, role):
        with self._lock:
            # Two readers run at once, so leave room for a second worst-case call.
            if self.spent() + 2 * WORST_CALL_USD > BUDGET_USD:
                raise BudgetExceeded(f"stopped at ${self.spent():.2f} of ${BUDGET_USD:.2f}")
            self.count += 1
            name = f"{self.count:02d}_{role}"
            start = max(time.monotonic(), Caller._next_start)
            Caller._next_start = start + PACE_SECONDS
        time.sleep(max(0, start - time.monotonic()))
        return name

    def _record(self, name, usd, trace):
        with self._lock:
            with self.ledger.open("a") as f:
                f.write(json.dumps({"run": self.run_dir.name, "call": name, "usd": round(usd, 6)}) + "\n")
            (self.run_dir / f"{name}.json").write_text(json.dumps(trace, indent=1, ensure_ascii=False), encoding="utf8")

    def __call__(self, role, system, content, schema, check=lambda answer: None):
        """Return a parsed answer that passed `check`. One retry, then Invalid."""
        error = None
        for _ in range(2):
            blocks = content + ([{"text": f"Your last answer was rejected by code: {error}"}] if error else [])
            name, usd = self._reserve(role), WORST_CALL_USD
            trace = {"role": role, "model": MODEL, "effort": EFFORT, "system": system, "content": [_loggable(b) for b in blocks]}
            try:
                response = self.client.models.generate_content(
                    model=MODEL, contents=[{"role": "user", "parts": blocks}],
                    config={"system_instruction": system, "max_output_tokens": MAX_TOKENS,
                            "thinking_config": {"thinking_level": EFFORT}, "response_mime_type": "application/json",
                            "response_json_schema": schema.model_json_schema(), "automatic_continuation": False})
                usage = response.usage_metadata
                thinking = usage.thoughts_token_count or 0
                output = (usage.candidates_token_count or 0) + thinking  # thinking is billed as output
                usd = usage.prompt_token_count * USD_PER_INPUT_TOKEN + output * USD_PER_OUTPUT_TOKEN
                stop = response.candidates[0].finish_reason.value if response.candidates else "BLOCKED"
                trace |= {"model_version": response.model_version, "stop_reason": stop, "usd": usd,
                          "input_tokens": usage.prompt_token_count, "output_tokens": output, "thinking_tokens": thinking}
                # Google can route a retired id to another model, so an answer from any other model stops everything.
                if not re.fullmatch(re.escape(MODEL) + r"(-\d+)?", response.model_version or ""):
                    raise RuntimeError(f"asked for {MODEL}, answered by {response.model_version}")
                if stop != "STOP" or not response.text:
                    raise Invalid(f"no usable output ({stop})")
                answer = schema.model_validate_json(response.text)
                trace["answer"] = answer.model_dump()
                check(answer)
                return answer
            except ValueError as e:  # Invalid, bad JSON and schema errors; API errors go up to the harness
                error = trace["rejected"] = str(e)[:500]
            except Exception as e:
                trace["api_error"] = type(e).__name__
                raise
            finally:
                self._record(name, usd, trace)
        raise Invalid(error)


def _loggable(block):
    if "inline_data" not in block:
        return block
    return {"image_sha256": hashlib.sha256(block["inline_data"]["data"]).hexdigest()}
