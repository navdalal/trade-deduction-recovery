"""Train (optional), evaluate per EVAL_PROTOCOL.md, and batch-score every deduction. Job task (serverless).
Writes deduction_scored_internal (read by jobs only), deduction_scored (governed copy for people and Genie),
model_evaluation and policy_backtest. Prints a JSON summary for the evidence step."""
import argparse, json
import mlflow, numpy as np, pandas as pd
from mlflow.tracking import MlflowClient
from pyspark.sql import SparkSession
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ap = argparse.ArgumentParser()
for k, d in (("--catalog", "nd_fe_bar_catalog"), ("--schema", "deductions"), ("--retrain", "true")): ap.add_argument(k, default=d)
A, _ = ap.parse_known_args()
S = f"{A.catalog}.{A.schema}"; MODEL = f"{S}.deduction_recovery_model"; K = 35
TRAIN_END, TEST_END = "2026-06-01", "2026-09-01"  # months 1-9 train, 10-12 held out, 13-15 live (EVAL_PROTOCOL.md section 2)
spark = SparkSession.builder.getOrCreate()
CAT = ["deduction_type", "portal", "channel", "tier", "region"]
FLAGS = ["f_duplicate", "f_rate_above_agreement", "f_outside_promo_window", "f_no_promotion", "f_full_delivery", "f_price_matches_list",
         "f_missing_invoice_ref", "f_unmatched_invoice"]
NUM = ["log_amount", "cases", "rule_score", "rate_excess_pct", "days_outside_window", "days_ship_to_claim", "pod_missing",
       "hist_reviewed_n", "hist_recovery_rate", "hist_flagged_recovery_rate"] + FLAGS

# Features use only what was known on the claim date; account history uses outcomes resolved >= 30 days before it.
df = spark.sql(f"""
WITH v AS (SELECT * FROM {S}.deduction_validation),
h AS (SELECT v.account_id, v.deduction_type, v.rule_score > 0 AS flagged, a.outcome, a.resolved_at
      FROM v JOIN {S}.silver_ar_history a USING (deduction_key) WHERE a.reviewed),
hist AS (SELECT c.deduction_key, count(h.outcome) AS hist_reviewed_n, avg(int(h.outcome = 'RECOVERED')) AS hist_recovery_rate,
           avg(CASE WHEN h.flagged THEN int(h.outcome = 'RECOVERED') END) AS hist_flagged_recovery_rate
         FROM v c LEFT JOIN h ON h.account_id = c.account_id AND h.deduction_type = c.deduction_type AND h.resolved_at <= date_sub(c.claim_date, 30)
         GROUP BY c.deduction_key)
SELECT v.*, hist.hist_reviewed_n, hist.hist_recovery_rate, hist.hist_flagged_recovery_rate, a.reviewed AS ar_reviewed, a.outcome AS ar_outcome,
  ln(v.amount) AS log_amount, (v.claimed_rate - v.agreed_rate) / v.agreed_rate AS rate_excess_pct, datediff(v.claim_date, v.ship_date) AS days_ship_to_claim,
  int(v.deduction_type = 'SHORTAGE' AND v.cases_received IS NULL) AS pod_missing,
  CASE WHEN v.disputable_amount > 0 THEN v.disputable_amount ELSE v.amount END AS recoverable_amount,
  to_date(date_trunc('WEEK', v.claim_date)) AS claim_week
FROM v LEFT JOIN hist USING (deduction_key) LEFT JOIN {S}.silver_ar_history a USING (deduction_key)""").toPandas()
for c in FLAGS: df[c] = df[c].astype(int)
for c in ("amount", "recoverable_amount", "disputable_amount", "claimed_rate", "agreed_rate", "contract_price", "invoice_price"): df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
for c in NUM: df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
df["claim_date"] = pd.to_datetime(df.claim_date); X = NUM + CAT

mlflow.set_registry_uri("databricks-uc")
me = spark.sql("SELECT current_user()").first()[0]; mlflow.set_experiment(f"/Users/{me}/svf-deduction-recovery")
train = df[(df.claim_date < TRAIN_END) & (df.ar_reviewed == True)]
if A.retrain.lower() == "true":
    pipe = Pipeline([("prep", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT)], remainder="passthrough")),
                     ("clf", HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, l2_regularization=1.0, random_state=42))])
    y = (train.ar_outcome == "RECOVERED").astype(int)
    with mlflow.start_run(run_name="train_deduction_recovery") as run:
        pipe.fit(train[X], y)
        mlflow.log_params({"model": "HistGradientBoostingClassifier", "train_rows": len(train), "train_positive_rate": round(y.mean(), 4),
                           "train_window": f"claims before {TRAIN_END}, reviewed only", "features": ",".join(X)})
        info = mlflow.sklearn.log_model(pipe, name="model", input_example=train[X].head(5), registered_model_name=MODEL)
    version = info.registered_model_version; MlflowClient().set_registered_model_alias(MODEL, "champion", version)
