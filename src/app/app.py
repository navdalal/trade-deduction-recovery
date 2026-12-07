"""Deduction Recovery app (Databricks App, FastAPI). SQL and Genie run AS THE SIGNED-IN USER (x-forwarded-access-token), so
Unity Catalog row filters and masks apply per user. Lakebase cases are read and written with the app's identity and filtered
here by the user's persona scope (app-enforced), with every edit written to case_history."""
import html, os, re, time
from urllib.parse import quote
import psycopg, uvicorn
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem as P
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

S = os.getenv("CATALOG_SCHEMA", "nd_fe_bar_catalog.deductions"); WH = os.getenv("WAREHOUSE_ID"); SPACE = os.getenv("GENIE_SPACE_ID")
EP = os.getenv("LAKEBASE_ENDPOINT", "projects/deduction-ops/branches/production/endpoints/primary")
APP = WorkspaceClient(); HOST = APP.config.host; app = FastAPI()
STATUSES = ["NEW", "IN_REVIEW", "DISPUTED", "RECOVERED", "ACCEPTED_VALID", "WRITTEN_OFF"]
PERSONAS = {"CFO": "CFO", "DIRECTOR_CFS": "Director, CFS", "ANALYST_GROCERY": "Analyst, grocery desk", "SALES_EAST": "Sales, East"}
e = lambda v: html.escape("" if v is None else str(v))
money = lambda v: "" if v is None else f"${float(v):,.0f}"


def user(req):  # a client acting as the signed-in user
    return WorkspaceClient(host=HOST, token=req.headers.get("x-forwarded-access-token"), auth_type="pat")


def sql(req, q, **params):
    c = user(req); r = c.statement_execution.execute_statement(warehouse_id=WH, statement=q, wait_timeout="30s",
                                                               parameters=[P(name=k, value=str(v)) for k, v in params.items()])
    while r.status.state.value in ("PENDING", "RUNNING"): time.sleep(1); r = c.statement_execution.get_statement(r.statement_id)
    if r.status.state.value != "SUCCEEDED": raise RuntimeError(r.status.error.message[:300])
    cols = [x.name for x in r.manifest.schema.columns]; return [dict(zip(cols, row)) for row in (r.result.data_array or [])]


def pg():  # Lakebase with the app's identity and a short-lived OAuth credential
    host = os.getenv("PGHOST") or APP.postgres.get_endpoint(name=EP).status.hosts.host
    return psycopg.connect(host=host, dbname=os.getenv("PGDATABASE", "databricks_postgres"), user=os.getenv("PGUSER") or APP.config.client_id,
                           password=APP.postgres.generate_database_credential(endpoint=EP).token, sslmode="require")


def scope(req):  # the user's persona, read from Unity Catalog as the user
    r = sql(req, f"SELECT e.persona, p.title, p.scope_type, p.scope_value, p.can_see_pricing FROM {S}.entitlements e JOIN {S}.personas p USING (persona) WHERE e.principal = current_user()")
    return r[0] if r else {"persona": None, "title": "no access", "scope_type": "NONE", "scope_value": None, "can_see_pricing": "false"}


def where(sc):  # app-enforced Lakebase filter that mirrors the UC row filter
    t = sc["scope_type"]
    if t == "ALL": return "TRUE", []
    if t in ("PORTAL", "REGION"): return f"{t.lower()} = %s", [sc["scope_value"]]
    return "FALSE", []


mask = lambda sc, t: t if sc["can_see_pricing"] == "true" else re.sub(r"\$[0-9][0-9.,]*", "$***", t or "")


