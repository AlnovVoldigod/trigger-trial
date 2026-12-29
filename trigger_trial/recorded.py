"""Plays recorded model answers back through the real one-reader pipeline. No key, no network.

Only the model is recorded. The checks on its answers, the replay, the sealed oracle and the repair rules all run again.
"""
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

from . import llm, pipeline

EVIDENCE = Path(__file__).parents[1] / "evidence" / "gate0"


def names():
    """One-reader and tamper runs that finished. A run voided by an outage lacks answers, so it cannot be replayed."""
    return [p.parent.name for p in sorted(EVIDENCE.glob("*/result.json"))
            if p.parent.name.startswith(("gate0_baseline_b", "gate0_tamper")) and result(p.parent.name)["status"] != "API_ERROR"]


def result(name):
    return json.loads((EVIDENCE / name / "result.json").read_text(encoding="utf8"))


class RecordedClient:
    """Exposes models.generate_content like the SDK. The tamper runs had two readers; the second one's answer is skipped."""

    def __init__(self, name):
        self.models = self
        traces = [json.loads(p.read_text(encoding="utf8")) for p in sorted((EVIDENCE / name).glob("[0-9]*.json"))]
        self.answers = iter([t for t in traces if t["role"] != "reader_b"])

    def generate_content(self, **request):
        if not (t := next(self.answers, None)):
            raise RuntimeError("the pipeline asked for more answers than this run recorded")
        usage = SimpleNamespace(prompt_token_count=t["input_tokens"], thoughts_token_count=t["thinking_tokens"],
                                candidates_token_count=t["output_tokens"] - t["thinking_tokens"])
        stop = SimpleNamespace(finish_reason=SimpleNamespace(value=t["stop_reason"]))
        return SimpleNamespace(text=json.dumps(t["answer"]), model_version=t["model_version"], candidates=[stop], usage_metadata=usage)


def run(name, folder):
    """Returns the pipeline's result. Requests and answers are logged to `folder`, as in any run."""
    call = llm.Caller(RecordedClient(name), folder, Path(folder) / "ledger.jsonl")
    return pipeline.run(call, pipeline.load_contract("jamaica_2024"), f"demo_{uuid.uuid4().hex}", "jamaica_2024", readers=1)
