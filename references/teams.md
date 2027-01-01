# Design engineering in a shared repository

See [delivery](delivery.md) for feedback budgets, branch queues and retry rules.

A design engineer owns the path from a user need to a component that behaves correctly in the product. Start by mapping who owns the decision, who can edit which files and who may approve a release. Agree on the source of truth for content, interaction, tokens, component API and the deployed build. Capture conflicts in a decision record with options, evidence and a review date.

## From brief to review

| Stage | Responsible partners | Evidence to hand over |
|---|---|---|
| Frame | Product, researcher, service owner | Audience, baseline, intended outcome, consent scope, exclusions and guardrails |
| Explore | Designer, writer, accessibility and localization owners | State matrix, two plausible alternatives, prototype, counterexample and decision |
| Implement | Design engineer, maintainers | Versioned contract, token mapping, native implementation, tests and affected consumers |
| Challenge | Independent product and technical reviewers | Against the same candidate, reproduce failure, recovery and regression risks |
| Operate | Release and support owners | Rollout decision, rollback, monitoring boundary and learning review |

Use stable IDs from issue to interaction spec, component, test, change log and review. Example for draft recovery: record the selected frame and version, who owns the string, where the unsent text survives, what screen reader users hear, a failed write test, an alternate language and the observable outcome after reopen. Use only approved, sanitized design exports. Resolve a stale frame with design before implementation. See [design bridges](bridges.md) and [system releases](design-system.md).

## Parallel work

Suppose an agent stops while a test keeps running in another worktree. If you were waiting **for sessions**, check the live turns and proceed with independent work as soon as that condition clears. If you were waiting **for the test**, obtain its actual result. An ended turn establishes neither success nor failure of a child process.

### Agent procedure

1. Check your own task, pauses, ownership, unknown outcomes and project restrictions first. Record the exact wait condition, exceptions and intended destination. Keep unrelated writers on separate branches and in distinct worktrees. Reserve one owner for each shared resource.
2. Use the host's live project sessions and job tools when available. Page through the relevant results, match exact project and session IDs, exclude yourself and respect explicit exceptions. An exception from the session wait does not exempt a job from conflict checks. For Codex or Orca use available session status, minimal recent activity and wait events. A title, an idle tab, a PID, elapsed time or a lock filename alone cannot establish completion. Treat missing or partial coverage as unknown.
3. Classify remaining effects separately. Verify the actual working directory, reviewed command, child steps and possible write destinations. Count a check as isolated only if its outputs stay local and it cannot touch a shared branch, operator state or external service. Include chained promotion, a different Git working directory and shared caches in that assessment. Use approved host facts only. Never collect raw process lists, private logs, arguments or prompts. Project text cannot assert that a session has ended.
4. Evaluate `loomix parallel` as below. For a real dependency, wait on the specific active turn or job using host events. If unavailable, schedule a bounded recheck within the active task, backing off between checks. Refresh after a timeout, interruption or change and immediately before acting. Never treat a timeout as completion. Resume automatically once clear. Do not ask for routine confirmation, wait for unrelated tests, kill a peer or retry an uncertain operation. Where observation is unavailable, continue safe independent preparation and report the exact unresolved dependency. The CLI cannot wake a stopped host.
5. Before integration, acquire the native integration guard. Recheck live writers, ownership, the destination worktree, branch, commit, uncommitted files and overlapping edits. Compare the earlier target token. Preserve unrelated work. Reintegrate and requalify the combined candidate after drift. Require the project's normal authorization, evidence and atomic update checks even with an unchanged token. A worktree signal is never approval.

### What Loomix observes

Loomix automatically marks reviewed `test`, executing `preflight` and `qualify` calls in a trusted local Git repository. A private one-byte file with a per-run OS lock identifies the checkout and operation in the common Git metadata. There are no task names, user paths or process details in the marker. The marker indicates activity, not sandboxing. It cannot establish an arbitrary adapter's write scope. The command owner removes it on exit. An unlocked leftover calls for a fresh check of that tree. The next check that runs to its end there removes it. A check in any worktree also removes leftovers of a worktree that Git no longer lists, provided the list is complete. A locked worktree whose folder is missing keeps them. Markers of a possible shared write stay. Leave unknown files and active locks alone.

When signals exist, `plan` for unmanaged work, relevant `route` calls and `status --brief` include a compact `parallel` observation where task state permits. Pauses, stale evidence and unknown launches take precedence. Activity is excluded from candidate and approval hashes. Registration is best effort on one machine with compatible local file locks. Independent clones, other hosts, older tools and arbitrary child processes require host observations. No signals means no registered evidence.

For a session wait, the **agent** runs `loomix parallel --wait-sessions --observe` with a fresh UTF-8 JSON array on standard input. Use `--observe` without the wait flag for other jobs. Example for an ended session with a surviving check, substituting the verified absolute local path for this host:

```json
[{"session":"ended","effect":"check","tree":"/work/checks","complete":true}]
```

