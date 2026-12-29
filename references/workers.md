# Stop and recover adapter jobs

Loomix supervises project checks launched through the [qualification gate](../scripts/gate.py) and [local checks](lite.md). This includes [isolated preflight](preflight.md) and selected test units. Keep each adapter and its descendants in the assigned job until they finish. Join child processes, close inherited pipes and wait for final writes before returning a result. A successful exit with a live descendant fails the check. Each captured pipe has a 16 MiB limit. Keep verbose logs outside the protocol.

Use reviewed, finite commands. A process group or job cannot establish that an external service, remote worker or deliberately detached process has stopped. On Unix, children must stay in the supplied session and process group. Avoid daemon mode, new sessions, independent process groups and work submitted to an existing service. Where a native tool requires these features, use its own reviewed execution controller with explicit cancellation and completion evidence. Preserve the project's stronger controls.

## What happens when a check stops

The [worker supervisor](../scripts/worker.py) records a private pending marker before launch. Its local metadata includes the coordinator, start time, temporary directory names, pool participation and, when available, the leader PID. It omits arguments, environment values, input packets and output. An unused resource reservation launches nothing and needs no recovery record.

- On Windows the adapter starts suspended. Loomix assigns it to a new Job Object with kill-on-close before resuming the thread. A failed assignment aborts the launch. Cancellation requests a console break for that process group when available. Forced termination targets the job. Loomix checks the active process count.
- On Unix the adapter starts in a new session. Loomix keeps its direct child unreaped during group signalling, sends TERM and escalates to KILL if necessary. It checks for live group members using Linux procfs, signal 0 on macOS and otherwise the system `ps` command. On macOS `ps` runs once at the end, and a sandbox that refuses it does not hold the job. An exited zombie cannot continue writing.
- A timeout or keyboard interruption cancels the check. Interruption of a parallel batch also signals its active checks. Allow up to 200 ms for a graceful response where supported. Loomix uses a two-second cleanup deadline for process and pipe checks. A blocked input or a child holding output open cannot turn into an unlimited pipe read by the coordinator.

A confirmed shutdown releases the reservation and permits ordinary temporary cleanup. The failed run still needs investigation and a fresh pass. If termination or pipe closure is uncertain, Loomix reports **Worker shutdown pending** and retains the marker and affected scratch areas. Loss of the coordinator can also leave a pending marker. Never treat an unlocked resource, a quiet log, a timeout or an old PID as proof of completion.

## Recover one interrupted job

1. Stop retries and retain the checkout, matching scratch areas and local evidence. Locate the named `.worker-*.pending` file in `.loom/local/workers` in the owning checkout. A direct call in an unbound disposable directory keeps the marker at its root. A participating [resource pool](resources.md) also uses the same filename in `.loomix-runners-v1` under the user's home directory. A pool marker contains one byte and is locked while supervised.
2. Reconcile the exact coordinator and job with the operating system or native host. Check creation times, job or process-group membership, live descendants, open handles, ongoing writes and any native scheduler. PIDs can be reused. Never signal a number copied from a marker or use a broad process-name match. If ownership or shutdown is uncertain, keep the hold and obtain host-level help.
3. After confirming shutdown, inspect any partially written outputs. Preserve needed evidence outside disposable trees. Under project authority remove only that confirmed job's marker and its matching unlocked pool marker, if present. Leave other markers, leases and budgets untouched. Recover or discard only verified, owned scratch areas.
4. Check the workspace and native controls again, review the cause and run fresh checks against the current candidate. Removing a marker supplies no passing evidence or approval.
