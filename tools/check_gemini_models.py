"""List the Gemini models this GEMINI_API_KEY can call, and check that the locked one is there. Generates nothing.

The list does not say which models accept images: the smoke test is what proves that for the locked one.
"""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1])]
from trigger_trial import llm  # noqa: E402

OTHER_USES = ("tts", "image", "audio", "live", "embedding", "transcribe", "robotics", "computer-use")

gemini = llm.client()  # kept in a name: the SDK closes a client nobody holds
models = sorted((m.name.removeprefix("models/"), m.input_token_limit, m.output_token_limit) for m in gemini.models.list()
                if m.name.startswith("models/gemini-") and "generateContent" in (m.supported_actions or [])
                and not any(word in m.name for word in OTHER_USES))
for name, tokens_in, tokens_out in models:
    print(f"{'*' if name == llm.MODEL else ' '} {name:<40} in {tokens_in:>9}  out {tokens_out:>7}")
found = llm.MODEL in [m[0] for m in models]
print(f"\nlocked model {llm.MODEL}: {'available' if found else 'NOT AVAILABLE on this key'}")
sys.exit(not found)
