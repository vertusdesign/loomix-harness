# Product capacity and hosting cost

Use `loomix capacity` to check whether a change preserves behavior and fits a
specific hosting plan. It reads two sets of local observations against one
contract. It never sends traffic, starts a benchmark, fetches prices or
provisions resources. Use [performance](performance.md) for the time and cost
of the engineering task itself.

~~~sh
loomix capacity --input examples/capacity.json
~~~

The [sample](../examples/capacity.json) contains invented numbers. In case 1
the candidate completes 12,000 successful requests in 80 seconds. Its p95 is
110 ms and its p99 is 210 ms. With 20% reserved, the 40-connection pool has
32 usable connections. Raising the candidate peak to 33 in a disposable
copy produces `capacity-connections`, exit 1 and no paired deltas. A faster
response cannot make an exhausted pool acceptable.

## Before changing code

1. Trace the user-visible path through queues, services, caches, storage and
   the final durable effect. Freeze expected results, access decisions,
   ordering, cancellation, retry counts and recovery after restart. Include a
   second owner and a neighboring record. Keep the oracle independent of
   either build. Retain [native checks and independent review](acceptance.md).
2. Choose anonymous cases for normal load, a burst, forecast peak, cold and
   warm caches, large or skewed data, concurrent background work and recovery
   where applicable. Exercise growth at the target data size. Include each
   repeat as a separate case. Freeze the observations required for each,
   minimum sample and time thresholds, error and latency objectives, sustained
   demand, acceptable regression, headroom, forecast horizon and budget.
3. Compare the current path with the simplest viable change. Measure work
   per request, rows scanned and returned, query count, lock waits, memory,
   cache hit rate and the slowest dependency. Inspect query plans on a
   representative isolated copy. Test bounded batches, cursor pagination,
   suitable indexes or eliminating repeated reads before adding machines.
   Account for index size and write costs, cache invalidation, stale reads,
   backpressure and the time to drain a queue. Include temporary space for
   migrations, restore tests and rollback. Recheck durability and permissions.
4. Obtain actual limits and prices from an approved source. Record its date,
   region, units, quota windows and exclusions privately. Model co-resident
   workloads and the tightest applicable limit on the busiest instance or
   shared service. Run separate checks for separate bottlenecks and plans.
   Never assume that doubling hosts doubles throughput.
5. Use a reviewed local driver in an isolated environment with synthetic data
   and fake recipients. Alternate run order. Keep the fixture, request mix,
   concurrency, arrival schedule, dataset, cache state, runtime, resources and
   checks identical within each pair. Schedule arrivals independently of
   slow replies when measuring queueing. Count every request and retain
   failures. Record the entire window through drain or cutoff. Treat missing
   evidence as pending. A zero asserts a measured zero.

## Supply a report

Pass a project-relative, regular UTF-8 JSON file up to 4 MiB. Links, duplicate
keys, traversal, extra fields, fractions and negative numbers are rejected.
Use the exact [sample shape](../examples/capacity.json). All counts and
amounts are integers up to 10 trillion. Use anonymous IDs from 1 to 999999.
Keep raw traces, prices and mappings private. Review the numerical results
and identifiers before sharing.

The **contract** consists of `schema` set to `loomix-capacity-v1`, `limits`,
`prices` and `cases`. Agree on it before collecting observations.

- Each of 1 to 128 cases has a unique `id`. Map `workload`, `environment` and
  `checks` to the exact conditions, including the trial and behavior rubric.
  Map `expected` to the independently specified normalized result, state and
  side effects. Include positive `offered` and `min_rps`, positive
  `p95_ms` and `p99_ms` in ascending order or equal, and `max_error_ppm`
  between 0 and 1,000,000. RPS counts successful requests per second.
- In `limits`, set positive `min_samples` and `min_window_ms` for each run.
  `regression_percent` is the allowed rise in each latency percentile and
  fall in successful throughput, from 0 to 99. Set `reserve_percent` from 1
  to 99. Usable CPU in millicores, RAM in MiB, concurrent connections,
  operations per second on storage, network KiB/s and disk MiB each equal
  the corresponding limit after reserve, rounded down. CPU, RAM and disk
  limits must be positive. Set positive `horizon_days` and
  `retention_days`. Set `monthly_micros` in millionths of one currency.
