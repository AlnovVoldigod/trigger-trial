# Trigger Trial

**Live demo:** <https://trigger-trial.vercel.app> (the precomputed snapshot; run it locally for the live engine)

Trigger Trial turns the payout clause of a catastrophe bond into code, replays recorded hurricanes through it, and asks a
sealed checker whether the payouts match the issuer's table. When they match, it says how little that proves: for Jamaica's
US$150 million 2024 bond, nine storms agree with the reading, and they test 5 of its 38 payout levels.

It is for people who price, buy or audit parametric cover, where one unstated rounding rule can move millions.

## Try it: no key, no cost

Python 3.13. Recorded mode needs `pydantic` and nothing else at run time.

```
python -m venv .venv
.venv\Scripts\activate          (macOS or Linux: source .venv/bin/activate)
pip install -r requirements.txt

python -m trigger_trial                          replay a recorded run through the real pipeline
python -m trigger_trial --run gate0_tamper1_1    the same, on a map with one altered number
python -m trigger_trial --serve                  the demo page, with the engine behind it
```

`--serve` prints an address to open. The page also works without a server: open `demo/index.html` from disk or host the
`demo/` folder anywhere. A badge says which mode you are in.

| Badge | Where the numbers come from |
|---|---|
| Live Local Engine | Python computes them when you ask, for any shift in 0.1 km steps |
| Precomputed Snapshot | `demo/data.js`, written earlier by the same functions, in 1 km steps |

**What "recorded" means.** Only the model's answers are played back. The checks on those answers, the storm replay, the sealed
oracle and the repair rules all run again, and the result is compared with the recording.

## How it works

```
clauses + 3 maps ──> reader (Gemini) ──> rule set ──> replay on NOAA storm tracks ──> payouts
                                            ^                                            │
                                            │                                            v
                                   repair (Gemini) <── ids of storms that fail ── sealed oracle
```

1. **Reader.** One model call fills in a fixed schema: 19 boxes, 38 pressure levels, 8 conventions. Each rule carries a quote
   that code checks word for word against the clauses, and says whether the text settles the point or is silent.
2. **Replay.** Plain Python works out each storm's payout. No model is involved.
3. **Sealed oracle.** A separate process holds the issuer's payout table. It answers MATCH, or the ids of the storms that fail.
   It never says what was expected or by how much, and it locks after four checks.
4. **Repair.** A second model call may change one convention, chosen from a fixed list and backed by a quote. It cannot enter a number.
5. **Report.** MATCH applies to the tested storms only. Every level that no storm pins down is listed as NOT TESTED. If nothing
   matches, the run ends in ABSTAIN.

| File | Role |
|---|---|
| `trigger_trial/pipeline.py` | Connects reader, replay, oracle and repair |
| `trigger_trial/guard.py` | Locks the process that talks to the model out of `sealed/` |
| `trigger_trial/sealed_oracle.py` | The oracle process |
| `trigger_trial/replay.py`, `spec.py` | The payout engine, the rule schema and its checks |
| `trigger_trial/llm.py` | The single place that calls the model: pacing, retries, spending cap, request log |
| `trigger_trial/recorded.py`, `demo.py` | Recorded answers, the page's numbers and its local server |
| `evidence/` | Every request and answer of the 21 counted runs, plus outages and the smoke check |
| `eval/` | The Gate 0 runs, their scoring and the page export |

**When something goes wrong.** Calls that hit a rate limit or an overloaded server wait and retry. An answer from any other
model stops the run. An invalid answer gets one retry with the reason. A spending cap stops the run before it is passed. If
the page loses its engine, it falls back to the snapshot and says so.

## What we measured

From [GATE0_REPORT.md](GATE0_REPORT.md), under rules fixed beforehand in [PASS_RULES.md](PASS_RULES.md). Five runs per design is a small sample.

The report and the recorded runs name commit `0271b37` as the code that ran. Before publishing, the author line of the early commits was
changed, which gave them new ids. The same files are now at the tag `gate0-run`.

| Design | Exact runs | Wrong shown as confirmed | Cost at list price |
|---|---|---|---|
| Two readers, replay, oracle, repair | 5/5 | 0 | $3.76 |
| One prompt, no replay, no oracle | 0/5 | 0 | $1.26 |
| One reader, replay, oracle, repair (this is what ships) | 5/5 | 0 | $1.92 |

- **Dean 2007.** Box 17 pays at 926 mb and Dean's calculated pressure is 926.33 mb. Read literally the bond pays 61.579%;
  rounded to a whole millibar it pays 92.2%, which matches. The quoted clauses do not say which to use.
- **Luck.** 2 of 11 single changes match, so three random tries would find one 49% of the time.
- **What history cannot settle.** Six other readings give the same nine payouts. If Beryl 2024 had passed 8 km further north,
  the bond would have paid $45.00M under the matched reading and $46.75M with pressure rounded down.
- **Altered maps.** With a decisive level changed, every run abstained, and none of the 768 combinations of readings could have
  matched. With an untested level changed, the storms still match and that level is listed as NOT TESTED.

## Tests

```
python -m pytest
```

They run offline. They replay all 11 finished one-reader and tamper runs with the network switched off, rebuild the page data,
and re-score `evidence/` in memory against the published report. Use this test to re-score: running
`eval/score.py evidence/gate0` directly would overwrite `GATE0_REPORT.md` and drop its smoke-check disclosure.

## Live mode

This calls Gemini with your own key. A Gate 0 run of this design cost about $0.40 at list price.

1. Save the [prospectus](https://thedocs.worldbank.org/en/doc/2744f96ba4d88e82921b654480991fe4-0340022024/original/ft2024-XS2806459314.pdf)
   as `private/ft2024-XS2806459314.pdf`. It is not in this repository because the copyright is the issuer's.
2. `pip install -r requirements-prep.txt`, then `python tools/prep_inputs.py` to cut out the three maps.
3. Set `GEMINI_API_KEY`, then run `python -m trigger_trial --live`.

## Limits and disclosures

- The tamper runs were recorded with two readers. Here they are replayed with one, leaving out the second reader's answer. The
  one-reader design was not run live on an altered map.
- A match is not proof. It means the nine storms agree at whole percents.
- Of the nine reference payouts, Beryl 2024 and Melissa 2025 are published real payouts. The other seven are the issuer's
  modelled figures.
- HURDAT2 is not the contract's own reporting source. Its positions sit on a 0.1 degree grid, about 11 km per step, so rounding
  alone moves a point by up to about 5.6 km north-south. 56 tracks cross the covered area, 22 of those have a pressure
  reading there, and 18 can be fully scored.
- The issuer's data file and the Event Calculation Agent Agreement are not public and were not used.
- The builder had read earlier research that named a likely repair before writing this code. No prompt mentions it.
- The oracle is isolated by process under one user account, not by machine.
- The model is `gemini-helium`. The prospectus is public, so the model may remember parts of it.
- Built with Claude Code. Libraries: google-genai, pydantic, pytest, and pymupdf (AGPL), which is used for map preparation and
  never loaded by the app. Data: NOAA HURDAT2, public domain. The page's coastline is Natural Earth 1:10m, public domain,
  simplified to 87 points and used for orientation only. The lines behind the page are HURDAT2 tracks, thinned to about
  one position a day and used as decoration only. Typefaces in `demo/fonts/`: National Park, B612 and Source Sans 3, all under
  the SIL Open Font License, with their licence texts beside them. Clause excerpts are short quotations; copyright stays with the issuer.
