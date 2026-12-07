"""Judge the latest AI dispute drafts (EVAL_PROTOCOL.md section 7). Job task, or run locally with --profile.
Four MLflow GenAI Guidelines judges on a GPT-family model (the drafter is Claude) + a code check that every $ amount
and ID in a draft appears in its facts. Appends per-draft results to draft_evaluations and prints a JSON summary."""
import argparse, json, os, re
import mlflow, pandas as pd
from mlflow.genai.scorers import Guidelines

ap = argparse.ArgumentParser()
for k, d in (("--catalog", "nd_fe_bar_catalog"), ("--schema", "deductions"), ("--judge_endpoint", "databricks-gpt-5-4-mini"), ("--profile", "")):
    ap.add_argument(k, default=d)
A, _ = ap.parse_known_args(); S = f"{A.catalog}.{A.schema}"
if A.profile:  # local run
    os.environ["DATABRICKS_CONFIG_PROFILE"] = A.profile; mlflow.set_tracking_uri("databricks")
    from databricks.connect import DatabricksSession; spark = DatabricksSession.builder.profile(A.profile).serverless().getOrCreate()
else:
    from pyspark.sql import SparkSession; spark = SparkSession.builder.getOrCreate()

# Judge wording frozen 2026-12-07 (EVAL_PROTOCOL.md section 7). Do not weaken to raise the pass rate.
JUDGES = {
    "grounded": "Every statement in the response is supported by the FACTS in the request. Restating a fact in other words is fine; "
                "adding a claim, finding or conclusion that is not in the FACTS is not.",
    "no_invented_data": "The response contains no amount, date, document, person, agreement status or event that does not appear in the FACTS. "
                        "Saying that a promotion 'was never authorized or communicated' when the FACTS only say none is on file counts as invented.",
    "correct_reason": "The dispute_reason matches the validation findings in the FACTS: duplicate -> DUPLICATE; claimed rate above agreed -> "
                      "RATE_ABOVE_AGREEMENT; shipped outside promo window -> OUTSIDE_PROMO_WINDOW; no promotion on file -> NO_PROMOTION; "
                      "POD shows all cases received -> FULL_DELIVERY; invoiced price equals contract -> PRICE_MATCHES_CONTRACT.",
    "actionable": "The dispute_note asks the retailer for a specific action on a specific dollar amount (for example, reverse or repay $X) "
                  "and the response lists the evidence to attach.",
}
scorers = [Guidelines(name=n, guidelines=g, model=f"databricks:/{A.judge_endpoint}") for n, g in JUDGES.items()]

d = spark.sql(f"SELECT * FROM {S}.dispute_drafts_history WHERE drafted_at = (SELECT max(drafted_at) FROM {S}.dispute_drafts_history)").toPandas()
version = d.prompt_version.iloc[0]
data = [{"inputs": {"request": f"Draft a dispute using only these FACTS:\n{r.facts}"},
         "outputs": {"dispute_reason": r.dispute_reason, "summary": r.summary, "dispute_note": r.dispute_note, "evidence_to_attach": r.evidence_to_attach},
         "tags": {"deduction_key": r.deduction_key}} for r in d.itertuples()]
me = spark.sql("SELECT current_user()").first()[0]; mlflow.set_experiment(f"/Users/{me}/svf-deduction-recovery")
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "4")  # limit parallel judge calls (avoid timeouts)
with mlflow.start_run(run_name=f"judge_drafts_{version}") as run:
    res = mlflow.genai.evaluate(data=data, scorers=scorers)
rd = res.result_df if hasattr(res, "result_df") and res.result_df is not None else res.tables["eval_results"]


def judge(row, name):  # pull value and rationale for one judge from the evaluation result row
    for a in row.get("assessments") or []:
        a = a if isinstance(a, dict) else a.to_dictionary()
        if a.get("assessment_name", a.get("name")) == name:
            fb = a.get("feedback") or {}; return str(fb.get("value", a.get("value"))).lower(), (a.get("rationale") or "")[:300]
    v = row.get(f"{name}/value", row.get(name)); return str(v).lower(), str(row.get(f"{name}/rationale", ""))[:300]


def ids_and_amounts(text):
    return set(re.findall(r"\$[\d,]+\.\d{2}", text or "")) | set(re.findall(r"\b(?:CLM-\d{8}|A\d{7}|\d{7}|SVF-\d{4})\b", text or ""))


rows = []
for i, r in enumerate(rd.to_dict("records")):
    src = d.iloc[i]; facts_tokens = {t.replace(",", "") for t in ids_and_amounts(src.facts)}
    out_text = f"{src.summary} {src.dispute_note}"; extra = sorted(t for t in ids_and_amounts(out_text) if t.replace(",", "") not in facts_tokens)
    rec = {"deduction_key": src.deduction_key, "prompt_version": version, "dispute_reason": src.dispute_reason, "code_check_pass": not extra,
           "code_check_unmatched": ", ".join(extra)}
    for n in JUDGES:
        v, why = judge(r, n); rec[f"{n}_pass"] = None if v in ("none", "nan", "") else v in ("yes", "true", "pass"); rec[f"{n}_rationale"] = why
    rec["all_judges_pass"] = all(rec[f"{n}_pass"] for n in JUDGES); rows.append(rec)
errors = sum(r[f"{n}_pass"] is None for r in rows for n in JUDGES)
if errors > 0.2 * len(rows) * len(JUDGES):  # a judge that errors is not a judge that failed: stop instead of reporting 0%
    raise RuntimeError(f"{errors} judge calls returned no verdict; check the judge endpoint")
ev = pd.DataFrame(rows); ev["mlflow_run_id"] = run.info.run_id; ev["evaluated_at"] = pd.Timestamp.now(tz="UTC")
spark.createDataFrame(ev).write.mode("append").option("mergeSchema", "true").saveAsTable(f"{S}.draft_evaluations")
summary = {"prompt_version": version, "drafts": len(ev), "judge_model": A.judge_endpoint, **{f"{n}_pass_pct": round(100 * ev[f"{n}_pass"].mean(), 1) for n in JUDGES},
           "all_judges_pass_pct": round(100 * ev.all_judges_pass.mean(), 1), "code_check_pass_pct": round(100 * ev.code_check_pass.mean(), 1)}
with mlflow.start_run(run_id=run.info.run_id): mlflow.log_metrics({k: v for k, v in summary.items() if isinstance(v, float)})
print(json.dumps(summary))
