# How much work did reuse avoid?

Measure whole requests with [performance](performance.md). Measure the native controller separately to find out whether an optimization pays for itself. The numbers below cover a controlled local verification task, from starting the runner on prepared input through validating the resulting evidence. The [historical LTK comparison](ltk-adoption.md) includes a separate experiment on 11 real JavaScript inputs and the limits of that comparison.

## Paired offline trial

Run `python -I -B -X utf8 tutorial/native_checks.py --pairs 10` in the distribution root. Use only trusted code. The tutorial creates disposable copies, runs shipped CLI validators, exercises the small Python card module and uses simulated native witnesses. It operates on 13 groups with 15 cases per snapshot. The full arm executes all 13 groups. Each local change executes two groups and inherits eleven. The base-only trial retains twelve results and runs integration. It does not measure Git merge time.

The table shows seconds on one Windows host with Python 3.13.15. Ten pairs per scenario alternate which arm goes first after a baseline and a confirming shadow run. Each arm uses the same target input and environment. Cells give p50 / p95 in that order. First means the first completed worker, CPU means parent process CPU time. See the LTK experiment for child CPU and peak memory.

| Task | Full elapsed | Enabled elapsed | Median reduction | First, full → enabled | CPU, full → enabled |
|---|---:|---:|---:|---:|---:|
| Guide wording | 2.128 / 3.676 | 0.171 / 0.379 | 92.0% | 0.047 / 0.234 → 0.038 / 0.065 | 0.359 / 0.500 → 0.117 / 0.188 |
| Deployment flag | 1.849 / 2.321 | 0.171 / 0.378 | 90.8% | 0.062 / 0.108 → 0.042 / 0.060 | 0.344 / 0.484 → 0.148 / 0.203 |
| UI color token | 1.478 / 1.577 | 0.282 / 0.294 | 80.9% | 0.054 / 0.074 → 0.131 / 0.144 | 0.359 / 0.469 → 0.156 / 0.219 |
| Glyph foreground | 1.566 / 2.272 | 0.242 / 0.304 | 84.6% | 0.061 / 0.089 → 0.049 / 0.059 | 0.406 / 0.469 → 0.133 / 0.188 |
| Isolated title function | 1.551 / 2.121 | 0.278 / 0.302 | 82.1% | 0.066 / 0.088 → 0.048 / 0.063 | 0.406 / 0.484 → 0.141 / 0.219 |
| Only base identity | 1.655 / 2.277 | 0.196 / 0.245 | 88.2% | 0.074 / 0.081 → 0.058 / 0.063 | 0.375 / 0.547 → 0.172 / 0.203 |

The UI token took longer to return the first result because a cheaper independent check no longer ran. The tenth observation determines nearest-rank p95 in this small sample. The percentage compares arm medians. Host contention varied. Startup, creating inputs, initial calibration, independent review and final promotion are outside these windows. Speedups in a small project depend on the cost of its independent workers. Instrument each adopter before projecting customer impact. Measure failed trials separately.

Both modes rejected an intentionally broken title function and an invalid chapter list. Both rejected the syntax defect in the real-file experiment. No enabled arm passed one of these defective inputs. A separate, deliberately incomplete model in the shadow tests shows how a predicted pass can fail. That control must quarantine the rule. None of these observations establishes universal independence.

## Repeat the controls

From the source repository run the following with an isolated interpreter.

~~~text
python -I -B -X utf8 -m unittest discover -s tests -k test_dependency_graph -k test_incremental -k test_ltk_shadow -k test_combine -k test_resources
~~~

| Introduced difference | Required observation |
|---|---|
| Transitive dependency, conditional or dynamic import, filesystem read, child process, missing trace | Follow the full chain. Unknown confined effects rerun their consumers. Global uncertainty forces a complete run. |
| Shared helper, tool, ordering, Python, PHP, Node, library or admission rule | No old calibrated proof can authorize inheritance under new global conditions. |
| File created or deleted, directory changed, schema or test alone edited | Affected inputs move. Preserve declared wider controls. |
| Mutation operator, target, condition, detector or invariant changed | Rerun the mutation. Reject a surviving mutant. |
| Local permission and a separate rules edit | Only the independently pinned boolean can have narrow scope. A rules change stays broad. |
| Fast-forward destination or new interaction in the merged graph | Inspect the actual tree, deny overlaps and rerun affected and integration work. |
| Tampered object, expired proof, partial save, restart | Verify the protected address, discard incomplete state and resume only the confirmed attempt. |
| Unexpected case, skip, flaky outcome, hidden defect, missing inventory or map edit | Refuse credit. A failed comparison blocks reuse, including concurrent publication. |
| Duplicate work, short work beside a constrained worker, occupied GUI, reduced RAM or disk | Independent jobs progress when allowed. No partial leases while waiting. Recheck identity before execution. |

## Field rollout

Keep the cold path and record paired requests from the start event through confirmed delivery. Use comparable versions, workload, host class and native obligations. Report elapsed p50 and p95, time to first useful result, queue waits, resource pressure, peak memory, retries, misses and failed comparisons. Include unsuccessful attempts and integrated changes. A target reduction is useful for planning. An unverified omission always costs more than the saved run.
