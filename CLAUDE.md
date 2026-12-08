# CLAUDE.md — FE Bar context, read before every task

## 1. Purpose
My own FE Bar prototype: stop **invalid retailer deductions expiring undisputed** at **Saffron Valley Foods** (fictional
$300M CPG snacks & beverages maker). Sponsor: **CFO**. Domain owner: **Director, Customer Financial Services**. KPIs:
invalid-deduction recovery % and $, days deductions outstanding, % disputed in the window, write-offs, cases per analyst.

## 2. Non-negotiable FE Bar rules
- One connected journey from raw synthetic data: Lakeflow → Unity Catalog → ML/GenAI → Lakebase → Genie → App. Each stage
  consumes the previous stage's output.
- The evaluator reads TEXT only and does not follow links: every stage needs committed text evidence that it ran.
- Scorer limits: 30 files, 9,000 chars per file, 90,000 chars total. The upload copy is curated to fit.
- Synthetic data only. No real company or person names, emails, workspace URLs, IDs or tokens anywhere.
- My own work: no Solution Builder output, no copying another person's build.

## 3. How you work with me
- Small, verifiable steps; after each, say what changed, how it was verified and what is next.
- STOP AND ASK before any decision on the story, personas, architecture, planted data issues, quality and access rules,
  AI approach, value numbers, slides or narrative. Give 2–3 options with pros, cons and a recommendation. I decide.
- Keep BUILD_LOG.md (tried, failed, changed, why) and DECISIONS.md (decision, options, why).
- Flag any drafted narrative or decision text so I rewrite it myself before it is committed.
- Never print, log or commit tokens, passwords or connection strings. Never guess a CLI profile.

## 4. Engineering conventions
- CLI profile `fe-bar` on every command. Everything in `nd_fe_bar_catalog.deductions`; raw files in volume `landing`.
  The metastore is shared, so names and comments are visible to others.
- Drafting with a Claude endpoint; judging with a GPT endpoint (a different family).
- One Declarative Automation Bundle (databricks.yml + resources/*.yml). Serverless everywhere. Pipelines in SQL.
- Reruns are idempotent. Every Python task prints a short JSON summary for the evidence step.
- Load the matching Databricks skill before working on each product.
- Evidence generation redacts the workspace host, emails and IDs.

## 5. Definition of done
Committed, deployed and run in the workspace, verified with a query or API call whose output is shown, and logged in
BUILD_LOG.md.
