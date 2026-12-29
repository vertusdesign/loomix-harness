# Local iteration

Start from a reviewed Git checkout with an approved [path map](routing.md#local-iteration). A clean PREVIEW is provisional. Recheck after editing. Never choose a new anchor to clear pending work. Use the installed CLI in an isolated checkout without secrets or live access.

1. Run `loomix route change --with-plan --read`. Check the base, affected paths, explanations, mapped commands and their dependencies. Review ignored build inputs separately. With a managed task, explicit risk, shared effects, unknown scope or a release use FULL. Keep specialist decisions and platform requirements.
2. For LITE or STANDARD run `loomix --session WRITER lite --run --trust DIFF` with the exact fingerprint from the preview. Fix the first failed check. Keep long builds under observation in the background. Recompute the preview after any change.
3. STANDARD needs a different reviewer. In their session inspect the exact changes and result, test a counterexample and record `loomix --session REVIEWER lite --approve RUN --trust DIFF --finding "Evidence and counterexample"`. A local name does not prove identity.
4. Confirm `loomix lite --gate`. Report the local result and any open native or visual checks. Continue through the project's required admission, integration and publication steps when requested. Local evidence cannot seal, release, approve a push or authorize external access.

## Check inputs and effects

Declare material [check inputs](check-inputs.md) for each command. The fingerprint includes the selected runners and environment. Loomix rechecks the checkout, engine and inputs after each resource wait and before recording success. If [worker shutdown](workers.md) remains pending, resolve it before retrying or cleaning up.

Review file writes, moving items to the trash, screen capture, uploads and opening external apps explicitly. Recognized changes such as `trashItem` calls require FULL even on a mapped view. Keep sensitive code in protected areas. Text matching cannot prove safety.

For example, consider a file that calls `copyItem` over three lines. Editing only a nearby label can use STANDARD if the same uninterrupted block contains the entire call in both versions. Changing its destination requires FULL. A closing parenthesis in a regular expression, nested template or ambiguous comment cannot establish the end of a call. This rule applies from the first line. Sensitive files with line breaks other than LF or CRLF require FULL because languages disagree on where a comment ends.

For ignored IDE state, only unmapped `.idea/workspace.xml`, `.kotlin/sessions/*.salive` and `.swiftpm/xcode/package.xcworkspace/xcuserdata/*.xcuserdatad/UserInterfaceState.xcuserstate` are treated as disposable files. Unexpected siblings such as Gradle settings, schemes, mirrors or `Package.resolved` require FULL. A project whose checks run only from the command line can list `.idea/**`, `.kotlin/**` or `.swiftpm/xcode/**` under `lite.ignored` after review. Package mirrors and registries in `.swiftpm/configuration` stay visible. Keep the shortcut off if any excluded file affects the build.

Before enabling these three folder patterns, save the reviewed project configuration. RC6 rejects the broader patterns. To roll back, restore a compatible `.loom/project.json` alongside the matching installation and lock in an isolated checkout. Check the plan and renew admission. Restoring the lock alone does not restore the configuration.

An accessibility, visual or proofreading guide can accompany a mapped UI edit. Run the requested observations separately. An explicit risk, a release or a stronger project requirement still controls the route. Review file deletion, writes, uploads and clipboard operations even in a view. A directory of translations or user documentation may also contain programs or build manifests. Keep those out of simple text maps.

## Repeated edits and worktrees

The size estimate compares consecutive versions, so changing one line five times does not count an unchanged block five times. Staged reversals and earlier changes still count.

Use `loomix route debug --with-plan --read` for a bug fix. Committing the checked files unchanged keeps a matching result. A different staged version or intermediate input can invalidate it. Loomix checks every transition in up to 32 linear commits, including reverted edits. Merges, longer histories and intermediate deletions require FULL. Commands run on the current files only. Earlier commits may still fail to build.

In a fresh linked worktree at the exact same reviewed commit, run `loomix lite --anchor-from ABSOLUTE_SIBLING_PATH`. The sibling must be clean, have the same engine and map, and already be anchored there. Both must share Git metadata. The new checkout gets a fresh private record with no check or reviewer decision.

For an existing baseline and the same binding, use `loomix lite --advance` after managed verification in a clean checkout with no active task. This rechecks the seal for the actual plan before advancing. Where native acceptance, archived plans or upgrades use different evidence, retain the old comparison until a clean checkout of the reviewed version is available. Setup and a changed binding still require a trusted human or project process to identify the initial reviewed commit. A local checksum cannot certify that choice.
