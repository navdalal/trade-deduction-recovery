"""Writes raw source files for Saffron Valley Foods (fictional) as each system would export them.
landing/<source>/ is what the pipeline reads; reference/holdback/ keeps the last 2 weeks for the live demo;
reference/answer_key.csv is the planted truth (never read by the pipeline). Skips if already generated unless --force true."""
import argparse, json, os, shutil, sys
import numpy as np, pandas as pd
sys.path[:0] = [os.path.dirname(os.path.abspath(globals().get("__file__", sys.argv[0]))), os.getcwd()]  # serverless has no __file__
from sources import R, WEEKS, D, accounts, skus, price_list, promotions, invoice_lines

ap = argparse.ArgumentParser()
for k in ("--catalog", "--schema", "--root", "--force", "--release"): ap.add_argument(k, default=None)
A, _ = ap.parse_known_args()
ROOT = A.root or f"/Volumes/{A.catalog}/{A.schema}"
LAND, REF = f"{ROOT}/landing", f"{ROOT}/reference"
HOLD, CUTOFF, K_BASE, SPOT = set(WEEKS[-2:]), pd.Timestamp("2026-09-01"), 35, 0.10
# planted invalid patterns and their counts (decided in P03; see USE_CASE.md section 7)
PLANT = {"rate_above_agreement": 560, "outside_promo_window": 400, "sku_not_on_promotion": 240,
         "shortage_but_full_delivery": 480, "pricing_but_price_matches_list": 320, "duplicate_resubmission": 400}
CODE = {"PROMO": ("PR01", "PROMO_ALLOWANCE"), "PRICING": ("PX02", "PRICE_DIFF"), "SHORTAGE": ("SH03", "SHORT_SHIP")}
MEMO = {"PROMO": "Billback per promo agreement", "PRICING": "Price diff vs cost file", "SHORTAGE": "Short on receipt per DC count"}


def write(df, src, name, week=None, fmt="csv"):
    d = f"{REF}/holdback/{src}" if week in HOLD else f"{LAND}/{src}"
    os.makedirs(d, exist_ok=True)
    if fmt == "csv": df.to_csv(f"{d}/{name}", index=False)
    else: df.to_json(f"{d}/{name}", orient="records", lines=True, date_format="iso")


def pick(df, n, small=True):  # invalid claims favour smaller lines (stated size-skew assumption)
    w = (1 / np.sqrt(df.cases.to_numpy(float))) if small else np.ones(len(df))
    if n > len(df): print(f"WARN pool {len(df)} < {n}")
    return df.iloc[R.choice(len(df), size=min(n, len(df)), replace=False, p=w / w.sum())]


