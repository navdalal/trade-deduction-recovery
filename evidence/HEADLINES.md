# Headline figures

The only numbers the README and the deck may use. Each one comes from the final run (week 2026-11-23 landed; no data has
landed since) or from the stated value-case assumptions. All data is synthetic, for a fictional company.

## Answer up front (deck slide 2, README top)
| # | Exact wording | Share of / scope | Type | Evidence |
|---|---|---|---|---|
| H7 | ≈ $0.85M a year: +$0.44M more recovered (recovery 28% → 65%) plus ≈ $0.40M of analyst capacity | $1.2M a year of invalid deductions at a $300M company (5% of sales deducted, 8% of that invalid); 13,600 claims × ~$97 handling, −30% | **Assumption** (value case in USE_CASE.md section 6). 28% is measured on the synthetic 12-month history; the 65% target is below the simulated capture in H2, so it is conservative | USE_CASE.md, 03 |
| H1 | $431K of deductions our rules flag as disputable were cleared without anyone reviewing them in the last 12 months | Flagged disputable $ in claim months Dec 2025 – Nov 2026 whose AR outcome is "cleared without review" | **Measured** on synthetic data | 04 (Genie Q5), app overview |
| H2 | With the same 35 disputes a week, the ranked worklist captured ~95% of invalid dollars in held-out months, against 34.8% for today's "largest first" rule (+173%, 95% CI 117–282%, the pre-registered model-vs-today comparison). The rules ranking we ship captured 95.6% | Invalid $ (answer key) in claim months Jun–Aug 2026, 14 calendar weeks, capacity 35 per week | **Simulated** (back-test on synthetic held-out data, protocol fixed before results) | 03 |
| H4 | 127 of 128 portal files reconciled to their control totals; the one short file was caught automatically | All Portal A and B weekly files landed, Sep 2025 – Nov 2026 | **Measured** | 01 |

## Why you can trust it (deck slide 9)
| # | Exact wording | Share of / scope | Type | Evidence |
|---|---|---|---|---|
| H5 | Genie gave the same answer as trusted SQL on 15 of 15 business questions (11 of 15 on the first run) | 15 benchmark questions agreed before testing; run 2 after a dated fix of 3 trusted answers and 1 instruction | **Measured** | 04 |
| H6 | AI-drafted disputes: 100% actionable and 98% passed a check that every $ amount and ID traces to the facts; strict grounding is 14%, and the judge was right on only 1 of 10 failures we reviewed | 50 v3 drafts in the final run, judged by a GPT-family model (the drafter is Claude); calibration on 10 failures from the first v3 batch | **Measured** | 03 |

## Supporting figures (allowed, not headlines)
| Exact wording | Type | Evidence |
|---|---|---|
| $13.4M deducted in the last 12 months; $1.10M (8.3%) flagged as disputable (window ends at the last full month of data; the app tile counts up to today, so it shows more) | Measured | 04 (Genie Q1) |
| Rules flag ~98% of each planted invalid pattern and 0 of the valid claims; misses are claims with no invoice reference | Measured against the answer key | 01 |
| The model did not beat the rules: −0.6% at 35 a week (95% CI −1.1% to 0.0%), so priority = rules × $ and the model shows confidence | Simulated | 03 |
| A non-admin service principal as Sales East saw only East claims, with every price masked | Measured | 02 |

Do not quote: any number not in this file, a recovery % from the pilot (not yet run), or real-world benchmark figures as our results.
