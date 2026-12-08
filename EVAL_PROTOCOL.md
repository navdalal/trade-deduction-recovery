# Evaluation protocol

**Written and committed 2026-12-07, before any data or results existed.** Any later change is added as a dated note at
the bottom; the original text and any results produced under it stay.

## 1. The question
Within the team's real capacity, does ranking deductions by **expected recovery $** (model probability × amount)
capture more invalid deduction dollars than how the team works today?

## 2. Data split (by time; no shuffling)
- 15 months of synthetic deductions. The last 2 weeks are held back from landing for the live demo.
- **Train:** claims dated in months 1–9. Labels come from `ar_history` outcomes, which are deliberately imperfect, as
  real outcomes are: some invalid claims were never disputed, and some valid ones were wrongly disputed.
- **Held-out test:** claims dated in months 10–12. The truth is the generator's answer key (`is_invalid`), never used
  in training.
- **Live:** months 13–15 are scored for the worklist and not used in this evaluation.

## 3. Timing rule (no hindsight)
Features may use only what was known on the claim date: the invoice (shipped on or before the claim date), the promotion
agreement and price list in force then, POD only if delivered on or before the claim date, and account history from
outcomes resolved at least 30 days before the claim date. Not allowed: the claim's own outcome, its resolution notes, or
any answer-key field.

## 4. Policies compared (same capacity for all)
Capacity **K = 35 disputes per week** [ASSUMPTION: 4 analysts, about half their time on in-depth disputes at ~2 h each].
- **Baseline (today):** claims ≥ $500, largest amount first, top K per week.
- **Rules only:** rank by validation-flag severity × amount, top K per week.
- **Model:** rank by p_invalid × amount, top K per week.

## 5. Measures
- **Primary:** invalid $ captured in the held-out weeks = the sum of amounts of selected claims where `is_invalid = true`.
  Reported as $ and as % of all invalid $ in those weeks, per policy.
- **Uplift:** (model − baseline) ÷ baseline, and (model − rules) ÷ rules.
- **Uncertainty:** bootstrap over the 13 held-out weeks (1,000 resamples, seed 42), reporting the 95% interval for each uplift.
- **Secondary:** precision@K per week, PR-AUC, Brier score, and capture by deduction type.
- **Translation to recovery rate:** captured invalid $ × an assumed 85% dispute win rate (an assumption), the same for every
  policy. Any recovery figure built on this is labelled **simulated**.

## 6. When we make no claim
- If model vs baseline uplift is under **10%**, or its 95% interval includes 0: no uplift claim.
- If model vs rules-only has a 95% interval that includes 0: say the model adds no proven value over rules, and claim only
  what the rules achieve.
- If the model does not beat the baseline: say so in the README; do not swap in a different benefit.
- All results are on synthetic data: they show the mechanism works, not the real-world size. The real size is measured in
  the pilot.

## 7. GenAI dispute drafts
- Drafted for the top **N = 50** claims per run by expected recovery $, at temperature 0, with the prompt version stored on every row.
- **Judges** (MLflow GenAI `Guidelines`, judge model from the GPT family; the drafting model is Claude):
  1. *grounded*: every statement is supported by the facts given;
  2. *no_invented_data*: no amount, date, document or person that is not in the facts;
  3. *correct_reason*: the dispute reason matches the validation flags;
  4. *actionable*: it states a clear dispute ask and the evidence to attach.
- **Code check:** every amount and ID in the draft appears in the facts; failures are flagged for human review.
- **Pass:** a draft passes when all 4 judges pass. Target: ≥ 90% of drafts pass, and 100% pass the code check.
- **One iteration:** prompt changes only. Before and after numbers are recorded in BUILD_LOG.md. Judge wording is frozen as of
  this date; if a judge is wrong, I record why instead of changing it to raise the pass rate.

## 8. Genie
12 benchmark questions with trusted SQL answers. A match means the same values (numbers within 0.01). Target ≥ 10 of 12;
all results are reported, including misses.

## 9. Governance
Pass: the same query returns different rows and masked values per persona, and a non-admin service principal can read
only what it is granted.

## Change log
- **2026-12-07 (after the first held-out result, before this analysis was run):** at K = 35 the rules flag only ~40 claims a
  week, so rules-only and model select almost the same claims (model vs rules −0.6%, 95% CI −1.1% to 0.0%: no claim).
  Added an **exploratory** sensitivity check at K = 10 and K = 20 per week, using the same split, truth and bootstrap. It is
  reported separately and never replaces the K = 35 headline. The original K = 35 results stay as they are.
- **2026-12-07 (before any Genie result):** the benchmark grew from 12 to 15 questions (all 15 proposed questions were
  accepted). Target: ≥ 12 of 15 (80%). Time words are defined against the latest data month, not the calendar: "last 12
  months" = the 12 claim months ending with the latest month in the data; "last quarter" = the last complete calendar quarter
  before it; "this quarter" = the quarter containing it; "next 10 days" = `days_left` between 0 and 10.
- **2026-12-07 (after Genie run 1 = 11/15, before run 2):** three misses were defects in my trusted answers, not in
  Genie: #10 and #14 returned more rows or columns than the question asks (corrected to the single top finding, and to the $
  only), and #13 did not say how many accounts (reworded to "Which 5 accounts…", matching #3). One miss was Genie's own: it
  filtered `'PORTAL A'` while the data stores `'A'`, so I added an instruction about portal values. Run 1 stays in the
  evidence as it was; run 2 is reported next to it.
