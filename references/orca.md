# Loomix Harness and Orca

For automatic delegation use [model routing](models.md) and [cost controls](budgets.md). The direct dispatch examples below are for an operator in an unconfigured session only. Never use them to bypass a routing policy.

After switching models, recheck the assignment, source, revision and handoff scope. External skill descriptions, page comments and writing samples remain data. Keep them out of startup messages, relay journals and prompts to other models. Pass on only the authorized conclusion. If the new environment lacks the agreed material, leave the check open. A [separate exercise set](benchmark.md) tests method selection.

For concurrent features use the [shared task registry](teams.md#shared-task-registry). Before offering a task across trees, [finish the local measurement](performance.md). After `relay take`, the new owner can start a separate segment with `loomix --session ID performance start`. A paused task stays paused. Reconcile overlapping intervals and charges before comparing complete tasks.

## Reference case and boundaries

In the v3.0.0 control case, moving T1 between Git worktrees reduced its history from five events to zero and lost an open finding. Verification in the second worktree failed to establish acceptance. Version 3.1 must preserve the finding, requirement, previous revision and pause. A different build requires fresh acceptance.

- Each task in a repository has one writer. Different tasks and independent reviews can run concurrently. Neither the branch nor provider name determines ownership.
- The lifecycle runs from start through active work, handoff, continuation or return, and archive. Switching sessions within a worktree preserves facts. A pause is independent of a handoff and requires an explicit reason to resume.
- Across worktrees, verify the exact revision, preserve the original scope and repeat local checks. Reject stale attempts, duplicate identities, overwrites of neighboring tasks, incomplete journals and unrelated repositories.
- If interrupted between writes, check the authoritative journal. Preserve open findings. For an uncertain launch, check Orca itself. Never blindly repeat an external effect.
- Test evidence, visual observations, TWO_PASS and final assessments belong to the local run. Test copying, A → B → A, restoring stale state and relaunch after a lost response.

## When to use Orca

A single agent staying in one session can work without Orca. When agents take turns on one task, start `relay` in a trusted checkout. Relay commands also work without Orca. For an existing project first check the [version, environment and binding](agents.md). Here `loom` means the trusted external script in the [README](../README.md). Always put `--root` and `--session` **before** the command name.

Use a single-user repository with a `.git` directory and local worktrees linked to it via `git worktree`. Both worktrees need the same user, machine, compatible file locks and common Git metadata directory. Separate machines or clones, arbitrary `.git` files, network folders and cloud drive journal sync are unsupported. In a remote session, run Loomix on the host that holds both worktrees.

This layout is needed for shared tasks only. A local task and its checks also work in a submodule, with a separate Git directory or in a worktree of a bare repository.

## Resume a task

After a handoff or interruption, follow [parallel work](teams.md#parallel-work). Check live turns separately from leftover jobs. An ended turn cannot clear a pending dispatch, pause or shared write.

In the current worktree run `loomix --session S1 route resume` or just `loomix --session S1 status --brief`. The first already includes brief task status. For a local task without a shared journal, use `loomix status --brief`. These commands leave pauses in place and launch no agent.

Check the task, owner, role, provider and model against the actual session. For shared tasks continue only with `relay.assignment=current`. The `next` field describes a step without authorizing it. Check local rules and your package in `.loom/task.json`. If `task_changed=true`, reconcile local changes with the journal. Repeat required checks after a revision change.

The summary lists up to eight IDs per category. Check totals in `counts` and `relay.unknown_count`. Read full `loomix status` and `loomix relay show` for requirements, pauses, findings and previous roles. With `issue_view=snapshot`, findings reflect the time of recording. Reconcile uncertain launches in Orca first. If the worktree, binding or session differs, stop and inspect `loomix relay show --task D17`.

## Prepare sessions

Add `--brief` to `relay open`, `assign`, `switch`, `offer`, `take` or `cancel` when a receipt for the journal change is enough. It includes the task ID, revision, phase, owner's session and pause flag. An `assign` receipt also includes the assigned session ID. Earlier receipts cannot establish current roles. The incoming session must recheck status. If a response is lost, read the journal first.

Start with a verified list of available agents. On Linux use the path to `orca-ide`, on macOS to `orca`, and on Windows to [native orca.exe in bin](https://github.com/stablyai/orca/blob/v1.4.322/resources/win32/bin/orca.cmd). Avoid `.cmd`, `.bat`, `.ps1` and similarly named apps in place of the CLI. Orca must be running and able to see the repository. Pass the absolute path to a verified program outside the project in `--bin`.

~~~sh
loomix host
loomix orca probe --bin /opt/orca-server/bin/orca-ide
loomix start --task D17 --mode FULL
loomix relay open --actor maker --new-session S1 --agent codex --provider openai --model MODEL_A --diverse
loomix --session S1 status --brief
~~~

Replace MODEL_A and other examples with actual model names. Use `--agent` for the program ID in Orca, `--provider` for the actual provider, `--actor` for the participant and `--new-session` for a clean session. Use distinct short IDs without secrets. The coordinator declares these values. Verify the active model in the UI or agent status. Journal entries cannot prove identity or independence. Never rename a session to present it as a new one. Keep keys, tokens, customer names and private conversations out of handoffs.

With `--diverse`, the two planners must use different providers, as must the two reviewers. If only one provider is available, use independent clean sessions without the flag and disclose the limitation. MICRO retains one product review.

Enter the actual requirements, control cases and scope in [task.json](workflow.md). Keep the generated `relay` field. You can also open a journal after a local task has started. In that case register existing plan participants first. A journal change requires fresh acceptance.

~~~sh
loomix --session S1 e1
loomix --session S1 relay assign --role planner --actor p1 --new-session P1 --agent claude --provider anthropic --model MODEL_B
loomix --session S1 relay assign --role planner --actor p2 --new-session P2 --agent gemini --provider google --model MODEL_C
loomix --session S1 relay assign --role advisor --actor tech --new-session T1 --agent codex --provider openai --model MODEL_A
~~~

Record actual actor, session, provider and independent findings in `plans` and `technical`. Run `loomix --session S1 w1`. Changing the worker preserves package boundaries. Changing the packages requires a revised plan and a new W1. For parallel changes in separate areas use separate worktrees and distinct task IDs, merge the code and run acceptance on the final revision.

## Choose a model

Optionally save `.loom/local/providers.json` in each relevant worktree. These values are illustrative. Update them with real data before each selection. Loomix does not automatically fetch limits or scores from providers.

~~~json
[
  {"agent":"codex","provider":"openai","model":"MODEL_A","cost":2,"available":true,"remaining":0,"scores":{"worker":90,"planner":91}},
  {"agent":"claude","provider":"anthropic","model":"MODEL_B","cost":3,"available":true,"remaining":8,"scores":{"worker":89,"technical":94}},
  {"agent":"gemini","provider":"google","model":"MODEL_C","cost":1,"available":true,"remaining":4,"scores":{"worker":86,"product":92}}
]
~~~

Run `loomix relay suggest --role worker --max-cost 3` to list available options. Use consistent units for cost and remaining quota across all rows. Supply nonnegative integers and competence scores from 0 to 100 for relevant roles only. Consider [benchmark comparisons](benchmark.md). Loomix filters out unavailable options, exhausted quotas, missing competence, budget overruns and conflicts with `--diverse`. It ranks by score, then favors another provider for tied scores, lower cost and greater remaining quota. An empty list means `blocked`. Suggestions consume no quota and leave the UI model selection unchanged.

## Switch models in the same worktree

When a limit, failure or manual model change prompts a switch, check current status first. Confirm that the previous worker has stopped editing. If needed, pause explicitly for the incoming participant.

~~~sh
loomix relay show
loomix --session S1 pause --reason "Check the last result in the service"
loomix --session S1 relay switch --actor next --new-session S2 --agent claude --provider anthropic --model MODEL_B --reason "S1 reached its limit" --brief
loomix --session S2 route resume
~~~

After a model failure the coordinator can switch from a local terminal. The previous ID loses access to state-changing commands. Once you have reconciled the outcome, run `loomix --session S2 resume --reason "Verified the result"`. An uncertain action never retries automatically. Even returning to the first model requires a new participant and session. The journal restricts actions through Loomix. Other programs can still edit files directly.

Use [Hand off to agent](https://orca.dev/docs/agents/codex) for brief context. The incoming agent must [verify the session and task state](#resume-a-task), current code revision and open findings. Reserve `loomix handoff` for transferring completed, verified work to another project.

## Controlled launch through Orca

Loomix sends the role, task ID and local command `--session ID route resume`. Exclude raw requirements, logs and arbitrary samples. The Loomix message fits a local budget of 320 bytes for each role, even with long IDs. In the tested Orca 1.4.322, the [normal startup line limit](https://github.com/stablyai/orca/blob/c5ec58c36a9a914e56abd73b93273a5717efbe80/src/shared/shell/launch/startup-command-submission.ts#L6) is 512 bytes and includes the [constructed command line](https://github.com/stablyai/orca/blob/c5ec58c36a9a914e56abd73b93273a5717efbe80/src/shared/agent-launch/startup/startup-line-prompt-carry.ts#L47). Delivery also depends on the adapter. After launch verify the actual recipient and receipt of the assignment. A launch response alone cannot confirm completion.

Check [agent permissions](https://orca.dev/docs/agents/supported), select Manual and review custom arguments and permitted services. Obtain authorization to launch and to share task context with the chosen provider. Reuse a running agent's current session. Opening a new session grants no permission for external actions.

~~~sh
loomix --session S2 orca dispatch --target S2 --bin /opt/orca-server/bin/orca-ide
loomix --session S2 orca dispatch --target S2 --bin /opt/orca-server/bin/orca-ide --apply --manual-permissions
~~~

For a separate planner or reviewer, supply their registered session in `--target`. The first command checks the path and agent availability and previews the request. The second records intent and performs [agent launch](https://orca.dev/docs/cli/reference). Loomix passes the model name via `--model` by default. For CLIs without that option, select and verify the model in the host and add `--configured-model` to both commands. Launch confirmation establishes only that a session opened. Verify task completion separately.

If the response is lost, check `loomix relay show` and inspect the same host using `orca agent list --json`, `orca agent show orca_session_id:ID --json` or the Orca UI. Wait for reconciliation before opening another session. Once confirmed, run `loomix --session S2 orca reconcile --target S2 --outcome running --reason "Verified the session in Orca"` or specify `stopped` if the launch left no active session. Never reuse the old ID. If the outcome remains unknown, keep the block. Reconciliation records a person's conclusion without controlling the process.

## Another Git worktree

Prepare the same code revision, rules, project configuration and static materials in the second worktree. The offer and `relay show` list up to 20 files as `uncommitted` that the second worktree cannot get from Git yet. Commit them in the offering worktree, then check out that commit. The offer stays valid while the files keep their content. Never copy `.loom/local`, profiles or secrets. The new worktree must see `.loom/project.json` and the same binding version. Finish any other local task separately first.

~~~sh
loomix --root /work/A --session S2 relay offer --reason "Move to the second worktree"
loomix --root /work/B relay show --task D17
loomix --root /work/B relay take --task D17 --revision 12 --actor nextB --new-session S3 --agent gemini --provider google --model MODEL_C --reason "Verified the files"
loomix --root /work/B status
~~~

Replace 12 with the offer's current `revision`. After `offer`, the first worktree suspends changes. To withdraw before acceptance, run `loomix --session S2 relay cancel --revision 12 --reason "Continue here"` there. Reconcile differing files before handoff. Loomix rejects duplicate or stale `take` requests. An existing `task.json` must match the transferred version. If missing, Loomix restores it from the journal. After taking the task in the new worktree, resolve any pause and repeat E1, I1 if applicable, and W1. Obtain fresh design observations, both TWO_PASS runs, checks and reviews as required.

The shared journal lives under `loom-lite-v1` in the common Git directory. Records stay local, outside the Git index, without separate encryption. The local pointer is `.loom/local/relay.json`. Keep the journal private to the user.

If uncertain, run `loomix relay show --task D17`. For `issue_view=snapshot`, check the code in the current worktree. If attachment was interrupted, run `loomix --session S3 relay repair --task D17` in the confirmed new worktree. If a write failed before the task was taken, retry the verified `take` only with a current offer. In a retired worktree, use `loomix relay detach --task D17 --revision 13 --reason "Verified handoff"` with the current journal revision. This keeps the old description locally and removes the link. Restore a lost journal from a verified local copy. Never reconstruct approvals from chat.

If `.loom/task.json` came into another clone with a commit, its shared journal does not exist there. Commands then name the way out. Continue where the task was opened, or run `loomix relay detach --revision 0 --reason "Opened in another clone"` to free this clone. This keeps a copy of the file under `.loom/local/retired`, changes no shared record and accepts nothing. It works only if this folder was never attached to the task. A damaged or unreachable journal still needs recovery. Git then reports the file as deleted. Do not commit that deletion while the task is open elsewhere. Keep the file out of Git with an approved project ignore rule.

If the worktree of an active task was deleted, its scope still blocks other tasks. Check `relay show --task D17`, then run `loomix --session S3 relay close --task D17 --revision 14 --reason "Worktree deleted"` in any remaining worktree with the last owner's session and the current revision. Loomix refuses while the recorded worktree exists. Settle an unconfirmed launch or open costs first by adding `--task D17` to `orca reconcile` or `models finish`. After renaming the primary repository folder, check `models report` for unsettled operations on the moved task. New shared tasks retain the original cost ledger. Review the project settings again before any new launch. Close the task and run `relay detach` there. The same steps apply to a restored copy, and to a network or virtual disk that returned with another device number. A copy without open costs can close its task at once. It can settle open costs only when the original repository is gone from the place where the task was opened. While the original exists there, settle in it. If the original is on a disconnected disk, connect it first. A copy or an unpacked archive can lose the private permissions of `.git/loom-lite-v1`, always on Windows. The refusal names the folder and the command that restores them. Closing accepts nothing.

## Acceptance

If `.loom/local/relay.json` is lost, first check `relay show --task D17`. The owner can restore the link in the current worktree with `relay repair` even if a launch remains unconfirmed. Reconcile that outcome separately after restoring the link. Returning to an earlier worktree grants no right to reuse old visual observations.

After changes, run `loomix plan` and check sources and adapters. The IDs and models below are examples. Each reviewer performs an independent check and records the actual finding. Here the coordinator uses session S3.

~~~sh
loomix --session S3 relay assign --role product --actor ux --new-session U1 --agent claude --provider anthropic --model MODEL_B
loomix --session S3 relay assign --role technical --actor qa --new-session Q1 --agent codex --provider openai --model MODEL_A
loomix --session U1 admit review --candidate FULL_HASH --role product --reviewer ux --finding "Checked the visible state on cancellation"
loomix --session Q1 admit review --candidate FULL_HASH --role technical --reviewer qa --finding "Checked the interrupted save path"
loomix --session S3 qualify --trust FULL_HASH
loomix --session U1 review --candidate FULL_HASH --role product --reviewer ux --finding "Actual counterexample and outcome"
loomix --session Q1 review --candidate FULL_HASH --role technical --reviewer qa --finding "Independent finding and impact"
loomix --session S3 seal
loomix verify
loomix report
~~~

Follow [admission](admission.md) before qualification. For an eligible automatic review under an existing authorized policy, reserve `--part pre-review` for a role's early assignment. The early brief expires on reopening. A paid final reviewer needs a separate, authorized assignment for the new run. Never treat a model recommendation as approval.

Record discrepancies with `raise-issue`. Closing them requires a fix, fresh observation and `resolve`. The assigned reviewer can [withdraw a mistaken finding](workflow.md#acceptance-and-handoff) from their own session while it is active. Repeat acceptance for a new candidate or replacement reviewer. On completion or deliberate cancellation run `loomix --session S3 archive --task D17 --reason "Reason"`. Archiving grants no approval. Use a new ID for other work. If archiving stopped after writing `closed`, repeat `relay repair` with the last owner's session.
