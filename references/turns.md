# Keep a ready task moving

A task can keep its place when its commit needs to change. The reservation protects one exact candidate. The turn controls who may ask for the next reservation. Only the project's admission and transfer procedure can change the destination.

## Decide which coordinator owns the branch

Use this protocol when [delivery](delivery.md) names the same local branch in every linked checkout and all writers use the current Loomix coordinator. This includes a documentation fix, generated admission record or maintenance commit. Keep an existing native queue in charge until its adapter supports the same protocol. Different clones, older runners, direct Git operations and other machines can bypass a cooperative queue. Branch protection or a central integration service is needed for a hard guarantee across writers.

The example uses a feature called tooltip and a destination called main. A job ID is a stable, non-sensitive label chosen by the agent. Use one job per checkout and one owner per job. All commands assume the trusted interpreter and installation from [the skill](../SKILL.md).

~~~text
loomix turn join --job tooltip --seconds 180 --risk local --dependents 1
loomix turn status
loomix turn wait --job tooltip
loomix turn take --job tooltip
~~~

1. Complete the feature, local checks and documentation. Commit on its own clean branch. Join once. Rejoining the same job in the same checkout keeps its age. Estimate the remaining checks in seconds. Use local, shared or critical as a scheduling hint only. Count tasks known to depend on this result. Supply --urgent only on the owner's instruction. No hint lowers any required check.
2. If another task is ahead, run only missing, isolated diagnostics with spare capacity. Reuse the existing guidance key. Avoid repeating a successful broad check, rebuilding the worktree or asking reviewers to inspect every intermediate destination. Use the host's completion event where available. Otherwise wait in bounded intervals. Each wait releases the checkout and relay locks for up to 45 seconds, watches the two queue files locally and rechecks ownership and Git on return. It runs no tests.
3. When can_take is true, take the turn promptly. A short preparation window now protects the first task against competing reservations. Read the latest base. Inspect incoming effects, update the existing isolated candidate once and preserve the original job commit as an ancestor. For a frozen source use [delivery rebuild](combine.md#rebuild-one-frozen-change) if eligible. A rewritten source without that ancestry needs a new registration. Inspect the actual diff even when ancestry is intact.
4. Review and freeze the exact result. Use the normal [reservation, checks and transfer](delivery.md). Explicitly name all original sources with --include when combining. Reviewers, tickets, access grants and seals cannot follow a task to a new version. After an external branch move, recheck the turn, resolve interactions and requalify. Retain only [independently verified computations](incremental.md).
5. After the destination reaches the exact reserved commit, run `loomix turn finish --job tooltip`. The next scheduler observation also retires this job. The latest matching observation gives seconds from first readiness to seeing promotion, including waits. Capture it promptly. It is neither a receipt nor a measure of deployment to users. Use [performance](performance.md) for development time, failed attempts and rollout.

## Queue policy and recovery

An existing reservation queue drains first. Preparation does not interrupt a running check. Waiting tasks gain one point per second. Bounded bonuses account for short estimates, explicit urgency, blocked dependents, the risk of delaying the change and forced retries. After 30 minutes, waiting jobs take precedence over newer work in registration order. An active window stays first. Report estimates honestly. This scheduling model has no authority to select tests.

A registration lasts up to 24 hours. Once first, an unattended job has two minutes to take the window. After taking, it has ten minutes to prepare for the exact reservation. Both limits apply only while somebody else waits. A lone job keeps its place, and the next arrival applies the limits at once. A running admission uses its own renewable two-hour lease. If a branch move invalidates a live reservation, its task gets a fresh preparation window. A new check cannot revive the old ticket after the branch moves back. Stale entries retire on observation. Jobs outside this protocol can still write directly. A stalled process cannot be diagnosed from age alone.

- To transfer a waiting or preparing task, run `loomix turn status` in the new linked checkout. From the old owner run `loomix turn pass --job tooltip --to CHECKOUT_ID` with the returned owner ID. Finish or cancel any live reservation first. Recheck the exact branch, source ancestry and approvals in the receiving checkout. Use the separate [relay](orca.md) for agent ownership and permissions.
- For a real blocker, cancel the exact reservation, then use `loomix turn yield --job tooltip` to give up priority. For long or indefinite repairs use `loomix turn leave --job tooltip`. Rejoin when ready. Never cancel someone else's work.
- If multiple owners have explicitly offered compatible revisions and joint integration is authorized, the agent uses `loomix turn take --job tooltip --batch`. This prepares a single unreferenced Git object from the current offers, including this source. It cannot change any branch. Inspect the returned sources and tree. Hand the place to the combined checkout before reserving there. The other contributors should withdraw offers and leave their waiting slots after the batch is confirmed. With fewer than two offers, proceed individually after withdrawing any individual offer. For a conflict, coordinate the owners and repeat review of the resolved result.

## Keep temporary work outside the product

~~~text
loomix area open --job tooltip-001
loomix area tree --job tooltip-001 --name test
loomix area status --job tooltip-001
loomix area close --job tooltip-001 --idle
~~~

Run these from the same owning checkout in a trusted, conventional Git repository. The private layout is a sibling of the main worktree under `.local/loomix-<repository-id>/`. Use `tasks/<job>/trees` for disposable snapshots, `logs` for diagnostics and `scratch` for temporary inputs. Put review material in `evidence/<job>` and final packages in `deliverables/<job>`. Keep IDs unique. A snapshot needs ordinary files. The one accepted link is `CLAUDE.md` to `AGENTS.md` beside it in the root. Normal work never scans every worktree for trash.

The agent schedules close after delivery, outside the admission path. Use --idle only once the owner confirms all processes and people using those trees have stopped. Without that evidence, run close without the flag and keep the trees. The command has no background daemon or universal process detector. Never race an active writer.

Only intact, registered, detached trees still recoverable on a local branch are eligible. Check the saved content, administrative metadata, extended data, links and Git status including ignored files. Any changes or uncertain filesystem support preserve the tree. Even a Loomix command that writes an ignored lock or receipt can make the copy ineligible. Close uses ordinary Git removal without force and removes only empty working directories. Logs, nonempty scratch directories, evidence, deliverables, old worktrees and manual checkouts remain under their owners' control. Recover a removed clean tree from the recorded commit. A closed job ID stays reserved for its evidence. If somebody already deleted or moved a tree by hand, close with --idle lists it as `missing` and only forgets it. Git keeps its own registration, so a moved tree stays usable after `git worktree repair`. Use `git worktree prune` for a deleted one. If the worktree that opened the job was deleted, run status and close from any other worktree of the repository. Mark a worktree on a portable disk with `git worktree lock`. Otherwise Loomix takes it for deleted while the disk is away.
