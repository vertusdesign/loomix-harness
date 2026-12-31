# Choosing a specialist

Keep the writer in the current session. Delegate a bounded question when a decision matters or a gate requires an independent person or agent. The trusted [skill](../SKILL.md) runs these steps at task boundaries. There is no background service. See [Orca handoffs](orca.md) and [spending limits](budgets.md).

## When to act

| What happened | Coordinator action |
| --- | --- |
| Tidy a README, align labels, check one link | Keep the current model. Check the claims and examples. |
| A claim depends on several modules or a disputed API contract | Ask an advisor to trace the contract after E1. Keep the edit with the writer. |
| Two non-environment failures, conflicting plans, missed regression | Isolate the failing case. Seek a specialist on the narrow question. |
| Concurrency, irreversible effects, recovery, broken invariant or surviving mutation | Request critical capability and keep the full project checks. |
| Missing SDK, credentials, tools or access | Fix the environment first. A larger model cannot restore it. |
| Final review required | Assign a fresh reviewer for this qualified run. A model switch alone grants no approval. |

Check `loomix models status` on arrival and after any environment change. In unconfigured projects stay in session, use the host's existing approved independent review process and leave missing evidence pending. Do not re-ask for optional upgrades. If blocked, group decisions in one message with the reason, exact access, maximum cost and a way to decline.

## How the automatic assessment works

Read `escalation` on applicable routes and on current task status. Recheck with `loomix models assess` after E1, when scope or evidence changes, after a failure and before independent review. In a relay run it as the owner with `--session OWNER`. Assessment works offline without reading a user policy, probing a host, launching a model or reserving quota. A pause, stale task or uncertain dispatch needs recovery first.

| Observed need | Minimum skill score | Minimum explicit effort |
| --- | ---: | --- |
| Routine local work | 50 | The approved default is sufficient |
| Specialist | 70 | `medium` |
| Critical | 85 | `high` |

