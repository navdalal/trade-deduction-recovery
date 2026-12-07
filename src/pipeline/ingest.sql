-- Bronze: every source read incrementally with Auto Loader, kept as landed, plus source file and load time.
-- Silver: the two portal formats conformed into one deduction table (two flows), quality rules, quarantine, dedup.

CREATE OR REFRESH STREAMING TABLE bronze_portal_a COMMENT 'Portal A (grocery chains) weekly remittance rows, as landed.' AS
SELECT *, _metadata.file_path AS _source_file, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/portal_a/', format => 'csv', header => true,
  schema => 'DED_NO STRING, INV_REF STRING, CUST_NO STRING, CLAIM_DT STRING, DED_AMT STRING, REASON_CD STRING, ITEM_NO STRING, QTY_CS STRING, CLAIM_RATE STRING, MEMO STRING');

CREATE OR REFRESH STREAMING TABLE bronze_portal_b COMMENT 'Portal B (distributors, club) weekly claim records, as landed.' AS
SELECT *, _metadata.file_path AS _source_file, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/portal_b/', format => 'json',
  schema => 'claimNumber STRING, invoiceNumber STRING, accountId STRING, claimDate STRING, amount DOUBLE, type STRING, sku STRING, cases INT, ratePerCase DOUBLE, backupText STRING');

CREATE OR REFRESH STREAMING TABLE bronze_manifests COMMENT 'Control totals sent by each portal per file (record count and $ total).' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/manifests/', format => 'json',
  schema => 'file_name STRING, portal STRING, week STRING, record_count BIGINT, total_amount DOUBLE');

CREATE OR REFRESH STREAMING TABLE bronze_invoices COMMENT 'ERP invoice lines, as landed (includes a re-sent month).' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/erp_invoices/', format => 'csv', header => true,
  schema => 'invoice_no STRING, line_no INT, account_id STRING, sku STRING, ship_date DATE, cases INT, list_price DOUBLE, invoice_price DOUBLE');

CREATE OR REFRESH STREAMING TABLE bronze_pod COMMENT 'Proof of delivery by invoice and SKU, as landed.' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/pod/', format => 'csv', header => true,
  schema => 'invoice_no STRING, sku STRING, delivered_at STRING, cases_shipped INT, cases_received INT');

CREATE OR REFRESH STREAMING TABLE bronze_promotions COMMENT 'Trade promotion agreements from the TPM system, as landed.' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/promotions/', format => 'json',
  schema => 'account_id STRING, sku STRING, start_date STRING, end_date STRING, rate_per_case DOUBLE, promo_type STRING, promo_id STRING, max_cases BIGINT');

CREATE OR REFRESH STREAMING TABLE bronze_price_list COMMENT 'Net price list by customer tier and effective dates, as landed.' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/price_list/', format => 'csv', header => true,
  schema => 'tier STRING, sku STRING, effective_from DATE, effective_to DATE, price_per_case DOUBLE');

CREATE OR REFRESH STREAMING TABLE bronze_accounts COMMENT 'Customer accounts from CRM, as landed.' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/accounts/', format => 'csv', header => true,
  schema => 'account_id STRING, channel STRING, account_name STRING, tier STRING, region STRING');

CREATE OR REFRESH STREAMING TABLE bronze_ar_history COMMENT 'AR resolution history for past deductions (labels for the model).' AS
SELECT *, _metadata.file_name AS _file_name, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/ar_history/', format => 'csv', header => true,
  schema => 'deduction_ref STRING, portal STRING, reviewed STRING, outcome STRING, resolved_at DATE, recovered_amount DOUBLE, analyst_note STRING');

-- One conformed deduction table fed by one flow per portal (different field names and codes for the same thing).
CREATE OR REFRESH STREAMING TABLE silver_deductions_conformed (
  portal STRING, claim_id STRING, invoice_no STRING, account_id STRING, claim_date DATE, amount DECIMAL(12,2), amount_raw STRING,
  deduction_type STRING, reason_code_raw STRING, sku STRING, cases INT, claimed_rate DECIMAL(10,2), memo STRING,
  _source_file STRING, _file_name STRING, _ingested_at TIMESTAMP)
COMMENT 'Both portals in one shape; not yet validated or deduplicated.';

CREATE FLOW conform_portal_a AS INSERT INTO silver_deductions_conformed BY NAME
SELECT 'A' AS portal, nullif(trim(DED_NO), '') AS claim_id, nullif(trim(INV_REF), '') AS invoice_no, trim(CUST_NO) AS account_id,
  try_to_date(CLAIM_DT, 'MM/dd/yyyy') AS claim_date, try_cast(regexp_replace(DED_AMT, '[$,]', '') AS DECIMAL(12,2)) AS amount,
  DED_AMT AS amount_raw,
  CASE upper(trim(REASON_CD)) WHEN 'PR01' THEN 'PROMO' WHEN 'PX02' THEN 'PRICING' WHEN 'SH03' THEN 'SHORTAGE' END AS deduction_type,
  REASON_CD AS reason_code_raw, trim(ITEM_NO) AS sku, try_cast(QTY_CS AS INT) AS cases,
  try_cast(CLAIM_RATE AS DECIMAL(10,2)) AS claimed_rate, MEMO AS memo, _source_file, _file_name, _ingested_at
FROM STREAM(bronze_portal_a);

