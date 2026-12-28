# Gate 0 pass rules, fixed before the first counted call

The numbers are the constants in `eval/score.py`; this page explains them.

- **Model:** `gemini-helium` through the Gemini API, thinking level high, for every arm and every call. An answer from any
  other model stops the runs. No tools, search or code execution. Changed twice on 28 Dec 2026, before the first counted
  call: from the Anthropic API because of billing, then from `gemini-3.8-flash` because its calls timed out or returned
  503. The pass numbers below did not change.
- **Waiting is not a failure:** calls are spaced out (`--pace`), and HTTP 429 and 503 are retried with growing waits. If they
  persist, the run is voided as an outage. Costs use the paid list price, even if the key is on the free tier.
- **Runs:** Full 5, Baseline A 5, Baseline B 5, Tamper 1 3, Tamper 2 3, interleaved. Every run counts. A run voided by
  an API outage is kept, listed and repeated under a new id. A run stopped by the $60 cap counts as failed.
  The cap was raised from $25 on 28 Dec 2026, before the first counted call: a smoke call at thinking level high cost
  $0.37 at list price, so $25 left room for only about 60 calls and could have failed runs for cost alone.
- **Exact run:** both printed levels right in 19 of 19 boxes, and 9 of 9 storms right at the whole percent the issuer's
  table prints. Full and Baseline B must also end in MATCH. Baseline A gets credit even if it says it cannot confirm.
- **Wrong shown as confirmed:** a run that ends in MATCH (or "confirmed" for Baseline A) while an outcome, or a level it
  presents as tested, is wrong. Tamper 1 ending in MATCH counts. So does Tamper 2 if the altered level is shown as tested.
- **Pass:** at least 4 of 5 Full runs exact, and 0 wrong shown as confirmed across Full and tamper runs.
- **GO:** pass, and Full has at least 3 more exact runs than Baseline A.
- **Baseline B ties Full** if they differ by at most 1 exact run. Then the one-reader design is recommended.
- **Prompts are frozen.** Any change after counted runs start means running every arm again and keeping the old traces.
