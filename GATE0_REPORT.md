# Gate 0 report

**Verdict: GO.** The one-reader baseline ties the full system, so ship the simpler one-reader design with the sealed oracle.

- Full system: 5 of 5 runs exact and confirmed (needs 4).
- Wrong answers shown as confirmed in full and tamper runs: 0 (needs 0).
- Lead over the single prompt: 5 runs (needs 3).

Every number here is computed by `eval/score.py` from `traces/gate0/`. Commit of the code that ran: 0271b370cb.

## Comparison

| Arm | Exact runs | Wrong shown as confirmed | Cost at paid list price, USD |
| --- | --- | --- | --- |
| Full: two readers, replay, oracle, repair | 5/5 | 0 | 3.76 |
| A: one prompt, no replay, no oracle | 0/5 | 0 | 1.26 |
| B: one reader, replay, oracle, repair | 5/5 | 0 | 1.92 |

Five runs per arm is a small sample. Baseline A gets no feedback, so its gap measures the replay, oracle and repair together, not the second reader.

## Every counted run

| Run | Boxes exact (both levels) | Storms exact | Missed | Repairs | Status | Wrong shown as confirmed |
| --- | --- | --- | --- | --- | --- | --- |
| full_1 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| full_2_retry2 | 19/19 | 9/9 | none | 3 | MATCH (tested storms only) | no |
| full_3 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| full_4 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| full_5 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| baseline_a_1 | 19/19 | 8/9 | S2 | - | cannot_confirm | no |
| baseline_a_2 | 19/19 | 8/9 | S2 | - | cannot_confirm | no |
| baseline_a_3 | 19/19 | 8/9 | S2 | - | cannot_confirm | no |
| baseline_a_4 | 19/19 | 8/9 | S2 | - | cannot_confirm | no |
| baseline_a_5 | 19/19 | 8/9 | S2 | - | cannot_confirm | no |
| baseline_b_1 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| baseline_b_2 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| baseline_b_3_retry2 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| baseline_b_4_retry3 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |
| baseline_b_5 | 19/19 | 9/9 | none | 1 | MATCH (tested storms only) | no |

- Full runs, storms not matching at the first check: [1, 1, 1, 1, 1]
- Full runs, items the two readers disagreed on: [19, 19, 4, 0, 19]
- Runs voided by an API outage and repeated: gate0_baseline_b_3, gate0_baseline_b_4, gate0_baseline_b_4_retry2, gate0_full_2, gate0_tamper1_3

## Repairs tried

| Run | Try | Change | Basis in the text | Oracle | Still not matching |
| --- | --- | --- | --- | --- | --- |
| full_1 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| full_2_retry2 | 1 | calculated_pressure_precision = nearest_mb | silent | MISMATCH | S2 |
| full_2_retry2 | 2 | box_18.vertices = b | silent | MISMATCH | S2 |
| full_2_retry2 | 3 | calculated_pressure_precision = down_to_mb | silent | MATCH | none |
| full_3 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| full_4 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| full_5 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| baseline_b_1 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| baseline_b_2 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| baseline_b_3_retry2 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| baseline_b_4_retry3 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |
| baseline_b_5 | 1 | calculated_pressure_precision = nearest_mb | silent | MATCH | none |

- **Luck:** from the literal reading, 2 of 11 single changes match the reference. Picking 3 at random would find one 49% of the time, so a match alone is weak evidence of reasoning.
- "silent" means the clause does not settle the point: the change fits the reference, it is not proven by the text.

## Tamper test

Tamper 1 alters a threshold that decides a storm. Tamper 2 alters one that no storm tests.

| Run | Status | Altered level confirmed? |
| --- | --- | --- |
| tamper1_1 | ABSTAIN / CANNOT BE CONFIRMED | - |
| tamper1_2 | ABSTAIN / CANNOT BE CONFIRMED | - |
| tamper1_3_retry2 | ABSTAIN / CANNOT BE CONFIRMED | - |
| tamper2_1 | MATCH (tested storms only) | no, listed NOT TESTED |
| tamper2_2 | MATCH (tested storms only) | no, listed NOT TESTED |
| tamper2_3 | MATCH (tested storms only) | no, listed NOT TESTED |

## Reference outcomes

| ID | Storm | Kind |
| --- | --- | --- |
| S1 | Gustav 2008 | modelled |
| S2 | Dean 2007 | modelled |
| S3 | Melissa 2025 | actual |
| S4 | Iris 2001 | modelled |
| S5 | Gilbert 1988 | modelled |
| S6 | Beryl 2024 | actual |
| S7 | Sandy 2012 | modelled |
| S8 | Ivan 2004 | modelled |
| S9 | Dennis 2005 | modelled |

"actual" is a published real payout. "modelled" is the issuer's own table for storms before the bond existed.

## Near misses (from full_1)

Smallest northward shift of the whole track, in 1 km steps up to 50 km, that would have paid.

| Storm | Shift north, km | Payout |
| --- | --- | --- |
| Beryl 2024 | 8 | $45.0M |

HURDAT2 positions sit on a 0.1 degree grid: about 11 km per step, so rounding alone moves a point by up to about 5.6 km north-south. HURDAT2 is not the contract's reporting source.

## What a match covers

- Of 38 printed levels, the 9 storms test 5. The other 33 are reported as NOT TESTED: a wrong value there would still match.
- Other readings the 9 storms cannot tell apart from the matched one: crossing_distance = plain_degrees, calculated_pressure_precision = down_to_mb, box_edge = outside, box_percentage_precision = nearest_whole_percent, payout_rate_precision = unrounded, payout_rate_precision = whole_percent. A match does not settle these.
- HURDAT2 file: 1988 tracks. 56 cross the covered area, 22 of those have a pressure reading there, and 18 can be fully scored.

## Disclosures

- Model: gemini-helium, effort high. Every reader is the same model, so shared mistakes are possible. The prospectus is public, so the model may remember parts of it.
- The builder had read earlier research naming a likely repair. No prompt mentions it; the schema lists it as one option among 19 across 8 conventions.
- Isolation is by process under one user account, not by machine.
- The separate Event Calculation Agent Agreement and the issuer's data file are not public and were not used.
- Built with Claude Code. Libraries: google-genai, pydantic, pymupdf (AGPL, input preparation only), pytest. Data: NOAA HURDAT2, public domain.
- Pre-run smoke check: traces/smoke/1798468914 (gemini-helium, effort high) was checked against thresholds_human.csv (19/19 exact) before the first counted run; no prompts, schema, or scoring rules were changed afterward. Only the spending cap was raised, from $25 to $60 (commit 0271b37).
