# Trigger Trial

**Live demo:** <https://trigger-trial.vercel.app> · **Run it yourself:** [three commands, no key, no cost](#try-it-no-key-no-cost)

Trigger Trial turns the payout clause of a catastrophe bond into code, replays recorded hurricanes through it, and asks a
sealed checker whether the payouts match the issuer's table. When they match, it says how little that proves: for Jamaica's
US$150 million 2024 bond, nine storms agree with the reading, and they test 5 of its 38 payout levels.

![The Coverage page: a map of Jamaica split into 19 numbered boxes. Five payout levels are marked as tested by a storm, the other 33 as NOT TESTED.](docs/coverage.webp)

**In one minute**

- **The problem.** These bonds pay by formula. If the wording leaves one rounding rule open, two careful readers can be millions of dollars apart.
- **What it does.** A model reads the contract. Plain code works out the payouts. A separate process that the model cannot see into says whether they match.
- **What it found.** For Hurricane Dean, rounding a third of a millibar moves the payout from $92.37M to $138.30M, and the quoted clauses do not say which is right.
- **What it refuses to do.** It does not guess. When nothing in the wording explains a mismatch, it ends in ABSTAIN. When a storm never tested a number, it says NOT TESTED.

**Contents:** [The problem](#the-problem) · [What it found](#what-it-found) · [Try it](#try-it-no-key-no-cost) · [How it works](#how-it-works) ·
[Keeping the model honest](#keeping-the-model-honest) · [When something goes wrong](#when-something-goes-wrong) · [What we measured](#what-we-measured) ·
[Check it yourself](#check-it-yourself) · [Live mode](#live-mode) · [Another contract](#using-it-on-another-contract) · [Questions](#questions-you-may-have) ·
[Limits](#limits-and-disclosures) · [Files](#files) · [License](#license)

## The problem

A **catastrophe bond** lets a country buy protection against a disaster. Investors put up the money. If a hurricane meets the
conditions in the contract, the country receives some or all of it, without anyone assessing damage on the ground. That is
called **parametric** cover: the payout depends on measurements, so it can be fast and hard to dispute, as long as everyone reads
the formula the same way.

Jamaica's 2024 bond draws 19 boxes around the island. Each box has two printed air pressures, in millibars (mb). A lower
pressure means a stronger storm.

| The storm's lowest pressure in a box | That box pays |
|---|---|
| Above Level One | Nothing |
| At Level One | 30% of the bond |
| Between the two levels | 30% to 100%, in a straight line |
| At or below Level Two | 100% |

The boxes are added up and capped at 100%. It looks simple, but the pressure where a storm crosses a box edge is
interpolated between two recorded positions, so it comes out as a number like 926.33. The box pays at 926. Does it pay?

That question matters to people who price, buy or audit this kind of cover. The usual check is to run past storms and see whether the
answers agree with the issuer's table. Trigger Trial runs that check, then reports what the agreement does **not** show.

## What it found

### 1. One silent clause is worth $45.9 million

![The Rule diff page: one of eight rules changed, calculated pressure precision, from unrounded to nearest mb. Dean 2007 now pays $138.30M.](docs/rule-diff.webp)

Read literally, the clauses give eight of the nine payouts in the issuer's table. Dean 2007 is the odd one out. Here is the
whole calculation. A box between its levels pays 30% + 70% × (Level One − pressure) ÷ (Level One − Level Two).

| Dean 2007 | Read literally | Pressure rounded to a whole mb |
|---|---|---|
| Box 17, levels 926 and 900 | 926.33 mb is above 926: **0%** | 926 mb is at Level One: **30%** |
| Box 18, levels 950 and 900 | 927.44 mb: **61.579%** | 927 mb: **62.2%** |
| Payout rate | **61.579%** | **92.2%** |
| Payout on $150M | **$92.37M** | **$138.30M** |
| Sealed checker | MISMATCH | MATCH |

The rounded version matches the issuer's table. The quoted clauses say how to round the final payout rate, but not the
pressure, so the repair is recorded as "silent": it fits the table, and the wording does not prove it.

### 2. An altered contract is caught where a storm tests it, and flagged where none does

![The Tamper test page: two maps side by side. On the left Box 13 was changed from 969 to 939, on the right Box 4 from 932 to 922.](docs/tamper-test.webp)

One printed number was changed on the map before the model saw it.

| Change | What happens |
|---|---|
| Box 13, Level One, 969 to 939 mb. Gilbert 1988 depends on it | Every run ends in **ABSTAIN / CANNOT BE CONFIRMED**. None of the 768 combinations of readings could have matched |
| Box 4, Level One, 932 to 922 mb. No storm depends on it | The storms still match, and the report lists that level as **NOT TESTED** |

The second row is the reason for the coverage map. A tool that printed only "match" would have hidden the altered number.

### 3. History leaves other readings open

![The Track shift page: Beryl 2024 moved 8 km north pays $45.00M under the matched reading and $46.75M if pressure is rounded down.](docs/track-shift.webp)

Six other readings give the same nine payouts, so past storms cannot tell them apart. A future storm could. If Beryl 2024 had
passed 8 km further north, the bond would have paid $45.00M under the matched reading and $46.75M with pressure rounded down.
As recorded, Beryl pays nothing.

## Try it: no key, no cost

Python 3.13. Recorded mode needs `pydantic` and nothing else at run time.

```
git clone https://github.com/AlnovVoldigod/trigger-trial
cd trigger-trial
python -m venv .venv
.venv\Scripts\activate          (macOS or Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

```
python -m trigger_trial                          replay a recorded run through the real pipeline
python -m trigger_trial --run gate0_tamper1_1    the same, on a map with one altered number
python -m trigger_trial --serve                  the demo page, with the engine behind it
```

The first command prints this:

```
Recorded run gate0_baseline_b_1: the model's answers are played back, everything else runs now.

Reader: 19 boxes and 11 rules read, 2 of them left open by the text.
Replay. Sealed oracle: MISMATCH on Dean 2007.
Repair 1: calculated_pressure_precision = nearest_mb, basis silent. Sealed oracle: MATCH.

MATCH (tested storms only)
The storms test 5 of 38 printed levels. The other 33 are NOT TESTED.
Readings these storms cannot tell apart from this one: crossing_distance = plain_degrees, [...]

Same result as the recording, in 3.1 s.
```

The second ends in `ABSTAIN / CANNOT BE CONFIRMED`, with the reason `repair found no alternative the wording supports`.

**What "recorded" means.** Only the model's answers are played back. The checks on those answers, the storm replay, the sealed
oracle and the repair rules all run again, and the result is compared with the recording.

### The demo page

`--serve` prints an address to open. The page also works without a server: open `demo/index.html` from disk or host the
`demo/` folder anywhere, as the live demo does. A badge says which mode you are in.

| Badge | Where the numbers come from |
|---|---|
| Live Local Engine | Python computes them when you ask, for any shift in 0.1 km steps. "Run it now" replays a recorded run |
| Precomputed Snapshot | `demo/data.js`, written earlier by the same functions, in 1 km steps. The live demo uses this |

| View | Try this |
|---|---|
| [Coverage](https://trigger-trial.vercel.app/#map) | Click a box on the map to see its two levels and which storm tests them |
| [Rule diff](https://trigger-trial.vercel.app/#repair) | Switch between "First reading" and "After repair"; click a rule to read its clause |
| [Tamper test](https://trigger-trial.vercel.app/#tamper) | "Walk through it" shows the change, the search and the verdict |
| [Track shift](https://trigger-trial.vercel.app/#shift) | Drag the slider, or click the chart, to move a storm north or south |

## How it works

![Four steps. The model reads the contract into rules. Code replays the storms. A sealed checker compares the payouts and names the storms that fail. The model may repair one rule, and the storms run again. The audit ends in MATCH or ABSTAIN.](docs/how-it-works.webp)

1. **Reader.** One model call takes the clauses and three maps and fills in a fixed schema: 19 boxes, 38 pressure levels, 8 conventions.
   Each rule carries a quote that code checks word for word against the clauses, and says whether the text settles the point or is silent.
2. **Replay.** Plain Python works out each storm's payout from NOAA's hurricane tracks. No model is involved.
3. **Sealed oracle.** A separate process holds the issuer's payout table. It answers MATCH, or the ids of the storms that fail.
   It never says what was expected or by how much, and it locks after four checks.
4. **Repair.** A second model call may change one convention, chosen from a fixed list and backed by a quote. It cannot enter a number.
   A change is kept if it fixes a storm and breaks none. Otherwise it is undone.
5. **Report.** MATCH applies to the tested storms only. Every level that no storm pins down is listed as NOT TESTED.

| Final status | Meaning |
|---|---|
| `MATCH (tested storms only)` | All nine payouts agree at whole percents. It does not confirm the untested levels |
| `ABSTAIN / CANNOT BE CONFIRMED` | No supported reading matched, or an answer failed its checks twice. The reason is kept |
| `UNCONFIRMED (No sealed reference table)` | There was nothing to compare with, so nothing is claimed |

**Why a model and code together?** Reading a map and a legal clause is what the model is good at. Arithmetic and judging its own
work are not left to it. In our test a single prompt read all 38 levels correctly and still got Dean wrong in
five runs out of five. To its credit, it said each time that it could not confirm its answer.

## Keeping the model honest

These limits are in code. None of them depends on asking the model to behave.

| Risk | What stops it |
|---|---|
| The model sees the answers | `guard.py` blocks the process that talks to the model from opening `sealed/` or starting any program except the oracle |
| The oracle leaks the answers | It replies with a verdict and storm ids, never a value, a direction or an error detail. It gets no API key |
| The model keeps guessing until something fits | Four checks for each run, then the oracle locks. A run id works once |
| The model invents support in the text | Every quote is matched word for word against the clauses |
| The model types in the number it needs | A repair can pick from listed options. There is no field for a number |
| The model uses outside help | Requests carry no tools, no search and no code execution |
| A prompt gives a hint | No prompt names a storm, a payout or the expected reading, and a test checks this |
| Another model answers | The model's name is checked on every answer. A different one stops the run |

The guard stops this project's own code from reading the answers by mistake or by design. It is not a sandbox against hostile
code, and the oracle is isolated by process under one user account, not by machine.

## When something goes wrong

| Problem | What happens |
|---|---|
| Rate limit or overloaded server | The call waits and retries, up to 8 attempts with growing pauses |
| The outage goes on during the measured runs | The run is voided, kept and listed, then repeated under a new id |
| Invalid answer, bad quote or cut-off output | One retry that includes the reason. A second failure ends in ABSTAIN |
| Spending gets close to the cap | The run stops before the cap is passed |
| The oracle gets a malformed request | It answers BAD_REQUEST, and the attempt still counts |
| The page loses its engine | It falls back to the snapshot and says so in the badge |
| The port is taken | The server says so and asks for another one |

## What we measured

From [GATE0_REPORT.md](GATE0_REPORT.md), under rules fixed beforehand in [PASS_RULES.md](PASS_RULES.md). Five runs per design is a small sample.

| Design | Exact runs | Wrong shown as confirmed | Cost of five runs at list price |
|---|---|---|---|
| Two readers, replay, oracle, repair | 5/5 | 0 | $3.76 |
| One prompt, no replay, no oracle | 0/5 | 0 | $1.26 |
| One reader, replay, oracle, repair (this is what ships) | 5/5 | 0 | $1.92 |

An exact run has all 38 levels and all nine payouts right. The second reader added cost and no accuracy here, so it was dropped.
Six more runs used altered maps: all three with a decisive change abstained, and all three with an untested change listed it as NOT TESTED.

**Luck.** 2 of 11 single changes match, so three random tries would find one 49% of the time. A match alone is weak evidence
of reasoning, which is why the report shows the basis in the text and the readings left open.

The report and the recorded runs name commit `0271b37` as the code that ran. Before publishing, the author line of the early
commits was changed, which gave them new ids. The same files are now at the tag `gate0-run`.

## Check it yourself

```
python -m pytest
```

The 64 tests run offline. They replay all 11 finished one-reader and tamper runs with the network switched off, try to break into
`sealed/`, rebuild the page data, and re-score `evidence/` in memory against the published report. Use this test to re-score: running
`eval/score.py evidence/gate0` directly would overwrite `GATE0_REPORT.md` and drop its smoke-check disclosure.

| To check | Look at |
|---|---|
| What the model was asked and what it answered | `evidence/`: every request and answer of the 21 counted runs, the outages and the smoke check |
| That the pass rules came before the results | [PASS_RULES.md](PASS_RULES.md) and the commits up to the tag `gate0-run` |
| The contract text the model saw | [contracts/jamaica_2024/clauses.md](contracts/jamaica_2024/clauses.md), with page numbers and a link to the source |
| The payout arithmetic | [trigger_trial/replay.py](trigger_trial/replay.py) |

## Live mode

This calls Gemini with your own key. A Gate 0 run of this design cost about $0.40 at list price.

1. Save the [prospectus](https://thedocs.worldbank.org/en/doc/2744f96ba4d88e82921b654480991fe4-0340022024/original/ft2024-XS2806459314.pdf)
   as `private/ft2024-XS2806459314.pdf`. It is not in this repository because the copyright is the issuer's.
2. `pip install -r requirements-prep.txt`, then `python tools/prep_inputs.py` to cut out the three maps.
3. Set `GEMINI_API_KEY`, then run `python -m trigger_trial --live`.

## Using it on another contract

This version has been run on one real contract. What carries over and what does not:

| Part | For another bond |
|---|---|
| Guard, oracle, repair loop, coverage report, model client | Unchanged |
| Clauses, maps, storm list, sealed payout table | New inputs, one folder each in `contracts/`, `private/` and `sealed/` |
| Rule schema and replay (`spec.py`, `replay.py`) | Reusable for boxes with two pressure levels. A trigger built on wind speed, rainfall or earthquakes needs a new schema and engine |
| `--live` | Points at the Jamaica contract today |

If the issuer publishes no payout table, the pipeline still runs and ends in `UNCONFIRMED`.

## Questions you may have

**The answers are in `sealed/`, in this repository. How is that sealed?** They are public here so that you can check the scoring.
What matters is that the process that talks to the model cannot open them while it runs. The tests try to get in by several routes.

**Could the model remember the answer from training?** It could remember parts of the prospectus, which is public. We cannot
rule that out. The altered maps are one check: in all six runs the model reported the changed
number, not the printed one.

**Is $138.30M the right payout for Dean?** It matches the issuer's modelled figure at whole percents. Dean struck in 2007, before
this bond existed, so nobody was paid. The wording quoted here does not settle the rounding.

**Is this legal or investment advice?** No. It shows where a contract's wording leaves a number open. What the wording means is for the parties and their lawyers.

## Limits and disclosures

- A match is not proof. It means the nine storms agree at whole percents.
- Of the nine reference payouts, Beryl 2024 and Melissa 2025 are published real payouts. The other seven are the issuer's
  modelled figures.
- The tamper runs were recorded with two readers. Here they are replayed with one, leaving out the second reader's answer. The
  one-reader design was not run live on an altered map.
- HURDAT2 is not the contract's own reporting source. Its positions sit on a 0.1 degree grid, about 11 km per step, so rounding
  alone moves a point by up to about 5.6 km north-south. The file holds 1,988 tracks. 56 cross the covered area, 22 of those have a
  pressure reading there, and 18 can be fully scored.
- The issuer's data file and the Event Calculation Agent Agreement are not public and were not used. The agreement may settle the rounding.
- The builder had read earlier research that named a likely repair before writing this code. No prompt mentions it.
- The model is `gemini-helium`. Every reader is the same model, so shared mistakes are possible.
- Built with Claude Code.

| Used | For | Terms |
|---|---|---|
| google-genai, pydantic, pytest | Model client, schema checks, tests | Installed from PyPI, not included here |
| pymupdf | Cutting the maps out of the prospectus. The app never loads it | AGPL, installed separately |
| NOAA HURDAT2 | Storm tracks; also the lines behind the page, thinned to about one position a day, as decoration | Public domain |
| Natural Earth 1:10m | The page's coastline, simplified to 87 points, for orientation | Public domain |
| National Park, B612, Source Sans 3 | Typefaces in `demo/fonts/`, with their licence texts | SIL Open Font License |

## Files

| Path | Role |
|---|---|
| `trigger_trial/pipeline.py` | Connects reader, replay, oracle and repair |
| `trigger_trial/reader.py`, `repair.py` | The two model roles and their prompts |
| `trigger_trial/guard.py` | Locks the process that talks to the model out of `sealed/` |
| `trigger_trial/sealed_oracle.py` | The oracle process |
| `trigger_trial/replay.py`, `spec.py` | The payout engine, the rule schema and its checks |
| `trigger_trial/llm.py` | The single place that calls the model: pacing, retries, spending cap, request log |
| `trigger_trial/recorded.py`, `demo.py` | Recorded answers, the page's numbers and its local server |
| `contracts/`, `data/` | Clause excerpts, storm lists and the NOAA track file |
| `sealed/` | The issuer's payouts and the level key, for the oracle and the scoring |
| `demo/` | The page: plain HTML, CSS and JavaScript, with no build step and no outside requests |
| `evidence/` | Every request and answer of the 21 counted runs, plus outages and the smoke check |
| `eval/`, `tools/`, `tests/` | The Gate 0 runs, their scoring and the page export; input preparation; tests |
| `docs/` | The screenshots on this page, taken from the demo with the local engine running |

## License

The code is under the [MIT License](LICENSE). It does not cover the third-party items in the table above, or the clause
excerpts and their quotations in `contracts/`, `evidence/` and `demo/data.js`, whose copyright stays with the issuer.
