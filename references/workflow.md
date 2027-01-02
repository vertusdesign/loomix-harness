# Managed tasks

Start with [whether acceptance applies](plan.md#does-this-work-need-acceptance). Use this procedure only for a concrete effect or an applicable requirement. A simple edit can end with no tests, reviews, task or receipt. Explain the failure each proposed check can detect and how the result changes the decision.

Adapted from Design Harness by [Denys Osadchyi](https://denys-make-design.dev/). See [sources](../SOURCES.md). In [Orca](orca.md) include `--session ID` before commands. Start a continuing session with `loomix --session ID route resume --read`. Use one task per isolated tree.

## Measure the work

Managed tasks start [local measurement](performance.md) at intake. Label waits for other workers and infrastructure and record actual rework, observed quality and available cost totals before archiving. Preserve all trials, including interruptions. Use early diagnostics while making corrections and verify the final result independently.

## Selecting reviewers

Keep the current writer. For required independent work or a concrete escalation use [specialist routing](models.md) after E1 or after qualification for final review. Respect the current scope, risk, access and budget. A launch receipt cannot stand in for findings.

## First steps

When another session or job might affect this work, apply [parallel work](teams.md#parallel-work) before waiting. Recheck at integration even if the earlier check found no conflicts.

Read nested rules and `loomix plan`. Choose FULL for shared effects, uncertainty, new state, new flows, permissions, data, cross-screen or integration work. FAST fits a known local scope. MICRO allows one worker and one reversible mechanical edit in one file. Preserve the project floor independently. Add relevant profiles before work. Never lower the mode after E1.

[Plan the feedback loop](plan.md) for the whole outcome. A mode sets obligations for acceptance. Schedule each at its actual trigger. Use the existing planning and feasibility reviews to find related counterexamples and the cheapest way to check them together.

Use `loomix start --task D17 --mode FULL` once. Add `--design` for UI, `--two-pass` to separate behavior and presentation in FULL. Bind real sources and testable expectations per requirement in .loom/task.json. Attach [design inputs](bridges.md) before `loomix e1`. Recipients also run `loomix i1`. Obtain independent plans in clean contexts and a separate read-only feasibility review for FAST/FULL. Resolve conflicts with the owner, assign disjoint paths, record decisions, then run `loomix w1` before edits. Resume at the first open step. Inspect new technology, modules and rule files with adapt. See the complete guide for the task schema.

## Planning details

Record owner, risks, requirements and source paths. Each check is a declared check or model. Distinguish observed evidence from a hypothesis. For design specify phases using `{"file":"docs/brief.md"}` or a justified omit. Brief, build and handoff require files. A planned implementation can appear later. Resolve scope before the first W1. One owner per shared component. Paths outside packages are protected. Entries describe work assignments and confer no OS permissions.

Give both planners the same E1 inputs without each other's answers. Prefer different providers if available. Otherwise disclose the shared provider. Record only work actually done. The ledger checks declared ID separation and does not authenticate reviewers. For MICRO leave plans empty and technical an empty object. Synthetic FAST shape follows.

~~~json
{
  "id":"D17", "mode":"FAST", "owner":"editor",
  "design":false, "two_pass":false, "presentation":[], "risks":[],
  "recipient":false, "phases":{},
  "requirements":[{"id":"R-1","source":"docs/save.md","text":"Save a draft","expect":"Reopen shows the entered text","check":"unit"}],
  "decisions":{"R-1":"Confirm by reading the stored draft"},
  "packages":[{"worker":"dev","paths":["app.py"],"components":["draft"]}],
  "plans":[
    {"actor":"a","session":"A1","provider":"example","summary":"Read after restarting"},
    {"actor":"b","session":"B1","provider":"example","summary":"Check revision before retry"}
  ],
  "technical":{"actor":"c","session":"C1","provider":"example","summary":"Commit before updating the screen"}
}
~~~

### Work from before the task

Commit or stash your own edits before `loomix start`. In a Git project the first W1 compares the files with the last commit. If a file in a package already differed at the first E1, W1 stops, because the reviewers would never see that change. Run the commands that the message names, usually `git stash push -u -m loomix-TASK -- FILES`, then `e1` and `w1`. Then find that name in `git stash list` and pop this entry. Worktrees share one list, so the newest entry can belong to another task. If the change was committed in the meantime, archive the task and start one with another ID. The same holds for a commit or merge that changes a package file between E1 and the first W1. Changed files outside every package, such as notes or `.loom/project.json`, stop nothing. W1, `plan` and the report list them under `before_start`. This task does not review them. A package that gains such a file later gets the same stop. Edits between E1 and the first W1 stay refused, and another E1 does not hide them. Files that Git was told to ignore, with an index mark or a personal exclude file, count too. A submodule counts with its own files. Work in a repository that the last commit does not track starts in that repository. If a file is back at the starting commit, `e1` is enough.

### Changed rules

`rules_changed` names the project settings, checks and requirement sources that differ from the first E1. It appears in `plan`, `status`, `admit status` and the report. It stops nothing. Reviewers ask why a check or a source changed during the task. A task that started with an earlier version has no such record and shows nothing.

### Other people's merged work

When main moves during a task, merge or rebase onto it and run `loomix w1 --base main` (or `origin/main`). Loomix compares the incoming branch with its common ancestor at the first E1. It takes over only incoming changes outside your packages that agree with both the merged commit and the working files. Your own changes stay in review. A task without a recorded starting commit needs ordinary package review. [Target checks](targets.md) retain the original comparison point for shared inputs.

Use the project's configured integration branch, otherwise the remote default branch. Without a remote use `main` or `master`. A local branch must be included in the fetched main branch. In a queue the local `delivery` branch is sufficient. With several remotes apply the rules for [a new baseline](lite.md#which-main-branch-counts).

A package path can name a file or folder that starts with a dot, such as `.github/workflows/test.yml`. The private `.loom` and `.git` folders stay out of reach.

## Implementation and two passes

Tie each requirement to an effect and a negative test. Use [focused diagnostics](preflight.md#during-editing) during edits. When status first shows `admit review`, read `before_review`. This is the next gate. A visible diff alone cannot show that the change is ready. Resolve related objections together and inspect the integrated diff. Preserve [native acceptance](acceptance.md). A preflight cannot satisfy a checkpoint.

For TWO_PASS declare the exact presentation subset of packages before W1. Exclude checks, tests and their dependencies. Implement behavior, including failure and recovery. Review `loomix plan`, run `loomix test --trust HASH_A` and `loomix checkpoint --candidate HASH_A`. Then edit only presentation paths. Capture agreed evidence under .loom/local/evidence/ or replan. The checkpoint is single use. If behavior must change after it, undo the presentation edits, run W1 and repeat test and checkpoint. W1 drops a checkpoint only when a behavior file really changed since or the plan is revised. Qualification needs a different candidate and run with the same protected files, passing counts and model metrics. Validate behavior separately.

## Acceptance and handoff

For bound UI run `loomix design` and after observation `loomix design --record --observer ID --environment ENV`. Inspect `loomix plan`. Follow [admission](admission.md). Record the independent `admit review` findings before any expensive acceptance run. Run `loomix qualify --trust HASH_B` on the frozen combined candidate. Use the same level through status. Each independent reviewer examines this exact run and records `loomix review --candidate HASH_B --role product --reviewer ID --finding "Counterexample examined and actual outcome"`. FAST/FULL also require a different technical reviewer. Exclude implementers, planners and the feasibility reviewer. Never invent reviews.

For an open defect use `loomix raise-issue --issue F1 --requirement R-1 --severity major --reason "Input disappeared"`. Resolve each minor, major or blocker with evidence via `loomix resolve --issue F1 --reason "Reopened the latest revision after restart"`. If a finding turns out to be wrong, a reviewer who did not plan or write the work can disprove it with `loomix resolve --issue F1 --withdrawn-by QA --reason "The draft is present after a restart in run 4"`. This needs no code change and covers only the files as they are at that moment. The finding opens again if other rejected files return. Pre-reviews and qualification follow again because the record of findings changed. Revisit the model for repeat failures. Before editing frozen work, reopen with a cause. Replan if facts or scope changed. Batch the fixes and check them together. Repeat pre-reviews, qualification and final reviews on the corrected candidate. An executed rerun invalidates prior approval. Run `loomix seal` and `loomix verify`. Expect READY and W2 PASS in `loomix status`. Commit if that is still open, then archive the task. This confirms the candidate. Continue through the [requested destination](delivery.md#finish-the-requested-work). A recoverable failure, changed base or unfinished verification needs another step. Use `admit defer` for unrelated improvements. `loomix report` creates local HTML and JSON. Digests do not authenticate people.

## Pause, transfer and close

Use `loomix pause --reason "Cause"` and `loomix resume --reason "Resolution"`. Recheck status. `loomix status`, `admit status`, `timings` and `relay show` also answer while a long check runs. They then return `busy: true`. New facts require E1 and W1 again, revised plans require W1 again. Implementation drift invalidates admission. A pause with no other change keeps the reviewed candidate.

Review `loomix handoff` contents and provenance before an authorized transfer. A recipient places the packet in .loom/incoming.json, starts with `--recipient`, preserves requirement IDs, wording and expectations, maps local sources, checks and decisions and repeats E1, I1, W1 and local acceptance. See [handoff](handoff.md).

Preserve .loom/local/work.json for local work and .loom/local/relay.json plus the shared ledger for [Orca](orca.md). To close a completed or deliberately abandoned task save the result and run `loomix archive --task D17 --reason "Reason"`. Open findings stop this command. Add `--unresolved` to abandon the task without acceptance. The result then lists them. `accepted` in the answer says whether a valid seal covered the files at that moment. If the project folder was renamed or moved during the task, restore its name to continue or archive the task in the new place. A shared task needs [relay close and relay detach](orca.md#another-git-worktree) instead. Repeat an interrupted archive command to finish it. If the local record of a task is lost, `loomix status` names the way out. This grants no admission to changed inputs. Review remaining design inputs and incoming packets before starting again.
