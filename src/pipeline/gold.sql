-- Gold: completeness per file, every deduction validated against invoice / promotion / price / delivery, monthly KPIs.

-- Completeness: what each portal said it sent (manifest) vs what landed, loaded, was quarantined or was a re-send.
CREATE OR REFRESH MATERIALIZED VIEW file_reconciliation (
  CONSTRAINT file_reconciled EXPECT (status = 'RECONCILED'))
COMMENT 'One row per portal file: manifest count and $ vs landed, loaded, quarantined and duplicate rows. RECONCILED or BREAK.' AS
WITH landed AS (
  SELECT _file_name, portal, count(*) AS landed_rows,
    sum(CASE WHEN claim_id IS NOT NULL AND amount > 0 AND claim_date IS NOT NULL AND deduction_type IS NOT NULL THEN amount END) AS landed_valid_amount
  FROM silver_deductions_conformed GROUP BY ALL),
loaded AS (SELECT _file_name, count(*) AS loaded_rows FROM silver_deductions GROUP BY ALL),
quar AS (SELECT _file_name, count(*) AS quarantined_rows FROM silver_quarantine GROUP BY ALL)
SELECT coalesce(m.file_name, l._file_name) AS file_name, coalesce(m.portal, l.portal) AS portal, to_date(m.week) AS file_week,
  m.record_count AS manifest_rows, coalesce(l.landed_rows, 0) AS landed_rows, coalesce(ld.loaded_rows, 0) AS loaded_rows,
  coalesce(q.quarantined_rows, 0) AS quarantined_rows,
  coalesce(l.landed_rows, 0) - coalesce(ld.loaded_rows, 0) - coalesce(q.quarantined_rows, 0) AS duplicate_rows,
  CAST(m.total_amount AS DECIMAL(14,2)) AS manifest_amount, CAST(l.landed_valid_amount AS DECIMAL(14,2)) AS landed_amount,
  CASE WHEN m.file_name IS NULL THEN 'NO_MANIFEST'
       WHEN m.record_count = coalesce(l.landed_rows, 0) AND abs(m.total_amount - coalesce(l.landed_valid_amount, 0)) < 0.01 THEN 'RECONCILED'
       WHEN l._file_name IS NULL THEN 'FILE_MISSING' ELSE 'BREAK' END AS status
FROM bronze_manifests m
FULL OUTER JOIN landed l ON m.file_name = l._file_name
LEFT JOIN loaded ld ON ld._file_name = coalesce(m.file_name, l._file_name)
LEFT JOIN quar q ON q._file_name = coalesce(m.file_name, l._file_name);

-- Every deduction matched to its invoice line, promotion agreement, contract price and proof of delivery,
-- with named validation flags and an explainable rule score (points per flag).
CREATE OR REFRESH MATERIALIZED VIEW deduction_validation
COMMENT 'One row per deduction with matched evidence, named validation flags, rule score and dispute deadline.' AS
WITH d AS (
  SELECT d.*, a.account_name, a.channel, a.tier, a.region, i.ship_date, i.cases AS invoiced_cases, i.invoice_price,
    p.price_per_case AS contract_price, pod.cases_shipped, pod.cases_received, pod.delivered_at
  FROM silver_deductions d
  LEFT JOIN silver_accounts a USING (account_id)
  LEFT JOIN silver_invoices i ON i.invoice_no = d.invoice_no AND i.sku = d.sku
  LEFT JOIN silver_price_list p ON p.tier = a.tier AND p.sku = d.sku AND i.ship_date BETWEEN p.effective_from AND p.effective_to
  LEFT JOIN silver_pod pod ON pod.invoice_no = d.invoice_no AND pod.sku = d.sku),
promo AS (
  SELECT d.deduction_key,
    max(CASE WHEN d.ship_date BETWEEN p.start_date AND p.end_date THEN p.rate_per_case END) AS agreed_rate,
    min(greatest(datediff(p.start_date, d.ship_date), datediff(d.ship_date, p.end_date), 0)) AS days_outside_window,
    count(p.promo_id) AS promos_for_sku
  FROM d LEFT JOIN silver_promotions p ON p.account_id = d.account_id AND p.sku = d.sku
  GROUP BY d.deduction_key),
dup AS (
  SELECT a.deduction_key, min(b.deduction_key) AS duplicate_of
  FROM silver_deductions a JOIN silver_deductions b
    ON a.account_id = b.account_id AND a.invoice_no = b.invoice_no AND a.sku = b.sku AND a.deduction_type = b.deduction_type
   AND a.deduction_key <> b.deduction_key AND abs(a.amount - b.amount) <= 0.03 * a.amount
   AND (b.claim_date < a.claim_date OR (b.claim_date = a.claim_date AND b.deduction_key < a.deduction_key))
  GROUP BY a.deduction_key),
