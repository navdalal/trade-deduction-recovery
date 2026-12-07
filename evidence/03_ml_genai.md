# Evidence 03: model, evaluation against today's process, GenAI drafts and their judges

Generated 2026-12-07 09:47 UTC by tools/generate_evidence.py from the live workspace.

**What this proves:** the model was trained and evaluated on held-out data against a pre-registered protocol (including where it did not win), and the AI drafts were generated, judged by a different model family, iterated and calibrated by a person.

## 1. Model
UC model `nd_fe_bar_catalog.deductions.deduction_recovery_model` version 3 (alias champion): HistGradientBoosting trained on 2307 reviewed claims from months 1–9; features known on the claim date only (EVAL_PROTOCOL.md).

## 2. Held-out evaluation (months 10–12, 14 weeks, capacity 35 disputes/week, truth = answer key)
| policy | invalid $ captured | % of all invalid $ |
|---|---|---|
| baseline_largest_over_500 | 105132.73 | 34.8 |
| rules_only | 289009.25 | 95.6 |
| model | 287329.44 | 95.0 |
| comparison | uplift % | 95% CI (bootstrap by week) | claim allowed by protocol |
|---|---|---|---|
| model vs today's rule | 173.3 | [116.8, 281.6] | True |
| model vs rules only | -0.6 | [-1.1, -0.0] | False |

PR-AUC model 0.9673 vs rule score 0.9171; Brier 0.0182.
Exploratory (declared in the EVAL_PROTOCOL change log before running): model vs rules at 10/week 0.0% (CI [-3.5, 2.9]), at 20/week -1.5% (CI [-2.6, -0.2]). Decision: worklist priority = rule score x recoverable $, model probability shown as confidence.

### Model probability by planted pattern (held-out claims)
| pattern | claims | avg_p_invalid | avg_rule_score |
|---|---|---|---|
| rate_above_agreement | 112 | 0.913 | 29.7 |
| sku_not_on_promotion | 51 | 0.911 | 35.0 |
| outside_promo_window | 103 | 0.896 | 25.5 |
| duplicate_resubmission | 83 | 0.876 | 38.6 |
| lookalike_extension | 14 | 0.753 | 39.3 |
| lookalike_contract_price | 8 | 0.744 | 35.0 |
| pricing_but_price_matches_list | 59 | 0.664 | 35.0 |
| lookalike_concealed_shortage | 12 | 0.505 | 35.0 |
| shortage_but_full_delivery | 93 | 0.486 | 34.2 |
| valid | 3449 | 0.0 | 0.0 |

## 3. GenAI dispute drafts: judge results per prompt version (judge: GPT family; drafter: Claude)
| prompt_version | drafts | grounded | no_invented_data | correct_reason | actionable | all_four | code_check_pct |
|---|---|---|---|---|---|---|---|
| v1 | 50 | 2.0 | 16.0 | 84.0 | 90.0 | 0.0 | 90.0 |
| v2 | 50 | 6.0 | 28.0 | 100.0 | 98.0 | 2.0 | 96.0 |
| v3 | 50 | 20.0 | 54.0 | 100.0 | 100.0 | 12.0 | 100.0 |

### Two verbatim v3 drafts with the facts they were given
```
Claim: CLM-10016124 from Valebrook Club (Club)
Deduction type: PROMO; amount claimed: $3,262.50; claim date: 2026-09-22
Invoice: 1007758; SKU: SVF-2046; shipped: 2026-09-04; cases claimed: 450
Claimed rate: $7.25/case; agreed promo rate in force at ship date: none (no promotion on file for this SKU and account)
Validation findings: no promotion on file for this SKU and account
Amount we can dispute: $3,262.50
Documents on file: invoice 1007758; proof of delivery
```
**NO_PROMOTION**: Dear Valebrook Club, We are writing regarding claim CLM-10016124, submitted on 2026-09-22, for a promotional deduction of $3,262.50 against invoice 1007758 (SKU SVF-2046, ship date 2026-09-04, 450 cases at $7.25/case). Upon review, no promotion is on file for this SKU and account at the time of shipment. As a result, we are unable to support the claimed promotional rate of $7.25/case. We respectfully request that you reverse the full disputed amount of $3,262.50 back to invoice 1007758. If you believe a promotion was in place for this SKU and account, please provide supporting documentation for our review. Thank you for your attention to this matter.

```
Claim: CLM-10018039 from Birchholt Club (Club)
Deduction type: PROMO; amount claimed: $7,704.84; claim date: 2026-11-06
Invoice: 1008654; SKU: SVF-2044; shipped: 2026-10-12; cases claimed: 449
Claimed rate: $17.16/case; agreed promo rate in force at ship date: $11.15/case
Validation findings: claimed $17.16/case vs agreed $11.15
Amount we can dispute: $2,698.49
Documents on file: invoice 1008654; promotion agreement for this SKU and account; proof of delivery
```
**RATE_ABOVE_AGREEMENT**: Dear Birchholt Club, We are writing regarding claim CLM-10018039, dated 2026-11-06, in the amount of $7,704.84, applied against invoice 1008654 (SKU SVF-2044, shipped 2026-10-12, 449 cases). Upon review, we find that the rate applied on this claim is $17.16/case. The promotion agreement on file for this SKU and account reflects an agreed promotional rate of $11.15/case as of the ship date of 2026-10-12. The claimed rate of $17.16/case exceeds the agreed rate of $11.15/case. Based on this finding, we respectfully request that you reverse the amount of $2,698.49, which represents the portion of the deduction attributable to the rate above the agreed $11.15/case. We have attached invoice 1008654, the promotion agreement for this SKU and account, and proof of delivery for your reference. Please do not hesitate to reach out if you have any questions or require additional information. Thank yo

## 4. Judge calibration: 10 v3 drafts the grounded judge failed (labels proposed by the AI coding assistant, confirmed by the FE)
| verdict | drafts | example_reason |
|---|---|---|
| W | 9 | Restates facts (31 days outside window, agreement on file); hedged conclusion, no new fact |
| R | 1 | Introduces a hypothetical signed promotion agreement we may have overlooked: a document not in facts |

The grounded judge was right on 1 of 10 failures reviewed: most failures flag the reversal request (required by the actionable judge), courtesy lines or restated facts. Judges were not weakened; an analyst reviews every draft before it is sent.
