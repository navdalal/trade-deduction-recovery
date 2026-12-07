# Build plan

All objects live in `nd_fe_bar_catalog.deductions` (written `<s>` below). Raw files land in `/Volumes/<s>/landing/`.

## 1. Data flow (each stage reads the previous one's output)
```
landing/ portal_a/*.csv  portal_b/*.json  manifests/*.json  erp_invoices/  promotions/  price_list/  pod/  ar_history/
   │ Lakeflow SDP (serverless), Auto Loader: STREAM read_files
   ▼
bronze_*            8 streaming tables, as landed + _source_file, _ingested_at
   ▼
silver_deductions   ONE streaming table fed by 2 flows (portal A, portal B), conformed names and reason codes
silver_quarantine   rejected rows + reject_reason        silver_invoices / promotions / prices / pod / ar_history (deduped)
   ▼
gold.file_reconciliation   per file: manifest count/$ vs landed, loaded, quarantined → RECONCILED | BREAK
gold.deduction_validation  each deduction matched to invoice, promo, price and POD + named flags + days_left
gold.account_kpis_monthly  deductions $, invalid $ flagged, recovered $, DDO, by account and month
   │ Unity Catalog: entitlements table, row filter by account, masks on net price / promo rate, comments, tags
   ▼
ML    train_score.py: model on ar_history outcomes (months 1–9) → UC model @champion
      → gold.deduction_scored  (p_invalid, expected_recovery = p × amount, top drivers)
GenAI draft_disputes (SQL ai_query, Claude, top N by expected recovery) → gold.dispute_drafts
      evaluate_drafts.py: MLflow GenAI judges (GPT) → gold.draft_evaluations
   ▼
Lakebase  project deduction-ops, db ops: cases (machine-owned + human-owned columns), case_history
          lakebase_sync.py: INSERT … ON CONFLICT DO UPDATE machine-owned columns only
   ▼
Genie     space over deduction_scored, dispute_drafts, account_kpis_monthly, file_reconciliation (≤ 5 tables)
App       FastAPI as the signed-in user: Overview · Worklist · Case · Ask Genie
```

## 2. Stage by stage
| Stage | What it does for the Director's team | In → out | Features | Proof (evidence file) |
|---|---|---|---|---|
| Lakeflow | Two portal formats become one trusted deduction list; nothing goes missing silently | landing → bronze/silver/gold | Auto Loader, streaming tables, CREATE FLOW, expectations, quarantine, materialized views | 01: update ID, rows per table, expectation counts, reconciliation |
| Unity Catalog | Each analyst sees their own accounts; sensitive prices are masked | gold tables → governed gold | Entitlements table, row filters, column masks, comments, tags, lineage | 02: same query as each persona; non-admin service principal test; lineage |
| ML / GenAI | Ranks what is worth disputing and drafts the dispute | deduction_validation → scored → drafts | MLflow, UC model registry, batch scoring, ai_query with JSON schema, MLflow GenAI judges | 03: metrics vs baseline, verbatim drafts, judge scores, iteration |
| Lakebase | The team's working case queue; edits survive refreshes | deduction_scored + drafts → cases | Lakebase Autoscaling Postgres, OAuth credential, upsert, history | 04: counts by status, edit-survives-refresh test |
| Genie | CFO and Director ask questions in plain English | governed gold → answers | Genie space, instructions, example SQL, benchmarks, Conversation API | 04: benchmark expected vs Genie answer |
| App | One place to see value, work the queue, act, and ask | gold (SQL as user) + Lakebase | Databricks Apps, user authorization, Genie API | 04: route checks; same screen as two personas |

## 3. Tables (grain)
- **Bronze** (8): one per source file type, one row per raw record, plus `_source_file` and `_ingested_at`.
- **Silver:** `silver_deductions` (one row per deduction claim), `silver_quarantine` (one row per rejected record), and one
  table each for invoice lines, promotions, prices, POD and AR history (one row per business key).
- **Gold** (pipeline): `file_reconciliation` (one row per source file), `deduction_validation` (one row per deduction),
  `account_kpis_monthly` (one row per account and month).
- **Gold** (job tasks): `deduction_scored` (one row per deduction), `dispute_drafts` (one row per top-N deduction per run),
  `draft_evaluations` (one row per draft and judge).
- **Governance:** `entitlements` (one row per user and account scope).

## 4. Bundle layout
- `databricks.yml` variables: `catalog`, `schema`, `warehouse_id`, `llm_endpoint`, `judge_endpoint`, `lakebase_project`, `top_n`.
- `resources/pipeline.yml`: the serverless SDP pipeline with `src/pipeline/ingest.sql` (bronze + silver + quarantine) and
  `gold.sql` (reconciliation + gold).
- `resources/job.yml`: `generate_data` (setup, manual), and the main job `deduction_cycle`.
- `resources/app.yml`: the app, with warehouse, Genie space and postgres resources and user API scopes.

## 5. Orchestration: job `deduction_cycle`
`refresh_pipeline` → `apply_governance` (idempotent SQL) → `score_deductions` → `draft_disputes` → `evaluate_drafts` →
`sync_lakebase`. Trigger: file arrival on `landing/manifests/`. Settings: max_concurrent_runs 1, queueing on.
Model training runs only when the job parameter `retrain=true` is set.

## 6. Time plan (≈ 7.5 h build)
| Step | Time |
|---|---|
| P03 synthetic data + answer key | 45 min |
| P04 Lakeflow pipeline | 75 min |
| P05 governance | 40 min |
| P06 model, drafts, judges, one iteration | 90 min |
| P07 Lakebase | 45 min |
| P08 Genie | 45 min |
| P09 app | 75 min |
| P10 orchestration + file-arrival demo | 30 min |

## 7. File budget (scorer reads 30 files at most)
Root 7 (README, CLAUDE, USE_CASE, BUILD_PLAN, DECISIONS, BUILD_LOG, EVAL_PROTOCOL) + bundle 4 + src 12
(generate.py, ingest.sql, gold.sql, governance.sql, train_score.py, draft_disputes.sql, evaluate_drafts.py,
lakebase_sync.py, space.json, app.py, app.yaml, requirements.txt) + tools 1 + evidence 5 (HEADLINES, 01–04) = **29**,
plus .gitignore. Every file stays under 9k chars.
