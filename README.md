# Trade Deduction Recovery for a mid-size CPG manufacturer

**≈ $0.85M a year back to the P&L: stop writing off retailer deductions that were never owed, by disputing the right claims before the window closes.**

Built for **Saffron Valley Foods**, a fictional $300M packaged snacks & beverages maker (Consumer Goods). For the **CFO**
(net margin, write-offs) and the **Director, Customer Financial Services** (recovery rate, days to resolve, claims expiring
undisputed). **All data is synthetic**; every number below is in [evidence/HEADLINES.md](evidence/HEADLINES.md).

## The problem and why now
- Retailers pay invoices short and call it promo, pricing or shortage. Four analysts match claims in spreadsheets and
  only chase claims above ~$500, so small invalid claims expire. [YOUR WORDS]
- In the last 12 months, **$431K** of deductions our rules flag as disputable were cleared without anyone reviewing them.
- Today's "largest first" rule recovers ~28% of invalid dollars (measured on the 12-month history); the survey median is ~60%.
- **Why now:** input-cost pressure means cutting leakage before taking price; retailer portals are shortening dispute
  windows (45 and 60 days here); peers are moving to automated deduction management. [YOUR WORDS]

## What it delivers
| Outcome for the customer | How it shows up | Proof |
|---|---|---|
| The right claims disputed in time | Ranked worklist with days left; at the same 35 disputes a week, **95.6%** of invalid $ captured vs **34.8%** today (simulated, +173%, CI 117–282%) | evidence/03 |
| A dispute ready to send | AI-drafted note from matched facts; 100% actionable, 98% pass the "every $ and ID traces to the facts" check; an analyst always reviews | evidence/03 |
| Trusted numbers | **127 of 128** files reconciled to control totals; bad rows quarantined with a reason | evidence/01 |
| Answers in plain English | Genie matched trusted SQL on **15 of 15** questions | evidence/04 |
| Right access per role | Sales East sees only East claims with prices masked, also for a non-admin identity | evidence/02 |

## Value (illustrative; replace any assumption with your own)
| Driver | Assumption | Value / yr |
|---|---|---|
| Invalid deductions | $300M sales × 5% deducted × 8% invalid = $1.2M | — |
| Recovery 28% → 65% | 28% measured on synthetic history; 65% is below the simulated capture, so conservative | +$0.44M |
| Analyst capacity | ~13,600 claims × ~$97 handling (2012 survey), −30% handling time | ≈ $0.40M |
| **Total** | ≈ 5% of net profit at a 5–7% net margin | **≈ $0.85M** |

## How it works: one connected journey
Weekly retailer files land → one job refreshes everything → analysts act in the app.
| Stage | What it does | Files |
|---|---|---|
| Lakeflow | Auto Loader ingests 9 raw sources; two portal formats conformed by two flows into one table; expectations, quarantine with reasons, reconciliation to manifests; gold validation flags | src/pipeline/ |
| Unity Catalog | Personas and entitlements as tables; row filter on portal/region; price masks on columns and free text; lineage | src/governance/ |
| ML + GenAI | Model trained on reviewed history (UC registry, batch scored); `ai_query` drafts disputes for the top 50; MLflow GenAI judges on a different model family | src/ai/ |
| Lakebase | Case queue: the sync updates machine-owned columns only, so analyst edits survive; full history; status copied back to Delta | src/serve/ |
| Genie | Space over 4 governed tables with business definitions and 15 benchmarks | src/genie/ |
| App | Overview, worklist, case actions, Ask Genie; runs as the signed-in user | src/app/ |
| Orchestration | One job: governance → pipeline → score → draft → judge / Lakebase sync | resources/ |

## Decisions and trade-offs ([DECISIONS.md](DECISIONS.md))
1. Files in a volume over a mock ERP database, because portals really deliver files. [YOUR WORDS]
2. Two portals merged with two flows over one portal, because duplicate claims only exist across both. [YOUR WORDS]
3. Quarantine with a reason over failing the update, so one bad file never blocks the worklist. [YOUR WORDS]
4. Policies on the tables people query, never on tables the pipeline reads; jobs read an internal copy. [YOUR WORDS]
5. Priority = rules × $ over model probability, because the model did not beat the rules on held-out data (−0.6%, CI −1.1 to 0.0). The model stays as confidence. [YOUR WORDS]
6. Batch scoring over a serving endpoint: claims arrive weekly. [YOUR WORDS]
7. The LLM only drafts the top 50, and never ranks. [YOUR WORDS]
8. A GPT judge for a Claude drafter, judges never weakened, and a human calibration instead. [YOUR WORDS]
9. A Lakebase upsert over a synced table, so human edits survive. [YOUR WORDS]
10. Release job chained to the cycle, because file-arrival triggers did not fire in this workspace (tested with a fresh job). [YOUR WORDS]

## How I used AI to build it
- **Tools:** Claude Code as my pair engineer, with a context file of FE Bar rules (CLAUDE.md), Databricks agent skills and the
  community FE Bar prompt library. It stopped at every decision; the choices are mine and are recorded in DECISIONS.md. [YOUR WORDS]
- **Practices that kept it honest:** EVAL_PROTOCOL.md was committed before any result, with dated notes for every change; an
  answer key for the synthetic data; evidence generated from the live workspace by tools/generate_evidence.py. [YOUR WORDS]
- **Iteration story:** dispute drafts v1 → v3. On the same 50 claims, grounded went 2% → 20% and correct reason 84% → 100% (on the final run's new top 50, v3 scores 14% and 94%). The v1 drafts overstated facts,
  computed new amounts and leaked internal terms. A review of 10 judge failures showed the judge was right on only 1, so I
  reported the strict rate as a floor instead of weakening the judge. [YOUR WORDS]
- **What failed** (BUILD_LOG.md): a deprecated judge endpoint silently scored 0%; the model learned history's bias against
  small shortage claims; Genie run 1 scored 11/15 because of my own over-specified benchmark answers. [YOUR WORDS]

## Run it
```
databricks bundle deploy -p <profile>                     # schema, volumes, pipeline, jobs
databricks bundle run generate_data -p <profile>          # synthetic raw files + answer key
databricks postgres create-project deduction-ops -p <profile>
databricks bundle run deduction_cycle -p <profile> --params retrain=true
python src/genie/deploy_space.py --profile <profile> --benchmark
databricks bundle deploy -p <profile> --var genie_space_id=<id> && databricks bundle run deduction_app -p <profile>
databricks bundle run release_holdback_week -p <profile>  # land the next week -> runs the whole cycle
python tools/generate_evidence.py --profile <profile>     # evidence/*.md from the live workspace
```
