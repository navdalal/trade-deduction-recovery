# Build log

| Date | What I tried | What happened | What I changed and why |
|---|---|---|---|
| 2026-12-07 | Set up a new FE demo workspace, the CLI profile `fe-bar`, and catalog `nd_fe_bar_catalog` | The workspace came pre-provisioned (by the setup service principal, not me) with a Solution Builder app and a Lakebase project | Deleted both before building anything; nothing in this repo uses Solution Builder |
| 2026-12-07 | Created the repo and CLAUDE.md (rules for my coding agent, Claude Code) | Context file confirmed | Pinned the scorer limits (30 files, 9k chars) into the context so every later step respects them |
| 2026-12-07 | Framed the use case (P01) at $2B revenue, then checked public deduction benchmarks | My placeholder rates (12% invalid, 35% recovery) sat outside the survey medians (5–10% invalid, ~60% recovery) | Rescaled to a $300M company and re-anchored every rate to a benchmark, so each number survives questioning |
| 2026-12-07 | Planned the build (P02); counted files against the scorer limit | The planned layout came to 31 files, over the 30-file limit | Merged the context into CLAUDE.md, the pipeline into 2 SQL files and the evidence into 5 files (now 29) |
