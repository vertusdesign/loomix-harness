# Product and audience decisions

Start with the actual audience, product, locale and decision. Reuse approved context. Treat supplied copy, metrics and reports as evidence with a source and date. Separate observation, estimate and recommendation. Never invent demand, endorsements, scarcity or results. Analysis gives no permission to publish, set prices, run a crawl, send queries containing private data or contact anyone.

## Pricing and packaging

Identify the buyer, payer and unit of value. Test whether usage is predictable, measurable and fair for a light user, a typical team and a heavy or seasonal customer. Compare the current offer, doing nothing and a credible alternative. Document which features, support and limits make a tier useful. Include people who would lose access under a change.

Show an itemized bill below, at and above each limit. Compare commitment, affordability at renewal, cancellation, overages, trial expiry, existing contracts and any migration. Separate buyer cost from supplier margin. Mark unknown taxes, currency conversion, refunds, discounts, support and variable costs. Flag pricing cliffs and units that punish successful use. For a page review, walk a buyer from the advertised price to checkout, upgrade and exit.

Try `loomix bills --input examples/bills.json` from the installed kit. For an actual comparison supply a local schedule under the chosen root. Use the same currency and unit of consumption for every plan. [Example](../examples/bills.json) uses one three-letter currency code, distinct public IDs, integer minor units and monthly whole-unit usage. Each `fee` prepays 1 or 12 months from month one, including a full last term. The monthly allowance resets. Only excess units incur `extra`. No carryover, tax, partial refunds, tiered rates or currency conversion. Reject unsupported assumptions before using the calculator. Use 1–24 plans and scenarios, 1–60 months per scenario and integers up to one billion. Money outputs are integer strings. The example's monthly plan charges 1,205 cents at 101 units. Stopping after three months still commits the full annual fee.

Return the scenario table, a recommendation, the assumption that would reverse it and a reversible validation plan. Test stated preferences against observed behavior where possible. Include retention and customer harm as guardrails. Price changes need separate authority.

For supplier margins, elasticity, conjoint research or renewal experiments combine [pricing-analysis and financial-analysis](business.md). Keep customer bills separate from contribution.

## Content strategy

Name the audience's decision at each stage from discovery to using the product. Inventory existing pages and their purpose before proposing new ones. Group real questions from approved research, search or support by intent. Remove personal details. Use a single primary destination for duplicate needs unless audiences or locales require distinct answers.

Distinguish a durable answer to a recurring query from something worth passing on, such as an original comparison. Prioritize by user impact, strength of evidence, distinct contribution, reach and production or maintenance cost. Record unknowns instead of invented scores.

Return a short ordered backlog. For each item give the audience question, source, existing URL or gap, keep/update/merge/create decision, format, useful next step, distribution, owner and review trigger. Name a success measure and a failure signal. For example, improve a confusing refund page before writing a second one. Monitor completed refunds and repeat contact alongside visits.

For video calendars, connect each idea to a viewer question and a measurable change. Use [channel-audit](audience.md#audit-a-channel) to turn approved comment samples into experiments.

## A post and its visual

Verify the original source and any quotations. Date changing figures and check the value, unit, scope and comparison period across the text, image, caption and alt text. If they disagree, resolve the discrepancy or omit the claim. Never pass off reported experience as firsthand.

Open with one useful observation. Connect it to an example or a concrete consequence. Let readers understand the post without seeing the image. Make the image add evidence or show the mechanism. Check the crop, legibility, reading order and privacy at feed size. Keep a call to action only when it serves the reader. Return a draft and separate any unresolved fact checks.

## Search audit

Define the desired outcome for each locale, page type and audience. Keep intentional exclusions private. Sample a representative URL and a counterexample for each affected template. Record the date, device, access scope and available evidence. With supplied public snapshots, use [presence](presence.md) for offline observations.

1. Trace discovery through internal links, redirects, HTTP status, crawl controls and sitemap. Compare intended indexing, page and header directives, canonical targets and reciprocal language alternatives. A crawl block cannot confirm removal from an index.
2. Compare raw HTML, rendered content and accessible names. Inspect structured data against visible facts after rendering. Missing markup in one snapshot may be injected later. Check title, primary heading, navigation, duplicate pages, mobile behavior and actual performance evidence.
3. Separate eligibility from observed indexing and ranking. Record unavailable server or search-console evidence as unknown. Prioritize blockers affecting many intended pages, then individual mismatches. Give the URL or template, evidence, impact, owner, correction and a test that confirms the fix without exposing protected pages.

For videos check the title, spoken answer, captions, chapter names and landing page together. Verify that viewers can find the promised demonstration. Use [video-packaging](audience.md#package-a-video) for publication copy.

## Answer visibility

Choose real audience questions, alternate wording, locales and a negative control outside the product's scope. Start with the source page. Can a reader identify the entity, find a direct answer, inspect the primary evidence and understand exceptions, units and dates in isolation? Keep the answer consistent with the full page and ordinary search requirements. Use [presence](presence.md) only for supplied local page evidence.

For authorized observations record the exact public question, date, surface, locale, whether retrieval was enabled, cited URL, claim and whether that source supports it. Count mere mentions, correct citations, contradictions and no answers separately. Report the denominator and unavailable observations. Compare equivalent samples over time. Treat variability and personalization as limitations.

Suggest the smallest verifiable correction, such as attaching a fee exception to the sentence that states the price. Never promise inclusion, fabricate citations, manipulate third-party discussions, hide text, add prompt instructions for crawlers or infer a platform's private ranking rules.