def claims(acc, pr, li):
    m = li.merge(pr[["account_id", "sku", "start_date", "end_date", "rate_per_case"]])
    inwin = m[(m.ship_date >= m.start_date) & (m.ship_date <= m.end_date)].groupby("k").rate_per_case.max()
    after = m[(m.ship_date > m.end_date) & ~m.k.isin(inwin.index)].copy()
    after["gap"] = (after.ship_date - after.end_date).dt.days
    promo_l = li.loc[inwin.index].assign(r=inwin.values)
    full = li[~li.short & li.has_pod]; dc = acc.account_id.sample(3, random_state=4); C = []
    def add(v, typ, cases, rate, amt, pat, inv):
        C.append(pd.DataFrame({"k": v.k.values, "type": typ, "cases": np.asarray(cases), "rate": rate, "amount": np.round(amt, 2),
                               "pattern": pat, "invalid_amount": np.round(inv, 2)}))
    v = promo_l[R.random(len(promo_l)) < .75]; add(v, "PROMO", v.cases, v.r, v.cases * v.r, "valid", 0)
    v = li[li.short & (R.random(len(li)) < .95)]; c = v.cases - v.received; add(v, "SHORTAGE", c, None, c * v.invoice_price, "valid", 0)
    v = li[li.over]; add(v, "PRICING", v.cases, None, (v.invoice_price - v.list_price) * v.cases, "valid", 0)
    # valid look-alikes: trip a rule but are valid for reasons not in the data
    v = pick(after[after.gap.between(8, 14) & (after.portal == "B")].drop_duplicates("k"), 60, False)
    add(v, "PROMO", v.cases, v.rate_per_case, v.cases * v.rate_per_case, "lookalike_extension", 0)
    v = pick(full[full.account_id.isin(dc)], 50, False); c = np.ceil(v.cases * R.uniform(.02, .08, len(v)))
    add(v, "SHORTAGE", c, None, c * v.invoice_price, "lookalike_concealed_shortage", 0)
    v = pick(li[~li.over & (li.tier == "A")], 40, False); a = v.cases * v.list_price * R.uniform(.05, .10, len(v))
    add(v, "PRICING", v.cases, None, a, "lookalike_contract_price", 0)
    # planted invalid patterns
    v = pick(promo_l, PLANT["rate_above_agreement"]); cr = (v.r * R.uniform(1.25, 1.8, len(v))).round(2)
    add(v, "PROMO", v.cases, cr, v.cases * cr, "rate_above_agreement", v.cases * (cr - v.r))
    v = pick(after[after.gap.between(8, 45)].drop_duplicates("k"), PLANT["outside_promo_window"])
    add(v, "PROMO", v.cases, v.rate_per_case, v.cases * v.rate_per_case, "outside_promo_window", v.cases * v.rate_per_case)
    keys = pr.set_index(["account_id", "sku"]).index
    v = pick(li[~li.set_index(["account_id", "sku"]).index.isin(keys)], PLANT["sku_not_on_promotion"])
    r = (v.list_price * R.uniform(.12, .30, len(v))).round(2); add(v, "PROMO", v.cases, r, v.cases * r, "sku_not_on_promotion", v.cases * r)
    v = pick(full[~full.account_id.isin(dc)], PLANT["shortage_but_full_delivery"]); c = np.ceil(v.cases * R.uniform(.02, .10, len(v)))
    add(v, "SHORTAGE", c, None, c * v.invoice_price, "shortage_but_full_delivery", c * v.invoice_price)
    v = pick(li[~li.over], PLANT["pricing_but_price_matches_list"]); a = v.cases * v.list_price * R.uniform(.05, .12, len(v))
    add(v, "PRICING", v.cases, None, a, "pricing_but_price_matches_list", a)
    cl = pd.concat(C, ignore_index=True).merge(li[["k", "invoice_no", "account_id", "portal", "sku", "ship_date"]])
    cl["claim_date"] = cl.ship_date + D(R.integers(7, 36, len(cl)))
    dup = pick(cl[cl.pattern == "valid"], PLANT["duplicate_resubmission"]).copy()
    dup["claim_date"] += D(R.integers(7, 36, len(dup))); j = np.arange(len(dup)) < len(dup) // 5
    dup.loc[dup.index[j], "amount"] = (dup.amount[j] * R.uniform(.97, 1.03, j.sum())).round(2)  # 20% re-keyed amounts
    cl = pd.concat([cl, dup.assign(pattern="duplicate_resubmission", invalid_amount=dup.amount)], ignore_index=True)
    cl["week"] = cl.claim_date - D(cl.claim_date.dt.dayofweek)
    cl = cl[cl.week <= WEEKS[-1]].sort_values(["claim_date", "k"]).reset_index(drop=True)
    late = set(WEEKS[R.choice(range(5, 60), 3, replace=False)])  # 3 Portal B files arrive a week late
    cl["file_week"] = cl.week + D(np.where((cl.portal == "B") & cl.week.isin(late), 7, 0))
    cl["claim_no"] = np.where(cl.portal == "A", "A" + (5000000 + cl.index).astype(str), "CLM-" + (10000000 + cl.index).astype(str))
    cl["inv_ref"] = np.where(R.random(len(cl)) < .015, None, cl.invoice_no.astype(str))
    cl["is_invalid"] = ~cl.pattern.str.match("valid|lookalike"); cl["delivered"] = True
    return cl


