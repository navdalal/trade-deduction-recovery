-- GenAI step: draft a dispute for the top-N OPEN claims only (ranking stays in the score, never in the LLM).
-- Facts are built from matched evidence; the model must use only those facts. Job SQL task with parameters
-- :llm_endpoint, :top_n, :prompt_version. Reads the internal (unfiltered) table so results never depend on who runs it.
USE CATALOG nd_fe_bar_catalog;
USE SCHEMA deductions;

CREATE OR REPLACE TABLE dispute_drafts COMMENT 'AI-drafted dispute for each top-priority OPEN deduction: reason, summary, note to the retailer, evidence list. Governed like deduction_scored.' AS
WITH top AS (
  SELECT deduction_key, portal, region, account_name, deduction_type, amount, recoverable_amount, priority_rank, p_invalid, rule_reasons,
    concat_ws('\n',
      concat('Claim: ', claim_id, ' from ', account_name, ' (', channel, ')'),
      concat('Deduction type: ', deduction_type, '; amount claimed: $', format_number(amount, 2), '; claim date: ', claim_date),
      concat('Invoice: ', coalesce(invoice_no, 'not provided'), '; SKU: ', sku, '; shipped: ', coalesce(CAST(ship_date AS STRING), 'unknown'), '; cases claimed: ', CAST(cases AS INT)),
      CASE WHEN deduction_type = 'PROMO' THEN concat('Claimed rate: $', coalesce(format_number(claimed_rate, 2), 'n/a'), '/case; agreed promo rate in force at ship date: ',
        coalesce(concat('$', format_number(agreed_rate, 2), '/case'),
          CASE WHEN :prompt_version <> 'v1' AND f_outside_promo_window THEN 'none (a promotion exists for this SKU, but its window did not cover the ship date)'
               WHEN :prompt_version <> 'v1' AND f_no_promotion THEN 'none (no promotion on file for this SKU and account)' ELSE 'none on file' END)) END,
      CASE WHEN deduction_type = 'PRICING' THEN concat('Invoiced price: $', format_number(invoice_price, 2), '/case; contract price at ship date: ', coalesce(concat('$', format_number(contract_price, 2)), 'unknown')) END,
      CASE WHEN deduction_type = 'SHORTAGE' THEN concat('Proof of delivery: ', coalesce(concat(CAST(cases_received AS INT), ' of ', CAST(cases_shipped AS INT), ' cases received'), 'no POD on file')) END,
      concat('Validation findings: ', coalesce(nullif(rule_reasons, ''), 'none')),
      concat('Amount we can dispute: $', format_number(recoverable_amount, 2)),
      CASE WHEN :prompt_version NOT IN ('v1', 'v2') THEN concat('Documents on file: ', concat_ws('; ',
        CASE WHEN invoice_no IS NOT NULL THEN concat('invoice ', invoice_no) END,
        CASE WHEN agreed_rate IS NOT NULL OR f_outside_promo_window THEN 'promotion agreement for this SKU and account' END,
        CASE WHEN deduction_type = 'PRICING' AND contract_price IS NOT NULL THEN 'contract price list' END,
        CASE WHEN cases_received IS NOT NULL THEN 'proof of delivery' END,
        CASE WHEN f_duplicate THEN concat('earlier claim (', regexp_extract(rule_reasons, 'duplicate of ([^,]+)', 1), ')') END)) END) AS facts
  FROM deduction_scored_internal WHERE claim_status = 'OPEN' AND priority_rank <= :top_n),
prompts AS (
  SELECT *, CASE :prompt_version
    WHEN 'v1' THEN concat('You are a deductions analyst at a consumer goods manufacturer. Using ONLY the facts below, draft a dispute of this retailer deduction.\n\nFACTS\n', facts)
    ELSE concat('You are a deductions analyst at a consumer goods manufacturer drafting a dispute that a retailer will read.\n',
      'RULES\n1. Use only the FACTS. Do not add any claim, document, person, date or amount that is not in the FACTS.\n',
      '2. State findings exactly as given: say "no promotion is on file", never "no agreement was ever authorized or communicated".\n',
      '3. Dispute exactly the "amount we can dispute". If a finding is a likely explanation rather than a proven fact, say so.\n',
      '4. Do not mention internal systems, scores, portals or our deadlines in the note to the retailer.\n',
      '5. Choose dispute_reason from the validation findings; if there are none, use NEEDS_REVIEW.\n',
      '6. evidence_to_attach lists only documents named in the FACTS (invoice, promotion agreement, price list, proof of delivery, earlier claim).\n',
      '7. Do not calculate new amounts or rates. Quote only amounts and rates that appear in the FACTS.\n',
      '8. Describe the finding; do not label the deduction invalid, unauthorized or fraudulent.\n',
      '9. The only request is: please reverse the amount we can dispute, quoting that exact amount, citing the finding.\n\nFACTS\n', facts) END AS prompt
  FROM top),
drafted AS (
  SELECT *, ai_query(:llm_endpoint, prompt,
    responseFormat => '{"type":"json_schema","json_schema":{"name":"dispute","strict":true,"schema":{"type":"object","properties":{"dispute_reason":{"type":"string","enum":["DUPLICATE","RATE_ABOVE_AGREEMENT","OUTSIDE_PROMO_WINDOW","NO_PROMOTION","FULL_DELIVERY","PRICE_MATCHES_CONTRACT","NEEDS_REVIEW"]},"summary":{"type":"string"},"dispute_note":{"type":"string"},"evidence_to_attach":{"type":"array","items":{"type":"string"}}},"required":["dispute_reason","summary","dispute_note","evidence_to_attach"],"additionalProperties":false}}}',
    modelParameters => named_struct('temperature', 0.0), failOnError => false) AS r
  FROM prompts),
parsed AS (SELECT *, from_json(r.result, 'dispute_reason STRING, summary STRING, dispute_note STRING, evidence_to_attach ARRAY<STRING>') AS d FROM drafted)
SELECT deduction_key, portal, region, account_name, deduction_type, amount, recoverable_amount, priority_rank, p_invalid, rule_reasons, facts,
  d.dispute_reason, d.summary, d.dispute_note, array_join(d.evidence_to_attach, '; ') AS evidence_to_attach, r.errorMessage AS ai_error,
  :llm_endpoint AS model, :prompt_version AS prompt_version, current_timestamp() AS drafted_at
FROM parsed;

CREATE TABLE IF NOT EXISTS dispute_drafts_history AS SELECT * FROM dispute_drafts WHERE false;
INSERT INTO dispute_drafts_history SELECT * FROM dispute_drafts;

ALTER TABLE dispute_drafts SET ROW FILTER f_account_visible ON (portal, region);
ALTER TABLE dispute_drafts ALTER COLUMN facts SET MASK f_mask_price_text;
ALTER TABLE dispute_drafts ALTER COLUMN dispute_note SET MASK f_mask_price_text;
ALTER TABLE dispute_drafts ALTER COLUMN summary SET MASK f_mask_price_text;
ALTER TABLE dispute_drafts ALTER COLUMN rule_reasons SET MASK f_mask_price_text;