def page(req, title, body, sc=None):
    sc = sc or scope(req); who = req.headers.get("x-forwarded-email", "")
    opts = "".join(f"<option value='{k}' {'selected' if k == sc['persona'] else ''}>{v}</option>" for k, v in PERSONAS.items())
    return HTMLResponse(f"""<!doctype html><html><head><meta charset='utf-8'><title>{e(title)}</title><style>
body{{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;margin:0;background:#F9F7F4;color:#1B3139}}
header{{background:#1B3139;color:#fff;padding:12px 24px;display:flex;gap:24px;align-items:center}} header a{{color:#fff;text-decoration:none;font-weight:600}}
header .brand{{color:#FF3621;font-weight:700}} header form{{margin-left:auto;font-size:13px}} main{{padding:20px 24px}}
.tiles{{display:flex;gap:14px;flex-wrap:wrap}} .tile{{background:#fff;border:1px solid #DCE0E2;border-radius:8px;padding:14px 18px;min-width:170px}}
.tile b{{display:block;font-size:26px}} .tile span{{color:#5A6F77;font-size:13px}} table{{border-collapse:collapse;background:#fff;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid #DCE0E2;padding:7px 9px;text-align:left;vertical-align:top}} th{{background:#EEEDE9}} .src{{color:#5A6F77;font-size:12px;margin:10px 0}}
.btn{{background:#FF3621;color:#fff;border:0;padding:7px 14px;border-radius:5px;cursor:pointer}} .warn{{color:#98102A;font-weight:600}} pre{{white-space:pre-wrap;background:#fff;padding:10px;border:1px solid #DCE0E2}}
</style></head><body><header><span class='brand'>Saffron Valley Foods</span><a href='/'>Overview</a><a href='/worklist'>Worklist</a><a href='/genie'>Ask Genie</a>
<form method='post' action='/persona'>{e(who)} as <select name='persona' onchange='this.form.submit()'>{opts}</select> <i>(demo control)</i></form></header>
<main><h2>{e(title)}</h2>{body}<p class='src'>Fictional company, synthetic data. Viewing as: {e(sc['title'])}.</p></main></body></html>""")


@app.get("/health")
def health(): return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def overview(req: Request):
    k = sql(req, f"""WITH m AS (SELECT max(claim_month) AS m FROM {S}.account_kpis_monthly)
      SELECT (SELECT sum(deductions_amount) FROM {S}.account_kpis_monthly, m WHERE claim_month > add_months(m.m, -12)) AS deducted,
        (SELECT sum(flagged_disputable_amount) FROM {S}.account_kpis_monthly, m WHERE claim_month > add_months(m.m, -12)) AS flagged,
        (SELECT sum(flagged_but_auto_cleared_amount) FROM {S}.account_kpis_monthly, m WHERE claim_month > add_months(m.m, -12)) AS leakage,
        (SELECT sum(recovered_amount) FROM {S}.account_kpis_monthly, m WHERE claim_month > add_months(m.m, -12)) AS recovered,
        (SELECT sum(recoverable_amount) FROM {S}.case_status WHERE status = 'DISPUTED') AS in_dispute,
        (SELECT count(*) FROM {S}.deduction_scored WHERE claim_status = 'OPEN' AND rule_score > 0 AND days_left BETWEEN 0 AND 10) AS expiring_n,
        (SELECT sum(disputable_amount) FROM {S}.deduction_scored WHERE claim_status = 'OPEN' AND rule_score > 0 AND days_left BETWEEN 0 AND 10) AS expiring_usd,
        (SELECT count_if(status = 'RECONCILED') || ' of ' || count(*) FROM {S}.file_reconciliation) AS files_ok,
        (SELECT max(claim_date) FROM {S}.deduction_scored) AS as_of""")[0]
    tiles = [("Deducted, last 12 months", money(k["deducted"])), ("Flagged as disputable", money(k["flagged"])),
             ("Leakage: flagged but cleared unreviewed", money(k["leakage"])), ("Recovered (AR history)", money(k["recovered"])),
             ("In dispute now", money(k["in_dispute"])), (f"Expiring in 10 days ({k['expiring_n']} claims)", money(k["expiring_usd"]))]
    body = "<div class='tiles'>" + "".join(f"<div class='tile'><b>{v}</b><span>{e(t)}</span></div>" for t, v in tiles) + "</div>"
    body += f"<p>Data completeness: <b>{e(k['files_ok'])}</b> portal files reconciled to their manifests. Data as of {e(k['as_of'])}.</p>"
    body += ("<p class='src'>Journey: retailer portal files, ERP, promotion, price and delivery files &rarr; Lakeflow pipeline (bronze, silver, quarantine, "
             "reconciliation, gold) &rarr; Unity Catalog policies &rarr; model + AI dispute drafts &rarr; Lakebase case queue &rarr; Genie &rarr; this app. "
             "Tiles read the governed gold tables as you, so they change with your role.</p>")
    return page(req, "Overview for the CFO", body)


