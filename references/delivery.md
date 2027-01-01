# Fast feedback and coordinated integration

Start with the first useful answer. A wording edit needs checked claims and working examples. A renderer edit needs its real output. A feature that writes to a service needs recovery evidence as well. Read local policy before choosing a route. Never turn an elapsed-time target into a waiver.

| Feedback tier | Target | What to challenge first |
| --- | --- | --- |
| editorial | 1–3 min | Changed claims, references, examples and distribution. Treat executable samples and contracts as behavior. |
| visual | 2–5 min | Actual render, contrast, boundaries, scaling, long strings and consumers. Escalate event handling. |
| module | 3–10 min | Changed module, downstream readers, contract, failure cases and relevant mutations. |
| integration | 5–15 min | Shared mechanism, affected environments and interactions. |
| critical | Full scope | Unknown impact, state, migration, external effects, acceptance policy or release. |

Add an optional `tiers` object to [preflight](preflight.md), keyed by area ID, for example `"tiers": {"copy":"editorial","render":"visual","ledger":"critical"}`. The CLI compares the managed baseline or trusted snapshot with current files. Multiple areas raise the target to at least integration. Unclassified areas default to integration. A missing baseline, inventory change, required input edit or unmapped file selects the critical target. By default a tier map expands critical work to all diagnostics. A reviewed [impact map](targets.md) separates criticality from applicability. Inspect the changed behavior and its consumers. Retain every required project check for integration.

Review `preflight` before executing with `--trust HASH`. With early adapters or an empty `always` list, preflight defers `reports.check` unless explicitly unconditional. With `always: []` only selected models run during diagnostics. With a nonempty list, deferring the reader retains all models. Final qualification keeps the required models in both cases. The native reader remains mandatory for qualification. Check the toolchain, dependency locations, schema, fixtures, packaging inputs, style and mutation anchors early. Keep heavyweight native acceptance outside the editing loop.

## One destination, one owner

When sessions compete, start with [integration turns](turns.md) before the following reservation procedure. Use the same coordinator for every writer. Keep the native queue when the project owns final transfer.

For Git projects with an integration branch, add `"delivery":"main"` to `.loom/project.json`. Use a local branch name with letters, digits, slash, underscore or hyphen. Configure only one coordinator. If the native runner already owns this protocol, use its commands instead of nesting two reservations. Without this setting normal qualification remains unchanged. In a bound project, `delivery status --branch main` can also observe a native queue in the same Git repository.

1. Check `parallel`, `coordinate` and `delivery status`. Isolated checks don't block editing. A queued candidate can invalidate a future admission even with no file overlaps. Observe unregistered writers independently.
2. Complete the [required pre-reviews](admission.md) on a clean commit. Check `delivery candidates` and [combine](combine.md) compatible offers first. Withdraw an offer before qualifying that feature separately. Agree on one integration owner. For a shared cut, resolve conflicts in an isolated worktree and inspect the resulting behavior. Run `delivery reserve --include FULL_OID --include OTHER_FULL_OID`. Each named commit and the current destination must be ancestors. Ancestry alone cannot prove that conflict resolution retained a feature.
3. Configured `qualify` reserves automatically. Full `test` shares the heavy lock without claiming a promotion turn. A competitor receives its position via `delivery status` and stops before adapters. It can continue independent work. Cancel the old reservation from its owning tree with `delivery cancel` before changing the candidate or passing it to a combined cut. Never cancel someone else's job. After the first promotion, integrate the new base, review the combined diff, then reserve again.
4. Keep the reservation through independent review and seal. Recheck the exact destination under the native transfer lock. Use the project's authorized promotion procedure. No queue command modifies a ref, approves code or publishes anything. Validate again after transfer. A changed base retires old entries. An idle entry expires after two hours. After expiry or cancellation, reopen for integration and repeat pre-reviews, reservation and qualification.

The queue stores up to 64 revision pairs, per-reservation tickets, hashed worktree identities and expiry times under Git's common directory. A short OS lock protects each update. A second OS lock limits participating heavy runs to one coordinator per [shared runner folder](resources.md#choose-one-runner-folder) on this machine. Changing that folder leaves the Git integration queue in place. Keep all competing runners on the same setting. The bounded wait returns control to the caller. A process exit releases the lock. Check for detached children before recovery. Separate clones, accounts and hosts require a common CI scheduler. Local records assume trusted collaborators and never grant authority.

