"""Create or update the Genie space from space.json, then ask every benchmark question through the Genie Conversation API
and compare Genie's result with the trusted SQL result. Usage: python src/genie/deploy_space.py --profile fe-bar [--benchmark]
Results go to /Volumes/.../reference/genie_benchmark.json (read by tools/generate_evidence.py). The space ID is printed, never committed."""
import argparse, io, json, os, time, uuid
from databricks.sdk import WorkspaceClient

ap = argparse.ArgumentParser(); ap.add_argument("--profile", default="fe-bar"); ap.add_argument("--benchmark", action="store_true")
A = ap.parse_args(); W = WorkspaceClient(profile=A.profile)
SPEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "space.json")))
WH = next(x.id for x in W.warehouses.list() if x.name == "Serverless Starter Warehouse")
sid = lambda text: uuid.uuid5(uuid.NAMESPACE_URL, text).hex  # stable IDs so re-deploys are idempotent


def serialized():
    return {"version": 2,
            "config": {"sample_questions": sorted([{"id": sid("sample:" + q), "question": [q]} for q in SPEC["sample_questions"]], key=lambda x: x["id"])},
            "data_sources": {"tables": sorted([{"identifier": t, "description": [d]} for t, d in SPEC["tables"].items()], key=lambda x: x["identifier"])},
            "instructions": {"text_instructions": [{"id": sid("instructions"), "content": ["\n".join(SPEC["instructions"] + ["Join keys: " + "; ".join(SPEC["joins"])])]}],
                             "example_question_sqls": sorted([{"id": sid("example:" + e["question"]), "question": [e["question"]], "sql": [e["sql"]]} for e in SPEC["examples"]], key=lambda x: x["id"])},
            "benchmarks": {"questions": sorted([{"id": sid("benchmark:" + b["q"]), "question": [b["q"]], "answer": [{"format": "SQL", "content": [b["sql"]]}]} for b in SPEC["benchmarks"]], key=lambda x: x["id"])}}


def deploy():
    ss = json.dumps(serialized())
    for s in W.genie.list_spaces().spaces or []:
        if s.title == SPEC["title"]:
            W.genie.update_space(s.space_id, serialized_space=ss, description=SPEC["description"], warehouse_id=WH); return s.space_id
    return W.genie.create_space(warehouse_id=WH, serialized_space=ss, title=SPEC["title"], description=SPEC["description"]).space_id


def sql_rows(sql):
    r = W.statement_execution.execute_statement(warehouse_id=WH, statement=sql, wait_timeout="50s")
    while r.status.state.value in ("PENDING", "RUNNING"): time.sleep(2); r = W.statement_execution.get_statement(r.statement_id)
    return r.result.data_array or []


def norm(v):
    try: return float(v)
    except (TypeError, ValueError): return str(v or "").strip().lower()[:10]


def same(a, b):  # number equal within 0.01, or equal at Genie's own precision; text equal on the first 10 chars
    if isinstance(a, float) and isinstance(b, float):
        d = len(str(b).split(".")[1]) if "." in str(b) else 0
        return abs(a - b) <= 0.01 or round(a, d) == round(b, d)
    return a == b


def matches(expected, got):
    if len(expected) != len(got): return False, f"{len(got)} rows vs {len(expected)} expected"
    for e in expected:
        ev = [norm(x) for x in e]
        if not any(all(any(same(x, norm(y)) for y in g) for x in ev) for g in got): return False, f"no Genie row matches {e[:3]}"
    return True, "all expected values found"


def benchmark(space):
    out = []
    for b in SPEC["benchmarks"]:
        exp = sql_rows(b["sql"]); rec = {"question": b["q"], "expected": exp[:5]}
        try:
            m = W.genie.start_conversation_and_wait(space, b["q"])
            att = next((a for a in m.attachments or [] if a.query), None)
            if not att: rec.update(match=False, reason="Genie returned no query", genie_text=(m.attachments[0].text.content if m.attachments and m.attachments[0].text else "")[:200])
            else:
                res = W.genie.get_message_attachment_query_result(space, m.conversation_id, m.id, att.attachment_id)
                got = res.statement_response.result.data_array or [] if res.statement_response.result else []
                ok, why = matches(exp, got); rec.update(match=ok, reason=why, genie_sql=att.query.query, genie_result=got[:5])
        except Exception as e:
            rec.update(match=False, reason=f"error: {str(e)[:150]}")
        print(("MATCH " if rec["match"] else "MISS  ") + b["q"][:70], "|", rec["reason"]); out.append(rec); time.sleep(3)
    W.files.upload("/Volumes/nd_fe_bar_catalog/deductions/reference/genie_benchmark.json", io.BytesIO(json.dumps(out, indent=1).encode()), overwrite=True)
    print(json.dumps({"benchmarks": len(out), "matched": sum(r["match"] for r in out)}))


space = deploy(); print("space ready (ID passed to the app at deploy time, not committed)")
if A.benchmark: benchmark(space)
open(os.path.expanduser("~/.svf_genie_space_id"), "w").write(space)  # local only, for `bundle deploy --var genie_space_id=...`
