# Check what changed and preserve the rest

Start with [whether acceptance applies](plan.md#does-this-work-need-acceptance). Use this procedure only for a concrete effect or an applicable requirement. A simple edit can end with no tests, reviews, task or receipt. Explain the failure each proposed check can detect and how the result changes the decision.

A floor such as `critical` defines obligations. A reviewed dependency map tells Loomix which checks must run again. For example, a font token edit still requires a real render, the affected consumer checks and the mandatory native checks. An isolated parser with identical evidence can keep its result. A change to shared recovery behavior can require a full run. Always inspect behavior before trusting a map.

For repeated presentation work, use [case-level selection](precision.md) to separate individual test methods, verify color contrast, compare rendered pixels and set full regression limits. Existing unit maps retain their original behavior until you opt in. Declare the measured cost and purpose of each expensive check.

If a native adapter already executes thousands of checks, adopt the [incremental native protocol](incremental.md) inside that runner. Keep its single outer evidence validator and all mandatory gates. First [compare the two dependency graphs](dependency-graph.md). The runner must show its own complete inventory and separately trusted results. A missing proof calls for execution.

## Choose final checks by impact

Before review, compare the integrated diff with the last accepted version. Inspect `admit plan`, including `justifications` per adapter and the explanation for a full run. Follow requirement IDs, affected areas, state models and mutation detectors to their actual users. A policy label alone cannot establish relevance. Resolve any missing rationale before launch. Challenge the map with one example outside the proposed set. A change to a shared input must reach every consumer. A change limited to one consumer reaches its inputs without sweeping in unrelated peers. Check both old and new dependencies. If an import, adapter, fixture or contract introduces a dependency, update the map first. When a dependency cannot be bounded, record the `uncertain` risk in a FULL task and renew E1 and W1. Never pass a hand-picked list to qualification.

Choose one mechanism for each suite.

- For native reports, compute applicability inside the native gate. Bind the previous accepted version, actual changes, policy, dependencies, required IDs, excluded IDs and reasons to the evidence. Reconstruct this decision at acceptance. Reject a replacement at equal counts, a missing detector, a skip or a result from another attempt. Keep the outer validator mandatory.
- For isolated units use the proof rules below. For ordinary separate adapters, opt in with `final_scope` in the project file. Without it the complete adapter list still applies. First review the impact map for final use. Require `admission`, `preflight.selection` set to `impact`, and explicit area tiers. Do not combine this option with native `reports` or isolated `units`.

```json
{
  "final_scope": {
    "selectable": ["panel", "panel-mutants", "export"],
    "mutations": {"panel-mutants": ["panel"]},
    "controls": ["ci/*", "toolchain/*", "shared-fixtures/*"]
  }
}
```

This fragment assumes three mapped final check IDs and an additional mandatory smoke test. Declare every selectable ID in the area's `tests`. Give each mutation adapter `mutation` coverage and list its detectors. Selecting either side includes both and any further linked checks. Declare shared runners, build inputs, configuration and other invalidators in `controls` with project-relative glob patterns. Declare external inputs in `check_inputs`. Keep mandatory and native guards outside the selectable list. A changed document may need only claim, example and link checks plus guards. A rule that changes execution, packaging or acceptance requires its actual behavioral tests.

The first qualification runs in full. Seal, verify and archive the task on its accepted files. Start the next task in the same checkout before editing. The first E1 pins that verified baseline through integration. Only bounded edits to existing files in editorial, visual and module areas can narrow execution. A missing or changed seal, inventory, policy, runtime or external input, a critical or release level, an explicit risk, a relay, a two-pass checkpoint, a control or an unknown dependency retains the full list. Plan a regression or environment reset as full before freezing.

Inspect `final_scope` for the selected IDs, exclusions, dependency paths, mutation pairs and reason. All models, requirement checks, readiness probes and unlisted adapters remain mandatory. Every obligation must still have coverage. The candidate and execution receipt bind the decision. A smaller selection runs fresh. Excluded IDs earn no pass. Review, seal and verify the exact result. Recompute after a change and resume only proofs supported by the existing gate.

## When code and its own test change together

A reviewed isolated unit can opt in to `"isolated_tests": ["tests/test_panel.py"]` inside `admission`. Use this only for a local test leaf. Declare the exact file in one module area directly named by its unit. Its test runner must exercise that file in the staged copy. Confirm that the test does not affect global discovery, setup or shared behavior. Review filenames and contents. The CLI excludes protected names as an additional safeguard. Never list fixtures, dynamic helpers, native tests or a runner.

After the first full run, a change to that file forces all its direct and transitive consumers to run. Inspect `changed_test_consumers` in `admit plan`. Independent units can retain matching proofs, including when a mapped module and its test change together. New files, unknown inputs, changed policy, critical scope, environment resets and mandatory controls keep the cold path. The absence of this setting preserves the previous rules. A project-specific native gate must prove its own dependencies independently.

## Read the result

| Observation | Meaning | Next action |
|---|---|---|
| PREVIEW | No final diff yet | Inspect the edited checkout again |
| LITE or STANDARD passed | The local map ran, including a separate review for STANDARD | Apply the project's remaining obligations |
| INCOMPLETE | Mandatory evidence is missing | Follow `next` and inspect `missing` before asking for approval |
| `pending` empty | All required pre-reviews are present or none apply | Check readiness and qualify |
| `final_pending` | Null before qualification. A list names outstanding final review roles once results exist | Collect actual reviews, then seal |
| `verified` | The current plan, required reports, reviews and seal agree | Confirm native delivery, destination and authorized remote state separately |

Use `admit status` to choose the next action. It never grants admission. Run `verify` against the actual candidate. If a saved run type or result changes before review, checkpoint or seal, inspect the original output and repeat the affected run. A diagnostic cannot be relabelled as qualification. The local digest detects damage and depends on trusted storage. It cannot authenticate an untrusted writer. With `execution.clean` enabled, keep the required checkout clean throughout execution and consumption of the results.

## Finish one change

Treat `next` as the next formal step. When `before_review` appears, [challenge the plan](plan.md) and finish the small regression group before asking for approval. Check `feedback` in `admit plan` for previous qualification attempts. Keep mandatory checkpoints and scheduled controls. Avoid running `test` as a rehearsal for `qualify`.

1. Follow [workflow](workflow.md). Inspect `loomix plan`, consider targeted [preflight](preflight.md) and check `loomix admit plan`. Compare the change with the original task and its downstream consumers. If the estimate looks broad, inspect the reason. Correct the dependency model separately if it is incomplete. Never shrink the map to force a quick result.
2. Inspect `loomix admit status`. Resolve missing obligations. Each required independent reviewer checks the diff, inverses and likely failure cases. Record the actual observation with `loomix admit review --candidate HASH --role product --reviewer R1 --finding "Observed the original draft after cancelling"`. The other reviewer uses `--role technical` and a different identity. For a standalone project add the same `--author BUILDER` to each command. Use actual IDs and findings. For objections use `--decision changes`. Leave unresolved reviews open. A managed task also records issues through `raise-issue`. Commit before the first review or later. A later commit of exactly the reviewed files on the same branch keeps the reviews, the qualification and the seal. A missing reviewed file or a hidden index entry prevents this transfer. On Windows a change to Git's executable bit also needs a fresh review. A project with `delivery` or `reports` binds to exact revisions, so commit there before the first review. With `delivery`, the first review is refused while reviewed files are uncommitted, the branch has no commit of its own or the destination has moved on. The message names the next step.
3. The last approval freezes this candidate. A rejection holds the work. Choose one [integration owner](delivery.md). If several features are ready, [combine](combine.md) before the expensive run. Review the actual combined candidate separately. A source review grants no combined approval.
4. Check the candidate and adapter trust boundary. For an external native gate run `loomix admit ready --trust HASH` before starting it. Within Loomix, `loomix qualify --trust HASH` runs readiness automatically. Avoid a duplicate manual probe for a Loomix-only run. Use `--level release` consistently for a release, including planning and early reviews. Use the complete candidate hash from that level.
5. Examine the new run, executed groups and original IDs of retained groups. Complete the [final reviews](acceptance.md), `seal` and `verify`. A final reviewer who finds a defect adds `--decision changes` to `loomix review`. This closes the candidate until `admit reopen` records the cause, also in a project without a managed task. The CLI catches common English refusal phrases such as "Reject:" at the start of an approval. Always set the decision explicitly for a rejection. Readiness remains blocked until reopening. Report what was checked, what was retained and any actual limits. Complete [delivery](delivery.md#finish-the-requested-work) within authority. Outside a managed task the next change then starts with its own reviews and needs no reopening. With `delivery` this holds once the destination contains the sealed commit. The evidence of the finished result stays valid for its own files. A stop signal ends the qualification loop only. Finish the requested integration and verify the destination. Save optional improvements with `loomix admit defer --reason "Consider a separate icon alignment follow-up"`. Deferral leaves the seal intact.

Managed MICRO requires a product pre-review. FAST and FULL require product and technical pre-reviews. Outside a managed task, strict, critical and release need both pre-reviews. A standalone standard or light project using `admission`, `delivery` or `reports` requires a product pre-review. Other light and standard projects retain the original workflow. The existing independent final review requirements still apply. Reviewers can assess both stages but must examine the actual final run. Only a reviewer may write their finding. Never impersonate a reviewer. Use assigned actors and sessions for [relay](orca.md).

## When work stops

`status` and `admit status` give the same `next` and explain it in `recovery`. If the files are unchanged and only the terminal or the level differs, the reviews still hold. `inspect-environment` names the changed variables and tools, `repeat with --level LEVEL` the level of the reviews. Continue there. `qualify --reason retry` follows an interrupted run in which no check failed. A check that writes into the project changes the candidate. The refusal names the written files. Let it write elsewhere or have Git ignore them.

If status returns `inspect-attempt`, read `recovery`. Check the original job, queue and final event. Fix the first failure before retrying. For a changed base integrate in isolation and reopen for integration. Repeat affected reviews and native checks. Keep working until completion or a concrete blocker.

- On a timeout or failure, reproduce the smallest failing group, explain the cause and inspect `timings`. Retry the same incomplete frozen candidate with `qualify --trust HASH --reason retry`. Never convert a skipped or flaky result into a pass. Use `--reason environment` to force a cold attempt after an environment incident.
- For a rejected or frozen candidate, use `loomix admit reopen --cause defect --reason "The reader discarded the restored draft"`. Other causes are `requirement`, `integration`, `environment` and `evidence`. This invalidates the active approval, withdraws this tree’s offer and cancels its reservation when configured. Batch related fixes, refresh applicable E1, W1 and UI evidence and repeat pre-review and qualification on the stable candidate. Environment and evidence resets discard prior reuse for the next attempt. The new run needs its own final reviews. Never reopen for unrelated polish.
- If a check truly needs a fresh run, keep it outside the unit map. On uncertain dependencies, use a cold run and fix the model. After destination drift, update the destination snapshot and re-integrate under native safeguards. Only content-bound units can survive the change. A reservation, prior review, passed diagnostic or old seal cannot transfer.

## Readiness and heavy checks

Merge project-specific settings into `.loom/project.json`. The example assumes a reviewed early adapter named `dependencies`, a final `native` adapter, a tracked runtime manifest and a tool available on PATH. Each field is optional. Remove irrelevant examples.

~~~json
{
  "admission": {
    "required": ["runtime.lock"],
    "tools": ["php", "node"],
    "probes": ["dependencies"],
    "heavy": ["native"]
  },
  "resources": {"max_workers": 2, "gui": ["native"]}
}
~~~

Check versions, importability (for example jsdom), credentials-free fixture accessibility, browser availability, mutation anchors and package inputs in a cheap offline probe. Declare ordinary host probes in `preflight.adapters`. Keep isolated diagnostics out of the probe list. Use the regular JSON check protocol. Loomix checks required files, tools, executable availability, explicit resource limits and positive probe outcomes before final adapters. It never installs dependencies. Ordinary early adapters in `always` also run during readiness. A probe listed in both places runs once during qualification. Inspect `prerequisites` alongside the final check list. The candidate must still match after probes. A probe must be safe to repeat. Keep slow suites out of probes and `always`. Mark final-only checks as `heavy` to defer them even on a broad diagnostic fallback. Include at least one cheap diagnostic. Full `test` is reserved for a frozen run or a required TWO_PASS checkpoint. See [resource scheduling](resources.md).

For a native transfer, optionally name one existing `reports.files` entry in `reports.freeze`. Pass the `freeze` value returned by `admit ready` to the trusted native runner as a generation input. The runner must write it to `loomix_freeze` in that JSON object during the run. Reject mismatches before final adapters. Keep enforcing native freshness, provenance, isolation and full receipt validation. An older native runner needs explicit adaptation to enforce this ordering outside Loomix. Never retrofit a token onto an old report.

## Partition final checks

Keep final-only units out of broad preflight. For the example below set `"heavy": ["render", "reader", "native"]` in `admission` and use a separate cheap adapter in `preflight.always`. For example, `"preflight": {"always":["lint"],"required":[],"areas":[],"adapters":[{"id":"lint","argv":["{python}","-I","lint.py"]}]}` assumes a reviewed `lint.py`. Map cheap consumer checks in `areas` where available. Preview `preflight` and confirm the final-only groups appear under `deferred`. Running all units as diagnostics would revoke all their previous proofs.

Start with the slowest independent groups from measured runs. Split a monolithic suite into stable groups of tests with known inputs. First compare group membership, totals, failures and skipped tests against a full run. Retain shared setup, cross-group interactions and protected behavior in a fresh adapter. Approve the map and pin the runtime in project policy. Add the following keys inside `admission`. The excerpt includes two units for a reader and an unrelated theme.

~~~json
{
  "environment": "python-3.13-image-2026-12-a",
  "areas": {
    "theme": {"tier": "visual", "files": ["theme.json"], "depends": []},
    "store": {"tier": "module", "files": ["app.py"], "depends": []},
    "reader": {"tier": "module", "files": ["page.txt"], "depends": ["store"]}
  },
  "units": {
    "render": {"areas": ["theme"], "inputs": ["tests/render.py"]},
    "reader": {"areas": ["reader"], "inputs": ["tests/read.py"]}
  }
}
~~~

Without case selection, each unit ID names an existing ordinary check. Its exact argv must be like `["{python}", "-I", "-B", "-S", "tests/read.py"]`. A unit receives its ID on stdin as JSON and returns positive integer `passed` with zero `failed` and `skipped`. Use deterministic, reviewed scripts with no clock, network, external packages, ambient data, shared state, account or display dependency. During preflight, test and qualification each runs in its own temporary copy with a private home and a reduced environment. This is file staging, not an OS security sandbox. Use a secure offline host. Never put a native suite that needs real project state in a unit.

- List exact relative paths, including test data and scripts. Each unit sees its explicit inputs and the files of all its areas and transitive dependencies. Changing store also refreshes reader. Every other final check, all models, current requirement checks, native reports, GUI adapters, always checks and protected coverage stay fresh. Recovery, boundaries, isolation, mutation, faults, security and package checks cannot opt in.
- Use [time targets](delivery.md) for editorial, visual, module and integration work. They guide diagnosis. They never permit omitting a required check. For the visual shortcut use flat JSON typography, palette, color, spacing, radius or size tokens with stable keys and types. Editorial files use plain prose. Flag code examples and contract changes as critical. Prefer a module tier for mixed renderer code. Every affected unit runs in full unless it opts into [per-test selection](precision.md). That extension also supports named Python literals with fresh render checks. Unknown dependencies always run.
- Missing baselines, unmapped paths, protected inputs, engine or policy drift, changed inventory or modes, critical changes, release and TWO_PASS require fresh coverage. Only previously successful isolated units from an interrupted non-release run can resume on the same frozen input. After a correction, eligible unaffected units can retain matching proofs. A failed, unstarted or skipped unit has no reusable result. Retesting a unit in diagnostics revokes its earlier local success and earns no admission credit. Any new attempt still needs fresh mandatory gates.
- Check `fresh`, `resumed`, `inherited` and `proofs` in the qualification result. Each proof binds the original run, count and input digest. The digest covers the engine lock, policy, runtime and exact inputs. Rotate `environment` when external runtime composition changes. Local checkpoints stay in `.loom/local/units.json`. A sealed baseline can be shared only through a configured delivery branch in the same Git common directory. Never copy local receipts. Trust the local collaborators and machine. Digests detect accidental change and cannot authenticate an author.

## Verify an upgrade

Finish active work first. Review `upgrade` and preserve stricter native rules. Add readiness probes, mark expensive suites and GUI consumers, then introduce reviewed partitions incrementally. Compare real outcomes with a cold control, inject a failing group, retry, change its dependency and confirm the consumer reruns. Test a stale destination and a real package. Use the same host, risk and scope for [measurements](performance.md). Report elapsed time, queue waits, fresh work, retries and escaped defects. Keep the full native path if equivalence is unproven.
