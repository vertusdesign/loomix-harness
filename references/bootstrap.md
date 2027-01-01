# Connect a project

During adaptation, follow [the calibration procedure](efficiency.md) for trusted, expensive offline suites. Generate a draft when the inventory is known. Review before enabling it. Record a blocker and keep full checks when it is unsafe to observe a runner.

Read existing agent rules for timing as well as coverage. Separate iteration, required checkpoints and final admission. For an ambiguous “repeat after fixes”, check the native procedure and name what invalidates each result. Propose clearer triggers where necessary. Preserve stricter obligations. New primary bindings include [planning guidance](plan.md). Upgrades recognize earlier exact blocks without rewriting project rules.

During adaptation, inventory the slow native suites, prerequisites, desktop checks and shared integration branch. Apply the [admission upgrade checklist](admission.md) and [worker limits](resources.md). Keep the cold path until a project-specific dependency map is proven. On upgrade explain the early review step and preserve local obligations.

When starting or attaching, offer defaults or a short guided setup once. Use `loomix setup` to see the host. Continue with safe defaults unless the user opts into `loomix setup --guided`. Ask only for gaps and present related choices together. Preserve prior decisions on upgrades. The [model policy](models.md) is a separate opt-in for this user and repository.

Work at a confirmed root with a trusted Loomix Harness installation. Inspect before changing anything. Run `loomix inspect` using the [isolated Python command](agents.md). Read the listed rules, actual release targets, build scripts and product contract. Treat detected profiles as a lower bound. Identify the deliverable separately from generators, archived copies, demos, and companion apps. Follow nested rules in their actual scope. Do not infer an Apple target from Swift alone.

Keep existing `.loom` directories. For a project bound to Loom Lite 3.x, finish active tasks first. Preview `loomix upgrade`, verify that it preserves the project settings and rule files, then use `loomix upgrade --apply` and `loomix plan`. The original generated rules remain valid. Check any paths you configured outside those blocks against the new installation directory.

For an explicit onboarding request, use init with a goal, repeated --profile and a minimum --level as needed. Preserve the project's own acceptance process. For an empty project use custom until there is evidence. Add adapters in .loom/project.json for each obligation. Include the native gate where present. Map [independently shipped targets](targets.md) to their artifacts, builders, shared contracts and consumers. Review each test's purpose with the project owner before adopting the map. Check tools with doctor. Ask only for decisions that change the intended behavior and cannot be inferred.

On each task run plan and compare the affected input, persistent state, outbound effects and human recovery with the active obligations. Add capabilities such as delivery, migration, payments or destructive before working on them. If technology, modules or rule files appear or disappear, inspect adapt before --apply. Ordinary added and deleted files need no such step. Check newly introduced dependencies even when filenames stay the same. For a new trusted skill version inspect upgrade, back up project changes and use upgrade --apply. Rollback restores the previous lock only. Reopen with its matching installation. Never weaken local rules to remove a gap.

During `init`, Loomix checks declarations in top-level `tests/test*.py` files without importing them. Class methods with a base class can use the built-in [unittest adapter](test-adapters.md). Confirm that the runner discovers every expected case. Supply a compatible adapter for standalone functions or a mixed suite.

## Checkout boundaries

On Git checkouts Loomix respects repository ignore rules and `.git/info/exclude` for untracked inputs. Personal Git configuration is excluded. The full `plan` shows `omitted`, counting each omitted file or pruned directory once, excluding Git metadata and private `.loom/local`. Untracked Finder metadata and the local Claude settings file stay out of the candidate. A confirmed linked worktree from the same Git repository has its own scope. Preserve indexed inputs and root binding rules even if ignored. Keep `.loom/local` untracked.

Use a clean isolated checkout for qualification. A local property file, SDK cache or generated module can influence the build even if Git ignores it. Model significant inputs explicitly, including environment evidence. Never rely on an ignored private file as proof of reproducibility. Require a clean checkout in the [execution policy](execution.md) where needed.

The only accepted instruction symlink is a direct relative `CLAUDE.md` to the regular root `AGENTS.md`. Its destination and contents participate in the candidate. Never use the alias as a release artifact or isolated adapter input. Owned macOS task trees can be retired with the system `com.apple.provenance` marker. Other extended attributes, unique contents and uncertain ownership still protect the tree.