CREATE FLOW conform_portal_b AS INSERT INTO silver_deductions_conformed BY NAME
SELECT 'B' AS portal, nullif(trim(claimNumber), '') AS claim_id, nullif(trim(invoiceNumber), '') AS invoice_no, trim(accountId) AS account_id,
  to_date(try_to_timestamp(claimDate)) AS claim_date, CAST(amount AS DECIMAL(12,2)) AS amount, CAST(amount AS STRING) AS amount_raw,
  CASE upper(trim(type)) WHEN 'PROMO_ALLOWANCE' THEN 'PROMO' WHEN 'PRICE_DIFF' THEN 'PRICING' WHEN 'SHORT_SHIP' THEN 'SHORTAGE' END AS deduction_type,
  type AS reason_code_raw, trim(sku) AS sku, cases, CAST(ratePerCase AS DECIMAL(10,2)) AS claimed_rate, backupText AS memo,
  _source_file, _file_name, _ingested_at
FROM STREAM(bronze_portal_b);

-- Valid deductions: quality rules (decision 4), and re-sent claim numbers kept once.
CREATE OR REFRESH MATERIALIZED VIEW silver_deductions (
  CONSTRAINT claim_id_present EXPECT (claim_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT amount_parseable EXPECT (amount IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT amount_positive EXPECT (amount > 0) ON VIOLATION DROP ROW,
  CONSTRAINT claim_date_parseable EXPECT (claim_date IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT known_deduction_type EXPECT (deduction_type IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT invoice_ref_present EXPECT (invoice_no IS NOT NULL))
COMMENT 'One row per valid deduction claim from either portal. Missing invoice refs are kept (warn) and flagged downstream.' AS
SELECT concat(portal, '|', claim_id) AS deduction_key, *
FROM silver_deductions_conformed
QUALIFY claim_id IS NULL OR row_number() OVER (PARTITION BY portal, claim_id ORDER BY _ingested_at, _source_file) = 1;

CREATE OR REFRESH MATERIALIZED VIEW silver_quarantine COMMENT 'Rejected deduction rows, each with the reason. Nothing is dropped silently.' AS
SELECT portal, claim_id, account_id, amount_raw, reason_code_raw, _file_name,
  CASE WHEN claim_id IS NULL THEN 'missing claim id' WHEN amount IS NULL THEN concat('amount not parseable: ', amount_raw)
       WHEN amount <= 0 THEN 'amount not positive' WHEN claim_date IS NULL THEN 'claim date not parseable'
       ELSE concat('unknown reason code: ', reason_code_raw) END AS reject_reason
FROM silver_deductions_conformed
WHERE claim_id IS NULL OR amount IS NULL OR amount <= 0 OR claim_date IS NULL OR deduction_type IS NULL;

CREATE OR REFRESH MATERIALIZED VIEW silver_invoices (
  CONSTRAINT positive_cases EXPECT (cases > 0) ON VIOLATION DROP ROW,
  CONSTRAINT positive_price EXPECT (invoice_price > 0) ON VIOLATION DROP ROW)
COMMENT 'One row per invoice line; the re-sent ERP month is deduplicated.' AS
SELECT invoice_no, line_no, account_id, sku, ship_date, cases, list_price, invoice_price, _file_name
FROM bronze_invoices QUALIFY row_number() OVER (PARTITION BY invoice_no, line_no ORDER BY _file_name) = 1;

CREATE OR REFRESH MATERIALIZED VIEW silver_pod (CONSTRAINT received_le_shipped EXPECT (cases_received <= cases_shipped) ON VIOLATION DROP ROW)
COMMENT 'One row per invoice and SKU delivered.' AS
SELECT invoice_no, sku, to_date(delivered_at) AS delivered_at, cases_shipped, cases_received
FROM bronze_pod QUALIFY row_number() OVER (PARTITION BY invoice_no, sku ORDER BY _file_name) = 1;

CREATE OR REFRESH MATERIALIZED VIEW silver_promotions (CONSTRAINT valid_window EXPECT (end_date >= start_date) ON VIOLATION DROP ROW)
COMMENT 'One row per promotion agreement. Overlapping agreements are kept; validation uses the highest agreed rate.' AS
SELECT promo_id, account_id, sku, to_date(start_date) AS start_date, to_date(end_date) AS end_date, CAST(rate_per_case AS DECIMAL(10,2)) AS rate_per_case, promo_type, max_cases
FROM bronze_promotions;

CREATE OR REFRESH MATERIALIZED VIEW silver_price_list COMMENT 'Net price per case by tier and SKU with effective dates.' AS
SELECT tier, sku, effective_from, effective_to, CAST(price_per_case AS DECIMAL(10,2)) AS price_per_case FROM bronze_price_list;

CREATE OR REFRESH MATERIALIZED VIEW silver_accounts COMMENT 'Retailer and distributor accounts (invented names).' AS
SELECT account_id, account_name, channel, tier, region, CASE WHEN channel = 'Grocery' THEN 'A' ELSE 'B' END AS portal FROM bronze_accounts;

CREATE OR REFRESH MATERIALIZED VIEW silver_ar_history COMMENT 'How past deductions were resolved (reviewed or not, outcome, $ recovered).' AS
SELECT concat(portal, '|', deduction_ref) AS deduction_key, reviewed = 'True' AS reviewed, outcome, resolved_at,
  CAST(recovered_amount AS DECIMAL(12,2)) AS recovered_amount, analyst_note
FROM bronze_ar_history;
