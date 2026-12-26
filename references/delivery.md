# Fast feedback and coordinated integration

Start with the first useful answer. A wording edit needs checked claims and working examples. A renderer edit needs its real output. A feature that writes to a service needs recovery evidence as well. Read local policy before choosing a route. Never turn an elapsed-time target into a waiver.

| Feedback tier | Target | What to challenge first |
| --- | --- | --- |
| editorial | 1–3 min | Changed claims, references, examples and distribution. Treat executable samples and contracts as behavior. |
| visual | 2–5 min | Actual render, contrast, boundaries, scaling, long strings and consumers. Escalate event handling. |
| module | 3–10 min | Changed module, downstream readers, contract, failure cases and relevant mutations. |
| integration | 5–15 min | Shared mechanism, affected environments and interactions. |
| critical | Full scope | Unknown impact, state, migration, external effects, acceptance policy or release. |

Add an optional `tiers` object to [preflight](preflight.md), keyed by area ID, for example `"tiers": {"copy":"editorial","render":"visual","ledger":"critical"}`. The CLI compares the managed baseline or trusted snapshot with current files. It expands dependencies in both directions. Multiple areas raise the target to at least integration. Unclassified areas default to integration. A missing baseline, inventory change, required input edit or unmapped file selects the critical target. With a tier map the critical target selects all diagnostics. Without one, keep the previous diagnostic selection. A tier never reduces required tests. Inspect semantics inside a path before trusting its tier. Route high risk to full checks even if the map is narrower.

Review `preflight` before executing with `--trust HASH`. With early adapters, preflight defers the check identified by `reports.check` unless it is explicitly in `always`. When the reader is deferred, all models and other selected obligations still run. The native reader remains mandatory for qualification. Check the toolchain, dependency locations, schema, fixtures, packaging inputs, style and mutation anchors early. Keep heavyweight native acceptance outside the editing loop.

## One destination, one owner

For Git projects with an integration branch, add `"delivery":"main"` to `.loom/project.json`. Use a local branch name with letters, digits, slash, underscore or hyphen. Configure only one coordinator. If the native runner already owns this protocol, use its commands instead of nesting two reservations. Without this setting normal qualification remains unchanged. In a bound project, `delivery status --branch main` can also observe a native queue in the same Git repository.

1. Check `parallel`, `coordinate` and `delivery status`. Isolated checks don't block editing. A queued candidate can invalidate a future admission even with no file overlaps. Observe unregistered writers independently.
2. Complete the [required pre-reviews](admission.md) on a clean commit. Check `delivery candidates` and [combine](combine.md) compatible offers first. Withdraw an offer before qualifying that feature separately. Agree on one integration owner. For a shared cut, resolve conflicts in an isolated worktree and inspect the resulting behavior. Run `delivery reserve --include FULL_OID --include OTHER_FULL_OID`. Each named commit and the current destination must be ancestors. Ancestry alone cannot prove that conflict resolution retained a feature.
3. Configured `qualify` reserves automatically. Full `test` shares the heavy lock without claiming a promotion turn. A competitor receives its position via `delivery status` and stops before adapters. It can continue independent work. Cancel the old reservation from its owning tree with `delivery cancel` before changing the candidate or passing it to a combined cut. Never cancel someone else's job. After the first promotion, integrate the new base, review the combined diff, then reserve again.
4. Keep the reservation through independent review and seal. Recheck the exact destination under the native transfer lock. Use the project's authorized promotion procedure. No queue command modifies a ref, approves code or publishes anything. Validate again after transfer. A changed base retires old entries. An idle entry expires after two hours. After expiry or cancellation, reopen for integration and repeat pre-reviews, reservation and qualification.

The queue stores up to 64 revision pairs, per-reservation tickets, hashed worktree identities and expiry times under Git's common directory. A short OS lock protects each update. A second OS lock in the user's `.loomix-runners-v1` directory limits participating heavy runs to one coordinator per account on this machine. The bounded wait returns control to the caller. A process exit releases the lock. Check for detached children before recovery. Separate clones, accounts and hosts require a common CI scheduler. Local records assume trusted collaborators and never grant authority.

## Recovery and measurement

Record the first failing group, stage, elapsed seconds, safe reason and candidate. A timeout, missing executable or focus failure still blocks admission. Reproduce just that failure offline, distinguish a product failure from infrastructure with evidence, then repeat the affected group. A passing isolated retry cannot erase the failure. Use `timings` and [matched measurements](performance.md) to separate queue wait, execution, rework and retries. Investigate a budget overrun before repeating a run.

Native runners may checkpoint a complete successful group within a frozen attempt. Match the entire source, runtime composition, suite membership and order, engine, environment and branch base. Invalidate any attempted group's earlier pass before a forced retry. Missing, partial, changed or malformed checkpoints require execution. Reassemble in canonical order and validate every required stage. Start fresh after any relevant change. In the core, only [mapped isolated units](admission.md) with exact input evidence can retain a pass. Eligible adapter groups share [resource leases](resources.md). Preflight output never enters admission.
