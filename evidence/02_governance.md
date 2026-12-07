# Evidence 02: Unity Catalog governance

Generated 2026-12-07 13:39 UTC by tools/generate_evidence.py from the live workspace.

**What this proves:** access is enforced by Unity Catalog per persona (rows and pricing), including for a non-admin identity, with lineage recorded.

## 1. Personas (access is data)
| persona | title | scope_type | scope_value | can_see_pricing |
|---|---|---|---|---|
| ANALYST_GROCERY | Deductions Analyst, grocery desk (Portal A accounts) | PORTAL | A | true |
| CFO | Chief Financial Officer | ALL |  | true |
| DIRECTOR_CFS | Director, Customer Financial Services | ALL |  | true |
| SALES_EAST | Sales Account Manager, East region | REGION | East | false |

## 2. Same query, different persona (row filter on account_kpis_monthly)
| persona | accounts | rows | regions | deductions_usd |
|---|---|---|---|---|
| CFO | 30 | 450 | Central/East/West | 16840655 |
| DIRECTOR_CFS | 30 | 450 | Central/East/West | 16840655 |
| ANALYST_GROCERY | 18 | 270 | Central/East/West | 9975698 |
| SALES_EAST | 10 | 150 | East | 5377434 |

### Masked pricing on deduction_scored (one sample claim)
| persona | visible_claims | claimed_rate | agreed_rate | reasons |
|---|---|---|---|---|
| CFO | 533 | 7.07 | 4.80 | claimed $7.07/case vs agreed $4.80 |
| DIRECTOR_CFS | 533 | 7.07 | 4.80 | claimed $7.07/case vs agreed $4.80 |
| ANALYST_GROCERY | 319 | 11.08 | 6.79 | claimed $11.08/case vs agreed $6.79 |
| SALES_EAST | 185 |  |  | claimed $***/case vs agreed $*** |

## 3. Policies attached
| table_name | policy | target_columns |
|---|---|---|
| account_kpis_monthly | nd_fe_bar_catalog.deductions.f_account_visible | portal, region |
| deduction_scored | nd_fe_bar_catalog.deductions.f_account_visible | portal, region |
| dispute_drafts | nd_fe_bar_catalog.deductions.f_account_visible | portal, region |
| case_status | nd_fe_bar_catalog.deductions.f_account_visible | portal, region |
| table_name | column_name | mask_name |
|---|---|---|
| deduction_scored | agreed_rate | nd_fe_bar_catalog.deductions.f_mask_price |
| deduction_scored | claimed_rate | nd_fe_bar_catalog.deductions.f_mask_price |
| deduction_scored | contract_price | nd_fe_bar_catalog.deductions.f_mask_price |
| deduction_scored | drivers | nd_fe_bar_catalog.deductions.f_mask_price_text |
| deduction_scored | invoice_price | nd_fe_bar_catalog.deductions.f_mask_price |
| deduction_scored | rule_reasons | nd_fe_bar_catalog.deductions.f_mask_price_text |
| dispute_drafts | dispute_note | nd_fe_bar_catalog.deductions.f_mask_price_text |
| dispute_drafts | facts | nd_fe_bar_catalog.deductions.f_mask_price_text |
| dispute_drafts | rule_reasons | nd_fe_bar_catalog.deductions.f_mask_price_text |
| dispute_drafts | summary | nd_fe_bar_catalog.deductions.f_mask_price_text |

## 4. Lineage (system.access.table_lineage)
| source | target |
|---|---|
| deduction_validation | account_kpis_monthly |
| silver_ar_history | account_kpis_monthly |
| deduction_scored_internal | deduction_scored |
| silver_accounts | deduction_validation |
| silver_deductions | deduction_validation |
| silver_invoices | deduction_validation |
| silver_pod | deduction_validation |
| silver_price_list | deduction_validation |
| silver_promotions | deduction_validation |
| deduction_scored_internal | dispute_drafts |
| dispute_drafts | dispute_drafts_history |
| bronze_manifests | file_reconciliation |
| silver_deductions | file_reconciliation |
| silver_deductions_conformed | file_reconciliation |
| silver_quarantine | file_reconciliation |
| bronze_accounts | silver_accounts |
| bronze_ar_history | silver_ar_history |
| silver_deductions_conformed | silver_deductions |
| bronze_portal_a | silver_deductions_conformed |
| bronze_portal_b | silver_deductions_conformed |
| bronze_invoices | silver_invoices |
| bronze_pod | silver_pod |
| bronze_price_list | silver_price_list |
| bronze_promotions | silver_promotions |
| silver_deductions_conformed | silver_quarantine |

## 5. Non-admin identity test (service principal holding the SALES_EAST persona)
| step | result |
|---|---|
| GRANT USE CATALOG ON CATALOG nd_fe_bar_catalog TO `<test-service-principal>` | ok |
| GRANT USE SCHEMA ON SCHEMA nd_fe_bar_catalog.deductions TO `<test-service-principal>` | ok |
| GRANT SELECT ON TABLE nd_fe_bar_catalog.deductions.account_kpis_monthly TO `<test-service-principal>` | ok |
| GRANT SELECT ON TABLE nd_fe_bar_catalog.deductions.deduction_scored TO `<test-service-principal>` | ok |
| read granted KPI table (expect 10 East accounts) | {"accounts": "10", "regions": "East"} |
| read granted claims (expect East only, pricing masked) | {"claims": "185", "rates_visible": "0", "sample_reason": "claimed $***/case vs agreed $***"} |
| join on a masked column | {"matches": "0"} |
| read protected table silver_deductions (not granted) | {"status": "FAILED", "error": "[INSUFFICIENT_PERMISSIONS] Insufficient privileges:"} |
| control: read access_probe (exists, not granted) | {"status": "FAILED", "error": "[INSUFFICIENT_PERMISSIONS] Insufficient privileges:"} |
| REVOKE SELECT ON TABLE nd_fe_bar_catalog.deductions.deduction_scored FROM `<test-service-principal>` | ok |
| REVOKE SELECT ON TABLE nd_fe_bar_catalog.deductions.account_kpis_monthly FROM `<test-service-principal>` | ok |
| REVOKE USE SCHEMA ON SCHEMA nd_fe_bar_catalog.deductions FROM `<test-service-principal>` | ok |
| REVOKE USE CATALOG ON CATALOG nd_fe_bar_catalog FROM `<test-service-principal>` | ok |
| OAuth secret deleted; grants revoked | done |

The protected table and the control table (which exists but was never granted) return the same response, so the denial comes from permissions, not from a missing table.