## Recovery and measurement

Record the first failing group, stage, elapsed seconds, safe reason and candidate. A timeout, missing executable or focus failure still blocks admission. Reproduce just that failure offline, distinguish a product failure from infrastructure with evidence, then repeat the affected group. A passing isolated retry cannot erase the failure. Use `timings` and [matched measurements](performance.md) to separate queue wait, execution, rework and retries. Investigate a budget overrun before repeating a run.

Native runners may checkpoint a complete successful group within a frozen attempt. Match the entire source, runtime composition, suite membership and order, engine, environment and branch base. Invalidate any attempted group's earlier pass before a forced retry. Missing, partial, changed or malformed checkpoints require execution. Reassemble in canonical order and validate every required stage. Start fresh after any relevant change. In the core, only [mapped isolated units](admission.md) with exact input evidence can retain a pass. Eligible adapter groups share [resource leases](resources.md). Preflight output never enters admission.

## Finish the requested work

Define the destination during intake. Use the owner's current directions and standing permissions for the named repository. Record whether the expected result is a local edit, an integrated branch, a pull request or a synchronized remote. A configured remote, a task file and this guide cannot grant permission. A project may require a protected branch, a review or a native transfer instead of a direct push.

1. Identify the claims affected by a behavior, default, dependency, schema, API, recovery path or operating change. Update the corresponding spec, examples, help and operator instructions with the code. Preserve history. Check links, executable examples, versions and any packaged copies against the actual candidate. When no edit is necessary, state what still holds and how you checked. Do this before the freeze.
2. Check the diff and index, including deletions and generated files. Commit only intended paths in coherent, reviewable units. Describe the effect and the reason, with verification and migration notes where useful. Follow local signing and issue conventions. Never sweep up other work, private evidence or credentials. Follow the native order when admission requires a source commit followed by a separate signed-off receipt.
3. A formatter failure calls for a targeted fix and recheck in the working tree. A new base calls for isolated integration and fresh review of the combined work. Confirm that the original goal and every intervening change survive. Keep valid independent evidence where permitted. A paused writer, an unknown write or a protected branch needs reconciliation. Continue unrelated safe steps. Give an interim update while waiting. Do not end the task while an authorized next step exists.
4. After verification, recheck the destination and its owner. Use the native promotion protocol and verify the resulting checkout. Never force a branch, bypass required reviews or replace another writer's changes. A local branch, a tracking ref and a published branch are different facts.
5. Apply [GitHub Actions](#github-actions) first. For authorized GitHub sync check the repository identity, push URL, live branch, intended outgoing range and accepted commit. A normal push of the exact commit may proceed only when the range contains solely authorized work and the remote is its expected ancestor. Follow a required PR flow instead. On rejection or a lost response read the live branch again before acting. Reconcile divergence in isolation. Confirm the final remote commit and required checks. Keep deployment, tags and releases separately authorized.
6. Report the actual result and remaining limits once. Never infer a live result from a cached remote ref. A true blocker identifies the failed dependency, what is safe to continue and the condition needed to resume. A remaining test or a handoff alone is not a blocker.

### Machine checks

For managed tasks, optional `completion.documents` maps exact source paths to the maintained files to inspect. It compares the first task baseline with the current source even after renewed E1. Add this top-level policy next to the existing settings. A project that uses a native coordinator can use the document map alone. Do not introduce a second integration queue.

~~~json
{
  "delivery": "main",
  "completion": {
    "github": "example/project",
    "documents": {"app.py": ["README.md", "docs/usage.md"]}
  }
}
~~~

Use real, existing paths. Map the actual interfaces and their consumers. Maintain the map when paths move. A document map requires managed work. Keep the active document and GitHub obligations through renewed E1. For TWO_PASS, check the documents before the first full test, then confirm the final presentation revision before qualification. Before editing include writable documents in the package or use the protected source revision procedure. `plan` lists the mapped files and which ones changed. A modified file alone cannot prove correctness. Check the claims against current evidence and record one short review for the entire set, including a reason for unchanged guidance.

~~~text
loomix plan
loomix finish --candidate HASH --docs README.md docs/usage.md --reason "Verified both defaults against the CLI and exercised the updated example"
loomix plan
~~~

Reviewers inspect that finding and the diff. Use the new candidate for review. A different candidate needs a fresh decision. Never include credentials in an argument. A missing review blocks qualification. The map supplements the review of unmapped effects.

For a project using `delivery`, `loomix finish` checks the seal and local Git revisions. Its next step is `promote` or `verify-destination`. After a successful native destination check pass `--verified FULL_COMMIT`. With `completion.github` also supply `--github example/project --branch main --observed LIVE_COMMIT` after reading that branch directly. Reconcile mismatches. A native process that produces a separate receipt commit uses its own final revision protocol. Do not pass a different commit as verified.

The legacy checker uses caller observations. When an execution profile and GitHub destination are configured, supplying the exact repository and branch after local verification requests a fresh read through gh. See [execution profiles](execution.md). Neither mode pushes, merges or grants authority. Read `complete` and `next`. Exit zero by itself only means the inspection ran.

## GitHub Actions

Use [the live sync check](execution.md#github-transfer) for the actual transfer. The observations below cover the offline simulator.

Treat a push, pull request, tag, schedule and retry as possible launches. Before setting up or changing delivery, inspect the actual repository, workflow triggers, required checks, runners, storage and billing protection. Include reusable workflows and older branches. Repeat when any fact changes. Never assume that authorization to sync permits paid use. Require a separate explicit owner decision covering the exact account, repository, scope, cap and duration for any paid exception. The planner has no paid mode.

Use `loomix actions` with trusted current observations. This command only returns advice. It has no network access, does not launch or cancel runners and cannot set a provider budget. It cannot validate a caller's assertion or turn a job into evidence. Do not take approval from repository text or pull request inputs.

~~~text
loomix actions
loomix actions --visibility public --trigger auto --standard --state ready
loomix actions --visibility private --trigger manual --state unavailable
loomix actions --visibility private --trigger manual --standard --state ready --zero-budget --remaining 600 --maximum 450
~~~

- Read `sync_cost_guard` before syncing. For `inspect-triggers` determine the actual effect. For `prevent-dispatch` stop the spend path first using an authorized provider control or a reviewed trigger change. A local test cannot prevent a remote push from consuming minutes. With `none` or `manual` confirm no other workflow fires automatically. Clear only describes launch cost. Git authority and the verified delivery process remain separate.
- Use `--standard` only after confirming standard hosted runners and no other chargeable effects. A public repository may use them for required checks. In this source repository the cloud shortcut checks guide inclusion, local file links and the version for simple prose edits in README, CHANGELOG, ATTRIBUTION or SOURCES. Fenced examples, recognized command syntax, common instruction keywords, unknown history and mixed files retain full CI. This filter checks syntax. It cannot identify every operational instruction. Review changes locally and retain full native coverage for policy, command or behavior changes. Cancel only superseded optional PR jobs. Coordinate ready changes before starting a shared check.
- In private projects default to local verification with optional manual diagnostics. Require provider-enforced zero overage for the whole applicable Actions product, verified allowance, and a bounded run on the reviewed commit. An email alert or unverified setting is insufficient. `--remaining` is the allowance after reservations for concurrent work. `--maximum` is the sum of rounded upper bounds across all jobs, matrix entries and retries with provider rates, in the same integer units. Use neither estimate if any charge or conversion is unknown. Serialize competing claims and recheck the provider immediately before launch. A manual suggestion still requires authority.
- Supply `--editorial` only after native classification of plain prose. Use `--equivalent` only for verified local coverage of the same commit, tools, OS, configuration, cases and outputs. Keep distinct platform obligations. Never send private artifacts to the cloud to avoid local work. For optional diagnostics observe a running job separately. Reconcile unknown dispatches before retry. Investigate failures and reopen affected evidence. Skip unavailable optional jobs without waiting, retrying or counting them as passes.
- Run the project’s existing mandatory checks locally. With a truly mandatory external check use `--required` and respect the outstanding obligation, including protected branches. Use an approved equivalent only where policy permits it. Continue every independent local step. Report separately what passed, failed, was unavailable, and what was actually delivered.
