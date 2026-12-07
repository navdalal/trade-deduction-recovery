# Evidence 04: Lakebase operations, Genie, the app and the orchestrated run

Generated 2026-12-07 13:40 UTC by tools/generate_evidence.py from the live workspace.

**What this proves:** analysts' edits live in Lakebase and survive refreshes, Genie answers match trusted SQL, the app serves every screen per persona, and one job runs every stage when a file lands.

## 1. Lakebase case queue (Postgres, read live)
| status | cases | disputable_usd |
|---|---|---|
| DISPUTED | 1 | 3263 |
| IN_REVIEW | 1 | 2748 |
| NEW | 358 | 183548 |

### Human edits survive every refresh (case edited, then the sync job ran again)
| deduction_key | status | owner | notes | refreshed_after_edit |
|---|---|---|---|---|
| B|CLM-10016124 | DISPUTED | grocery desk analyst | Disputed via portal with invoice and POD | True |
| B|CLM-10016911 | IN_REVIEW | club desk | Pulled TPM export to confirm no promotio | True |
| deduction_key | source | field | old_value | new_value |
|---|---|---|---|---|
| B|CLM-10016911 | sync | status | None | NEW |
| B|CLM-10016124 | sync | status | None | NEW |
| B|CLM-10016124 | app | status | NEW | DISPUTED |
| B|CLM-10016124 | app | owner | None | grocery desk analyst |
| B|CLM-10016124 | app | notes | None | Disputed via portal with invoice and POD |
| B|CLM-10016911 | app | status | NEW | IN_REVIEW |
| B|CLM-10016911 | app | owner | None | club desk |
| B|CLM-10016911 | app | notes | None | Pulled TPM export to confirm no promotio |

## 2. Genie benchmarks through the Conversation API (run 1: 11/15, run 2: 15/15)
| question | run 1 | run 2 | Genie run 2 result (first rows) |
|---|---|---|---|
| How much did retailers deduct in the last 12 months, and how much of it was | match | match | [["13376736.87", "1104753.70"]] |
| What share of last quarter's deductions was flagged as disputable, by deduc | match | match | [["SHORTAGE", "473430.81999999995", "49934.29", "10.547325583915303"], |
| Which 5 accounts have the most disputable deduction dollars? | match | match | [["Hollowell Club", "71902.89999999997"], ["Oakhaven Market", "57695.0 |
| How much did we recover from deductions each month over the last 6 months? | match | match | [["2026-06-01T00:00:00.000Z", "31956.77"], ["2026-07-01T00:00:00.000Z" |
| How much flagged money was cleared without anyone reviewing it in the last  | match | match | [["431173.54"]] |
| What is the monthly trend of total deductions? | match | match | [["2025-09-01T00:00:00.000Z", "272", "195552.51"], ["2025-10-01T00:00: |
| How many open claims expire in the next 10 days, and what are they worth? | match | match | [["60", "35898.01"]] |
| What are the top 10 open claims to dispute, with account and reason? | match | match | [["B|CLM-10016124", "CLM-10016124", "Valebrook Club", "PROMO", "2026-0 |
| How many cases are in each status in the dispute queue? | match | match | [["NEW", "261"], ["DISPUTED", "1"]] |
| Which validation finding accounts for the most disputable dollars among ope | MISS: 1 rows vs 6 expected | match | [["outside promo window", "49662.5"]] |
| What is the average time to resolve reviewed deductions, by channel? | match | match | [["Club", "44.0"], ["Distributor", "43.8"], ["Grocery", "44.6"]] |
| Which portal files did not reconcile to their manifest? | match | match | [["remit_2026-01-19.csv", "A", "2026-01-19", "208", "205", "197", "0", |
| Which accounts have the most duplicate claims? | MISS: 1 rows vs 5 expected | match | [["Coldmere Distributor", "23"], ["Oakhaven Market", "20"], ["Fernvale |
| How much money is currently in dispute? | MISS: no Genie row matches ['1', '3262.5'] | match | [["3262.5"]] |
| Compare Portal A and Portal B disputable amounts this quarter. | MISS: no Genie row matches ['A', '71359.549999 | match | [["A", "71359.55"], ["B", "47318.64"]] |
Between runs (EVAL_PROTOCOL change log): 3 trusted answers corrected to ask exactly what the question asks, 1 instruction added (portal values).

## 3. App (runs as the signed-in user)
| route | HTTP status | bytes |
|---|---|---|
| /health | 200 | 11 |
| / | 200 | 2802 |
| /worklist | 200 | 21989 |
| /worklist?expiring=1 | 200 | 13329 |
| /case/B%7CCLM-10016124 | 200 | 3787 |
| /genie?q=How%20many%20cases%20are%20in%20each%20status%20in%20the%20dispute%20queue%3F | 200 | 3173 |

### Same screens, two personas
| persona | worklist cases | masked $ values | overview: deducted last 12 months |
|---|---|---|---|
| SALES_EAST | 100 | 94 | $4,434,185 |
| DIRECTOR_CFS | 100 | 0 | $14,042,373 |

## 4. Orchestration: one job runs every stage when a week of files lands
The job also has a file-arrival trigger on landing/manifests/ (the production design). In this demo workspace it never fired, including for a fresh test job on a new folder, so job svf-release-holdback-week lands a week (data files first, manifests last) and then runs this job.
Run `50858130119723`, trigger **RUN_JOB_TASK** (started by the release job after week 2026-11-23 landed), result **SUCCESS**, 9.1 min.
| task | state | minutes | task output (last JSON line) |
|---|---|---|---|
| draft_disputes | SUCCESS | 0.9 |  |
| score_deductions | SUCCESS | 1.7 | {"scored_rows": 19241, "open_claims": 2484, "model_version": "3", "train_rows": 2307, "captured_pct_baseline_largest_over_500": 34.8, "captured_pct_ru |
| apply_governance | SUCCESS | 0.4 |  |
| sync_lakebase | FAILED | 0.7 |  |
| sync_lakebase | FAILED | 0.4 |  |
| sync_lakebase | SUCCESS | 0.6 | {"cases": 360, "inserted": 98, "refreshed": 262, "status_counts": {"DISPUTED": 1, "NEW": 358, "IN_REVIEW": 1}, "history_rows": 366} |
| refresh_pipeline | SUCCESS | 1.9 |  |
| evaluate_drafts | SUCCESS | 1.4 | {"prompt_version": "v3", "drafts": 50, "judge_model": "databricks-gpt-5-4-mini", "grounded_pass_pct": 14.0, "no_invented_data_pass_pct": 52.0, "correc |

### Cross-check: the same numbers everywhere after the run
| where | open flagged or queued cases |
|---|---|
| gold deduction_scored (UC, open and flagged or top 50) | 279 |
| Lakebase ops.cases currently queued (open: priority_rank set, flagged or top 50) | 279 |
| Lakebase ops.cases, all rows (cases are kept after they expire) | 360 |
| case_status (Delta copy of all Lakebase rows) | 360 |