@app.get("/worklist", response_class=HTMLResponse)
def worklist(req: Request, expiring: int = 0):
    sc = scope(req); w, args = where(sc)
    q = f"SELECT deduction_key, priority_rank, account_name, deduction_type, recoverable_amount, days_left, p_invalid, rule_reasons, status FROM ops.cases WHERE {w}"
    if expiring: q += " AND days_left BETWEEN 0 AND 10"
    with pg() as cx: rows = cx.execute(q + " ORDER BY (status = 'NEW') DESC, priority_rank NULLS LAST LIMIT 100", args).fetchall()
    body = f"<p><a href='/worklist?expiring=1'>Only expiring in 10 days</a> | <a href='/worklist'>All</a> &mdash; {len(rows)} cases shown</p><table><tr><th>#</th><th>Account</th><th>Type</th><th>Disputable</th><th>Days left</th><th>Model confidence</th><th>Why</th><th>Status</th></tr>"
    for k, rk, acct, t, amt, dl, p, why, st in rows:
        body += (f"<tr><td>{e(rk)}</td><td><a href='/case/{quote(k, safe='')}'>{e(acct)}</a></td><td>{e(t)}</td><td>{money(amt)}</td><td class='{'warn' if (dl or 99) <= 10 else ''}'>{e(dl)}</td>"
                 f"<td>{'' if p is None else f'{100 * p:.0f}%'}</td><td>{e(mask(sc, why))}</td><td>{e(st)}</td></tr>")
    body += "</table><p class='src'>Source: Lakebase ops.cases, refreshed by the job; filtered by your role in the app (Lakebase has no UC row filters).</p>"
    return page(req, "Dispute worklist", body, sc)


@app.get("/case/{key:path}", response_class=HTMLResponse)
def case(req: Request, key: str):
    sc = scope(req); w, args = where(sc)
    with pg() as cx:
        c = cx.execute(f"SELECT * FROM ops.cases WHERE deduction_key = %s AND {w}", [key] + args); row = c.fetchone()
        if not row: return page(req, "Case not available for your role", "<p>This case is outside your access scope.</p>", sc)
        d = dict(zip([x.name for x in c.description], row))
        hist = cx.execute("SELECT changed_at, changed_by, source, field, old_value, new_value FROM ops.case_history WHERE deduction_key = %s ORDER BY id", [key]).fetchall()
    ev = sql(req, f"SELECT invoice_no, sku, ship_date, cases, claimed_rate, agreed_rate, contract_price, invoice_price, cases_shipped, cases_received FROM {S}.deduction_scored WHERE deduction_key = :k", k=key)
    body = f"<p><b>{e(d['account_name'])}</b> &middot; claim {e(d['claim_id'])} &middot; {e(d['deduction_type'])} &middot; claimed {money(d['amount'])} &middot; disputable <b>{money(d['recoverable_amount'])}</b> &middot; {e(d['days_left'])} days left</p>"
    body += "<h3>Evidence (governed claim row, read as you)</h3><table><tr>" + "".join(f"<th>{e(c)}</th>" for c in (ev[0] if ev else {})) + "</tr><tr>" + "".join(f"<td>{e(v) if v is not None else '<i>masked or n/a</i>'}</td>" for v in (ev[0].values() if ev else [])) + "</tr></table>"
    body += f"<p>Findings: {e(mask(sc, d['rule_reasons']))}</p><h3>AI-drafted dispute ({e(d['dispute_reason'])}) &mdash; review before sending</h3><pre>{e(mask(sc, d['ai_dispute_note']) or 'No draft: not in the top 50 this week.')}</pre>"
    sel = "".join(f"<option {'selected' if s == d['status'] else ''}>{s}</option>" for s in STATUSES)
    body += (f"<h3>Action</h3><form method='post'><label>Status <select name='status'>{sel}</select></label> <label>Owner <input name='owner' value='{e(d['owner'])}'></label> "
             f"<label>Disputed on <input type='date' name='disputed_at' value='{e(d['disputed_at'])}'></label><br><br><textarea name='notes' rows='3' cols='90'>{e(d['notes'])}</textarea><br><button class='btn'>Save</button></form>")
    body += "<h3>History</h3><table><tr><th>When</th><th>Who</th><th>Source</th><th>Field</th><th>From</th><th>To</th></tr>" + "".join("<tr>" + "".join(f"<td>{e(x)}</td>" for x in h) + "</tr>" for h in hist) + "</table>"
    return page(req, "Case", body, sc)


