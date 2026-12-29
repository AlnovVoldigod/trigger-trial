# Trigger Trial: locked rules

Solo entry for the Zyrelyx Global AI Hackathon (deadline 31 Dec 2026, 22:15 WIB).

**Current phase: MVP.** Gate 0 ended in GO (tag `gate0-go`). What ships is one reader, replay, sealed oracle and repair.
Prompts, schema, scoring, `PASS_RULES.md` and `GATE0_REPORT.md` stay frozen. Never fake, massage or cherry-pick a number.
After changing the engine or `evidence/`, run `python eval/export_demo.py`; the page computes no payout of its own.

## Non-negotiable

1. **Fresh code, measured numbers.** All core code, prompts and assets are written in this repo.
   Never copy a number from prior research notes into code or a report. Every reported metric
   comes from running the code here, and `eval/score.py` must be able to rebuild it from `traces/` (public copy: `evidence/`).
2. **Copyright and confidentiality.** Never commit a prospectus PDF, a figure cropped from one, or
   any AIR/vendor data file. They live in `private/` (git-ignored). Commit only short, necessary
   clause excerpts with page numbers and a link. Storm tracks are public NOAA HURDAT2.
3. **Privilege separation, enforced in code.** Reader and repair agents have no filesystem, env,
   prompt or tool access to `sealed/`. Model calls carry no tools. The process that builds prompts
   runs under `trigger_trial/guard.py`. Only the `sealed_oracle` process reads the reference
   outcomes, and only `eval/score.py` reads the threshold key, after all runs end.
   Never replace this with a prompt instruction. Never print a sealed value to a trace or a prompt.
4. **No hints.** Prompts must not name a storm, a payout, or the reading we expect to be right.
5. **Honest claims.** Never write "first" or "only" about this project. MATCH means the tested storms
   agree; it never means every threshold is confirmed. Say which reference outcomes are real payouts
   and which are the issuer's modelled figures.
6. **Never guess.** Retries exhausted without a match means `ABSTAIN / CANNOT BE CONFIRMED` with the
   failure trace. No reference table means `UNCONFIRMED (No sealed reference table)`.

## Always disclose

- Third-party libraries, datasets and AI coding tools used.
- HURDAT2 is not the contract's own reporting source.
- HURDAT2 positions are on a 0.1 degree grid: about 11 km per step, so rounding alone moves a point
  by up to about 5.6 km north-south.
- How many tracks cross the covered area, and how many of those have pressure readings there.
  Use the count printed by `trigger_trial/replay.py`, not a remembered one.
- The builder had seen prior research that named a likely repair before writing this code.

## Scope lock: do not build

User accounts, pricing engines, catastrophe risk models, blockchain, unrelated contract types,
adversarial debating agents.
