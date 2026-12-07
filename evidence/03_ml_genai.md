# Evidence 03: model, evaluation against today's process, GenAI drafts and their judges

Generated 2026-12-07 13:39 UTC by tools/generate_evidence.py from the live workspace.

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
| v3 | 50 | 14.0 | 52.0 | 94.0 | 100.0 | 14.0 | 98.0 |

### Two verbatim v3 drafts with the facts they were given
```
Claim: A5018834 from Elkhorn Market (Grocery)
Deduction type: PROMO; amount claimed: $3,555.68; claim date: 2026-11-22
Invoice: 1008978; SKU: SVF-2096; shipped: 2026-11-06; cases claimed: 284
Claimed rate: $12.52/case; agreed promo rate in force at ship date: none (no promotion on file for this SKU and account)
Validation findings: no promotion on file for this SKU and account
Amount we can dispute: $3,555.68
Documents on file: invoice 1008978; proof of delivery
```
**NO_PROMOTION**: Dear Elkhorn Market, We are writing regarding deduction claim A5018834, dated 2026-11-22, in the amount of $3,555.68, taken against invoice 1008978 (SKU SVF-2096, ship date 2026-11-06, 284 cases at a claimed rate of $12.52/case). Upon review, we find that no promotion is on file for this SKU and account. Without a promotion on file to support the claimed rate of $12.52/case, we are unable to honor this deduction. We respectfully request that you reverse the full disputed amount of $3,555.68 back to invoice 1008978. Please do not hesitate to reach out if you have supporting documentation that may help resolve this matter.

```
Claim: A5018614 from Pinecroft Market (Grocery)
Deduction type: SHORTAGE; amount claimed: $2,856.96; claim date: 2026-11-18
Invoice: 1008730; SKU: SVF-2044; shipped: 2026-10-19; cases claimed: 72
Proof of delivery: 514 of 586 cases received
Validation findings: duplicate of A|A5017577
Amount we can dispute: $2,856.96
Documents on file: invoice 1008730; promotion agreement for this SKU and account; proof of delivery; earlier claim (A|A5017577)
```
**DUPLICATE**: Dear Pinecroft Market, We are writing regarding deduction claim A5018614, dated 2026-11-18, in the amount of $2,856.96. This claim references invoice 1008730 for SKU SVF-2044 (shipped 2026-10-19) and asserts a shortage of 72 cases against a shipment of 586 cases. Upon review, we have identified that claim A5018614 appears to be a duplicate of claim A|A5017577, which was previously submitted and covers the same shortage event on the same invoice and SKU. Our proof of delivery on file for invoice 1008730 confirms receipt of 514 of 586 cases, consistent with the shortage already addressed under claim A|A5017577. Because this deduction duplicates an existing claim, we respectfully request that you reverse the full disputed amount of $2,856.96. Please refer to the attached documents — invoice 1008730, proof of delivery, and earlier claim A|A5017577 — for your reference. Thank you for your pro

## 4. Judge calibration: 10 v3 drafts the grounded judge failed, from the first v3 batch (labels proposed by the AI coding assistant, confirmed by the FE)
| verdict | drafts | example_reason |
|---|---|---|
| W | 9 | Restates facts (31 days outside window, agreement on file); hedged conclusion, no new fact |
| R | 1 | Introduces a hypothetical signed promotion agreement we may have overlooked: a document not in facts |

The grounded judge was right on 1 of 10 failures reviewed: most failures flag the reversal request (required by the actionable judge), courtesy lines or restated facts. Judges were not weakened; an analyst reviews every draft before it is sent.