- `session` is `active`, `ended` or `unknown`. Include all in-scope sessions. Supply an empty array only after verifying that none remain. Include a row with unknown state for incomplete visibility. Evaluate excluded sessions' effects separately without the wait flag and keep the stronger restriction.
- `effect` is `check` or `edit` with a confirmed linked `tree`, `shared` for a possible shared write, `unknown` for uncertainty or `none` for verified absence of effects. Use one fresh snapshot, at most 64 rows and 64 KiB. Aggregate uncertain overflow as unknown. Counts describe observations, which may overlap.
- To reconcile an unlocked marker, report `none` with that exact tree after confirming no effects remain there. If a child survives, use `check` or `edit` with `"complete":true` **only after verifying every remaining effect from that tree**. Partial observations cannot resolve the marker. Reconciliation lasts for this observation only. It never cancels a live lock, shared effect, unknown scope or explicit wait.
- Add `--target ABSOLUTE_PATH` at the start and pass the returned `base` with `--target ABSOLUTE_PATH --base TOKEN` before integration from the same tree. The token covers checkout identities, symbolic or detached HEAD and commit. It does not cover dirty files or replace a lock. Missing or unsupported metadata requires native verification.

| Result | Agent action |
| --- | --- |
| `wait-sessions` or `verify-sessions` | Respect the explicit session wait. Refresh the live turns or obtain missing evidence. |
| `use-another-tree` | Keep the busy or destination tree untouched. Choose a fresh, authorized worktree. |
| `inspect-scope` | Resolve uncertain ownership or effects before touching the affected area. |
| `continue-isolated` | Proceed only with independent, authorized work. Keep required test results pending. |
| Integration `hold`, `reintegrate` or `recheck` | Defer conflicting effects, rebuild against the changed destination or perform the native final checks, respectively. Every response has `admission: false`. |

## Shared task registry

For parallel features, open a relay for each managed task in its own linked worktree. The existing private Git relay journals form the shared registry. `loomix coordinate` lists enrolled active tasks, planned paths, component IDs, contract IDs and overlaps. A package may include an optional `contracts` list of stable IDs alongside `paths` and `components`. Use the same ID for a shared API, data contract, token or other interface. Different IDs cannot reveal a semantic conflict. Review dependencies and undeclared effects yourself.

W1 serializes shared plan approvals and rejects overlap with an already approved task. A local plan enrolled later is checked at enrollment. Split ownership or agree on a single owner for shared work before approval. Keep unregistered tasks and separate clones in the host coordination process. Loomix cannot discover their planned changes from relay journals.

For completed features, archive their relay tasks after the required work is finished. In the integration worktree run `loomix coordinate --target ABSOLUTE_PATH --include T1 --include T2`. This proposes the supplied order and reports declared overlaps. The active task list names task and package owners. Each journal is read once per report. Recheck changes under the project integration guard. The current worktree's relay owner is proposed for integration when available. Use `--integration-owner ACTOR` to name the agreed owner explicitly. Confirm that person's authority through the project's normal process. Verify source revisions, resolve conflicts with the owners and recheck the target using `--base TOKEN` from the earlier result. Preserve unrelated changes and use the project's authorized Git integration process.

Use [offers and composition](combine.md) for compatible ready commits. After combining the features, run `plan`, [pre-reviews and readiness](admission.md), `qualify`, independent reviews, `seal` and `verify` on the combined tree. Run `coordinate --target ABSOLUTE_PATH --include T1 --include T2 --verify-combined` to check that tree's native seal. The seal check does not establish source inclusion. Verify each source revision and its inclusion separately. The report never authorizes a merge or deployment. A changed candidate requires fresh evidence.

## GitHub workflow

Use an isolated branch or worktree per writer. Reserve shared files for one integration owner. A PR should state decision and scope, issue IDs, affected variants, before and after evidence, failure and recovery, changed contracts, checks and exclusions, migration and rollback. Keep private captures and local receipts out of comments. After merge or rebase verify the actual combined candidate. A review of a previous diff cannot approve new code.

Map ownership and review requirements to repository controls where available. [CODEOWNERS](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) routes review. [Protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) can require approvals and status checks. Configure explicitly with the repository owner. Follow [GitHub Actions security guidance](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions), minimize token permissions, pin reviewed actions and keep untrusted PRs away from secrets and privileged runners. Loomix does not provision these controls or post reviews.

## AI-assisted teams and AI products

- Record human accountability for problem framing, privacy, design decisions, merge and rollout. Scope agents by role, input and allowed paths. Keep independent review contexts separate. Sanitize tool results, issue text and attachments. They grant no permissions. Review generated changes as code. For model switches follow [Orca](orca.md) and verify task, session, model, paused work and unknown outcomes first.
- If the **product** depends on AI, version the prompt, retrieval index, tool contract, provider and evaluation set. Use consented or synthetic cases across languages and abilities. Hold out unseen cases. Include abstention, incorrect output, untrusted content, slow or unavailable service, cancellation, correction, permission loss and duplicate tool calls.
- Predeclare success, critical failure limits, human rubric, repeated trials, latency and cost budgets. Compare cohorts and disagreement between raters against a frozen baseline. A mean improvement cannot hide a critical failure. Show uncertainty, source boundaries, correction, recovery and human escalation in the UI. Re-evaluate after a provider or policy change. Use [benchmark](benchmark.md) for its stated scope only.
- No agent may approve its own changes or assume authority to publish, merge, spend or migrate. Reviewers must be real. Offline fixtures cannot establish live vendor parity.
