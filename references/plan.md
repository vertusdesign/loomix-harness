# Starting or planning work

## Does this work need acceptance?

First decide whether this outcome needs acceptance. Name the effect on behavior, a consumer, an obligation or a delivery decision. If none applies, finish directly. Zero tests, mutations and reviews are valid. Before each check identify what might fail and which decision a result would change. Drop duplicates and steps without a reason.

Decide before starting a managed task, choosing FULL or asking for a review. Revisit the answer on the actual combined change. A direct answer or a wording fix may need no command, record or checklist. A project level constrains a real admission. It cannot create one by itself.

For example, removing a repeated paragraph from a recovery guide may only require reading the remaining paragraph in context. If the two versions disagree about a build, compare the surviving claim with the approved pin. A change to the actual pin affects loading and recovery. Test that the matching kit loads and a mismatched kit is rejected. Add UI tests only if the effect reaches the UI.

Trace each proposed test, mutation and review to a failure it can detect. A group may share a reason only if it applies to every member. Ask what would happen if the check were omitted. Remove any check whose result could not affect the decision. Challenge defaults, previous runs, file labels and broad wrapper commands. Honor applicable explicit obligations. Investigate unknown consumers before choosing a scope. Record the specific remaining exposure if it forces a full run.

### Optional intake advice

No command is required to make this decision. In a trusted Git worktree, `loomix need --base COMMIT --guide docs/help.md` compares the worktree with an exact reviewed commit. Supply only guides already known to be inert. Confirm there are no excluded inputs, active managed obligations, generated consumers, changed instructions or delivery requirements. Git can omit ignored files. A textual comparison cannot establish meaning. A sentence with a number or a negation must stay as it is. Otherwise the change is returned for inspection. Use `--trigger "Changed recovery contract"` to identify a binding reason, or `loomix need --advice` for a read-only question.

The result is advisory. `required: false` means no acceptance for the stated scope. An unknown result calls for inspection. A true result starts reasoning about checks. None authorizes transfer, changes existing evidence or permits bypassing a project gate. Use the native decision where available. If no checks apply, stop here.

## Plan applicable work

Distinguish outcome, acceptance evidence and constraints from a proposed implementation. Identify what the user actually delegated. For a related project, verify the current root and project rules, identify reusable method and list only the decisions that must be made afresh. Do not import a previous project's state, identifiers or history.

When choosing between a direct check, staged work, isolated comparisons or bounded iteration, use [agent-patterns](patterns.md#choose-a-workflow). Check context freshness, resource limits and independent verification first.

Plan by outcome. For a simple fix, one sentence can cover the observable result, the fastest way to disprove the fix and the final checks due. Use the existing task record where required. Avoid a new checklist for each edit.

## Challenge the plan

Before each proposed action, check the exact rule, its authority, scope and trigger. What risk does it cover? What would the result change now? Separate a mandatory checkpoint from a default, an example or your own assumption. Drop self-imposed steps that add no evidence. Choose a cheaper equivalent when the rule leaves the method open. Keep explicit requirements, safety boundaries and independent decisions. If a rule really requires wasteful work, explain the cost and propose a narrow change to its owner. Keep working within the current rule.

1. Find the assumption most likely to waste the next long run. Reproduce the defect and gather related failure cases up front. Invite required independent challenges early. Check formatting, inputs, environment and affected consumers while fixes are cheap.
2. When testing will inform a decision, choose a short repeatable example or group. Check the failing case during edits and run the group after related fixes. Inspect `feedback` in the plan and preview [preflight](preflight.md). Use `preflight --focused --trust HASH` for a reviewed, narrow selection or a smaller approved native probe. FULL sets the acceptance depth. It does not schedule a full run after each edit.
3. When the group passes, look for a counterexample outside it. Resolve findings, documentation and integration on the combined change. Check [final applicability](admission.md#choose-final-checks-by-impact) against the accepted base, dependencies and risks. Account for relevant mutation detectors. Name the reason before starting a full suite. Freeze after required pre-reviews. Aim for one complete qualification of the stable candidate, plus any explicit checkpoints. Complete independent final review and delivery as required.
4. If a defect escapes, ask why the group missed it. Reopen frozen work before editing. Add the failing case and its neighbors, fix together and renew affected evidence on the corrected candidate. For unchanged inputs, inspect the job and receipts first. Resume valid work. Repeat only for a named failure, changed input, missing evidence or required control. Reconsider the approach before repeating a costly cycle.

When blocked, try a materially different authorized route if worthwhile. Stop at a real permission boundary or a missing non-inferable decision. Avoid extra plans when direct work is feasible.

## Reassess the boundary

Inspect [components](components.md) on setup, a change of stack or ownership, or evidence of missed or excessive work. Follow each changed input outward. Trace wrappers down to the tests and mutations they actually launch. If the plan joins peers only through an unchanged input, split it. Resolve remaining uncertainty with the operator using a concrete choice and a reasoned recommendation.
