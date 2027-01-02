# Acceptance

Start with [whether acceptance applies](plan.md#does-this-work-need-acceptance). Use this procedure only for a concrete effect or an applicable requirement. A simple edit can end with no tests, reviews, task or receipt. Explain the failure each proposed check can detect and how the result changes the decision.

See [delivery](delivery.md) for feedback budgets, branch queues and retry rules.

Identify the deliverable first. For an independently shipped component use its [target contract](targets.md) where available. Record the dependency or policy behind each blocker, including checks added in wrappers. Keep package results separate from full integration and classify an unavailable environment separately from a product failure.

Classify the consequences first. A text edit may change an amount, permission or delivery target. Freeze the expected effect and counterexample from the contract. For a defect reproduce on the old revision, then fix and retain that case. Evaluate the inverse case, a neighboring record, concurrent changes, time boundaries, user cancellation, and reopening. For strict work involve an independent test designer before implementation. Keep their evidence separate.

For stateful logic record all states, external triggers, terminal outcomes and invariants. Compare each generated trace with observed states from a fresh real implementation. Check unmodeled database and file writes separately. For irreversible effects simulate loss before and after acknowledgment and restart using the same journal. Count actual operations at a fake recipient. Resolve uncertainty by observation before retry. Test the available user action and its persisted effect. Deliberately perturb critical branches in disposable copies. A broken environment or timeout is not a detected mutation.

Follow the [admission sequence](admission.md) before qualification. Collect all required independent pre-reviews, resolve objections and check runtime readiness before starting expensive native work. Determine [final applicability](admission.md#choose-final-checks-by-impact) on the combined change. Inspect the exact plan, commands and executable dependencies in an isolated copy without credentials or live access. Trust only the reviewed candidate. Keep project-native acceptance mandatory. Never substitute a generic green check for a platform/device test. After qualification obtain a separate reviewer for strict, critical and release. Give the reviewer the contract, scope and revision. Ask for a new counterexample. Only the reviewer records acceptance. If unavailable, leave the gate pending. Requalify the stable candidate after grouping corrections. Seal and verify the exact candidate, then use release solely to validate named artifacts. Report evidence, remaining gaps, simulations, skipped work and live limits separately.

Use [focused diagnostics](preflight.md#during-editing) for early checks and review. When a correction is needed, first collect related failures and stabilize the combined change. Renew required reviews and qualification on that candidate. Keep the complete native and final gates on the frozen candidate.

## Check validity

Before trusting a runner, review [test adapters](test-adapters.md), declare [execution inputs](check-inputs.md) and confirm how the project stops its workers. Require stable identities and a complete inventory for selective checks. Recheck after a toolchain change. A timeout or interruption requires confirmed [worker shutdown](workers.md) before cleanup or retry. Keep pending work and evidence private.
