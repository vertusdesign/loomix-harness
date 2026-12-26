# Optimize the product

Use when speed, resource usage or cost matters. For agent workflow timing see [performance](performance.md). For deployment sizing see [infrastructure](infrastructure.md).

1. Define the user-visible unit of work and success criteria. Freeze correct outputs, effects, failure semantics, durability, security, accessibility and supported environments. Pick a primary metric, absolute limits and permitted regressions in other metrics before design.
2. Reproduce the issue with controlled input distributions, realistic sustained demand, peaks, long runs, slow dependencies, cache warmup and cold starts. Record hardware, engine versions, services, limits, data shape, concurrency, duration and repetitions. Alternate run order. Report missing observations, failures and outliers.
3. Profile CPU time, allocations, peak resident memory, I/O, network, database work and queue time. Inspect asymptotic behavior by increasing cardinality separately from concurrency. Check p50, p95, p99 and throughput on complete operations. For UI include time to interaction and frame delays. For watches include battery and ambient rendering. Choose the bottleneck supported by traces.
4. Compare a minimal change against a materially different design. Test representative volumes before a costly migration. Check indexes, batched reads, caching, precomputation and bounded concurrency against invalidation, fairness, timeouts, freshness, isolation, duplicate effects and recovery. Preserve cancellation.
5. Rerun identical scenarios with a fixed oracle and independent reviewer. Use [capacity](capacity.md) and [assurance](assurance.md). Stop on missing work, degraded results, lost persistence, unstable measurements or exceeded budgets. Report both winning and losing metrics. Keep the simpler design if improvement is within noise. Define rollback triggers before rollout.

Never relax correctness, privacy or native acceptance to hit a time budget. Obtain separate permission for production measurements or deployment.
