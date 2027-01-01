# Check one deliverable

Start with what will ship. An analytics plugin, a browser client, a desktop application and integration into the shared branch can have four different sets of checks. A critical risk can justify more permission and recovery cases for a plugin. It cannot establish that the plugin uses a desktop menu.

Use this path when the project has reviewed separate delivery contracts. A target result supplies evidence for the named package only. Keep the project's required sign-offs, native release procedure, destination checks and rollback. Full integration still needs [admission](admission.md), including the native gate. An existing project without a separate contract retains its current gates.

## Map the product

Adapt the [example](../examples/targets.json) in an isolated project. Merge the fields into `.loom/project.json`, keeping existing controls. The paths and commands stand for project-owned files. Review each adapter, its environment and actual tests. The example assumes a package validator that exercises all the listed protections. Split those checks if different tools provide the evidence.

1. Start from each exact deliverable. List its root areas in `targets.NAME.areas`. Trace the installed contents, build scripts, tool versions, assets, data contracts, tests and shared code. In `preflight.areas` point each consumer's `depends` at its inputs. Map a shared file to a common area or to every owner. Keep exact paths where possible. A glob can match descendants. Set `preflight.selection` to `impact` after reviewing these relationships.
2. Give each target an `owner`, the relative path of its `policy`, applicable `profiles`, explicit `required` check or model IDs and exact `artifacts` paths. An artifact is one file. Pack a folder such as an app bundle or name the files in it. Each list must be nonempty. Include each artifact in a root or its dependencies. Declare the builder, version inputs and external [check inputs](check-inputs.md). Keep required controls explicit. Every selected area needs at least one ordinary check or model. Use a dedicated adapter for a package with its own native contract.
3. Check the reverse case. A shared calculation edit must select its consumers. An edit to one consumer must leave its siblings alone. Compare the plan with the native inventory, wrapper commands, focused runs and final batches. Use one stable ID per real check and one plan across all entry points. Remove an unconditional wrapper call only after confirming who needs it and preserving the required path. Loomix cannot filter inside an opaque native command.
4. Preserve `preflight.always`, readiness probes and managed requirements. Keep project-only integration tests in the full gate. A native report reader, isolated unit, precision render guard or heavy final suite needs its own protocol. If selected, it blocks target checking until a dedicated adapter is available. Never reinterpret a previous whole-project report as a package receipt.

## Inspect and run

Use the managed task's original E1 baseline. Include the target checks in its requirements. After `w1 --base main`, changes from main still count for target selection. For example, an incoming builder change can affect every client using that builder. An integration task that requires the whole native report cannot be narrowed to a package by changing commands. Use a separate reviewed task for the independent deliverable.

For standalone work, run `loomix target baseline` **before editing**. Inspect the clean base, project map and exact inventory. Use `loomix target baseline --trust BASE_HASH` with that command's full hash. This records one comparison point for all targets without launching tests or requiring desktop tools. Keep it through the comparison. A changed `.loom/project.json`, an update of Loomix or another folder needs a new one. Set the edits aside and leave the project file and its lock in place, for example with `git stash push -u -- . ':(exclude).loom'`, or check out the commit before them. Record the baseline there and bring the edits back. An ordinary preflight snapshot cannot replace it.

Build the artifacts in the isolated checkout. Each must be in the candidate inventory. Keep generated packages in reviewed locations where the inventory includes them. Review inventory drift and apply `adapt` only after confirming the new paths and rules. For the example's plugin use these commands.

~~~text
loomix target plan plugin
loomix target check plugin --trust TARGET_HASH
loomix target verify plugin
~~~

Read the plan before supplying its complete target hash. Inspect `contract`, `paths`, the SHA-256 `manifest`, `coverage` and `missing`. Compare the actual archive entries to the reviewed build manifest in the package adapter. The CLI binds file bytes and measured tools. It cannot infer an archive's intended contents or the installed version from a filename.

| Change or delivery | Checks to expect in the example |
|---|---|
| Plugin code only | Policy, package, PHP permissions, browser behavior and exchange rates. No desktop menu |
| Shared rates | Add the archive consumer. A change to a shared builder also reaches other products that use it |
| Local binding or client release | Real client, browser and Windows controls for that client |
| Desktop menu | The desktop target requires the real menu. Failure to acquire focus blocks that check |
| Unrelated shell edit alongside a plugin change | The plugin keeps its own dependencies. Project preflight includes both edits |
| New, renamed or removed file inside the map | The map judges it like an edit. Its areas and their consumers are checked. See `relevance.additions` and `relevance.removals` and check all owners. A new technology, module or rule file needs `adapt` first. Project preflight follows the same rule |
| Unmapped path, added or removed hidden path at the project root, missing baseline or changed required input | Inspect `relevance.advice`. A required input change or hidden path addition or removal keeps the full selection even if the path matches a pattern |

In `relevance`, `primary` lists the product and its inputs. `consumers` traces changed inputs to affected consumers. `inputs` traces dependencies. Overlapping owners contribute all their affected consumers. Inspect `unmapped` and `fallback` for uncertainty. The `reasons` for a check can include an area, requirement, policy or fallback. A fallback adds work. It cannot supply missing primary coverage. A target always requires release-level protections and the declared product profiles. The full project retains its own profiles, floor and checks.

## Read the evidence

The runner calls each selected ID once. Probes and always checks run first. Area-only early adapters appear under `diagnostics` and cannot satisfy release coverage. The remaining checks run in project order. Existing check packets gain `target`, `candidate` and `artifacts` with exact hashes. A model also receives its normal routes. Support ordinary project packets separately in the same adapter. Use the [standard response](test-adapters.md) or, when a required environment is unavailable, return exactly `{"blocked":"environment"}` with exit code zero. Preserve focus and input ownership guards. Never send input to another window to make a test pass.

The first failure or block stops the run with exit code 1. Read `passed`, `failed`, `blocked`, `not_run` and `excluded` separately. A skip fails. An interruption leaves incomplete evidence. The latest result for each target stays under `.loom/local/targets/`. A failed or interrupted shared check invalidates older results depending on it. A failed target check also prevents reliance on an older full project pass. An unavailable environment tested nothing, so it leaves older results of the same files valid. The blocked target itself still has no result. Preserve the original logs privately before retries.

Verification rechecks the exact checkout, selected inputs, target identity, file hashes and result inventory. Even an unrelated file edit changes the candidate. A new plan may still exclude its tests. Local hashes detect drift and depend on trusted storage. `target-verified` has `admission: false`. It cannot seal the project, promote a branch, authorize an installation or confirm live behavior.