asof AS (SELECT max(claim_date) AS as_of_date FROM silver_deductions),
f AS (
  SELECT d.*, p.agreed_rate, p.days_outside_window, p.promos_for_sku, dup.duplicate_of, asof.as_of_date,
    coalesce(d.invoice_no IS NULL, false) AS f_missing_invoice_ref,
    coalesce(d.invoice_no IS NOT NULL AND d.ship_date IS NULL, false) AS f_unmatched_invoice,
    coalesce(dup.duplicate_of IS NOT NULL, false) AS f_duplicate,
    coalesce(d.deduction_type = 'PROMO' AND p.agreed_rate IS NOT NULL AND d.claimed_rate > p.agreed_rate + 0.01, false) AS f_rate_above_agreement,
    coalesce(d.deduction_type = 'PROMO' AND p.agreed_rate IS NULL AND p.promos_for_sku > 0 AND p.days_outside_window > 7, false) AS f_outside_promo_window,
    coalesce(d.deduction_type = 'PROMO' AND d.ship_date IS NOT NULL AND coalesce(p.promos_for_sku, 0) = 0, false) AS f_no_promotion,
    coalesce(d.deduction_type = 'SHORTAGE' AND d.cases_received IS NOT NULL AND d.cases_received >= d.cases_shipped, false) AS f_full_delivery,
    coalesce(d.deduction_type = 'PRICING' AND d.contract_price IS NOT NULL AND abs(d.invoice_price - d.contract_price) < 0.01, false) AS f_price_matches_list
  FROM d LEFT JOIN promo p USING (deduction_key) LEFT JOIN dup USING (deduction_key) CROSS JOIN asof)
SELECT *,
  40 * int(f_duplicate) + 35 * int(f_full_delivery) + 35 * int(f_price_matches_list) + 35 * int(f_no_promotion)
    + 30 * int(f_rate_above_agreement) + 25 * int(f_outside_promo_window) AS rule_score,
  concat_ws(', ', CASE WHEN f_duplicate THEN concat('duplicate of ', duplicate_of) END,
    CASE WHEN f_rate_above_agreement THEN concat('claimed $', claimed_rate, '/case vs agreed $', agreed_rate) END,
    CASE WHEN f_outside_promo_window THEN concat('shipped ', days_outside_window, ' days outside promo window') END,
    CASE WHEN f_no_promotion THEN 'no promotion on file for this SKU and account' END,
    CASE WHEN f_full_delivery THEN concat('POD shows ', cases_received, ' of ', cases_shipped, ' cases received') END,
    CASE WHEN f_price_matches_list THEN concat('invoiced $', invoice_price, ' = contract $', contract_price) END) AS rule_reasons,
  CAST(CASE WHEN f_rate_above_agreement AND NOT (f_duplicate OR f_full_delivery OR f_price_matches_list OR f_no_promotion OR f_outside_promo_window)
            THEN cases * (claimed_rate - agreed_rate)
            WHEN f_duplicate OR f_full_delivery OR f_price_matches_list OR f_no_promotion OR f_outside_promo_window THEN amount
            ELSE 0 END AS DECIMAL(12,2)) AS disputable_amount,
  date_add(claim_date, CASE portal WHEN 'A' THEN 45 ELSE 60 END) AS dispute_deadline,
  datediff(date_add(claim_date, CASE portal WHEN 'A' THEN 45 ELSE 60 END), as_of_date) AS days_left,
  date_trunc('MONTH', claim_date) AS claim_month
FROM f;

CREATE OR REFRESH MATERIALIZED VIEW account_kpis_monthly
WITH ROW FILTER nd_fe_bar_catalog.deductions.f_account_visible ON (portal, region)
COMMENT 'One row per account and month: deductions, rule-flagged disputable $, and (from AR history) recovered $ and days to resolve.' AS
SELECT v.account_id, v.account_name, v.channel, v.portal, v.region, v.claim_month,
  count(*) AS deductions, CAST(sum(v.amount) AS DECIMAL(14,2)) AS deductions_amount,
  count_if(v.rule_score > 0) AS flagged_deductions, CAST(sum(v.disputable_amount) AS DECIMAL(14,2)) AS flagged_disputable_amount,
  count_if(h.reviewed) AS reviewed_deductions, CAST(coalesce(sum(h.recovered_amount), 0) AS DECIMAL(14,2)) AS recovered_amount,
  CAST(sum(CASE WHEN h.outcome = 'AUTO_CLEARED' THEN v.disputable_amount END) AS DECIMAL(14,2)) AS flagged_but_auto_cleared_amount,
  round(avg(CASE WHEN h.reviewed THEN datediff(h.resolved_at, v.claim_date) END), 1) AS avg_days_to_resolve_reviewed
FROM deduction_validation v LEFT JOIN silver_ar_history h USING (deduction_key)
GROUP BY ALL;
