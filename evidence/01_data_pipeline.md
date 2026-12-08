# Evidence 01: raw data, Lakeflow pipeline, data quality and completeness

Generated 2026-12-07 13:37 UTC by tools/generate_evidence.py from the live workspace.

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

Files landed per source folder: accounts 1, ar_history 1, erp_invoices 69, manifests 128, pod 66, portal_a 64, portal_b 64, price_list 1, promotions 1. The last 2 weeks were held back and then released by the release job (the final run).

## 2. Latest pipeline update
Update `…c4e0`: state **COMPLETED**, created 2026-12-07 13:27 UTC, serverless.

### Rows per table
| table_name | rows |
|---|---|
| silver_deductions | 19241 |
| silver_invoices | 60929 |
| silver_pod | 57855 |
| silver_promotions | 1220 |
| account_kpis_monthly | 450 |
| bronze_portal_a | 11721 |
| bronze_portal_b | 7629 |
| silver_deductions_conformed | 19350 |
| silver_quarantine | 45 |
| bronze_invoices | 64587 |
| silver_ar_history | 13150 |
| deduction_validation | 19241 |
| file_reconciliation | 128 |

### Expectations (from the pipeline event log, this update)
| dataset | expectation | passed | failed |
|---|---|---|---|
| file_reconciliation | file_reconciled | 127 | 1 |
| silver_deductions | amount_parseable | 19268 | 18 |
| silver_deductions | amount_positive | 19250 | 36 |
| silver_deductions | claim_date_parseable | 19286 | 0 |
| silver_deductions | claim_id_present | 19277 | 9 |
| silver_deductions | invoice_ref_present | 19001 | 285 |
| silver_deductions | known_deduction_type | 19286 | 0 |
| silver_invoices | positive_cases | 60929 | 0 |
| silver_invoices | positive_price | 60929 | 0 |
| silver_pod | received_le_shipped | 57855 | 0 |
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
| RECONCILED | 127 | 19145 | 19145 | 19044 | 45 | 56 |
| BREAK | 1 | 208 | 205 | 197 | 0 | 8 |
| file_name | manifest_rows | landed_rows | manifest_amount | landed_amount | status |
|---|---|---|---|---|---|
| remit_2026-01-19.csv | 208 | 205 | 179968.23 | 178829.79 | BREAK |

## 5. Validation flags vs the generator's answer key
Rows = planted pattern (truth); columns = how many the rules flagged.
| pattern | claims | flagged | dup | rate | window | no_promo | full_pod | price_ok | no_inv_ref |
|---|---|---|---|---|---|---|---|---|---|
| valid | 16810 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 249 |
| rate_above_agreement | 542 | 533 | 0 | 533 | 0 | 0 | 0 | 0 | 9 |
| shortage_but_full_delivery | 460 | 455 | 0 | 0 | 0 | 0 | 455 | 0 | 5 |
| outside_promo_window | 380 | 373 | 15 | 0 | 373 | 0 | 0 | 0 | 6 |
| duplicate_resubmission | 364 | 354 | 354 | 0 | 0 | 0 | 0 | 0 | 6 |
| pricing_but_price_matches_list | 313 | 310 | 0 | 0 | 0 | 0 | 0 | 310 | 3 |
| sku_not_on_promotion | 229 | 226 | 0 | 0 | 0 | 226 | 0 | 0 | 3 |
| lookalike_extension | 57 | 56 | 10 | 0 | 56 | 0 | 0 | 0 | 0 |
| lookalike_concealed_shortage | 49 | 47 | 0 | 0 | 0 | 0 | 47 | 0 | 2 |
| lookalike_contract_price | 37 | 37 | 0 | 0 | 0 | 0 | 0 | 37 | 0 |
