# Review business scenarios offline

Use the [decision methods](business.md) to select the question. In a trusted kit run either example. Each intentionally exits 1 with findings. Read the JSON before deciding what to change.

~~~sh
python -I -B -X utf8 scripts/loomix.py business --input examples/business.json
python -I -B -X utf8 scripts/loomix.py business --input examples/market-entry.json
~~~

## Should we scale the campaign?

The [pilot](../examples/business.json) uses synthetic US cents. Keep the current plan while validating incremental demand. Marketing reports $5,000 attributed to $1,000 in ads. The base case assumes $2,000 additional net sales. At 30% contribution before marketing, that leaves $600 against $1,000 spent. ROMI is −40% despite 5× ROAS. Break-even requires $3,333.34 in incremental sales at this margin, before discounting. With all proceeds in month two at 1% monthly, the NPV hurdle rises to $3,400.34. Holding costs nothing in the incremental model.

| Case | Incremental sales | ROMI | Lowest cash | Decision |
|---|---:|---:|---:|---|
| Hold | — | — | $1,300 | Preserve the baseline |
| Unmeasured | Unknown | Unknown | Unknown | Estimate lift with a control |
| Base | $2,000 | −40% | $300 | Revise cost or targeting |
| Upside | $4,000 | +20% | $300 | Review a capped trial |
| Delayed collection | $4,000 | +20% | −$100 | Defer until payment terms protect the reserve |

Finance needs a $100 reserve. In the delayed case a $400 outflow before collection creates a $200 shortfall despite $200 operating profit, positive NPV and $1,500 ending cash. The marketing and operating views include the same $1,000 cost. Never subtract it twice. For the experiment, 120/1,000 versus 100/1,000 is +2 percentage points or +20% relative. The practical hurdle is 1.5 points. Even a rough independent-binomial 95% interval on the difference spans zero (about −0.74 to +4.74 points). Check the design and revenue per additional order before linking that observation to sales. The upside is a sensitivity case.

Ask the growth owner to reconcile refunds and assigned customers with finance after the pilot window. Review the lift interval, month-one reserve and cancellation rate before any expansion. The separate cohort example shows why targeting matters. Aggregate conversion falls from 42% to 23% while each segment improves by five points. The shift in mix contributes −24 points. Check traffic quality before redesigning checkout. CAC is $50 and discounted payback in month three relies on a forecast. Try an adverse retention case with zero forecast contributions.

## Which segment can we serve?

The [entry case](../examples/market-entry.json) withholds totals until sales verifies disjoint accounts. The second scenario assumes the two populations are disjoint. Its annual TAM of $240,000 is $10,000 below the external estimate. Recheck classification and geography. SAM is $120,000. The team can serve only 25 of 50 expected wins. Preserving the sales mix gives $3,600 SOM. At the same reach, ten agencies first and fifteen studios would give $4,200 if service effort is identical. Check delivery hours and contribution per constrained hour before prioritizing agencies.

A studio paying $120 plus $30 to switch saves $30 against $180 of manual work in year one. A missing bundle quote prevents declaring a price leader. The separate price test raises price from $120 to $150 and cuts units from 100 to 75. At $50 variable cost, 70 units match old contribution. The new mix adds $500 despite lower sales volume. The product owner should test willingness to switch with lost buyers, obtain a comparable quote and review support load before committing. Keep the manual option if the migration burden exceeds savings.

## Input and interpretation

Copy the relevant example and keep only the required models. Supply a relative, regular UTF-8 JSON file within the selected root, up to 128 KiB. No evaluation, external fetch or project writes occur. Use unique public IDs matching `[a-z][a-z0-9-]{0,39}`, a single three-letter uppercase currency and a period ID. Use 1–48 sources indexed by ID, each with ISO date `as_of` and `basis` of observed, estimate, assumption or synthetic. A source ID points to a dated evidence record you retain. For a composite extract record the provenance of each field, including cohort, date range and timezone. Use the least certain applicable basis and record mixed inputs explicitly. The CLI checks references within this file. It cannot authenticate the records, verify independence or discover actual overlap.

