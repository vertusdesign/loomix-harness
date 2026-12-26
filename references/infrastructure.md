# Plan hosting capacity and cost

Before choosing a platform, record the verified plan, date, region, billing period, currency, hard limits, throttling and burst rules. Include CPU and execution time, RAM, process and connection limits, storage, IOPS, egress, background schedules, runtime versions and database features. Unknown limits need confirmation from the operator's approved material or the provider's official documentation. Never assume zero cost or unlimited capacity.

Build a workload table for today, peak demand and the agreed growth horizon. Include concurrency, payload distribution, reads and writes per operation, cache misses, background overlap, maintenance windows and failed dependencies. Check arrival rate against completions, backlog clearance and p95/p99 response objectives. Compute storage with retained data, indexes, logs, rebuilds and backups. Reserve headroom for spikes and recovery. Separate fixed costs, metered requests, egress and additional storage. Document excluded taxes, pricing tiers, commitments and overage rules.

Compare at least two viable options, including the smallest improvement to the current one. Estimate total operating and migration cost. A faster database query may still exhaust a shared CPU allowance during a daily rebuild. Try sustainable alternatives on an isolated representative workload. Validate data correctness and run [capacity](capacity.md). Mark unknowns as unverified.

Record failure domains, rollback owner, backup age and recovery time objectives. Specify signals for reassessment, alert thresholds, an escape plan and what users see during overload. Recheck quotas on a new plan or major data growth. A local result grants no authority to increase spending or deploy.

See [capacity planning](https://learn.microsoft.com/en-us/azure/well-architected/performance-efficiency/capacity-planning).
