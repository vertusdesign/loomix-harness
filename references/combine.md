# Combine ready features before qualification

Use this procedure in trusted linked worktrees with a configured [delivery branch](delivery.md). Agree on an integration owner, check [parallel work](teams.md) and follow the project's native transfer rules. Keep each feature's implementation, requirements and checks with its owner. A queue reservation or archived task alone gives no permission to include a feature.

## Offer an exact commit

Each owner finishes the targeted checks, commits the feature, reviews the diff and obtains the required pre-freeze reviews in that checkout. Start from the current destination and use a clean source tree. If a feature already has a reservation, its owner cancels that reservation first. Offer the reviewed revision before running the expensive qualification.

~~~sh
loomix delivery ready --component draft --contract draft-format
~~~

Repeat `--component` and `--contract` for shared interfaces. Use the same stable IDs across teams. A managed task also contributes its approved package paths, components, contracts and protected requirement sources. The committed change must match the task's implementation. Keep worktree-local task descriptions out of shared commits. A project that tracks conflicting task metadata needs its normal supervised integration procedure.

The offer covers only the recorded full commit. Later source edits cannot enter the batch. Run `loomix delivery withdraw` in the offering tree before replacing it. Reopening for corrections also withdraws the offer. The shared Git directory holds up to 32 offers per destination with a two-hour lifetime. The registry records checkout identities as hashes, revision IDs, scope, timestamps and digests of the configuration, engine, diff and review evidence. Keep this local metadata private. It assumes trusted collaborators.

## Build the combined object

Both `delivery combine` and `turn take --batch` recheck the offering worktrees. A deleted worktree loses its offer. If Git cannot establish the full list, restore access before combining. A locked worktree on an offline disk retains its place.

The integration owner checks the proposal and runs one command to compose all current offers.

~~~sh
loomix delivery candidates
loomix delivery combine
~~~

At least two offers must be current. Loomix checks each original base, computes actual path changes including both sides of a rename and checks declared conflicts. A fast-forward destination change is allowed when it leaves the offered scopes and protected inputs untouched. New commits on the destination stay in the result. A rewrite, a previously integrated source, an ambiguous merge base, a policy edit, overlapping scopes or expired evidence requires reconciliation. Check the owners and repeat the affected reviews before offering a replacement. Unknown dependencies can still conflict even when paths differ.

The command creates an unreferenced Git commit using a temporary index. Its first parent is the observed destination. Further parents are the offered commit IDs in sorted order. Loomix checks that every resulting file mode and blob change matches the exact union of the offers. It leaves the worktrees, branches, indexes, reservations and reviews in place. Repeating the operation on the same inputs yields the same object. The result contains `head`, `tree`, `base`, `sources` and `admission: false`. Record the returned IDs promptly because Git can eventually collect unreachable objects.

## Qualify once

For a managed integration, create a fresh detached worktree at the returned `base`. Keep `.loom/task.json` local using an approved project ignore rule. Record E1 and W1 on that baseline with the union of the paths, requirements and consumers. Only then fast-forward that isolated worktree to the returned `head`. Starting a managed task on the combined head would hide the implementation delta. A standalone verification may start directly at `head`.

Use at least the returned `level` for the combined run. Carry any explicit higher level through `delivery ready --level release`, `delivery reserve --level release` and all admission steps when applicable. Recheck its parents, combined behavior, unregistered writers and destination. Run the project's full integration workflow, including the required managed task, checks and independent pre-freeze reviews for the combined candidate. Preserve any stronger native gates.

Reserve in that checkout with `loomix delivery reserve --include FIRST_FULL_OID --include SECOND_FULL_OID`, repeating `--include` for each source. Run `loomix qualify --trust COMBINED_CANDIDATE_HASH` after reviewing the new plan. Use the candidate hash from Loomix, distinct from the Git commit ID. Complete independent final reviews, seal and verify. The source offers supply no combined approval, qualification or transfer authority. Recheck the exact destination under the native transfer guard. If the destination changes again, rebuild and recheck the new candidate. Withdraw completed offers from their owning trees. An offer whose worktree was deleted drops out by itself.

## Rebuild one frozen change

If main advances after pre-review, use `loomix delivery rebuild` in the clean, frozen source worktree before reopening it. Keep the original level. This path needs a configured delivery branch and the source's recorded pre-review and Git identities. It checks the original delta against the new destination and reports `destination_changes`. It refuses unchanged destinations, protected edits, overlaps, rewritten ancestry or ambiguous sources. For conflicts, resolve and review the integration in isolation.

The returned unreferenced commit combines the actual destination and source with a private index. No offer, queue position, approval or branch changes. Use the same isolated worktree procedure above with the single source ID. Recompute the graph on that exact version, including interactions between changes. A trusted native adapter can [retain certified computations](incremental.md) across the move. The new version needs new reviews and a new freeze, reservation, integration checks, seal and verification.