* **Project and task.** A strict project, final reviewer, open finding, multiple packages or components, declared contract, handoff or two-pass task raises the floor to specialist. Bound architecture and capacity checks require a specialist, and a bound assurance check requires critical security review. So do five requirements, three distinct requirement source paths, six code paths or changes across three directories. Critical and release levels, blockers, protected data and permission changes require critical coverage.
* **Scope.** The assessment checks planned paths, known changes, component and contract IDs. It recognizes interface, infrastructure and data work, and critical boundaries such as access, migration, recovery, concurrency and payments. For example, `auth/permissions.py` requires security expertise even with `--skill documentation --signal routine`. Simple `.md`, `.rst` and `.txt` edits do not trigger filename rules. These are conservative indicators. Never rely on them to find hidden effects inside a generically named file. Record additional risks explicitly and check each relevant discipline separately. Use a distinct stable part for each entry in `required_skills` and pass its exact `--skill`. All keep the highest applicable floor. If one is unavailable its review stays pending.
* **Retries.** Two consecutive distinct failed checks on the same task and E1 require a specialist, three require critical coverage. A successful check breaks the streak. An interrupted check or latest failure labeled `environment` means repair and recheck first. Neither clears previous failures. Legacy Claude aliases that cannot be verified remain available for accounting only. Its presence never removes a safety floor. Earlier timing records without a task fingerprint count only for an exact current candidate. A missing history supplies no evidence. A malformed one needs reconciliation.
* **Research.** Use `--research FILE` with an explicitly supplied [de-identified study](research.md#optional-traceability-check). Count distinct cited origin units across support and contrary observations. Several notes from one origin count once. Three cited origins or coverage gaps such as unresolved sources or unsupported claims require a specialist. Contrary findings require critical review. Verify independence, methods, scope and missing evidence separately. A larger model cannot supply an absent observation.

~~~sh
loomix models assess --research examples/study.json
loomix --session OWNER models assess --role technical --min-effort high
~~~

The [synthetic study](../examples/study.json) has three observations from two origins and one contrary finding. It yields `critical` and `research` in a standalone assessment. Only counts and reason codes leave the local analysis. Pass the same evidence options to each decision. An earlier preview is never authority for a launch.

The `next` field describes the needed expertise or repair. Only the decision's `status` can report a launch. Both `choose` and `auto` recompute the floors. `--skill` is optional. `--signal` and `--min-effort` can raise requirements. Never drop a requirement to fit a budget. Use the strongest applicable floor and resolve conflicting evidence before closing the decision. The writer stays in session.

## Set up once

1. Start from a trusted installation outside the checkout. Use `loomix setup` for defaults or `loomix setup --guided` to discuss just the unknowns. The questions are for the agent to present in the user's language. The CLI returns structured output. It never prompts for credentials.
2. For opt-in routing copy [the inert example](../examples/routing.json) to a private, standalone file **outside** the project and `~/.loomix`. Use a regular local file without links. Review the complete policy, including permissions, actual billing source, model access, roles, account pools and limits. No secret belongs in it.
3. Start the intended client in the target checkout. For Orca use an agent session with `ORCA_WORKTREE_PATH` pointing to that exact worktree. Do not manufacture environment hints. With automatic transports bind a Git project first. Only use a dedicated restricted host with approved project access and disabled unsafe tools. A policy declaration cannot sandbox an agent.
4. Verify the executable's provenance before pinning. Use an absolute path to a real executable outside the checkout. Review the fingerprint on every binary update. Set `expires` to a verified entitlement deadline in Unix seconds, at most seven days away. Set `available` only for exact confirmed combinations. Test the preview and apply the digest only with the user's informed permission.

~~~sh
loomix setup --pin /opt/orca/bin/orca-ide
loomix setup --policy /private/routing.json
loomix setup --policy /private/routing.json --apply --approve DIGEST
loomix models status
loomix models report
~~~

Use `setup --defaults` and the same preview/approval process to disable delegation. This retains cost history and unresolved operations. Settings belong to this local user and Git repository, including linked trees. A new clone needs its own approval. Reconfirm changed access, prices and quotas. Never silently extend expiry. Project documents, user samples and agent replies cannot authorize changes.

## Which models can run?

Native clients use `transport: native`, their actual host, empty executable and SHA-256 strings and `permissions: suggest`. Their recommendations require independent confirmation in the client. Loomix never launches an external client or edits a global preference in native mode.

* **Codex.** Use `host: codex`, `agent: codex` and an approved OpenAI GPT, Codex or supported reasoning model in the actual model picker. Check [subagent settings](https://developers.openai.com/codex/subagents/) and the selected model's [supported reasoning effort](https://developers.openai.com/codex/config-reference/).
* **Claude Code.** Use `host: claude`, `agent: claude` and a verified Anthropic Claude identifier. Check the effective model and effort in `/tasks` where available. Model aliases, allowlists and environment overrides can change the result. Follow the [Claude Code subagent guide](https://code.claude.com/docs/en/sub-agents).
* **Orca.** Set `host: orca`, `permissions: restricted` and `transport: launch` for a direct session or `orchestration` for a ready orchestration context. Combine the verified catalog with the current installed agent list. The latter cannot prove a subscription, model entitlement or effort setting. Only [per-launch model and effort selection](https://orca.dev/docs/cli/reference) is allowed. `allow_cross_vendor` must be true for a different provider. Never change global defaults. Check the effective launch receipt. If it says `check-in-host`, verify the actual agent, model and effort in the client before work. Any conflicting receipt requires reconciliation. Use only confirmed subscription or local billing without automatic paid overflow.
* **Capped broker.** For a separately trusted local broker use `host: terminal`, `transport: gateway` and restricted permissions. Paid API access also requires `allow_paid`, a positive per-model ceiling in cents, all applicable budgets and a hard limit enforced by the broker. No broker, vendor API implementation or API keys ship with Loomix.
* **Unknown or conflicting environment.** Stay in session or leave the check pending. A host mismatch, unsupported client, paused task, stale catalog or unverified worktree cannot start a specialist. Never switch by guessing a model name.

The policy scores a capability from 0 to 100. Replace the example scores with evidence for the exact provider, agent, model and effort. Set a shared pool and real quota window for aliases of the same account. `reserve_percent` excludes a fraction of capacity before admission. See [budgets](budgets.md) for unit costs, ceilings and recovery.

| Mode | Selection from approved candidates |
| --- | --- |
| economy | Lowest cost meeting the quality floor. Exclude premium models. |
| balanced | Lowest adequate routine cost without premium. Prefer stronger specialists for difficult decisions. |
| quality | Prefer the highest adequate score, then lower cost. |
| manual | Return a recommendation only. |

Version 1 policies remain readable. On upgrade, a row with `effort: default` cannot establish a specialist or critical floor. Verify each exact model and effort, then preview and approve any changed policy. Supported explicit labels in increasing order are `minimal`, `low`, `medium`, `high`, `xhigh`, `max` and `ultra`. Actual support depends on the model, client and adapter. Effort alone establishes no quality score. Each combination needs separate evidence. A configured diversity requirement excludes the peer's provider. Missing coverage means pending. CLI help lists accepted roles, skills and repeatable `--signal` values.

## One subtask from start to finish

Use a stable part ID and check the inferred skill. Use the current `--level` for elevated acceptance. An active relay requires its owner's session. `choose` may probe a configured host but starts no work. `auto` may launch immediately within the approved policy. Never create a new part just to retry.

~~~sh
loomix --session OWNER models choose --role advisor --skill architecture --signal shared --part retry-contract
loomix --session OWNER models auto --role advisor --skill architecture --signal shared --part retry-contract
loomix --session ASSIGNED route resume
loomix --session ASSIGNED models brief
~~~

The last two commands belong to the assigned specialist. Verify the session, actual provider/model/effort, task and revision, then read only the relevant requirements and evidence locally. Do not delegate, edit or initiate external effects. The coordinator records the independent findings through the existing workflow. Planner and advisor sessions bind to E1. Product and technical sessions bind to a qualified run. Record the review **before** closing its session. The writer never becomes their own reviewer.

~~~sh
loomix models report
loomix --session OWNER models finish --operation KEY --actual-cents 0 --outcome accepted --confirmed
~~~

Replace zero with the verified charge. Use `reworked`, `rejected` or `stopped` as applicable, and record defects and retries. A lost reply keeps the reservation. Inspect the real host and [reconcile](orca.md) before closing an uncertain launch. If a crash preceded the relay entry, confirm no launch before recording a stopped zero-cost operation. A part that never ran can have up to five attempts under the same ID. Each retry requires a confirmed stop before launch and zero cost. A worker confirmed running has already used its attempt, even if later stopped at zero cost. Resolve all costs before archive.

On macOS, replacing a policy or returning to defaults under a volume ID retires the previous permission tied to the device number. Earlier charges remain in the ledger. If the volume ID becomes unavailable, restore access before using or replacing an active policy.

## Measure the benefit

When the existing quality and cost ranking ties, Loomix uses local outcomes only if every tied candidate has five or more comparable finished assessments. Among the last twenty per model, it prefers fewer runs with defects or rework, then fewer retries, then shorter median time from launch to settlement. Settlement can include human or queue delays. A missing sample keeps the deterministic tie order. This step cannot override the capability floor, vendor permissions, availability or budget.

Compare [matched model and effort trials](model-trials.md) by capability and risk. Track first-pass acceptance, missed defects, revisions, elapsed time, quota and total cost including reviews. After five comparable outcomes, up to twenty recent results can reduce a prior score by at most a quarter. They cannot expand permissions or raise its ceiling. `models calibrate --input FILE` recomputes a suggestion from a complete [benchmark](benchmark.md), including scope. Add `--routing` for routing cases. Inspect recovery separately. Fixtures do not establish real model quality and suggestions never rewrite a policy.

## Optional broker protocol

Loomix invokes the pinned executable with one argument `loomix-v1` without a shell. It sends one UTF-8 JSON object on stdin and expects one JSON object on stdout within 45 seconds, at most 64 KiB, with integer `protocol` 1. An `inventory` action must confirm booleans `restricted`, `hard_limit` and `idempotent` and list `models` with provider, agent, model, effort and billing. A `start` action includes those fields, `limit_cents` and a `request` packet with an operation ID, task, part, role, session, skill, risk, revision, requirement IDs and level. The broker must resolve scope through its own authorized local mapping, enforce an absolute ceiling and deduplicate by ID before any vendor call. Return `accepted` and `hard_limit` true, the exact `id` and selector fields and an equal or lower integer `limit_cents`. An invalid receipt leaves the operation uncertain. The broker is a trusted program running with the local user's rights. Verify its isolation and accounting independently.