@app.post("/case/{key:path}")
def save(req: Request, key: str, status: str = Form(...), owner: str = Form(""), notes: str = Form(""), disputed_at: str = Form("")):
    sc = scope(req); w, args = where(sc); who = req.headers.get("x-forwarded-email", "app-user")
    new = {"status": status if status in STATUSES else "NEW", "owner": owner or None, "notes": notes or None, "disputed_at": disputed_at or None}
    with pg() as cx:
        c = cx.execute(f"SELECT status, owner, notes, disputed_at::text FROM ops.cases WHERE deduction_key = %s AND {w} FOR UPDATE", [key] + args); old = c.fetchone()
        if old:
            for f, o in zip(new, old):
                if (o or None) != new[f]: cx.execute("INSERT INTO ops.case_history (deduction_key, changed_by, source, field, old_value, new_value) VALUES (%s, %s, 'app', %s, %s, %s)", [key, who, f, o, new[f]])
            cx.execute("UPDATE ops.cases SET status = %s, owner = %s, notes = %s, disputed_at = %s, updated_by = %s, updated_at = now() WHERE deduction_key = %s", list(new.values()) + [who, key])
    return RedirectResponse(f"/case/{quote(key, safe='')}", status_code=303)


@app.get("/genie", response_class=HTMLResponse)
def genie_form(req: Request, q: str = ""):
    body = "<form method='get'><input name='q' size='90' value='" + e(q) + "'> <button class='btn'>Ask</button></form><p>Try: " + " | ".join(
        f"<a href='/genie?q={e(s)}'>{e(s)}</a>" for s in ["How many open claims expire in the next 10 days, and what are they worth?", "How many cases are in each status in the dispute queue?",
                                                            "Which 5 accounts have the most disputable deduction dollars?"]) + "</p>"
    if q:
        c = user(req); m = c.genie.start_conversation_and_wait(SPACE, q)
        for a in m.attachments or []:
            if a.text: body += f"<p>{e(a.text.content)}</p>"
            if a.query:
                r = c.genie.get_message_attachment_query_result(SPACE, m.conversation_id, m.id, a.attachment_id).statement_response
                cols = [x.name for x in r.manifest.schema.columns]; data = (r.result.data_array or [])[:50] if r.result else []
                body += f"<p>{e(a.query.description)}</p><table><tr>" + "".join(f"<th>{e(x)}</th>" for x in cols) + "</tr>" + "".join("<tr>" + "".join(f"<td>{e(v)}</td>" for v in row) + "</tr>" for row in data) + "</table>"
                body += f"<details><summary>SQL Genie ran (as you)</summary><pre>{e(a.query.query)}</pre></details>"
    return page(req, "Ask Genie", body)


@app.post("/persona")
def persona(req: Request, persona: str = Form(...)):  # demo control: switch your own entitlement row
    if persona in PERSONAS: sql(req, f"UPDATE {S}.entitlements SET persona = :p WHERE principal = current_user()", p=persona)
    return RedirectResponse(req.headers.get("referer", "/"), status_code=303)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("DATABRICKS_APP_PORT", "8000")))
