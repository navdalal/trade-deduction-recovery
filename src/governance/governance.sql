-- Unity Catalog governance for Saffron Valley Foods (fictional). Idempotent; run by the job as a SQL task.
-- Access is data: a persona table (what each role may see) and an entitlements table (who has which persona).
-- Policies go on the tables people and Genie query, never on tables the pipeline or model read.
USE CATALOG nd_fe_bar_catalog;
USE SCHEMA deductions;

CREATE TABLE IF NOT EXISTS personas (
  persona STRING NOT NULL, title STRING, scope_type STRING COMMENT 'ALL, PORTAL or REGION', scope_value STRING,
  can_see_pricing BOOLEAN COMMENT 'May see claimed rate, agreed rate, contract and invoice price')
COMMENT 'What each role may see. Changing access is a row change, not a code change.';

MERGE INTO personas t USING (SELECT * FROM VALUES
  ('CFO', 'Chief Financial Officer', 'ALL', NULL, true),
  ('DIRECTOR_CFS', 'Director, Customer Financial Services', 'ALL', NULL, true),
  ('ANALYST_GROCERY', 'Deductions Analyst, grocery desk (Portal A accounts)', 'PORTAL', 'A', true),
  ('SALES_EAST', 'Sales Account Manager, East region', 'REGION', 'East', false)
  AS v(persona, title, scope_type, scope_value, can_see_pricing)) s ON t.persona = s.persona
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;

CREATE TABLE IF NOT EXISTS entitlements (principal STRING NOT NULL COMMENT 'User email or service principal application ID', persona STRING NOT NULL)
COMMENT 'Who holds which persona. One row per principal.';

-- The person who deploys the build starts as the Director; the demo switches this row between personas.
MERGE INTO entitlements t USING (SELECT current_user() AS principal, 'DIRECTOR_CFS' AS persona) s ON t.principal = s.principal
WHEN NOT MATCHED THEN INSERT *;

CREATE OR REPLACE FUNCTION f_account_visible(p_portal STRING, p_region STRING) RETURNS BOOLEAN
COMMENT 'Row filter: the current principal sees an account if its persona scope is ALL, or matches the account portal or region.'
RETURN EXISTS (
  SELECT 1 FROM nd_fe_bar_catalog.deductions.entitlements e JOIN nd_fe_bar_catalog.deductions.personas p ON p.persona = e.persona
  WHERE e.principal = current_user()
    AND (p.scope_type = 'ALL' OR (p.scope_type = 'PORTAL' AND p.scope_value = p_portal) OR (p.scope_type = 'REGION' AND p.scope_value = p_region)));

CREATE OR REPLACE FUNCTION f_mask_price(v DECIMAL(12,2)) RETURNS DECIMAL(12,2)
COMMENT 'Column mask: pricing values are NULL unless the persona may see pricing.'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM nd_fe_bar_catalog.deductions.entitlements e JOIN nd_fe_bar_catalog.deductions.personas p ON p.persona = e.persona
  WHERE e.principal = current_user() AND p.can_see_pricing) THEN v END;

CREATE OR REPLACE FUNCTION f_mask_price_text(v STRING) RETURNS STRING
COMMENT 'Column mask for free text: dollar figures are replaced with $*** unless the persona may see pricing.'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM nd_fe_bar_catalog.deductions.entitlements e JOIN nd_fe_bar_catalog.deductions.personas p ON p.persona = e.persona
  WHERE e.principal = current_user() AND p.can_see_pricing) THEN v ELSE regexp_replace(v, '\\$[0-9][0-9.,]*', '\\$***') END;
