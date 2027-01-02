# Reduce full reruns without weakening admission

Start with [whether acceptance applies](plan.md#does-this-work-need-acceptance). Use this procedure only for a concrete effect or an applicable requirement. A simple edit can end with no tests, reviews, task or receipt. Explain the failure each proposed check can detect and how the result changes the decision.

[Precision suites](precision.md) are final-only. Configure a cheap diagnostic for early feedback so a broad selection cannot consume or invalidate the per-case results.

See [delivery](delivery.md) for feedback budgets, branch queues and retry rules.

Separate iteration from acceptance. Optimize the point at which the first complete run happens. Never treat diagnostic success as a final proof.

1. Reproduce the defect and agree on measurable outcomes, exclusions and recovery paths. Identify owners, affected consumers and shared state. Run native planning and `loomix plan`. Check environment, dependency availability, target matrix, packaging paths, documentation inventory and test discovery before expensive runs.
2. Define cheap project-owned checks. Examples include syntax without importing application code, missing inputs, migration compatibility on disposable data, state and transition registry agreement, declared mutation targets and release manifest consistency. Include negative examples. Use the same contract as the native gate. Keep tests isolated from operator state, secrets, network and live services.
3. Iterate using a [reviewed map](../examples/preflight.json). Challenge product behavior and technical failure paths independently **before** freezing the combined diff. Batch compatible fixes. A finding that affects scope goes back to planning. These early reviews have no approval authority.
4. Follow [admission](admission.md) to collect required pre-reviews and freeze one candidate. Run every native gate and full `qualify`, independent final review where required, `seal` and `verify`. Include mandatory checkpoints, package and release checks. If a fix, test change, scope change or new integration affects the candidate, return to step 3. Qualify the corrected candidate with fresh reviews. If a native verification transfers evidence between isolated trees use the opt-in protocol below.
5. Inspect `loomix timings --last 5`. Compare equivalent scope and platforms. Separate adapter time from review, infrastructure, retries and integration. Report sample size and reasons. Never trade coverage for a target runtime.

## During editing

For example, a desktop window keeps large controls when the display scale goes down. Reproduce the transition. Test both directions and a round trip in one short group. Include cached fonts, spacing, a menu that is already open and a selection changed by the user during resize. Check the affected consumers and run formatting early. Use an isolated fixture that closes even after failure. A simulated transition leaves physical display switching unverified. Check the integrated behavior before asking reviewers to freeze it.

For a mapped project, inspect the current candidate and what its commands actually run. A narrow list can hide an expensive wrapper.

~~~text
loomix route debug ui --with-plan --read
loomix preflight
loomix preflight --focused --trust CURRENT_HASH
~~~

Use the full hash from the reviewed preview. The last command recomputes the selection. For a nonempty selection it runs the same diagnostics as ordinary preflight or refuses the selection (exit 2). An empty selection returns `not-applicable` or `unresolved` (exit 0). Neither status records a run or a pass. A refusal leaves attempts and approvals alone. A successful diagnostic grants no approval. Recheck after a meaningful change. For LITE or STANDARD keep the [local procedure](lite.md).

`plan`, `route --with-plan`, `preflight` and `admit plan` show `feedback`. It describes the selection **before execution**. `selected` counts all selected IDs. Compare `project_checks` with `eligible_checks` to see how many ordinary check adapters would run. Both counts exclude final-only groups. Inspect models and early adapters separately in the preview.

| Observation | Decision |
|---|---|
| `focused: true` | A mapped selection is available. Check actual cost and whether it tests the suspected failure. |
| Fallback such as `no-map`, `no-baseline`, `unmapped-input` or `inventory-change`, or `all-checks` even on a map | Start with an approved project probe. `advice` names files without an area. Keep required broad checks at their proper stage. Never reset a baseline around existing edits. |
| `unchanged-pass`, `failed-attempt` or `unfinished` | Check the latest attempt. Identify new evidence, reproduce the failure or reconcile the original job first. |
| `existing-evidence` | Inspect the checkpoint, freeze or result in `status` and `admit status`. Finish pending work or reopen for a substantive cause. |
| `over-budget` | The last successful preflight with the same runtime policy and executed adapter IDs exceeded this tier's target. Inspect slow stages and queue waits. |
| `no-diagnostics` | Stop if no evidence is needed. No substitute is required. |
| `unavailable` | Inspect the missing information before deciding whether a check would help. |

The guard uses the local timing window of up to 50 attempts. `last_preflight_ms` includes waits. Inputs and work inside a wrapper can differ. Qualification counts follow the managed task and E1 across edits, or only the exact candidate outside a task. `last_qualification_ms` covers the Loomix attempt. Measure any separate native work from its own journal. Neither value predicts a saving. When `before_repeat` appears, identify why another qualification is needed and what the last one missed.

If the project requires a broad diagnostic or a repeat has a specific purpose, inspect the ordinary preview and use `preflight --trust CURRENT_HASH` with the actual reason. Keep all required probes, independent reviews, full checkpoints and final gates. The focused option never changes their scope.

## Optional mapping

For products sharing a repository, see [target checks](targets.md). Choose the delivery contract before assigning tests. Trace each proposed blocker to a changed behavior, consumer, build input or explicit rule. Keep integration work separate.

Merge the example's preflight key into .loom/project.json. Replace its paths and IDs with real ones. It presumes existing final adapters named storage, draft and export. Add reviewable early adapters only if needed. They follow the ordinary check protocol of one JSON request and a response like `{"passed":3,"failed":0,"skipped":0}`. Run without a shell. A check that covers a final obligation must be declared in the ordinary checks or models. An early adapter cannot fill that gap.

- `required` names exact existing files inside the candidate inventory, relative to the root. `always` can be empty. List only checks, models or early adapters with a justified unconditional role in this workflow. Listed IDs run first, including during full runs. Early adapters used exclusively by areas are for iteration. Qualification requires every model and all final checks unless [final applicability](admission.md#choose-final-checks-by-impact) explicitly excludes independent checks. Only declared isolated units may retain an exact proof. Declare heavy final-only suites in `admission.heavy`.
- Each area has an id, nonempty paths, a possibly empty tests list and a depends list of area IDs. Use case-sensitive relative paths with forward slashes. Python fnmatchcase lets * cross directories. Overlap takes the union. By default selection expands dependency links in both directions. Managed tasks include all requirement checks.
- With a reviewed directional map, set `"selection": "impact"` in `preflight`. Loomix visits changed areas, their transitive consumers and the inputs of those areas. It avoids jumping from an unchanged input to unrelated consumers. Critical tiers keep their risk level without adding unrelated diagnostics. Changes to required inputs and project release preflight still select broadly. Inspect `relevance.reasons`, `relevance.fallback`, `relevance.unmapped`, `excluded` and `deferred` before a run. The cache still binds the full connected input set.
- Managed tasks use the existing E1 baseline. In an unmanaged tree record one before editing with `loomix preflight --snapshot --trust BASE_HASH` after reading the plan. Each hash must come from an inspected plan. With an empty `always` list, an ordinary preflight without eligible diagnostics returns `not-applicable`. A missing baseline, an unmapped input or a hidden name added to the project root returns `unresolved` when no stronger trigger applies. A new or removed file inside a mapped area counts like an edit of it. Both leave the run history untouched. Neither confers admission. Legacy fallback without a map or with unconditional checks can select broadly. Inspect that selection before execution. Drift must first be resolved via a reviewed adapt or upgrade. Map accuracy remains a project responsibility.
- Preview `loomix preflight`. For a mapped fix use `loomix preflight --focused --trust CURRENT_HASH --reason fix`. Inspect a refusal before choosing a broader diagnostic. Treat even a broad fallback as diagnostic. A run invalidates existing approval for that candidate. A preview or baseline snapshot grants nothing. Preflight checks may require an already prepared native environment. Configure a lightweight standalone native contract check where appropriate.
- `test`, executed preflight and `qualify` record at most 50 local attempts under .loom/local/timings.json. Stage starts and ends use UTC, elapsed times use a monotonic clock. The retained fields are IDs, hashes, stage status and reason, never adapter output. The automatic reason compares candidate, policy and task scope with the preceding attempt. Supply `--reason first|fix|integration|review|environment|retry|scope` to document actual cause. An interrupted attempt can remain running. Timing excludes planning, human review, and external builds.

## Optional isolated diagnostics

In the [example map](../examples/preflight.json), editing `editor/fields.json` selects the editor and store areas. `contracts` runs first. The independent `fields` and `schema` scripts can overlap, then the ordinary `storage` and `draft` checks run serially. Replace both sample scripts and input lists with reviewed project files. To use only ordinary checks, remove `isolated`, `workers`, `reuse` and the two sample scripts and their test IDs.

- `isolated` maps early adapter IDs to nonempty lists of exact candidate files, including each script and every input it reads. If another area owns an input, changes to that area or its connected dependencies and consumers also select the script. An edit to a required file selects all isolated scripts. Resolve unmapped changes before a run. Loomix rejects missing, ignored, duplicate or .loom inputs. Always-run IDs, final checks and models are ineligible.
- Use exactly `["{python}","-I","-B","-S","tools/check_fields.py"]` with your script path. Read the JSON request from stdin and files relative to the current directory. Return complete counts on stdout. Loomix checks each copy against the planned digest and gives each invocation a separate temporary directory, home, temp and bytecode cache with a minimal environment. It copies only declared files. The process still has the user's OS permissions. Review scripts for deterministic, independent, offline operation and use a trusted environment with external access blocked. Exclude checks that rely on third-party packages, time, hidden inputs, other jobs or shared state.
- `workers` defaults to 1 and accepts integers from 1 to 4. Only consecutive isolated scripts in the selected order can overlap. Each group finishes before the next starts. Failure, skipped checks, invalid output, timeout or candidate drift fails the attempt. A failed group blocks later checks. Timings include each actual invocation, so overlapping durations can add up to more than wall time.
- `reuse` defaults to false. When true, use `loomix preflight --focused --trust CURRENT_HASH` on a changed, mapped candidate to reuse matching results from the immediately preceding successful mapped preflight. The `reused` array lists those IDs. Preview, repeated trust and the final candidate recheck still apply. The key binds the checkout, engine, Python executable and version, policy, task scope, required files, declared inputs, area files and connected dependencies and consumers. A change in an unrelated mapped area can preserve a match. Use `--reason environment` to force fresh execution after changes outside this inventory, including interpreter library updates.
- Only the last eligible run ID, check IDs, digests and passing counts are kept in `.loom/local/preflight-reuse.json` (up to 1 MiB). Missing or damaged results, broad selection, an interrupted or failed attempt and an intervening full run prevent reuse. Keep local state private and trusted. Digests detect accidental corruption and cannot authenticate a writer. No diagnostic result can satisfy `test`, `qualify`, a checkpoint, review or release.

## Optional native receipts

Use only with a **trusted local Git repository**, two separate linked worktrees at the same clean committed HEAD, a trusted Git executable and reviewed Git configuration and filters. Commit all required source and policy inputs, including managed task inputs that Git regards as untracked. Keep local evidence and the native output directory ignored. Generate reports outside the Loomix candidate tree. Use a fresh verification tree per run. Add this top-level configuration and a normal check named native.

~~~json
{"reports":{"directory":"tmp/acceptance","files":["native.json","mutations.json"],"check":"native"}}
~~~

Before native acceptance complete `admit review` and `admit ready`. Use [the optional freeze challenge](admission.md) when supported. After native acceptance run `loomix qualify --trust HASH --reports-from /trusted/native-tree`. Only the listed UTF-8 JSON objects are staged under .loom/local/native. No wildcards, links, unrelated files or existing destination. Up to 64 files, 8 MiB each, 32 MiB total. Preserve earlier evidence separately. For TWO_PASS use `test --trust HASH_A --reports-from /trusted/native-tree` before checkpoint. After checkpoint archive the complete phase A staging folder separately, outside the source inventory. Commit the presentation change in both trees and import fresh phase B reports during qualification. The import records its source commit. A subsequent full run without the option reads the staged set at that commit only. At another commit, move `.loom/local/native` aside, for example to `.loom/local/native-old`, and import fresh reports. Reports that a native runner places in the folder itself have no recorded commit and rely on its own freshness rules. Use the same declared names for every attempt.

**The project's mandatory native adapter must independently verify provenance, expected candidate, source and policy digests, completeness, run ID, counts, skipped checks and actual native verdict.** Reject stale, forged, partial, failed or mixed reports. Git HEAD alone cannot verify ignored files or semantics. Loomix checks tree identity at transfer and binds the staged bytes and HEAD to the full record. It rechecks them for admission. No transfer of .loom/local, executable commands or trust. Do not configure this extension for an unreviewed adapter. External side effects, uncertain results and publication remain subject to the original gates.
