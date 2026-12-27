# Measure whole tasks

See [request time and verification](efficiency.md) for combined routing, same-context reuse, dependency calibration, control failures and queue metrics.

Use `loomix performance report` in an initialized, isolated project. The report separates total elapsed time, recorded waits, work phases, checks, retries and outcomes. All commands run locally. No measurement grants permission, passes a gate, launches a provider or changes the required [acceptance process](acceptance.md).

## Record a task

A successful managed `loomix start` starts an intake clock unless you started one explicitly. Use one isolated tree per active task. In shared work include `--session ID` as the current owner. To include early reading or measure an unmanaged workflow, run `loomix performance start` before intake.

Mark changes when they happen. For example, while waiting for an outside decision, enter the first command below. Enter the second when work actually resumes.

~~~sh
loomix performance phase wait-user
loomix performance phase implementation
loomix performance report
~~~

Choose from `intake`, `plan`, `implementation`, `preflight`, `qualification`, `review`, `fix`, `integration`, `package`, `handoff`, `wait-user`, `wait-agent` and `wait-infra`. Each change closes the previous interval. The clock continues across CLI invocations and restarts. Successful managed operations also mark the following boundaries.

| Command | New phase or effect |
|---|---|
| `e1`, `i1` | Plan |
| `w1` | Implementation |
| `pause`, `resume` | Wait for the user, then restore the previous phase. Select a more specific wait if needed. |
| `raise-issue` | Fix and count a finding |
| `resolve`, `qualify`, `review` | Review |
| `seal` | Package |
| `verify` | Handoff and record which run was verified |
| `archive` | Close an unfinished measurement as archived. Preserve an explicitly finished one. |

At the agreed end of the task, after its checks and handoff and before archiving, record the actual outcome. This example assumes zero observed defects and regressions, one round of rework and known resource totals.

~~~sh
loomix performance finish --outcome passed --defects 0 --regressions 0 --rework 1 --tokens 28400 --cost-micros 125000
loomix performance report
~~~

Use `failed`, `blocked` or `cancelled` where applicable. Count defects found by the independent final evaluation, regressions against the starting behavior and rounds of rework using the same rubric throughout the study. An unmanaged measurement also records a successful Loomix verification when it matches the latest fresh qualification in that measurement. Record total tokens across all participants and actual cost in millionths of one common currency, including retries. Omit unknown quantities. An omitted value remains unknown. Recording a zero asserts a measured zero. The CLI never infers quality from the absence of findings. Use `report` before retrying an interrupted finish.

## Run a paired study

Agree on the cases and number of trials in advance. Use equivalent clean copies and independent sessions. Alternate or randomize which workflow runs first. Keep the starting revision, prompt, acceptance rules, observation window, model, reasoning effort, tools, environment, cache conditions and resource limits equal. Keep all unsuccessful trials. Never relax safety rules or required checks to create a baseline.

Assign anonymous integers from 1 through 999999 using the same private mapping in both arms. The case identifies the exact input and scope, trial the repetition within that case, model the provider and model settings, environment the machine and tools, checks the quality rubric and required checks, and budget the resource limits. Supply all six IDs before the managed start. For example, begin one baseline trial with the following command.

~~~sh
loomix performance start --arm baseline --case 1 --trial 1 --model 1 --environment 1 --checks 1 --budget 1
~~~

Run the baseline workflow through its real end, recording phases and finishing as above. Repeat in the matching clean environment with `--arm loomix`. Use identical start and end boundaries. Repeat with a new trial ID for each pair. For an existing workflow without automatic hooks, use the same manual phase boundaries. If a task crosses trees, finish the local segment before offering the task. Use `--outcome blocked` when work is incomplete. After `relay take` the authorized owner can run `loomix --session ID performance start` to measure a new segment. A paused task starts in `wait-user` until resumed. History before the new start stays outside the segment, including on a return to the original tree. Keep segment reports separate from whole-task comparisons. Do not copy a private cache between trees.

Export each arm in its own tree. Save the JSON output to private files outside both source inventories. Export includes all study trials for that arm, including failures. It excludes ordinary measurements without study IDs. For multiple isolated trees combine only the `trials` arrays of like exports under the same envelope, retaining every trial. In a separate directory containing the two files run the comparison.

~~~sh
loomix performance export --arm baseline
loomix performance export --arm loomix
loomix performance compare baseline.json loomix.json
~~~

To inspect a complete synthetic example, from a verified Harness clone run the following read-only command. The files [baseline](../examples/performance-baseline.json) and [Loomix](../examples/performance-loomix.json) contain invented numbers to illustrate pairing and one slower trial. They provide no evidence of a speed improvement.

~~~sh
loomix performance compare examples/performance-baseline.json examples/performance-loomix.json
~~~

## Interpret the results

- `wall_ms` sums phase intervals on the local wall clock. `wait_ms` sums the three marked wait phases. `active_ms` is the remainder. Unmarked idle time stays in the last phase. Treat clock changes, missing transitions and unattended intervals as measurement limitations.
- `check_ms` and `adapter_ms` are separate breakdowns **within** elapsed time. Never add them to the total. [Timing history](preflight.md) supplies monotonic attempt durations, status and reasons. Overlapping adapter intervals count once using their UTC boundaries. Mark `qualification` or `preflight` before running checks for precise phase attribution. Automatic boundaries after successful commands cannot reconstruct when editing actually stopped.
- Full runs include `test` and `qualify`. A repeat means another invocation of the same action within one task. A first test followed by a first qualification counts as two runs and zero repeats. Inspect `by_action` and `by_reason` for durations, failures and repeats. Use the check's `--reason` to distinguish fixes, review, integration, environment problems and changes of scope.
- Each reported metric shows the available sample count, total, median (p50) and nearest-rank p95. With small samples the p95 can be the maximum. Paired deltas are Loomix minus baseline for each matched pair, summarized after subtraction. A negative wall-time delta means less elapsed time. Missing resource totals suppress that metric's paired delta. No result establishes causation or statistical significance.
- A mismatched case, repetition, condition, source type, duplicate or invalid input stops comparison with exit 2. Failed outcomes, missing quality, increased defect or regression counts in any pair, incomplete history, unresolved check failure, invalid time or missing required verification leave the arm summaries visible and suppress all paired deltas with exit 1. Every managed trial and any manual trial using Loomix qualification needs verification of its latest qualification inside the measurement. When closing the clock, Loomix rechecks the current candidate and its seal at the original verification level without rerunning adapters. A changed candidate or missing evidence invalidates the verification for comparison. A purely external workflow can report its own independent result. A complete comparison exits 0. Always inspect sample sizes and warnings. The CLI checks declared conditions and cannot authenticate measurements or detect omissions from both arms.

## Local data and limits

`.loom/local/performance.json` holds one current clock, the last 50 ordinary measurements and up to 100 study trials. Use a fresh study tree after that limit. The private clock records a task binding, time and timing cursors. Public JSON omits these, paths, source text, adapter names, candidate hashes, sessions, model names and task IDs. Review anonymous IDs, durations, costs and sample sizes for sensitivity before sharing. Comparison reads local relative JSON files up to 4 MiB each. Neither export nor compare sends data.

The underlying timing log retains at most 50 attempts and also has a size cap. A missing starting cursor, interrupted attempt or a full log with no starting cursor makes coverage uncertain. Preserve the log until the measurement is complete. A damaged diagnostics file cannot grant or invalidate acceptance. Preserve it privately and investigate the clock, file or scope problem before using results. In a restricted context follow the project's stronger privacy rules.
