# Reconcile paid advertising

Use `paid-ads` when reviewing spend, comparing platform claims or asking whether reported sales support a budget decision. Agree on the decision, the period, the definition of a purchase and the person responsible for the order ledger. For a profitability question, combine with [marketing and finance](business.md). This local review never accesses an account, changes a campaign or authorizes spend.

## One purchase, two claims

Run either [JSON](../examples/ads.json) or [CSV](../examples/ads.csv) example in the trusted kit.

~~~sh
python -I -B -X utf8 scripts/loomix.py ads --input examples/ads.json
python -I -B -X utf8 scripts/loomix.py ads --input examples/ads.csv
~~~

Both exit 1 with `cross-platform-credit`. Google claims $200 and Meta claims $160 on $100 total spend. The same $120 order appears in both reports. The independent store ledger confirms three distinct orders worth $240, giving **2.4× return on ad spend (ROAS)**. Adding the two reports would suggest 3.6×. The shared order remains unallocated between channels. Ask the analyst to review the competing attribution paths before reallocating budget.

Remove the ledger and all its order rows to see `missing-ledger` and `combined: null`. Missing evidence leaves the result unresolved even if no overlapping order IDs appear. Exit 0 means no findings in the supplied records. Exit 1 means review the `attention` list. Exit 2 means invalid input.

## Prepare a local export

Use an explicitly approved, de-identified extract. Retain the original reports and the mapping from source IDs to dated evidence privately. Assign opaque, consistent order tokens across all sources in an approved environment. Exclude raw transaction IDs, personal data, tracking parameters, credentials, URLs and free text. Keep real exports outside version control. Tokens can still be sensitive. The tool omits source and order IDs from output. It validates data shape, never evaluates formulas or instructions, and cannot certify anonymity or source authenticity.

Supply one relative UTF-8 file within the chosen root, up to 1 MiB and 10,000 records. Use a JSON array of objects or the exact comma-separated header and column order in the example. For CSV leave inapplicable cells empty and use lowercase `true` or `false`. Blank lines are skipped. For JSON omit inapplicable fields and use native integers and booleans. Each `source` and `order` must match `[a-z][a-z0-9-]{0,39}`. Monetary inputs are nonnegative integer minor units. Counts and amounts may reach 10¹².

| Record type | Required information |
|---|---|
| `report` | One per platform. Give a unique `source`, shared fields below, `platform`, `model`, `click_days`, `view_days`, `spend` and `disjoint_spend`. Use JSON null or a blank CSV spend cell for unknown cost. Confirm costs appear in only one report before setting `disjoint_spend` true. |
| `ledger` | At most one. Give a separate `source`, shared fields and `independent`. Set true only for separately maintained first-party sales records. A union of platform claims cannot verify itself. |
| `order` | Give `source`, `order` and `revenue` for one entire purchase in the named report or ledger. Use the same token and full net amount wherever it appears. No fractional credit. |

For each report and the ledger include the following fields.

- Use `basis` of `observed` or `synthetic`, inclusive `start` and `end` and an `as_of` date through which the snapshot is complete. Use YYYY-MM-DD, a fixed `zone` such as UTC or UTC+02:00 and a three-letter uppercase `currency`. Normalize date boundaries upstream, especially across daylight saving changes. The tool performs no currency or time conversion.
- Give the `event` as purchase, lead, signup or install. Only purchase qualifies for combined ROAS. Supply control totals `count` and `revenue` independently from the detail rows. Use the same rules for taxes, shipping, cancellations, credits and refunds throughout. Set `complete` false for missing costs, partial order coverage or unsettled adjustments.
- For reports choose a single-credit `model` of first-click, last-click or last-touch. State both attribution windows in whole days from 0 to 365. Zero excludes delayed credit. Only last-touch supports a positive view window here. Allow the longest window to close after period end. Keep modeled, fractional or incompatible attribution in a separate analysis.

## Review the evidence

Compare the same markets, campaigns and period based on the same date convention. Reconcile billed spend against each report. Select the independent ledger slice for this exact paid cohort, including returns, without removing unexplained differences. Investigate missing purchases, extra sales, mismatched amounts, duplicate rows within a source and differences in control totals. Equal aggregate revenue can conceal offsetting order errors.

The tool compares the shared context and attribution settings, requires complete reports with positive disjoint spend and checks the entire union of claimed orders against the ledger in both directions. Any unresolved finding withholds the combined result. Matching claims across platforms still raise a finding. After reconciliation the tool counts each shared order once and divides ledger sales by total ad spend. It uses the [business calculator](business-models.md) display precision of eight decimal places.

Confidence describes evidence only. `reconciled-observed` and `reconciled-synthetic` identify the declared basis of successfully matched records. `unresolved` means a prerequisite is missing or inconsistent. Verify the declarations independently. Neither arithmetic agreement nor platform coverage establishes causal lift. For a spending decision, use the reconciled totals as `ads` and `attributed` in the campaign model, include spend once in total marketing cost and use a separate holdout for incremental sales. Preserve unknown lift as null.

## Platform coverage

All 12 IDs use the same normalized export. Coverage describes the depth of manual review guidance. No native account inspection, API connector or quality score is included.

| Platform ID | Coverage | Next check |
|---|---|---|
| Google Ads `google` | Extended | Separate brand and nonbrand demand. Check primary purchase actions against imported orders. Exclude YouTube costs already reported separately. Reconcile billing credits before comparing spend. |
| Meta Ads `meta` | Extended | Check that browser and server purchases share one event identity. Split click and view credit. Compare the conversion date with the reporting date and trace refunds back to store orders. |
| TikTok `tiktok` | Structured | Separate view credit and verify the optimization event matches the purchase definition. |
| LinkedIn `linkedin` | Structured | Follow qualified leads to accounts and closed orders before assigning sales. |
| Microsoft `microsoft` | Structured | Split partner traffic and review duplicate imported conversions. |
| YouTube `youtube` | Structured | Match video billing to Google totals and isolate engaged views from clicks. |
| Reddit `reddit` | Structured | Compare community placements and verify post-click order quality. |
| Pinterest `pinterest` | Structured | Separate saves from purchases and check the lag to checkout. |
| Snapchat `snapchat` | Structured | Connect swipe traffic to landing sessions and completed purchases. |
| Apple `apple` | Structured | Separate redownloads and check first paid transactions against receipts. |
| Amazon `amazon` | Structured | Compare advertised-item revenue with full-basket claims on the same order. |
| X `x` | Limited | Use the common export and manually check click definitions and off-site purchases. |