else:
    version = MlflowClient().get_model_version_by_alias(MODEL, "champion").version
model = mlflow.sklearn.load_model(f"models:/{MODEL}/{version}")
df["p_invalid"] = model.predict_proba(df[X])[:, 1]
df["expected_recovery"] = (df.p_invalid * df.recoverable_amount).round(2)

# Held-out evaluation (EVAL_PROTOCOL.md sections 4-6). Truth comes from the generator's answer key, never used in training.
key = spark.sql(f"""SELECT concat(portal, '|', claim_no) AS deduction_key, is_invalid = 'True' AS is_invalid, CAST(invalid_amount AS DOUBLE) AS invalid_amount
                   FROM read_files('/Volumes/{A.catalog}/{A.schema}/reference/answer_key.csv', format => 'csv', header => true, inferSchema => false)""").toPandas()
t = df[(df.claim_date >= TRAIN_END) & (df.claim_date < TEST_END)].merge(key, on="deduction_key")
t["truth_usd"] = np.where(t.is_invalid, t.invalid_amount, 0.0)
pol = {"baseline_largest_over_500": t.amount.where(t.amount >= 500, -1.0), "rules_only": t.rule_score * t.recoverable_amount, "model": t.expected_recovery}
weeks = sorted(t.claim_week.unique()); rows = []
for name, s in pol.items():
    for w in weeks:
        g = t[t.claim_week == w].assign(s=s[t.claim_week == w]); g = g[g.s >= 0].nlargest(K, "s")
        rows.append({"policy": name, "claim_week": str(w), "selected": len(g), "invalid_selected": int(g.is_invalid.sum()), "captured_invalid_usd": round(g.truth_usd.sum(), 2)})
bt = pd.DataFrame(rows); wk = bt.pivot(index="claim_week", columns="policy", values="captured_invalid_usd")
rng = np.random.default_rng(42); boot = {"model_vs_baseline": [], "model_vs_rules": []}
for _ in range(1000):
    b = wk.iloc[rng.integers(0, len(wk), len(wk))].sum()
    boot["model_vs_baseline"].append(b.model / b.baseline_largest_over_500 - 1); boot["model_vs_rules"].append(b.model / b.rules_only - 1)
tot = wk.sum(); allinv = t.truth_usd.sum()
m = {"heldout_weeks": len(wk), "heldout_claims": len(t), "heldout_invalid_usd": round(allinv, 2), "capacity_per_week": K,
     **{f"captured_usd_{p}": round(tot[p], 2) for p in pol}, **{f"captured_pct_{p}": round(100 * tot[p] / allinv, 1) for p in pol},
     "uplift_model_vs_baseline_pct": round(100 * (tot.model / tot.baseline_largest_over_500 - 1), 1),
     "uplift_model_vs_baseline_ci95": [round(100 * x, 1) for x in np.percentile(boot["model_vs_baseline"], [2.5, 97.5])],
     "uplift_model_vs_rules_pct": round(100 * (tot.model / tot.rules_only - 1), 1),
     "uplift_model_vs_rules_ci95": [round(100 * x, 1) for x in np.percentile(boot["model_vs_rules"], [2.5, 97.5])],
     "pr_auc_model": round(average_precision_score(t.is_invalid, t.p_invalid), 4), "pr_auc_rule_score": round(average_precision_score(t.is_invalid, t.rule_score), 4),
     "brier_model": round(brier_score_loss(t.is_invalid, t.p_invalid), 4), "model_version": str(version), "train_rows": len(train)}
for name in ("model_vs_baseline", "model_vs_rules"):  # EVAL_PROTOCOL.md section 6: when we make no claim
    lo = m[f"uplift_{name}_ci95"][0]; m[f"claim_{name}"] = bool(m[f"uplift_{name}_pct"] >= 10 and lo > 0)
for k2 in (10, 20):  # EXPLORATORY capacity sensitivity (EVAL_PROTOCOL.md change log, 2026-12-07); never the headline
    cap = {p: [t[t.claim_week == w].assign(s=s[t.claim_week == w]).query("s >= 0").nlargest(k2, "s").truth_usd.sum() for w in weeks] for p, s in pol.items()}
    cw = pd.DataFrame(cap); bs = [(lambda b: b.model / b.rules_only - 1)(cw.iloc[rng.integers(0, len(cw), len(cw))].sum()) for _ in range(1000)]
    m[f"exploratory_K{k2}_captured_pct"] = {p: round(100 * cw[p].sum() / allinv, 1) for p in pol}
    m[f"exploratory_K{k2}_model_vs_rules_pct"] = round(100 * (cw.model.sum() / cw.rules_only.sum() - 1), 1)
    m[f"exploratory_K{k2}_model_vs_rules_ci95"] = [round(100 * x, 1) for x in np.percentile(bs, [2.5, 97.5])]
