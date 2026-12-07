# Build log

| Date | What I tried | What happened | What I changed and why |
|---|---|---|---|
| 2026-12-07 | Set up a new FE demo workspace, the CLI profile `fe-bar`, and catalog `nd_fe_bar_catalog` | The workspace came pre-provisioned (by the setup service principal, not me) with a Solution Builder app and a Lakebase project | Deleted both before building anything; nothing in this repo uses Solution Builder |
| 2026-12-07 | Created the repo, FEBAR_CONTEXT.md (rules for my coding agent, Claude Code) and CLAUDE.md | Context file confirmed | Pinned the scorer limits (30 files, 9k chars) into the context so every later step respects them |
