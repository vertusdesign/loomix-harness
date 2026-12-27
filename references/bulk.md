# Before changing many records

Use this for a bulk edit, repair, migration or backfill. Skip it for unrelated work. Start from the existing dry run. Keep records and credentials in the native tool. Loomix can inspect a redacted plan offline. It cannot authorize a write, guarantee that an inventory is truthful or operate the service.

## Spend verification time once

1. Record a stable source revision and destination identity. From the same inventory pass, classify rows by cost, write steps, size and exceptions. Count all pages, unchanged rows and affected IDs. Resolve aliases and assign temporary numeric IDs to planned parents and children. Check the entire desired graph, including ancestors outside the pilot. Do not request a second export just to populate this tool.
2. Use `loomix bulk --input examples/bulk.json` from a trusted extracted kit. For the example the planner selects rows 1, 3 and 5, forecasts 36 requests with a ceiling of 42, and lists nine repeated reads for inspection. Use `--observations progress.json` with the same plan to account for confirmed rows and update the estimate. A plan fingerprint changes with the run, snapshot, costs or inventory.
3. Pilot the smallest and largest examples in each action and risk combination. Include a shared parent, newly created relation, ambiguous name, boundary page and interrupted record when applicable. Simulate faults offline. A pilot on a live target requires explicit authority. Review the actual target, access, persisted intent and preconditions before each effect. When uncertain, reconcile the original intent by reading. Never automatically retry an ambiguous write. Resume the remaining IDs from the durable native journal. A verified pilot row is already done.
4. Stop expansion on a gap, overdue response, limit, mismatch, missing receipt or changed version. Do not reset the journal to clear a hold. Rebuild a changed plan from the latest verified state. Preserve independent records and unrelated fields. Reconcile the entire original inventory at the end. Run the same planner on the result and expect no further changes.
5. Measure total elapsed time from request through verified delivery. Include input preparation, queues, retries, review and overhead. Compare against the same work and checks under the same conditions. Replace redundant reads or loops before enabling a slower workflow. Keep the faster safe path if the result is a tie or unclear. Never use a time target to waive correctness.

## Local input

Start with [the small example](../examples/bulk.json). Use integer counts and opaque positive numeric IDs. Keep the mapping to real identities private. The local projection accepts up to 100,000 changed rows and 16 MiB per file. For larger jobs, first verify uniqueness, dependencies, global budgets and all pages in the source system. Split only at independently reconciled boundaries. Do not split a shared budget into several full allowances.

- `run` identifies this invocation. Bind `snapshot` to one immutable manifest including target, scope, identities, expected revisions and policy. Keep `total = unchanged + number of items`. Let the native inventory prove those counts and detect duplicated or missing pages.
- `parents` lists every [child, parent] pair, using 0 for a root. Each ID has one direct parent. Include all intended IDs in `required` and the resulting full assignment in `members`. Both may be empty when there is no taxonomy. Check unresolved identities in the source. The helper checks uniqueness, required membership, cycles, missing nodes and explicit ancestor assignment.
- Give each item an `id`, `class` and positive `size`. Use the applicable `risks` from `new-parent`, `alias`, `shared`, `recovery`, `page-edge`, `conflict` and `boundary`. Include cross-products by class. Model independent write counts as different classes. A risk label requests coverage. It does not resolve a conflict.
- `setup` includes shared reads, pagination and elapsed milliseconds once. Class `reads` includes all checks, `writes` includes all expected effects and `retries` reserves extra **reads**. `repeated_reads` counts potential overlaps already included in reads. Estimate `typical_ms` and a conservative `upper_ms` including throttling, backoff, queue and retries. Use observed per-class averages for remaining work after a pilot. The upper forecast reserves full class ceilings for remaining rows. This is serial planning. Use [capacity](capacity.md) to check measured peak CPU, RAM, I/O, rate limits and connection headroom before parallelizing independent reads. A write shared by several rows needs a single owner and separate accounting.
- Bound requests, total milliseconds, pilot size and cost. Use integer millionths of a single currency in `pricing` and `limits.cost_micros`. Use null for both only when there is no monetary decision. Missing prices with an active money cap block expansion. Never infer a free operation. Use the project's separate spending policy for paid models and services.

## Updating the forecast

Supply an ordered snapshot, including all previously processed rows once. The following deliberately incomplete example returns a hold. Replace the fingerprint with the actual result of planning.

~~~json
{
  "plan": "COPY_THE_PLAN_DIGEST",
  "results": [
    {"id": 1, "state": "verified", "checks": ["authority", "revision", "intent", "readback", "preserved"], "reads": 5, "writes": 1, "ms": 520}
  ]
}
~~~

Include the five named checks only when the native receipts prove each property. Use `failed`, `drift` or `unknown` for unresolved outcomes. Inspect `flags`. An unresolved outcome returns a null forecast. The reported requests cover observations only. They exclude setup and cannot price missing outcomes. A partial pilot, out-of-order expansion or drift gives `hold` and exit 1. Invalid inputs or a stale plan give exit 2. A clean forecast gives exit 0 and recommends `pilot`, `continue` or `final-reconciliation`. An empty residual inventory with no classes and all rows unchanged yields `no-changes`. No result grants admission. A caller must retain the original journal, check cumulative history and enforce holds independently.

## Find redundant work

Only coalesce reads that share a target, permissions, fields, revision and consistency requirement. Key a per-run cache by all five. Invalidate affected keys on writes and drift. For a batched read, verify exact unique requested IDs, names, parent relations and pagination. Compare independent confirmations across separate observations. Never replace both with one cached answer. Check errors, partial commits and cancellation using the existing test suite. Use [completion signals](watch.md) and [inspect repeated checks](efficiency.md) before adding a polling loop or another test pass.
