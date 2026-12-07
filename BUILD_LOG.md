# Build log

| Date | What I tried | What happened | What I changed and why |
|---|---|---|---|
| 2026-12-07 | Set up a new FE demo workspace, the CLI profile `fe-bar`, and catalog `nd_fe_bar_catalog` | The workspace came pre-provisioned (by the setup service principal, not me) with a Solution Builder app and a Lakebase project | Deleted both before building anything; nothing in this repo uses Solution Builder |
| 2026-12-07 | Created the repo and CLAUDE.md (rules for my coding agent, Claude Code) | Context file confirmed | Pinned the scorer limits (30 files, 9k chars) into the context so every later step respects them |
| 2026-12-07 | Framed the use case (P01) at $2B revenue, then checked public deduction benchmarks | My placeholder rates (12% invalid, 35% recovery) sat outside the survey medians (5–10% invalid, ~60% recovery) | Rescaled to a $300M company and re-anchored every rate to a benchmark, so each number survives questioning |
| 2026-12-07 | Planned the build (P02); counted files against the scorer limit | The planned layout came to 31 files, over the 30-file limit | Merged the context into CLAUDE.md, the pipeline into 2 SQL files and the evidence into 5 files (now 29) |
| 2026-12-07 | Data generator (P03), first local run | Deductions 4.2% of sales, invalid 10.5% of deduction $, history recovery 31%: off from USE_CASE assumptions (5%, 8%, 40%) | Calibrated two inputs to the stated assumptions (promo claim rate 60→75%, planted invalid counts −20%): now 4.7% and 7.4% |
| 2026-12-07 | Tried to reach the assumed 40% history recovery by raising team capacity | 35/wk → 28%, 50/wk → 33%, 60/wk → 36%: largest-first misses small invalid claims | Kept 35/wk (EVAL_PROTOCOL) and changed the USE_CASE baseline to the measured ~28% instead of fitting the data |
| 2026-12-07 | pandas weighted sampling without replacement failed on small pools | ValueError | Switched to numpy weighted choice; warn if a pool is smaller than the planted count |
| 2026-12-07 | Ran the generator as a serverless job | First run failed: `NameError: __file__` (serverless Python tasks do not define it) | Resolved the module path from sys.argv/cwd; rerun SUCCEEDED in ~50 s with output identical to the local run (seed is deterministic across environments) |
| 2026-12-07 | Acceptance check by SQL over the landed files | 11,208 unique Portal A + 7,293 Portal B claims = 18,501 = answer key (0 missing either way); 64 re-sent rows; 45 malformed rows; manifests 18,613 vs landed 18,610 (3-record short file) | Planted messiness is present and countable; ready for the pipeline |
