# CLAUDE.md — FE Bar context, read before every task

## 1. Purpose
I am building my own FE Bar submission: a working prototype that solves **invalid retailer deductions that expire
undisputed** for **Saffron Valley Foods** (fictional), a North American packaged snacks & beverages manufacturer, in
**Consumer Goods (CPG)**. The executive sponsor is the **CFO**; the domain owner is the **Director, Customer Financial
Services** (deductions team). They measure: invalid-deduction recovery rate and $, days deductions outstanding (DDO),
% of deductions resolved within the retailer dispute window, write-offs, and cases per analyst per day.

## 2. Non-negotiable FE Bar rules
- One connected journey from RAW synthetic data: Lakeflow ingest → Unity Catalog governance → ML/GenAI →
  Lakebase operational serving → Genie agent → Databricks App. Each stage consumes the previous stage's output.
- The evaluator reads TEXT only and does not follow links. Every stage needs committed text evidence that it ran
  (query results, run output, model output). Screenshots do not count. Source code alone fails the Build domain.
- Scorer limits: at most **30 files**, **9,000 chars per file**, **90,000 chars total**. Keep the repo at 30 files or fewer and every
  file under 9k chars. Split or trim rather than exceed.
- The GitHub repo (github.com/navdalal) must be readable by the evaluator.
- Synthetic data only. No real customer, retailer, company or person names, emails, workspace URLs, workspace/org IDs or
  tokens in code, data, docs, evidence, commit messages or the deck. Retailers use invented names.
- This is my own work. Never use or imitate Solution Builder output, and never copy another person's build.
- A business deck (attached as a file) and a Yoodli role-play are also required; we prepare them at the end.

## 3. How you work with me
- Work in small, verifiable steps. After each one, say what changed, how it was verified, and what is next.
- STOP AND ASK before any decision about: the use case and story, personas, architecture and trade-offs, which data
  issues to plant, quality rules, access rules, AI approach, numbers in the value case, slide content, and the narrative.
  Give 2–3 options with pros and cons and a recommendation. I decide.
- Keep BUILD_LOG.md: date, what was tried, what failed, what changed and why.
- Record every decision in DECISIONS.md (decision, options, why). I rewrite it in my own words.
- Flag any drafted narrative, opinion or decision text to me so I can rewrite it myself before it is committed.
- Never print, log or commit tokens, passwords or connection strings. Never guess a CLI profile.

## 4. Engineering conventions
- Databricks CLI profile: `fe-bar`. Use `--profile fe-bar` on every CLI command.
- Everything lives in Unity Catalog under `nd_fe_bar_catalog.deductions`; raw files go in the UC volume
  `nd_fe_bar_catalog.deductions.landing`. The metastore is shared, so assume table names and comments are visible to others.
- Models: drafting with a Claude endpoint; judging with a GPT endpoint, a different family.
- Deploy with a Declarative Automation Bundle: databricks.yml with variables (catalog, schema, warehouse_id, endpoints)
  and one target; resources/*.yml for the pipeline, job and app. Use `databricks bundle validate|deploy|run`.
- Serverless everywhere: pipelines, jobs and the SQL warehouse.
- Pipelines in SQL (Lakeflow Spark Declarative Pipelines) unless Python is clearly better.
- Reruns must be idempotent; a step run twice must not duplicate rows.
- Every Python task ends by printing or exiting with a short JSON summary (rows, IDs, pass counts) for the evidence step.
- Load the matching Databricks skill before working on each product (pipelines, UC, Lakebase, apps, Genie, MLflow, jobs, bundles).
- Evidence generation redacts the workspace host, emails and workspace/org IDs.

## 5. Repository layout (budget: 30 files or fewer)
README.md, CLAUDE.md (this file), USE_CASE.md, BUILD_PLAN.md, DECISIONS.md, BUILD_LOG.md, EVAL_PROTOCOL.md, databricks.yml,
resources/, src/data/, src/pipeline/, src/governance/, src/ai/, src/serve/, src/genie/, src/app/, tools/, evidence/.
The deck is kept outside the scored folder and attached in the form. Submit a clean `git archive HEAD` copy.

## 6. Definition of done for every task
The code is committed, deployed and run successfully in the workspace, then verified with a query or API call whose
output is shown, and a line is added to BUILD_LOG.md.
