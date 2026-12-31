# Stop and recover adapter jobs

Loomix supervises project checks launched through the [qualification gate](../scripts/gate.py) and [local checks](lite.md). This includes [isolated preflight](preflight.md) and selected test units. Keep each adapter and its descendants in the assigned job until they finish. Join child processes, close inherited pipes and wait for final writes before returning a result. A successful exit with a live descendant fails the check. Each captured pipe has a 16 MiB limit. Keep verbose logs outside the protocol.

Use reviewed, finite commands. A process group or job cannot establish that an external service, remote worker or deliberately detached process has stopped. On Unix, children must stay in the supplied session and process group. Avoid daemon mode, new sessions, independent process groups and work submitted to an existing service. Where a native tool requires these features, use its own reviewed execution controller with explicit cancellation and completion evidence. Preserve the project's stronger controls.

## What happens when a check stops

The [worker supervisor](../scripts/worker.py) records a private pending marker before launch. Its local metadata includes the coordinator, start time, temporary directory names, pool participation and, when available, the leader PID. It omits arguments, environment values, input packets and output. A shared pool also keeps the project path beside the marker, so a blocked project can name the owner. An unused resource reservation launches nothing and needs no recovery record.

- On Windows the adapter starts suspended. Loomix assigns it to a new Job Object with kill-on-close before resuming the thread. A failed assignment aborts the launch. Cancellation requests a console break for that process group when available. Forced termination targets the job. Loomix checks the active process count.
- On Unix the adapter starts in a new session. Loomix keeps its direct child unreaped during group signalling, sends TERM and escalates to KILL if necessary. It checks for live group members using Linux procfs, signal 0 on macOS and otherwise the system `ps` command. On macOS a denied signal probe can trigger a fallback `ps` listing. The listing has its own ten-second timeout. An exited zombie cannot continue writing.
- A timeout, a keyboard interruption, a termination request or a closed terminal cancels the check. A forced kill of the coordinator cannot be handled and leaves the marker. Interruption of a parallel batch also signals its active checks. Allow up to 200 ms for a graceful response where supported. Loomix budgets two seconds for process and pipe cleanup. Waiting for an operating system probe can extend elapsed time. A blocked input or a child holding output open cannot turn into an unlimited pipe read by the coordinator.

A confirmed shutdown releases the reservation and permits ordinary temporary cleanup. The failed run still needs investigation and a fresh pass. If a macOS sandbox refuses both signal 0 and `ps`, Loomix reaps the finished child and requires the process group to disappear. Two refused probes alone confirm nothing. If termination or pipe closure is uncertain, Loomix reports **Worker shutdown pending** and retains the marker and affected scratch areas. Loss of the coordinator can also leave a pending marker. Never treat an unlocked resource, a quiet log, a timeout or an old PID as proof of completion.

## What Loomix clears by itself

The next check removes a leftover marker if this computer can prove that the job ended. An empty marker or one ending in `-uncertain.pending` requires manual recovery because recording the last observation failed. Look for the original name without `-uncertain` in the shared pool. For ordinary markers one of these two facts is enough.

- The same computer has restarted since the launch.
- The coordinator no longer exists and neither does the whole process group or job leader that it started.

The marker names the computer, its start and, on Linux, the PID namespace. A marker from another computer or container stays. Give cloned virtual machines their own machine ID or name, otherwise they look like one computer. So does a marker from an older Loomix, one whose process number is in use again or one that the system refuses to answer about. On Windows only the process facts count. If Loomix itself reported an uncertain end, for example because a helper kept the output open, the marker says so. Then only a restart of the computer or a person clears it. A helper that left its group and closed the output stays invisible here, which is why adapters must not start one.

## Recover one interrupted job

These steps apply when Loomix cannot prove the end of the job and keeps the hold.

1. Stop retries and retain the checkout, matching scratch areas and local evidence. Locate the named `.worker-*.pending` file in `.loom/local/workers` in the owning checkout. A direct call in an unbound disposable directory keeps the marker at its root. A participating [resource pool](resources.md#choose-one-runner-folder) also uses the same filename in the runner folder selected at launch. Resolve pending work there before changing the folder. A pool marker contains one byte and is locked while supervised. The message names the project that started the job. This is a hint and proves nothing about the process.
2. Reconcile the exact coordinator and job with the operating system or native host. Check creation times, job or process-group membership, live descendants, open handles, ongoing writes and any native scheduler. PIDs can be reused. Never signal a number copied from a marker or use a broad process-name match. If ownership or shutdown is uncertain, keep the hold and obtain host-level help.
3. After confirming shutdown, inspect any partially written outputs. Preserve needed evidence outside disposable trees. Under project authority remove only that confirmed job's marker and its matching unlocked pool marker, if present. The `.owner` note of a removed marker disappears on the next check. Leave other markers, leases and budgets untouched. Recover or discard only verified, owned scratch areas.
4. Check the workspace and native controls again, review the cause and run fresh checks against the current candidate. Removing a marker supplies no passing evidence or approval.