- In `prices`, put all fixed monthly hosting and service charges in
  `fixed_micros`. Set monthly rates per GiB of storage and backup, the
  number of full backup copies, and rates per GiB of egress and million
  billable operations. Use one currency, billing month and tariff throughout.

Set `source` to `fixture` for exercises or `measured` for actual observations.
Only measured inputs may supply a `revision` of 64 lowercase hexadecimal
digits. For an enabled project check, declare `capacity` and `contract` under
`engineering` in `.loom/project.json` with the paths `.loom/capacity.json`
and `.loom/contract.json`. Place the four frozen fields together under
`capacity` in the contract file. Keep other configured checks intact. After
reviewing path changes and updating the inventory, use the full
`loomix plan` result's `engineering.revision` for the measured report. Measure
again on source or contract changes. A fixture, missing revision, stale
report, changed contract or finding cannot satisfy that project check.

Each of `baseline` and `candidate` contains `usage` and exactly one entry in
`runs` for every declared case. Match by `id`, `workload`, `environment`,
`checks` and initial queue depth. Supply these observations for each run.

| Fields | What to record |
| --- | --- |
| `observed`, `checks_passed` | Independently classified result ID and a boolean covering all required checks. Use null for an unknown. Both arms must match the oracle and pass. |
| `elapsed_ms`, `latency_ms` | Positive wall time and up to 32,768 strictly increasing pairs of positive whole milliseconds and counts for successful requests. Round each latency up. Include queueing and retries. Use an empty list for zero successes. |
| `errors`, `dropped`, `unfinished` | Terminal errors, discarded requests and unresolved work. These disjoint counts plus successes must equal the offered count. Count a retried request once at its final outcome. |
| `queue_start`, `queue_end` | Outstanding background work at matching boundaries. Neither run may accumulate backlog. Check job age and stuck items independently. |
| `peak` | Observed maxima in the same scope and units as each resource limit except disk. CPU and RAM must be positive. Include background and neighboring load. |

In `usage`, estimate retained MiB as existing data plus durable daily growth
for the full horizon plus expiring daily growth for the smaller of the
horizon and retention period. Count indexes, journals and replicas in the
appropriate component. Only classify growth as expiring after proving
authorized, timely expiration. Add peak `scratch_mib` for disk and storage
billing. Backups use retained space times the number of copies. Include
forecast `monthly_egress_mib` and `monthly_operations` for the same demand
in both arms. A GiB is 1,024 MiB. Round each metered charge up to one
millionth of the currency and add the fixed fee. The sample candidate
requires 11,032 MiB at peak and costs 42.241407 per forecast month.

## Interpret the result

- Exit 0 means the declared checks hold. Exit 1 returns `attention` and
  per-case or plan-level `flags`. Exit 2 means invalid or unmatched input.
  Recover missing observations or rerun matched trials. Keep the original
  evidence. Revisit the design, limits or hosting choice with the owner if
  the constraints cannot be met.
- Both arms need complete work, proven behavior and sufficient observations.
  Percentiles use nearest ranks. `sample_support` requires the agreed duration
  and at least the greater of 1,000 successes and `min_samples`. At 1,000,
  only ten sorted positions lie above the p99 rank, possibly tied.
  This threshold gives no statistical confidence interval. Inspect variation
  across independent runs and increase the sample for rare events.
- Candidate errors must meet the ceiling and never exceed baseline errors.
  Check p95, p99 and throughput against absolute targets and all three
  percentiles and throughput against the allowed relative change. Rates
  compare exactly before truncation to thousandths of a request per second.
  Only the candidate must fit the hosting and spending limits.
- Any finding suppresses **all** `paired_delta` values. Otherwise deltas are
  candidate minus baseline, using displayed rates. Negative cost and latency
  deltas mean reductions. A single favorable pair cannot establish a trend.
- This checker cannot authenticate inputs, reconstruct omitted cases, model
  nonlinear tariffs or infer future traffic. Verify provider billing tiers,
  failover load, per-shard hotspots, backup capacity, contention and actual
  plan restrictions separately. Keep required live checks pending until
  explicitly authorized. The report itself grants no admission or authority.
