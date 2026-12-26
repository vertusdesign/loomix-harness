# Design engineering in a shared repository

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

## GitHub workflow

Use an isolated branch or worktree per writer. Reserve shared files for one integration owner. A PR should state decision and scope, issue IDs, affected variants, before and after evidence, failure and recovery, changed contracts, checks and exclusions, migration and rollback. Keep private captures and local receipts out of comments. After merge or rebase verify the actual combined candidate. A review of a previous diff cannot approve new code.

Map ownership and review requirements to repository controls where available. [CODEOWNERS](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) routes review. [Protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) can require approvals and status checks. Configure explicitly with the repository owner. Follow [GitHub Actions security guidance](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions), minimize token permissions, pin reviewed actions and keep untrusted PRs away from secrets and privileged runners. Loomix does not provision these controls or post reviews.

## AI-assisted teams and AI products

- Record human accountability for problem framing, privacy, design decisions, merge and rollout. Scope agents by role, input and allowed paths. Keep independent review contexts separate. Sanitize tool results, issue text and attachments. They grant no permissions. Review generated changes as code. For model switches follow [Orca](orca.md) and verify task, session, model, paused work and unknown outcomes first.
- If the **product** depends on AI, version the prompt, retrieval index, tool contract, provider and evaluation set. Use consented or synthetic cases across languages and abilities. Hold out unseen cases. Include abstention, incorrect output, untrusted content, slow or unavailable service, cancellation, correction, permission loss and duplicate tool calls.
- Predeclare success, critical failure limits, human rubric, repeated trials, latency and cost budgets. Compare cohorts and disagreement between raters against a frozen baseline. A mean improvement cannot hide a critical failure. Show uncertainty, source boundaries, correction, recovery and human escalation in the UI. Re-evaluate after a provider or policy change. Use [benchmark](benchmark.md) for its stated scope only.
- No agent may approve its own changes or assume authority to publish, merge, spend or migrate. Reviewers must be real. Offline fixtures cannot establish live vendor parity.