with mlflow.start_run(run_name=f"evaluate_v{version}"):
    mlflow.log_metrics({k: v for k, v in m.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
spark.createDataFrame(pd.DataFrame([{"metric": k, "value": json.dumps(v)} for k, v in m.items()])).write.mode("overwrite").saveAsTable(f"{S}.model_evaluation")
spark.createDataFrame(bt).write.mode("overwrite").saveAsTable(f"{S}.policy_backtest")

# Score every deduction. Open = not yet resolved in AR history and still inside the dispute window.
df["claim_status"] = np.where(df.ar_outcome.notna(), "RESOLVED", np.where(df.days_left > 0, "OPEN", "EXPIRED"))
df["priority_score"] = (df.rule_score * df.recoverable_amount).round(2)  # rules x $ won on held-out data (DECISIONS.md #8); model p breaks ties
o = df[df.claim_status == "OPEN"].sort_values(["priority_score", "expected_recovery"], ascending=False)
df["priority_rank"] = pd.Series(np.arange(1, len(o) + 1), index=o.index).reindex(df.index)
hr = df.hist_flagged_recovery_rate
df["drivers"] = df.rule_reasons.fillna("") + np.where(hr.notna(), " | account history: " + (100 * hr).round(0).astype("Int64").astype(str) + "% of similar flagged claims recovered", "")
df["model_version"] = str(version); df["scored_at"] = pd.Timestamp.now(tz="UTC")
keep = ["deduction_key", "portal", "claim_id", "account_id", "account_name", "channel", "tier", "region", "invoice_no", "sku", "deduction_type",
        "claim_date", "claim_month", "ship_date", "amount", "cases", "claimed_rate", "agreed_rate", "contract_price", "invoice_price", "cases_shipped",
        "cases_received", "rule_score", "rule_reasons", "disputable_amount", "recoverable_amount", "p_invalid", "expected_recovery", "priority_score", "priority_rank",
        "claim_status", "dispute_deadline", "days_left", "drivers", "model_version", "scored_at"] + FLAGS[:6] + ["f_missing_invoice_ref"]
out = df[keep].copy(); out["claim_date"] = out.claim_date.dt.date
for c in FLAGS[:7]: out[c] = out[c].astype(bool)
spark.createDataFrame(out).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.deduction_scored_internal")
price = ["claimed_rate", "agreed_rate", "contract_price", "invoice_price"]
spark.sql(f"""CREATE OR REPLACE TABLE {S}.deduction_scored COMMENT 'One row per deduction with validation flags, model probability that it is invalid and recoverable, expected recovery $ and priority. Governed: rows by persona scope, pricing masked.'
  AS SELECT * EXCEPT ({', '.join(price)}), {', '.join(f'CAST({c} AS DECIMAL(12,2)) AS {c}' for c in price)} FROM {S}.deduction_scored_internal""")
spark.sql(f"ALTER TABLE {S}.deduction_scored SET ROW FILTER {S}.f_account_visible ON (portal, region)")
for c in price: spark.sql(f"ALTER TABLE {S}.deduction_scored ALTER COLUMN {c} SET MASK {S}.f_mask_price"); spark.sql(f"ALTER TABLE {S}.deduction_scored ALTER COLUMN {c} SET TAGS ('sensitive' = 'true')")
for c in ("rule_reasons", "drivers"): spark.sql(f"ALTER TABLE {S}.deduction_scored ALTER COLUMN {c} SET MASK {S}.f_mask_price_text")
for c, d in {"p_invalid": "Model probability (0-1) that the deduction is invalid and recoverable", "expected_recovery": "p_invalid x recoverable_amount, in USD",
             "priority_score": "rule_score x recoverable_amount", "priority_rank": "1 = dispute first, among OPEN claims (by priority_score, then expected_recovery)", "days_left": "Days until the retailer dispute window closes (as of the latest data)"}.items():
    spark.sql(f"ALTER TABLE {S}.deduction_scored ALTER COLUMN {c} COMMENT '{d}'")
summary = {"scored_rows": len(out), "open_claims": int((out.claim_status == "OPEN").sum()), **{k: m[k] for k in ("model_version", "train_rows", "captured_pct_baseline_largest_over_500",
           "captured_pct_rules_only", "captured_pct_model", "uplift_model_vs_baseline_pct", "uplift_model_vs_baseline_ci95", "uplift_model_vs_rules_pct", "uplift_model_vs_rules_ci95", "pr_auc_model", "pr_auc_rule_score", "exploratory_K10_model_vs_rules_pct", "exploratory_K10_model_vs_rules_ci95", "exploratory_K20_model_vs_rules_pct", "exploratory_K20_model_vs_rules_ci95")}}
print(json.dumps(summary))
