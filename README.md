# Trade Deduction Recovery for a mid-size CPG manufacturer

**≈ $0.85M a year back to the P&L: stop writing off retailer deductions that were never owed, by disputing the right claims before the window closes.**

Built for **Saffron Valley Foods**, a fictional $300M packaged snacks & beverages maker (Consumer Goods). For the **CFO**
(net margin, write-offs) and the **Director, Customer Financial Services** (recovery rate, days to resolve, claims expiring
undisputed). **All data is synthetic**; every number below is in [evidence/HEADLINES.md](evidence/HEADLINES.md).

## The problem and why now
- Retailers short-pay us and call it promo, pricing or shortage. The analysts keep chasing the big ones above $500 and
  ignore the small wrong ones, which then just expire.
- In the last 12 months, **$431K** of deductions our rules flag as disputable were cleared without anyone reviewing them.
- Today's "largest first" rule recovers ~28% of invalid dollars (measured on the 12-month history); the survey median is ~60%.
- **Why now:** cost pressure means we have to cut the leakage before taking price, and peers are also moving towards
  automated deduction management.

## What it delivers
| Outcome for the customer | How it shows up | Proof |
|---|---|---|
| The right claims disputed in time | Ranked worklist with days left; at the same 35 disputes a week, **~95%** of invalid $ captured vs **34.8%** today (simulated, +173%, CI 117–282%, pre-registered; the rules ranking we ship: 95.6%) | evidence/03 |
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

The scored upload holds the docs, all evidence and the key code for each stage (built by tools/make_upload.sh to fit the
scorer's limits). The data generator, ingest SQL, model training, app and Genie config are in the full repo.

## Decisions and trade-offs ([DECISIONS.md](DECISIONS.md))
1. Files in a volume over a mock ERP database: portals anyway give us files, so I have placed the files in a volume.
2. Two portals merged with two flows over one portal: to create a real scenario like duplicate claims, I have taken 2 portals and merged them.
3. Quarantine over failing the update: to keep the pipeline from failing, I quarantine bad rows with a reason so that one bad file does not break the update.
4. Instead of defining the policies on the tables that the pipeline reads, I have kept them on the tables that people query, because jobs read an internal copy.
5. Priority = rules × $ over model probability: the model did not beat the rules on held-out data (−0.6%, CI −1.1 to 0.0), so I kept the rules to rank and the model stays as a second opinion.
6. Since the claims arrive weekly, I have kept batch scoring over a serving endpoint.
7. The LLM never ranks; it only drafts the top 50.
8. There is a GPT judge for a draft that is prepared by Claude, and human calibration is also in place.
9. To make sure that the humans' edits survive, there is a Lakebase upsert rather than a synced table.
10. As the file-arrival triggers did not fire in the workspace (tested with a fresh job too), I chained the release job to the cycle.

## How I used AI to build it
- **Tools:** I used Claude Code with a context file that contains the FE Bar rules (CLAUDE.md), Databricks agent skills and
  the community FE Bar prompt library. Claude stopped at every decision and presented the options; I made all the
  decisions, and they are recorded in DECISIONS.md.
- **Practices that kept it honest:** EVAL_PROTOCOL.md was committed before any results, with a date for every change, and
  there is an answer key for the synthetic data. The evidence files are generated from the live workspace by
  tools/generate_evidence.py.
- **Iteration story:** I took the dispute drafts from v1 to v3. The v1 drafts overstated facts, worked out new amounts on
  their own and leaked internal terms, so I tightened the prompt each round. On the same 50 claims, grounded went from 2%
  to 20% and correct reason from 84% to 100% (on the final run's new top 50, v3 scores 14% and 94%). When I reviewed 10
  judge failures, the judge was right on only 1, so I report the strict rate as a floor and did not weaken the judge.
- **What failed** (BUILD_LOG.md): the first judge endpoint was deprecated and silently scored everything 0%, so I switched
  it and made the job fail when judge calls return no verdict. The model picked up history's bias against small shortage
  claims, which is why the rules rank. Genie run 1 scored 11/15 because my own benchmark answers were over-specified; I
  corrected them, added an instruction and got 15/15.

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