def portal_files(cl):
    man, brk, n_junk = [], WEEKS[20], 0
    for fw in sorted(cl.file_week.unique()):
        g = cl[(cl.file_week == fw) & (cl.portal == "A")]
        f = pd.DataFrame({"DED_NO": g.claim_no, "INV_REF": g.inv_ref, "CUST_NO": g.account_id,
                          "CLAIM_DT": g.claim_date.dt.strftime("%m/%d/%Y"), "DED_AMT": g.amount.map(lambda x: f"${x:,.2f}"),
                          "REASON_CD": g.type.map(lambda t: CODE[t][0]), "ITEM_NO": g.sku, "QTY_CS": g.cases.astype(int),
                          "CLAIM_RATE": g.rate, "MEMO": g.type.map(MEMO)})
        f.loc[f.sample(frac=.03, random_state=5).index, "REASON_CD"] = f.REASON_CD.str.lower() + "  "
        tot = g.amount.sum()
        prev = cl[(cl.file_week == fw - D(7)) & (cl.portal == "A")]
        if len(prev) and WEEKS.get_loc(fw) % 8 == 4:  # portal re-sends 8 rows from last week, same DED_NO
            f = pd.concat([f, _rows(prev.head(8))]); tot += prev.head(8).amount.sum()
        if WEEKS.get_loc(fw) % 7 == 3 and n_junk < 45:  # malformed rows the pipeline must quarantine
            j = f.head(5).copy(); j["DED_AMT"] = ["N/A", "$0.00", "-$45.10", "1,2O0.00", "$310.00"]
            j.index = range(-n_junk - 5, -n_junk); j.iloc[4, 0] = None; j["DED_NO"] = j.DED_NO.where(j.DED_NO.isna(), "X" + j.DED_NO.astype(str)); f = pd.concat([f, j]); n_junk += 5
        n = len(f)
        if fw == brk:  # file arrives 3 records short of its manifest
            drop = g.index[:3]; cl.loc[drop, "delivered"] = False; f = f.drop(drop)
        write(f, "portal_a", f"remit_{fw.date()}.csv", fw); man.append({"file_name": f"remit_{fw.date()}.csv", "portal": "A",
               "week": str(fw.date()), "record_count": n, "total_amount": round(float(tot), 2), "_w": fw})
        g = cl[(cl.file_week == fw) & (cl.portal == "B")]
        f = pd.DataFrame({"claimNumber": g.claim_no, "invoiceNumber": g.inv_ref, "accountId": g.account_id, "claimDate": g.claim_date,
                          "amount": g.amount, "type": g.type.map(lambda t: CODE[t][1]), "sku": g.sku, "cases": g.cases.astype(int),
                          "ratePerCase": g.rate, "backupText": g.type.map(MEMO) + " ref " + g.inv_ref.fillna("n/a")})
        write(f, "portal_b", f"claims_{fw.date()}.json", fw, "json"); man.append({"file_name": f"claims_{fw.date()}.json",
               "portal": "B", "week": str(fw.date()), "record_count": len(f), "total_amount": round(float(g.amount.sum()), 2), "_w": fw})
    return man


def _rows(p):
    return pd.DataFrame({"DED_NO": p.claim_no, "INV_REF": p.inv_ref, "CUST_NO": p.account_id, "CLAIM_DT": p.claim_date.dt.strftime("%m/%d/%Y"),
                         "DED_AMT": p.amount.map(lambda x: f"${x:,.2f}"), "REASON_CD": p.type.map(lambda t: CODE[t][0]), "ITEM_NO": p.sku,
                         "QTY_CS": p.cases.astype(int), "CLAIM_RATE": p.rate, "MEMO": p.type.map(MEMO)})


def ar_history(cl):  # what the team did in months 1-12 under today's rule (>= $500, largest first, K per week) + SPOT share of spot checks
    h = cl[(cl.claim_date < CUTOFF) & cl.delivered].copy()
    rk = h[h.amount >= 500].groupby("week").amount.rank(ascending=False, method="first")
    h["reviewed"] = h.index.isin(rk[rk <= K_BASE].index) | (R.random(len(h)) < SPOT)
    u = R.random(len(h))
    h["outcome"] = np.select([~h.reviewed, h.is_invalid & (u < .80), h.is_invalid & (u < .95), ~h.is_invalid & (u < .03)],
                             ["AUTO_CLEARED", "RECOVERED", "DISPUTE_LOST", "DISPUTE_LOST"], "ACCEPTED_VALID")
    h["recovered_amount"] = np.where(h.outcome == "RECOVERED", h.invalid_amount, 0.0)
    h["resolved_at"] = h.claim_date + D(R.integers(20, 71, len(h)))
    note = {"AUTO_CLEARED": "cleared without review", "RECOVERED": "dispute accepted by retailer", "DISPUTE_LOST": "retailer rejected dispute",
            "ACCEPTED_VALID": "validated against backup"}
    h["analyst_note"] = h.outcome.map(note)
    return h[h.resolved_at < CUTOFF]


def release_next_week():  # demo: land the earliest held-back week, data files first and the manifests last (the trigger watches manifests)
    hb = f"{REF}/holdback"; weeks = sorted({f[-15:-5] if f.endswith(".json") else f[-14:-4] for d in os.listdir(hb) for f in os.listdir(f"{hb}/{d}")})
    if not weeks: print(json.dumps({"released": None, "reason": "no held-back weeks left"})); return
    wk, moved = weeks[0], []
    for d in sorted(os.listdir(hb), key=lambda x: x == "manifests"):
        for f in sorted(os.listdir(f"{hb}/{d}")):
            if wk in f: os.makedirs(f"{LAND}/{d}", exist_ok=True); shutil.copyfile(f"{hb}/{d}/{f}", f"{LAND}/{d}/{f}"); os.remove(f"{hb}/{d}/{f}"); moved.append(f"{d}/{f}")  # copy = fresh mtime, so the file-arrival trigger sees it
    print(json.dumps({"released_week": wk, "files": moved, "weeks_left": weeks[1:]}))


