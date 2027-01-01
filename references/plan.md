# Starting or planning work

Distinguish outcome, acceptance evidence and constraints from a proposed implementation. Identify what the user actually delegated. For a related project, verify the current root and project rules, identify reusable method and list only the decisions that must be made afresh. Do not import a previous project's state, identifiers or history.

When choosing between a direct check, staged work, isolated comparisons or bounded iteration, use [agent-patterns](patterns.md#choose-a-workflow). Check context freshness, resource limits and independent verification first.

Plan by outcome. For a simple fix, one sentence can cover the observable result, the fastest way to disprove the fix and the final checks due. Use the existing task record where required. Avoid a new checklist for each edit.

## Challenge the plan

Before costly work, check the exact rule, its authority, scope and trigger. What risk does it cover? What would the result change now? Separate a mandatory checkpoint from a default, an example or your own assumption. Drop self-imposed steps that add no evidence. Choose a cheaper equivalent when the rule leaves the method open. Keep explicit requirements, safety boundaries and independent decisions. If a rule really requires wasteful work, explain the cost and propose a narrow change to its owner. Keep working within the current rule.

1. Find the assumption most likely to waste the next long run. Reproduce the defect and gather related failure cases up front. Invite required independent challenges early. Check formatting, inputs, environment and affected consumers while fixes are cheap.
2. Make one short repeatable test group. Check the failing case during edits and run the group after related fixes. Inspect `feedback` in the plan and preview [preflight](preflight.md). Use `preflight --focused --trust HASH` for a reviewed, narrow selection or a smaller approved native probe. FULL sets the acceptance depth. It does not schedule a full run after each edit.
3. When the group passes, look for a counterexample outside it. Resolve findings, documentation and integration on the combined change. Check [final applicability](admission.md#choose-final-checks-by-impact) against the accepted base, dependencies and risks. Account for relevant mutation detectors. Name the reason before starting a full suite. Freeze after required pre-reviews. Aim for one complete qualification of the stable candidate, plus any explicit checkpoints. Complete independent final review and delivery as required.
4. If a defect escapes, ask why the group missed it. Reopen frozen work before editing. Add the failing case and its neighbors, fix together and renew affected evidence on the corrected candidate. For unchanged inputs, inspect the job and receipts first. Resume valid work. Repeat only for a named failure, changed input, missing evidence or required control. Reconsider the approach before repeating a costly cycle.

When blocked, try a materially different authorized route if worthwhile. Stop at a real permission boundary or a missing non-inferable decision. Avoid extra plans when direct work is feasible.
