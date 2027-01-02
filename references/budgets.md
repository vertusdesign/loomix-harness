# Local spending and quota limits

All cooperating worktrees on one computer share a trusted user directory, `~/.loomix`. Keep it outside checkouts and synced folders. Use a private local volume with working SQLite locks. Projects can have different policies within the shared ceilings for daily user spending and concurrent premium runs.

`loomix models report` shows usage, recent attempts and unresolved operation IDs. A preview only shows whether a request fits at the time of the read. A successful reservation commits capacity. A reservation grants no permission to contact a provider.

## What counts

Use nonnegative integer USD cents. Estimate the maximum cost of one run before starting. An unknown price cannot be treated as zero. A subscription or local run with a confirmed zero price can fit a zero monetary limit when the corresponding total is also zero. Quota and premium checks still apply.

| Policy field | Amount compared with the limit |
|---|---|
| `run_cents` | The maximum for this run |
| `task_cents` | Final charges and outstanding reservations for this task in this project, across all days |
| `project_daily_cents` | Today's final charges for the project plus every outstanding reservation for that project |
| `user_daily_cents` | Today's final charges across all projects plus every outstanding reservation |
| `premium_per_task` | All premium reservations ever made for this task in this project, except launches that never started |
| `parallel_premium` | All unsettled premium reservations across all projects |

The day changes at midnight UTC. A final charge counts on the UTC day when it is recorded. Suppose a run reserves 80 cents on Monday and the operator confirms a 55-cent final charge on Tuesday. Until confirmation the full 80 cents count against Tuesday's limits. After confirmation 55 cents count against Tuesday and the task. An overrun is recorded in full and can block subsequent work.

A launch counts as never started once the host was reconciled as `stopped` without a receipt and its final cost was confirmed as zero with the outcome `stopped`. Both the run history and the shared journal must say so. A run that started and was then stopped still counts.

If a limit keeps every otherwise suitable model out, `models choose` and `models auto` return `pending` with a reason such as `limit-reached: premium_per_task`. `quota` stands for the account pool. `no-eligible-model` means that no model fits the task at all.

Quota is separate. The policy groups models by account pool and window. Use the same pool and window for all models drawing from one allowance, across projects. The usable capacity is the window allowance after the policy reserve percentage, rounded down. Every reservation consumes its units for the entire window, including after settlement at zero cost. Only a launch of the current task that never started uses no units. Change the window only after verifying a real quota reset. Midnight alone has no effect on these units.

## Change the shared ceilings

Prepare a reviewed JSON file containing only `user_daily_cents` and `parallel_premium`. Use an absolute local path outside the checkout and `~/.loomix`. Run `loomix setup --ceilings PATH` to preview the values. After verifying both numbers, use the returned approval digest in `loomix setup --ceilings PATH --apply --approve DIGEST`.

The first applied policy sets the shared ceilings. The preview of a policy above them names each limit under `blocked`, and applying it is refused until you change one of the two. Each project uses the lower of its own limit and the shared ceiling. Changing either ceiling keeps all previous charges, pending reservations and quota usage.

## When a run stops

1. Keep the same operation ID from reservation through provider work and reconciliation. A duplicate reservation fails even if its parameters are identical. A failed or uncertain acknowledgement never authorizes another launch.
2. If a worker dies, times out or gets no reply, leave the reservation open. It keeps its full estimate and any premium slot. Check the provider's final receipt and the worker outcome independently.
3. Record the confirmed final charge once, including a confirmed zero if nothing was billed. The same confirmation is safe to submit again. Conflicting confirmations and unknown IDs stop further settlement. Never clear a hold just because it is old.
4. On clock reversal, damaged storage or uncertain history, stop and reconcile the local evidence with the provider. Preserve `spend.marker`, the database and its rollback journal together. Do not delete or replace the ledger to resume work.

The current coordinator records the outcome of a verified operation. For example, if the confirmed final charge is 55 cents and the result was accepted, use the operation ID from the report.

~~~sh
loomix --session SESSION models finish --operation ID --actual-cents 55 --outcome accepted --confirmed
~~~

Other outcomes are `reworked`, `rejected` and `stopped`. If a launch is still marked UNKNOWN, reconcile it with the host before recording a final outcome.

## Integration and storage

The `spend` module takes a trusted absolute `Path` for `home`. Supply stable, case-sensitive identifiers of 1 to 128 printable ASCII characters without spaces. Use one project ID across linked worktrees and a globally unique operation ID. Pass only opaque labels or hashes. Never use credentials, prompts or private content as IDs.

~~~python
spend.check(home, project, task, cents, premium, limits, **quota)
spend.reserve(home, project, task, operation, cents, premium, limits, **quota)
spend.settle(home, operation, actual_cents)
report = spend.summary(home, project, task, pool=pool)
~~~

These calls illustrate the interface. Settlement requires a confirmed outcome. The first three calls return `None` on success and raise `ValueError` on refusal. Only `CapacityExceeded` means a budget or quota declined the request. `UnknownOperation` means the local ledger has no record for settlement. Neither error confirms what happened at the provider.

Supply the six fields above in `limits`. `check`, `reserve` and `summary` also take `unused`, the operation IDs of launches that never started. The ledger ignores a name whose operation is open or has a charge. `CapacityExceeded.limit` holds the field name or `quota`. Routed models use `pool`, `units` and `capacity` as quota arguments. The summary gives the amounts in use for each limit except the single run, plus `utc_day`, `task_held_count`, `task_held_cents` and `pool_units` for the requested pool. Without a pool it reports zero pool units.

The first reservation initializes `spend/ledger.sqlite3` under the user directory. Before recording any charges, the writer saves a matching random ledger identifier in `~/.loomix/spend.marker`. Losing the entire `spend` folder while this marker remains blocks new work. A missing or mismatched marker also blocks access to a used ledger. If setup stops before writing the marker, the next reservation can finish initialization only for a verified empty ledger.

SQLite serializes checks and writes for each reservation in one transaction. The ledger keeps hashed identifiers, UTC days, amounts, units and premium flags. Reads can recover an interrupted SQLite transaction. A sequence check and digest detect accidental damage to the event history. Each call checks the entire history, so larger ledgers take longer to read.

The ledger has no automatic expiry or reset. Local hashes provide neither encryption nor proof of authorship. Losing both the folder and the marker, or restoring a complete earlier copy with the same identity, can go undetected. The ledger cannot see other machines, untracked calls or a provider's actual bill. Verify these separately and keep provider-side spending limits in place.
