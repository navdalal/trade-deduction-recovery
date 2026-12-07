"""Lakebase operational sync (job task). Upserts the analysts' case queue in Lakebase Postgres: machine-owned columns are
refreshed every run, human-owned columns (status, owner, notes, ...) are never overwritten, and new cases get a history row.
Then copies case status back to Delta (case_status) so Genie and the CFO view see what analysts did. Prints a JSON summary."""
import argparse, json
import pandas as pd, psycopg, psycopg.sql
from databricks.sdk import WorkspaceClient
from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
for k, d in (("--catalog", "nd_fe_bar_catalog"), ("--schema", "deductions"), ("--project", "deduction-ops"), ("--top_n", "50")): ap.add_argument(k, default=d)
A, _ = ap.parse_known_args(); S = f"{A.catalog}.{A.schema}"
spark = SparkSession.builder.getOrCreate(); w = WorkspaceClient()
EP = f"projects/{A.project}/branches/production/endpoints/primary"
MACHINE = ["claim_id", "account_id", "account_name", "portal", "region", "deduction_type", "invoice_no", "claim_date", "amount", "recoverable_amount",
           "priority_score", "priority_rank", "p_invalid", "rule_reasons", "dispute_reason", "ai_summary", "ai_dispute_note", "dispute_deadline", "days_left"]
DDL = """
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.cases (
  deduction_key text PRIMARY KEY, claim_id text, account_id text, account_name text, portal text, region text, deduction_type text, invoice_no text,
  claim_date date, amount numeric(12,2), recoverable_amount numeric(12,2), priority_score numeric(14,2), priority_rank int, p_invalid double precision,
  rule_reasons text, dispute_reason text, ai_summary text, ai_dispute_note text, dispute_deadline date, days_left int, last_refreshed_at timestamptz,
  status text NOT NULL DEFAULT 'NEW' CHECK (status IN ('NEW','IN_REVIEW','DISPUTED','RECOVERED','ACCEPTED_VALID','WRITTEN_OFF')),
  owner text, notes text, disputed_at date, recovered_amount numeric(12,2), updated_by text, updated_at timestamptz);
CREATE TABLE IF NOT EXISTS ops.case_history (
  id bigserial PRIMARY KEY, deduction_key text NOT NULL REFERENCES ops.cases(deduction_key), changed_at timestamptz NOT NULL DEFAULT now(),
  changed_by text NOT NULL, source text NOT NULL CHECK (source IN ('sync','app')), field text NOT NULL, old_value text, new_value text);
CREATE INDEX IF NOT EXISTS case_history_key ON ops.case_history (deduction_key, changed_at);"""


def connect():
    host = w.postgres.get_endpoint(name=EP).status.hosts.host
    token = w.postgres.generate_database_credential(endpoint=EP).token  # short-lived OAuth credential, never stored
    return psycopg.connect(host=host, dbname="databricks_postgres", user=w.current_user.me().user_name, password=token, sslmode="require")


