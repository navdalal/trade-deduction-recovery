# Use case: Trade Deduction Recovery for Saffron Valley Foods

*Fictional customer. All data is synthetic. Benchmarks are public industry ranges; sources are listed at the end of section 6.*

## 1. One-line outcome
Saffron Valley Foods stops writing off money it never owed. We find and dispute the invalid retailer deductions
before the window closes, lifting recovery from **~28% to 65%** and returning **≈ $0.85M a year** (≈ 5% more net profit).

## 2. The problem in the customer's words
"Retailers short-pay our invoices and call it promo, pricing or shortage, and we only get 45 to 60 days to dispute.
My four analysts match each claim against invoices and promo agreements in spreadsheets, so they only chase claims above
about $500. Everything smaller expires. Last year we wrote off about **$0.86M** of deductions we believe were invalid."

## 3. Why now
1. **Margin pressure (lead):** input costs keep rising, and the CFO has been told to cut leakage before taking price. Trade
   spend is the second-largest P&L line after cost of goods for a CPG company, often 15–25% of gross sales.
2. **Shrinking dispute windows:** retailers are moving to self-serve portals with stricter deadlines. One major portal
   now gives 45 days, the other 60. A claim that is not disputed in time is lost.
3. **Peers are moving:** CPG companies are moving towards automated deduction management, while the survey median
   recovery on invalid deductions is still only ~60%.

## 4. Personas
| | Executive sponsor: **CFO** | Domain owner: **Director, Customer Financial Services** |
|---|---|---|
| Reports upward | Trade spend % of sales, write-offs, working capital, net margin to the board | Recovery rate, days deductions outstanding (DDO), % expired undisputed, team cost |
| KPI they own | Net margin; write-offs $ | Invalid-deduction recovery %; DDO; claims per analyst |
| What they need | A credible $ number and a bounded, low-risk pilot | A ranked daily worklist with evidence, so analysts dispute the right claims in time |

## 5. Today versus tomorrow
| Today | Tomorrow |
|---|---|
| Weekly manual download from 2 portals with different formats | Files land and are ingested, conformed and checked for completeness automatically |
| Spreadsheet matching to invoices, promos and delivery records | Every deduction is auto-matched, with named validation flags (duplicate, rate above agreement, outside promo window, full delivery) |
| Claims under ~$500 ignored, so they expire | Claims ranked by **expected recovery $** (probability × amount) and days left in the window |
| Analyst writes each dispute from scratch | AI drafts the dispute rationale from the matched facts; the analyst reviews, edits and submits |

## 6. Value hypothesis (illustrative; every number is an assumption a customer can replace)
| Driver | Baseline | Change | Assumption | Value / yr |
|---|---|---|---|---|
| Gross sales | $300M | — | Mid-size packaged foods manufacturer | — |
| Total deductions | 5% of sales = **$15M** (~1,150/month, ~$1,100 avg) | — | Benchmark 2–15% of sales | — |
| Invalid deductions | 8% = **$1.2M** | — | Survey median 5–10% | — |
| Recovery of invalid $ | ~28% ($0.34M); $0.86M written off | 28% → 65% | 28% measured on our synthetic 12-month history under today's rule (35 disputes/week, largest ≥ $500 first); survey median ~60% | **+$0.44M** |
| Analyst effort | ~13,600 claims × ~$97 ≈ $1.3M | −30% handling time | ~$97 per deduction (2012 survey; a floor today) | **≈ $0.40M** capacity |
| **Total** | | | | **≈ $0.85M** |

Context: assuming a ~5–7% net margin, net profit is ≈ $15–21M, so $0.85M is ≈ 5% of net profit. (The food-processing
sector average is nearer 3%, which would make the share larger, so 5% is the cautious figure.)

Sources: deduction rates, the $97 cost and the ~60% recovery median are CRF/Attain survey figures as summarised by
overdeduct.com's CPG deduction benchmark; trade spend share from the Promotion Optimization Institute; sector margin from
NYU Stern (Damodaran, Jan 2026).
Break-even logic: at ~$97 to dispute and ~60% expected recovery, a manual dispute pays only above ≈ $160–170. Ranking by
expected value, plus AI-drafted disputes, lowers the cost per dispute, so smaller invalid claims become worth pursuing.

## 7. The data (synthetic, 15 months)
| Source system | File | Rows (approx.) | What is messy |
|---|---|---|---|
| Retailer Portal A (grocery chains) | Weekly deduction remittance, CSV | ~10k | Amounts as text with "$" and commas; trailing spaces; its own reason codes; some missing invoice refs |
| Retailer Portal B (distributors, club) | Weekly claims, JSON | ~7k | Different field names and reason codes for the same thing; free-text backup memo; late files |
| Both portals | Control manifest per file (record count, $ total) | ~130 | One file arrives short of its manifest (a completeness break) |
| ERP | Invoice lines, CSV | ~60k | Duplicated rows from a re-sent extract |
| Trade promotion system | Promotion agreements, JSON | ~1.2k | Overlapping promotions for the same SKU and retailer |
| Pricing | Price list by customer tier and date, CSV | ~2k | Effective-date gaps |
| Logistics | Proof of delivery, CSV | ~12k | Partial deliveries |
| ERP AR | Resolution history for past deductions (recovered / accepted / written off) | ~11k | Labels for the model; free-text resolution notes |

About 30 retailer and distributor accounts and ~150 SKUs, all with invented names.
Planted invalid patterns (counts fixed at data generation): duplicate claims across portals, claimed rate above the agreed
promo rate, claims outside the promo window, SKU not on promotion, shortage claims where delivery shows full receipt, and
pricing claims where the invoice matched the price list.

## 8. How the six stages serve the Director's team
- **Lakeflow:** ingests both portals, the ERP, promotions, pricing and delivery files incrementally. Conforms the two portal
  formats into one deduction table, quarantines bad rows with a reason, and reconciles each file to its manifest.
- **Unity Catalog:** analysts see only their assigned retailer accounts; net price and promo rates are masked for roles that
  should not see them; lineage shows where every deduction figure came from.
- **ML / GenAI:** a model trained on past resolutions scores how likely each deduction is to be invalid and recoverable.
  For the top claims, an LLM drafts the dispute rationale from the matched facts only, and a judge model checks it.
- **Lakebase:** the operational case queue. Analysts set status, owner, notes and submitted date; these edits survive every
  pipeline refresh, with full history.
- **Genie:** the CFO and Director ask "how much did we recover from pricing deductions last quarter by retailer?" in plain
  English and get governed, SQL-backed answers.
- **App:** a CFO overview, the analyst's ranked worklist with days left, a case screen to dispute, accept or write off, and
  Ask Genie.

## 9. What we will NOT build
- Live portal integration or automatic dispute submission. A person always approves and submits.
- Posting resolutions back to the ERP.
- Compliance fines (labelling, on-time delivery penalties) and damaged-goods claims.
- Trade-spend forecasting or promotion planning.
- Multi-currency and multi-entity accounting.
