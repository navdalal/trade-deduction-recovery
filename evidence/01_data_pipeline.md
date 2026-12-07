# Evidence 01: raw data, Lakeflow pipeline, data quality and completeness

Generated 2026-12-07 08:27 UTC by tools/generate_evidence.py from the live workspace.

**What this proves:** the build starts from raw synthetic files, the serverless pipeline ran, bad rows were quarantined with reasons, every file was reconciled to its manifest, and the validation rules find the planted invalid claims.

## 1. Synthetic raw data (src/data/generate.py, seed 20261207)
| measure | value |
|---|---|
| weeks | 65 |
| accounts | 30 |
| invoice_lines | 60929 |
| promotions | 1220 |
| claims | 19244 |
| invalid_claims | 2289 |
| deductions_pct_of_sales | 4.73 |
| invalid_pct_of_deductions | 7.44 |
| median_claim | 576.64 |
| median_invalid_claim | 450.46 |
| history_recovery_pct | 28.4 |

Files landed per source folder: accounts 1, ar_history 1, erp_invoices 67, manifests 124, pod 64, portal_a 62, portal_b 62, price_list 1, promotions 1. The last 2 weeks are held back for the live demo.

## 2. Latest pipeline update
Update `25086cb8-7324-43a1-a53c-00dcc7f23e6d`: state **COMPLETED**, created 2026-12-07 08:22 UTC, serverless.

### Rows per table
| table_name | rows |
|---|---|
| silver_deductions | 18501 |
| silver_invoices | 59070 |
| silver_pod | 56005 |
| silver_promotions | 1220 |
| account_kpis_monthly | 450 |
| bronze_portal_a | 11317 |
| bronze_portal_b | 7293 |
| silver_deductions_conformed | 18610 |
| silver_quarantine | 45 |
| bronze_invoices | 62728 |
| silver_ar_history | 13150 |
| deduction_validation | 18501 |
| file_reconciliation | 124 |

### Expectations (from the pipeline event log, this update)
| dataset | expectation | passed | failed |
|---|---|---|---|
| file_reconciliation | file_reconciled | 123 | 1 |
| silver_deductions | amount_parseable | 18528 | 18 |
| silver_deductions | amount_positive | 18510 | 36 |
| silver_deductions | claim_date_parseable | 18546 | 0 |
| silver_deductions | claim_id_present | 18537 | 9 |
| silver_deductions | invoice_ref_present | 18276 | 270 |
| silver_deductions | known_deduction_type | 18546 | 0 |
| silver_invoices | positive_cases | 59070 | 0 |
| silver_invoices | positive_price | 59070 | 0 |
| silver_pod | received_le_shipped | 56005 | 0 |
| silver_promotions | valid_window | 1220 | 0 |

## 3. Data quality: quarantine with reasons
| reject_reason | rows |
|---|---|
| amount not parseable: <raw value> | 18 |
| amount not positive | 18 |
| missing claim id | 9 |

## 4. Completeness: every file reconciled to its manifest
| status | files | manifest_rows | landed | loaded | quarantined | resent_duplicates |
|---|---|---|---|---|---|---|
| RECONCILED | 123 | 18405 | 18405 | 18304 | 45 | 56 |
| BREAK | 1 | 208 | 205 | 197 | 0 | 8 |
| file_name | manifest_rows | landed_rows | manifest_amount | landed_amount | status |
|---|---|---|---|---|---|
| remit_2026-01-19.csv | 208 | 205 | 179968.23 | 178829.79 | BREAK |

## 5. Validation flags vs the generator's answer key
Rows = planted pattern (truth); columns = how many the rules flagged.
| pattern | claims | flagged | dup | rate | window | no_promo | full_pod | price_ok | no_inv_ref |
|---|---|---|---|---|---|---|---|---|---|
| valid | 16171 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 237 |
| rate_above_agreement | 515 | 506 | 0 | 506 | 0 | 0 | 0 | 0 | 9 |
| shortage_but_full_delivery | 444 | 439 | 0 | 0 | 0 | 0 | 439 | 0 | 5 |
| outside_promo_window | 367 | 362 | 12 | 0 | 362 | 0 | 0 | 0 | 4 |
| duplicate_resubmission | 344 | 334 | 334 | 0 | 0 | 0 | 0 | 0 | 6 |
| pricing_but_price_matches_list | 303 | 300 | 0 | 0 | 0 | 0 | 0 | 300 | 3 |
| sku_not_on_promotion | 220 | 218 | 0 | 0 | 0 | 218 | 0 | 0 | 2 |
| lookalike_extension | 55 | 54 | 9 | 0 | 54 | 0 | 0 | 0 | 0 |
| lookalike_concealed_shortage | 46 | 44 | 0 | 0 | 0 | 0 | 44 | 0 | 2 |
| lookalike_contract_price | 36 | 36 | 0 | 0 | 0 | 0 | 0 | 36 | 0 |
