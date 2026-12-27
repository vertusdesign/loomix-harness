# Respond when work finishes

Prefer the host's completion event, retained process handle or job subscription. Wait for exit or new output with a bounded timeout, drain both streams, and check the actual exit status and expected artifact. Early errors must wake the agent just like successes. Run cheap checks such as formatting and dependency probes inside readiness before a long job. Avoid long fixed sleeps followed by a status query. Check deadlines using a monotonic clock.

For a process already owned by the host, use its native wait operation. When a native coordinator has a wake-up event, pass a bounded signal wait into `watch.observe(read, run, wait=signal_wait)`. It must consume the signal, return promptly on completion or cancellation and honor the timeout in seconds. A signal only triggers a fresh read. A PID, a silent console, an ended chat or an unchanged log cannot prove an outcome.

## When the only interface is a local status file

An authorized reporter can atomically replace a small, private file under the chosen root. Use a fresh unpredictable 32-character lowercase hex ID for every run and pass it independently to the observer. Never reuse a previous run ID.

~~~json
{"run":"a19389ed0fcd47a8b86979d129a81a58","sequence":4,"done":3,"total":3,"state":"finished","code":0,"retry_ms":0}
~~~

`loomix watch --input progress.json --run a19389ed0fcd47a8b86979d129a81a58 --timeout 120 --idle 45`

Use a regular local file up to 2 KiB. Set `code` to null while running. Increase `sequence` on every change. Keep a positive fixed total and nondecreasing completed count. The fallback checks immediately, starts at 50 ms, backs off to two seconds and resets on progress. It makes no remote requests. A heartbeat alone never resets the idle budget. Limit one observation to an hour. Use timeout zero for a single read. Keep the original task deadline across calls.

- `finished` requires all items and exit code 0. Exit 0 means to verify the actual result independently. A status file is not an acceptance receipt.
- `failed` requires a nonzero integer exit code. For `cancelled` or `unknown` use a null code. Return immediately. Reconcile effects before any retry.
- `backoff` carries a positive `retry_ms` and null code. Return immediately with the full delay. Respect the server's minimum even if the current wait budget is shorter. All other states require zero retry delay.
- `timeout` or `stalled` ends observation only. Leave the original process untouched. Inspect progress, blockers and resource ownership. A second run may duplicate an effect.
- Unfinished or failed outcomes exit 1. Invalid, stale, regressing or disappearing evidence exits 2. Preserve the original process and investigate.

Use the fallback only when a reporter already exists or replaces slower polling. Never add file writes, extra checks or background processes to ordinary work to support monitoring.
