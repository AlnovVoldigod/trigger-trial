"""The single place that calls the model. Requests never carry tools, so a model can only return JSON."""
import hashlib
import json
import threading
from pathlib import Path

from . import guard
from .spec import Invalid

MODEL = "claude-opus-5-6"
EFFORT = "high"
MAX_TOKENS = 32000
USD_PER_INPUT_TOKEN, USD_PER_OUTPUT_TOKEN = 4 / 1e6, 20 / 1e6
BUDGET_USD = 25.0
WORST_CALL_USD = MAX_TOKENS * USD_PER_OUTPUT_TOKEN + 20000 * USD_PER_INPUT_TOKEN


class BudgetExceeded(RuntimeError):
    pass


class Caller:
    """Logs every request and answer of one run, and shares one spending ledger across all runs."""
    _lock = threading.Lock()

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
            return f"{self.count:02d}_{role}"

    def _record(self, name, usd, trace):
        with self._lock:
            with self.ledger.open("a") as f:
                f.write(json.dumps({"run": self.run_dir.name, "call": name, "usd": round(usd, 6)}) + "\n")
            (self.run_dir / f"{name}.json").write_text(json.dumps(trace, indent=1, ensure_ascii=False), encoding="utf8")

    def __call__(self, role, system, content, schema, check=lambda answer: None):
        """Return a parsed answer that passed `check`. One retry, then Invalid."""
        error = None
        for _ in range(2):
            blocks = content + ([{"type": "text", "text": f"Your last answer was rejected by code: {error}"}] if error else [])
            name, usd = self._reserve(role), WORST_CALL_USD
            trace = {"role": role, "model": MODEL, "effort": EFFORT, "system": system, "content": [_loggable(b) for b in blocks]}
            try:
                with self.client.messages.stream(
                        model=MODEL, max_tokens=MAX_TOKENS, system=system, thinking={"type": "adaptive"},
                        output_config={"effort": EFFORT}, output_format=schema,
                        messages=[{"role": "user", "content": blocks}]) as stream:
                    message = stream.get_final_message()
                usd = (message.usage.input_tokens * USD_PER_INPUT_TOKEN
                       + message.usage.output_tokens * USD_PER_OUTPUT_TOKEN)
                trace |= {"stop_reason": message.stop_reason, "input_tokens": message.usage.input_tokens,
                          "output_tokens": message.usage.output_tokens, "usd": usd}
                if message.stop_reason != "end_turn" or message.parsed_output is None:
                    raise Invalid(f"no usable output ({message.stop_reason})")
                trace["answer"] = message.parsed_output.model_dump()
                check(message.parsed_output)
                return message.parsed_output
            except ValueError as e:  # Invalid, bad JSON and schema errors; API errors go up to the harness
                error = trace["rejected"] = str(e)[:500]
            except Exception as e:
                trace["api_error"] = type(e).__name__
                raise
            finally:
                self._record(name, usd, trace)
        raise Invalid(error)


def _loggable(block):
    if block["type"] != "image":
        return block
    return {"type": "image", "sha256": hashlib.sha256(block["source"]["data"].encode()).hexdigest()}
