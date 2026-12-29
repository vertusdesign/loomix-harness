# Share local test capacity

Loomix schedules adapters in managed tasks and projects using admission controls. Other projects can opt in by adding `resources` to `.loom/project.json`. Omitting it in a legacy project preserves its existing scheduling. A native scheduler that already controls the same checks should own this step once. Keep the [integration queue](delivery.md) and the project's stronger isolation rules.

## Set the limits

Size each worker from a representative run, including its child processes and temporary outputs. For example, if the adapter named `shortcuts` takes keyboard focus, add this top-level setting and retain the rest of the project configuration.

~~~json
{
  "resources": {
    "max_workers": 3,
    "ram_mib_per_worker": 1536,
    "disk_mib_per_worker": 768,
    "gui": ["shortcuts"],
    "short": [],
    "browser": [],
    "io": [],
    "wait_seconds": 20
  }
}
~~~

Every field is optional. An empty object uses the defaults. Use whole numbers for limits.

| Field | Default | Effect |
| --- | --- | --- |
| `max_workers` | 4 | Allow 1–4 participating workers, counting jobs already running when scheduling this group. The project’s [isolated preflight](preflight.md) worker limit still applies. Ordinary adapters run serially within a run. |
| `ram_mib_per_worker` | 1024 | Estimate available physical memory per worker in MiB. |
| `disk_mib_per_worker` | 512 | Estimate free space per worker in MiB on both the checkout and temporary volumes. |
| `gui` | [] | List unique configured adapter IDs that need exclusive access to the desktop. Mark every focus-sensitive check, including wrappers that launch a GUI. |
| `short` | [] | Give short, measured checks up to three seconds of priority over a competing request. |
| `browser` | [] | Reserve a single shared browser lane for each named adapter. Also use GUI for window focus. |
| `io` | [] | Reserve a single shared lane for heavy storage activity, in addition to free disk space. |
| `wait_seconds` | 30 | Allow 0–60 seconds of contention per request. Zero tries once. |

The two size estimates accept 1–1,073,741,824 MiB. Setting either explicitly makes that estimate a required minimum, even if the chosen number matches the default. If a required reading is unavailable or cannot fit one worker, resolve the shortage before retrying. Without explicit minima, low or missing readings reduce parallel work to one worker. Keep your own checks for write access, dependencies, permissions and output locations.

## Interpret the readings

The read-only estimate reports `available_workers` before competing leases. It grants no reservation or approval. CPU capacity uses the process affinity mask where available. On Windows, `cpu_busy_percent` uses system CPU time deltas. The first sample takes about 40 ms. Nearby checks share samples. On Unix the percentage estimates pressure from one-minute load divided by available processors, capped at 100. Loomix keeps a spare processor when possible. Unknown pressure or processor count limits work to one worker.

`ram_mib` uses available physical RAM on Windows, Linux `MemAvailable` or free pages on macOS. `disk_mib` uses the smaller free-space reading from the checkout and expected temporary location. Previews avoid creating test files. Confirm the actual scratch location if the runtime can fall back to another volume. Host readings may exceed container or CI quotas. Keep the runner's tighter limits in force.

## What happens during a run

Before each group Loomix checks current capacity and reserves a consecutive group of at most four workers. It counts live slots and subtracts their estimated memory and disk costs. This can leave extra headroom when the operating system already reflects those costs. A GUI check runs alone in its group and holds the shared GUI lock. Other participating checks that need focus wait. Background work may continue. Reserve a dedicated desktop if other tools or users could interfere.

Each user account shares OS locks and small numeric budget files in `.loomix-runners-v1` under its home directory. Jobs in other worktrees and participating repositories share this pool. Waiting releases partial claims and retries with fresh readings. For isolated groups only, ready work runs before blocked resources and short jobs go first. Only compatible independent workers share a group. The scheduler reserves all needed lanes or releases them before waiting. Earlier requests cannot be overtaken indefinitely. Up to 24 live requests share the queue. Once a group starts, its workers finish before the next group. If capacity stays busy, inspect the active run and resume after it releases its slots. Keep all required checks and preserve failure evidence.

An agent sandbox must allow writes to this folder. Otherwise a check stops with **Cannot write to .loomix-runners-v1** and starts nothing. If the owner approves a sandbox exception, the Claude Code setting is `{"sandbox": {"filesystem": {"allowWrite": ["~/.loomix-runners-v1"]}}}` for the shared pool. Do not redirect the pool to another folder, since other projects would no longer see its locks.

Process exit releases locks. Unlocked budget files are ignored. Check for surviving child processes before resuming interrupted work. Never delete active locks or assume that a free slot proves a desktop is clear. Separate hosts, accounts and nonparticipating processes need their own coordination. These estimates do not impose operating-system quotas or change process priorities.

## Right-size different checks

Use measured peaks for the entire process tree, including temporary files and simultaneous actions. Compare a cold and warm run with the same coverage and a realistic competing workload. Include high-water marks, queue time, failures and a safety margin. Retain the conservative setting if evidence is missing. A short command or a successful run does not establish a safe minimum.

Under `resources` an optional `estimates` map sets a specific request for each named adapter. For example, `"estimates": {"lint": {"ram_mib_per_worker": 384, "disk_mib_per_worker": 128}, "render": {"ram_mib_per_worker": 2048}}` illustrates two different measured workloads. Replace these examples with local evidence. Each explicit amount is mandatory for that adapter. A project-wide explicit minimum remains a floor. With no explicit floor a small reviewed probe may request less than the default estimate. An unlisted adapter keeps its previous behavior. Different estimates run in separate batches and charge the shared pool at their own rates.

A snapshot from `ready` shows project-wide capacity. Each actual lease checks its own budget with outstanding reservations. The more restrictive host or native scheduler still applies. Diagnose contention separately from a failed test. A partially written progress record may still belong to a live worker. Check the final event and process state. Do not start a duplicate, discard an independent pass or relax the limit to obtain a green result.

On macOS the worker estimate uses the available memory percentage supplied by XNU and physical RAM, rounded down. If the percentage is unavailable, only the reported free pages count. An invalid estimate cannot satisfy a configured RAM minimum. Measure actual capacity before raising concurrency. The default adapter timeout is 300 seconds. Set `timeout_seconds` on a specific reviewed check or model to an integer from 1 through 3600 for a measured cold build. Resource estimates do not change that limit.