Supply 1–12 scenarios with unique `id` and a nonempty `models` object. Each named model has exactly `source` and `inputs`. Use the field names in the examples. Compare like horizons and scope. Different models may describe the same money. No automatic aggregation across models or scenarios. All numbers are integers up to 10¹² in magnitude. Use nonnegative counts and minor currency units unless signed values are specified. Rates ending in `_bps` are 0–10,000 basis points, with campaign contribution allowed down to −10,000. Use 1–24 rows per segment or option list. Money and calculated numbers are returned as decimal strings, ratios as fractions of one, rounded to eight decimal places only for display. A null indicates unavailable, undefined or outside the supported model. Inspect small amounts near zero and compare exact inputs.

| Model | Definition and limits |
|---|---|
| operating | One stable product and period. Net sales = units × price. Gross margin = (sales − unit COGS × units) / sales. Treat all unit COGS as variable here. Contribution also deducts other variable costs. Subtract fixed expense once for simplified operating profit. Break-even rounds fixed / positive unit contribution up. Working capital = current assets − current liabilities. Current ratio divides those two balances. |
| cash | Opening cash precedes signed net flows for time zero and 1–60 equal months. Use a ring-fenced budget with all relevant flows for liquidity. For project valuation use incremental flows only. Separate the two cases if those flows differ. Check opening and each closing balance against reserve. Runway uses headroom just after time zero divided by positive mean future monthly burn. NPV sums flow[t] / (1 + monthly rate)^t. Payback starts at the first month after an initial outlay when cumulative project cash remains nonnegative through the horizon. Reversed recoveries raise findings. Discounted payback uses present values. IRR solves NPV = 0 by bisection for one initial outlay and nonnegative receipts within −99% to 1,000% monthly. Other series return null for IRR. |
| campaign | Ads are included in marketing. ROAS = attributed sales / ads. Signed incremental sales or null must come from separate evidence or a named assumption. Multiply by pre-marketing contribution rate, subtract total marketing and divide by marketing for ROMI. Break-even sales use a positive margin and round up. |
| acquisition | CAC = acquisition cost / new paying customers. Enter consecutive signed monthly contribution totals for the original cohort, excluding acquisition cost, before and after the observation cutoff (up to 60 months combined). Include attrition. Sum discounted contributions from month one and divide by original customers. LTV covers the stated horizon only and needs forecast data. Payback requires discounted contributions to cover acquisition cost through the remaining horizon. |
| recurring | Paid accounts only, one period. Start with opening monthly recurring revenue (MRR). Deduct the opening revenue of lost accounts and contraction of survivors, add expansion, then new MRR. ARR = 12 × ending MRR. GRR excludes expansion and new sales. NRR includes expansion but excludes new sales. Divide both by opening MRR. Churn uses lost / opening customers. ARPU uses ending MRR / ending paying accounts. Keep reactivations, nonrecurring fees and recognized revenue separate. |
| market | Each serviceable count is a subset of buyers and reach is a subset of serviceable accounts. Multiply each count by annual net price for TAM and SAM respectively. SOM uses reachable accounts × win rate × price, scaled proportionally when expected wins exceed capacity. Annualized expected amounts can include fractional customers. Top-down gap is TAM less an independent total or null. Set disjoint false if overlap is unknown. |
| alternatives | Two or more comparable options. Add switching to known annual cost. Use null for an unknown annual cost or unverified fit and false for established failure. Review fit and nonprice evidence before ranking. |
| pricing | Signed midpoint elasticity = change in quantity / mean quantity divided by change in price / mean price. Compare total contribution at common unit variable cost. Match units round up to preserve prior contribution at a positive new unit margin. |
| diagnostics | For disjoint segments calculate conversions / eligible count before and after. Within effect weights segment rate changes by baseline shares. Mix is the remaining difference at current rates. Empty segment bases suppress decomposition. |
| experiment | One binary event per assigned unit. Treatment rate minus control rate gives absolute lift. Divide by control rate for relative lift. Compare absolute lift with a prespecified basis-point minimum. Record actual randomization, completion and harm flags. No significance test or causal certification. |

Exit 0 means no listed findings. Exit 1 identifies scenarios needing attention. Exit 2 rejects malformed or unsupported input. Triage prioritizes stop for reported harm, revise for enumerated profit or liquidity failures, investigate for other findings, and review otherwise. It cannot authorize a decision. A missing model gives no assurance about its domain. Inspect assumptions and the full findings even when a different finding dominates.