with connect() as cx:
    cx.execute(DDL)
    try:  # let the app's service principal read cases and write analyst actions (the schema is owned by the job identity)
        sp = w.apps.get("svf-deduction-recovery").service_principal_client_id
        if cx.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [sp]).fetchone():
            for g in ("GRANT USAGE ON SCHEMA ops TO {r}", "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ops TO {r}", "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ops TO {r}"):
                cx.execute(g.format(r=psycopg.sql.Identifier(sp).as_string(cx)))
    except Exception as ex:
        print("app grant skipped:", type(ex).__name__)
    existing = {r[0] for r in cx.execute("SELECT deduction_key FROM ops.cases")}
    src = spark.sql(f"""
      WITH d AS (SELECT * FROM {S}.dispute_drafts_history WHERE drafted_at = (SELECT max(drafted_at) FROM {S}.dispute_drafts_history))
      SELECT s.deduction_key, s.claim_id, s.account_id, s.account_name, s.portal, s.region, s.deduction_type, s.invoice_no, s.claim_date,
        CAST(s.amount AS DOUBLE) AS amount, CAST(s.recoverable_amount AS DOUBLE) AS recoverable_amount, s.priority_score, CAST(s.priority_rank AS INT) AS priority_rank,
        s.p_invalid, s.rule_reasons, d.dispute_reason, d.summary AS ai_summary, d.dispute_note AS ai_dispute_note, s.dispute_deadline, CAST(s.days_left AS INT) AS days_left
      FROM {S}.deduction_scored_internal s LEFT JOIN d USING (deduction_key)
      WHERE s.claim_status = 'OPEN' AND (s.rule_score > 0 OR s.priority_rank <= {int(A.top_n)})""").toPandas()
    if existing - set(src.deduction_key):  # cases already in Lakebase keep refreshing machine columns after they leave the worklist
        more = spark.sql(f"""SELECT deduction_key, claim_id, account_id, account_name, portal, region, deduction_type, invoice_no, claim_date, CAST(amount AS DOUBLE) AS amount,
          CAST(recoverable_amount AS DOUBLE) AS recoverable_amount, priority_score, CAST(priority_rank AS INT) AS priority_rank, p_invalid, rule_reasons,
          CAST(NULL AS STRING) AS dispute_reason, CAST(NULL AS STRING) AS ai_summary, CAST(NULL AS STRING) AS ai_dispute_note, dispute_deadline, CAST(days_left AS INT) AS days_left
          FROM {S}.deduction_scored_internal""").toPandas()
        src = pd.concat([src, more[more.deduction_key.isin(existing - set(src.deduction_key))]], ignore_index=True)
    for c in ("priority_rank", "days_left"): src[c] = pd.to_numeric(src[c]).round().astype("Int64")  # mixed frames turn ints into floats
    src = src.astype(object).where(src.notna(), None)
    cols = ["deduction_key"] + MACHINE
    with cx.cursor() as cur:
        cur.execute(f"CREATE TEMP TABLE stage (LIKE ops.cases INCLUDING DEFAULTS) ON COMMIT DROP")
        with cur.copy(f"COPY stage ({', '.join(cols)}) FROM STDIN") as cp:
            for r in src[cols].itertuples(index=False): cp.write_row(r)
        # machine-owned columns only: status, owner, notes, disputed_at, recovered_amount, updated_* are never touched by a refresh
        cur.execute(f"""INSERT INTO ops.cases ({', '.join(cols)}, last_refreshed_at) SELECT {', '.join(cols)}, now() FROM stage
          ON CONFLICT (deduction_key) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in MACHINE)}, last_refreshed_at = now()
          RETURNING deduction_key, (xmax = 0) AS inserted""")
        res = cur.fetchall(); new = [k for k, ins in res if ins]
        cur.executemany("INSERT INTO ops.case_history (deduction_key, changed_by, source, field, old_value, new_value) VALUES (%s, 'lakebase_sync', 'sync', 'status', NULL, 'NEW')",
                        [(k,) for k in new])
    counts = dict(cx.execute("SELECT status, count(*) FROM ops.cases GROUP BY 1").fetchall())
    rows = cx.execute("SELECT deduction_key, portal, region, account_name, deduction_type, recoverable_amount::float, status, owner, disputed_at, recovered_amount::float, updated_at FROM ops.cases").fetchall()
    hist = cx.execute("SELECT count(*) FROM ops.case_history").fetchone()[0]

# Loop back: what analysts did, as a governed Delta table for Genie and the CFO view.
cs = pd.DataFrame(rows, columns=["deduction_key", "portal", "region", "account_name", "deduction_type", "recoverable_amount", "status", "owner", "disputed_at",
                                 "recovered_amount", "updated_at"])
cs["synced_at"] = pd.Timestamp.now(tz="UTC")
spark.createDataFrame(cs.astype(object).where(cs.notna(), None), schema="deduction_key string, portal string, region string, account_name string, deduction_type string, "
                      "recoverable_amount double, status string, owner string, disputed_at date, recovered_amount double, updated_at timestamp, synced_at timestamp") \
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.case_status")
spark.sql(f"COMMENT ON TABLE {S}.case_status IS 'Analyst case status copied from Lakebase each run: one row per case in the dispute queue (NEW, IN_REVIEW, DISPUTED, RECOVERED, ACCEPTED_VALID, WRITTEN_OFF).'")
spark.sql(f"ALTER TABLE {S}.case_status SET ROW FILTER {S}.f_account_visible ON (portal, region)")
print(json.dumps({"cases": len(rows), "inserted": len(new), "refreshed": len(res) - len(new), "status_counts": counts, "history_rows": hist}))