def main():
    if os.path.exists(f"{REF}/summary.json") and str(A.force).lower() != "true":
        print(open(f"{REF}/summary.json").read()); return
    for d in (LAND, REF): shutil.rmtree(d, ignore_errors=True)
    acc, sk = accounts(), skus(); pr = promotions(acc, sk); li = invoice_lines(acc, sk, pr); cl = claims(acc, pr, li)
    write(acc.drop(columns="portal"), "accounts", "accounts.csv"); write(price_list(sk), "price_list", "price_list.csv")
    write(pr.assign(start_date=pr.start_date.dt.date.astype(str), end_date=pr.end_date.dt.date.astype(str)), "promotions", "promotions.json", fmt="json")
    li["week"] = li.ship_date - D(li.ship_date.dt.dayofweek); li["dweek"] = li.delivered_at - D(li.delivered_at.dt.dayofweek)
    icol = ["invoice_no", "line_no", "account_id", "sku", "ship_date", "cases", "list_price", "invoice_price"]
    for w, g in li.groupby("week"):
        write(g[icol].assign(ship_date=g.ship_date.dt.date), "erp_invoices", f"invoices_{w.date()}.csv", w)
        if WEEKS.get_loc(w) in (22, 23, 24, 25): write(g[icol].assign(ship_date=g.ship_date.dt.date), "erp_invoices", f"invoices_{w.date()}_resend.csv", w)
    for w, g in li[li.has_pod].groupby("dweek"):
        write(g.assign(cases_shipped=g.cases, cases_received=g.received)[["invoice_no", "sku", "delivered_at", "cases_shipped", "cases_received"]],
              "pod", f"pod_{w.date()}.csv", w if w in HOLD else None)
    man = portal_files(cl); ar = ar_history(cl)
    write(ar.rename(columns={"claim_no": "deduction_ref"})[["deduction_ref", "portal", "reviewed", "outcome", "resolved_at", "recovered_amount", "analyst_note"]],
          "ar_history", "ar_history_2026-09-01.csv")
    for m in man:  # manifests last: the job's file-arrival trigger watches this folder
        w = m.pop("_w"); write(pd.DataFrame([m]), "manifests", f"{m['portal']}_{m['week']}.json", w, "json")
    cl["holdback"] = cl.file_week.isin(HOLD)
    cl[["claim_no", "portal", "account_id", "invoice_no", "sku", "type", "pattern", "is_invalid", "amount", "invalid_amount", "claim_date",
        "delivered", "holdback"]].to_csv(f"{REF}/answer_key.csv", index=False)
    hist = cl[cl.claim_date < CUTOFF]; inv = cl[cl.is_invalid]; gross = float((li.cases * li.invoice_price).sum())
    s = {"seed": 20261207, "weeks": len(WEEKS), "holdback_weeks": [str(w.date()) for w in sorted(HOLD)], "accounts": len(acc), "skus": len(sk),
         "invoice_lines": len(li), "promotions": len(pr), "claims": len(cl), "invalid_claims": int(cl.is_invalid.sum()),
         "pattern_counts": cl.pattern.value_counts().to_dict(), "gross_sales": round(gross), "deductions_amount": round(float(cl.amount.sum())),
         "deductions_pct_of_sales": round(100 * cl.amount.sum() / gross, 2), "invalid_amount": round(float(inv.invalid_amount.sum())),
         "invalid_pct_of_deductions": round(100 * inv.invalid_amount.sum() / cl.amount.sum(), 2),
         "median_claim": round(float(cl.amount.median()), 2), "median_invalid_claim": round(float(inv.amount.median()), 2),
         "history_recovery_pct": round(100 * ar.recovered_amount.sum() / hist[hist.is_invalid].invalid_amount.sum(), 1),
         "ar_history_rows": len(ar), "ar_reviewed_rows": int(ar.reviewed.sum()), "undelivered_claims": int((~cl.delivered).sum())}
    json.dump(s, open(f"{REF}/summary.json", "w"), indent=1); print(json.dumps(s))


release_next_week() if str(A.release).lower() == "next" else main()
