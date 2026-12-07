"""Reference data and invoice lines for Saffron Valley Foods (fictional). Used by generate.py. Deterministic."""
import numpy as np, pandas as pd

R = np.random.default_rng(20261207)
WEEKS = pd.date_range("2025-09-01", periods=65, freq="7D")
INC = pd.Timestamp("2026-03-02")            # list price increase (+4%)
TIER = {"A": 0.92, "B": 0.95, "C": 1.0}     # net price factor by customer tier
D = lambda n: pd.to_timedelta(n, unit="D")
WORDS = ("Brindle Calder Dunmore Elkhorn Fernvale Glenrock Harrowgate Ivydale Kestrel Larkmoor Marrowby Northvale "
         "Oakhaven Pinecroft Quillan Redwyn Stonebrae Thistlewood Uplands Valebrook Westmere Yarrowfield Ashcombe "
         "Birchholt Coldmere Driftholm Emberleigh Foxmere Greystow Hollowell").split()


def accounts():
    a = pd.DataFrame({"account_id": [f"C{1001+i}" for i in range(30)], "portal": ["A"] * 18 + ["B"] * 12})
    a["channel"] = np.where(a.portal == "A", "Grocery", np.where(a.index % 2, "Club", "Distributor"))
    a["account_name"] = [f"{w} {'Market' if c == 'Grocery' else c}" for w, c in zip(WORDS, a.channel)]
    a["tier"] = R.choice(list("ABC"), 30, p=[.3, .4, .3])
    a["region"] = R.choice(["East", "Central", "West"], 30)
    return a


def skus():
    cat = R.choice(["Chips", "Crackers", "Nuts", "Juice", "Sparkling Water", "Iced Tea"], 150)
    return pd.DataFrame({"sku": [f"SVF-{2001+i}" for i in range(150)], "category": cat,
                         "list_price": R.uniform(18, 45, 150).round(2)})


def price_list(sk):
    gap = set(sk.sku.sample(10, random_state=1))  # messiness: new price starts 3 days late for 10 SKUs
    rows = []
    for t, f in TIER.items():
        for s, p in zip(sk.sku, sk.list_price):
            rows.append((t, s, "2025-01-01", str((INC - D(1)).date()), round(p * f, 2)))
            rows.append((t, s, str((INC + D(3 if s in gap else 0)).date()), "2099-12-31", round(p * f * 1.04, 2)))
    return pd.DataFrame(rows, columns=["tier", "sku", "effective_from", "effective_to", "price_per_case"])


def promotions(acc, sk):
    lp = dict(zip(sk.sku, sk.list_price)); rows = []
    for q in pd.to_datetime(["2025-09-01", "2025-12-01", "2026-03-01", "2026-06-01", "2026-09-01"]):
        for a in acc.itertuples():
            for s in R.choice(sk.sku, 8, replace=False):
                st = q + D(int(R.integers(0, 70)))
                rows.append([a.account_id, s, st, st + D(int(R.integers(14, 29))),
                             round(lp[s] * TIER[a.tier] * R.uniform(.12, .30), 2),
                             R.choice(["BILLBACK", "SCAN", "OFF_INVOICE"])])
    pr = pd.DataFrame(rows, columns=["account_id", "sku", "start_date", "end_date", "rate_per_case", "promo_type"])
    ov = pr.sample(20, random_state=2).copy()  # messiness: 20 overlapping agreements for the same SKU
    ov[["start_date", "end_date"]] += D(7); ov["rate_per_case"] = (ov.rate_per_case * R.uniform(.8, 1.2, 20)).round(2)
    pr = pd.concat([pr, ov], ignore_index=True)
    pr["promo_id"] = [f"P-{10001+i}" for i in range(len(pr))]
    pr["max_cases"] = R.integers(2000, 9000, len(pr))
    return pr


def invoice_lines(acc, sk, pr, lam=4.9):
    lp = dict(zip(sk.sku, sk.list_price)); hdr, rows, inv = [], [], 1000001
    for w in WEEKS:
        for a in acc.itertuples():
            for _ in range(R.poisson(lam)):
                sd = w + D(int(R.integers(0, 5))); hdr.append((inv, a.account_id, sd))
                for ln, s in enumerate(R.choice(sk.sku, int(R.integers(1, 10)), replace=False), 1):
                    rows.append((inv, ln, a.account_id, s, sd))
                inv += 1
    li = pd.DataFrame(rows, columns=["invoice_no", "line_no", "account_id", "sku", "ship_date"])
    h = pd.DataFrame(hdr, columns=["invoice_no", "account_id", "ship_date"]).merge(pr[["account_id", "sku", "start_date", "end_date"]])
    h = h[(h.ship_date >= h.start_date) & (h.ship_date <= h.end_date)]
    h = h[R.random(len(h)) < .7].drop_duplicates(["invoice_no", "sku"])  # promoted SKUs ship during the promo
    h = h.merge(li[["invoice_no", "sku"]], how="left", indicator=True).query("_merge == 'left_only'")
    h["line_no"] = 100 + h.groupby("invoice_no").cumcount()
    li = pd.concat([li, h[["invoice_no", "line_no", "account_id", "sku", "ship_date"]]], ignore_index=True)
    li = li.merge(acc[["account_id", "tier", "portal"]]).sort_values(["invoice_no", "line_no"]).reset_index(drop=True)
    n = len(li)
    li["cases"] = np.maximum(5, R.lognormal(np.log(150), .75, n)).astype(int)
    li["list_price"] = (li.sku.map(lp) * li.tier.map(TIER) * np.where(li.ship_date >= INC, 1.04, 1.0)).round(2)
    li["over"] = R.random(n) < .055                       # our billing error -> valid pricing claim
    li["invoice_price"] = (li.list_price * np.where(li.over, 1 + R.uniform(.05, .15, n), 1)).round(2)
    li["short"] = R.random(n) < .07                       # real shortage -> valid shortage claim
    li["received"] = np.where(li.short, li.cases - np.ceil(li.cases * R.uniform(.02, .15, n)), li.cases).astype(int)
    li["delivered_at"] = li.ship_date + D(R.integers(1, 5, n))
    nopod = li.invoice_no.drop_duplicates().sample(frac=.05, random_state=3)  # messiness: POD missing for 5% of invoices
    li["has_pod"] = ~li.invoice_no.isin(nopod)
    li["k"] = np.arange(n)
    return li
