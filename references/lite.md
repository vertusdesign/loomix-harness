# Local iteration

Start from a reviewed Git checkout with an approved [path map](routing.md#local-iteration). A clean PREVIEW is provisional. Recheck after editing. Never choose a new anchor to clear pending work. Use the installed CLI in an isolated checkout without secrets or live access.

1. Run `loomix route change --with-plan --read`. Check the base, affected paths, explanations, mapped commands and their dependencies. Review ignored build inputs separately. With a managed task, explicit risk, shared effects, unknown scope or a release use FULL. Keep specialist decisions and platform requirements.
2. For LITE or STANDARD run `loomix --session WRITER lite --run --trust DIFF` with the exact fingerprint from the preview. Fix the first failed check. Its output stays hidden because it can hold private data. Add `--show-output` to read it on this screen. Loomix does not store it. A check from the managed `checks` list names the command that shows its output instead. Keep long builds under observation in the background. Recompute the preview after any change.
3. STANDARD needs a different reviewer. In their session inspect the exact changes and result, test a counterexample and record `loomix --session REVIEWER lite --approve RUN --trust DIFF --finding "Evidence and counterexample"`. A local name does not prove identity.
4. Confirm `loomix lite --gate`. Report the local result and any open native or visual checks. Continue through the project's required admission, integration and publication steps when requested. Local evidence cannot seal, release, approve a push or authorize external access.

## Check inputs and effects

Declare material [check inputs](check-inputs.md) for each command. The fingerprint includes the selected runners and environment. Loomix rechecks the checkout, engine and inputs after each resource wait and before recording success. If [worker shutdown](workers.md) remains pending, resolve it before retrying or cleaning up.

Review file writes, moving items to the trash, screen capture, uploads and opening external apps explicitly. Recognized changes such as `trashItem` calls require FULL even on a mapped view. Keep sensitive code in protected areas. Text matching cannot prove safety.

For example, consider a file that calls `copyItem` over three lines. Editing only a nearby label can use STANDARD if the same uninterrupted block contains the entire call in both versions. Changing its destination requires FULL. The block includes a target that starts above the call, as in `File(` on one line and `).delete()` four lines below, a value or command that follows on the next lines, and a block passed to the call, as in `file.outputStream().use { ... }` or `with open(path, "w")`. A function passed by name, as in `pool.submit(shutil.rmtree, folder)`, includes the call around it. An import, `@Environment(\.openURL)` or a comment covers its own lines. In a sensitive file, moving `/*`, a triple quote or `#if` can switch other code on or off, so an unmatched one in the edit requires FULL. A shell command in a document includes its continued lines and pipes. An expression over 40 lines stays uncertain. A closing parenthesis in a regular expression, nested template or ambiguous comment cannot establish the end of a call. This rule applies from the first line. Sensitive files with line breaks other than LF or CRLF require FULL because languages disagree on where a comment ends.

A preview names the first ignored input that could change the checks. Use the following rules.

- **Local state needs nothing.** Loomix skips the `.DS_Store` files that Finder writes, `*.log` files, an ignored `.claude/launch.json` with preview servers, a `__pycache__` folder containing only bytecode without corresponding local Python sources, and Xcode window layout, scheme order and breakpoints under `xcuserdata`. A path inside a mapped area always counts as input, with one exception. Finder adds `.DS_Store` to any folder somebody opens, so a file with Finder's own header is skipped there too. A build that copies a whole folder can carry it along. Any other content under this name stays visible.
- **A disposable folder can be accepted.** After review list its exact path in `lite.ignored`, for example `node_modules/**`, `.venv/**`, `Pods/**`, `.vscode/**` or `App.xcodeproj/xcuserdata/**`. Accept `node_modules`, `Pods` or `.venv` only if a tracked lock file fixes their content. Personal Xcode schemes stay visible until you accept their folder.
- **Python bytecode next to its source can be accepted.** Python may run a cached copy instead of a changed module if size and time match. Delete the folder and run Python with `-B`, or list its exact path after review, for example `scripts/__pycache__/**`. This also works inside a mapped area. The folder may hold only `.pyc` files.
- **A private file that the build reads can be measured.** Declare it as a [check input](check-inputs.md) for every check in the map, for example a `.env` file with nonsecret build options only. Keep credentials out of these inputs. Its content then becomes part of each result. An edit needs a new run. `lite.ignored` refuses such files.

In other editor folders, only unmapped `.idea/workspace.xml`, `.kotlin/sessions/*.salive` and `.swiftpm/xcode/package.xcworkspace/xcuserdata/*.xcuserdatad/UserInterfaceState.xcuserstate` are treated as disposable files. Unexpected siblings such as Gradle settings, schemes, mirrors or `Package.resolved` require FULL. A project whose checks run only from the command line can list `.idea/**`, `.kotlin/**` or `.swiftpm/xcode/**` under `lite.ignored` after review. Package mirrors and registries in `.swiftpm/configuration` stay visible. Keep the shortcut off if any excluded file affects the build.

Before enabling these three folder patterns, save the reviewed project configuration. RC6 rejects the broader patterns. To roll back, restore a compatible `.loom/project.json` alongside the matching installation and lock in an isolated checkout. Check the plan and renew admission. Restoring the lock alone does not restore the configuration.

An accessibility, visual or proofreading guide can accompany a mapped UI edit. So can `loop-check`, `agent-patterns` and `media-check` with any mapped edit, for example `loomix route debug loop-check` when a fix stalls. Run the requested observations separately. An explicit risk, a release or a stronger project requirement still controls the route. Review file deletion, writes, uploads and clipboard operations even in a view. A directory of translations or user documentation may also contain programs or build manifests. Keep those out of simple text maps.

## Deletions, pictures, tests and sensitive names

These edits need a separate reviewer instead of FULL. The reviewer opens the listed files and tries a counterexample.

- **Deleting or renaming a mapped file.** Its earlier versions are still inspected. Links, executable files, test files, protected paths and a rename that only changes the letter case require FULL.
- **Another picture under a mapped path.** PNG, JPEG, GIF and WebP count only if the content matches the suffix. Somebody has to look at the result.
- **A new or longer test in a `tests` or `test` folder.** Name the folder in an area, for example `Tests/ScreenTests/**`. A wide pattern such as `**` does not open it. An existing test file may gain whole new tests, helpers, imports, snapshot entries, lines in a table of cases, assertions and local values under new names. Any other edit of it requires FULL, for example a changed assertion, a skip or a line that could switch a test off. Edits in other folders, such as `AppTests` or `__tests__`, follow the tier of their area. Choose `standard` there if a second person should read them.
- **An ordinary screen with a sensitive name,** such as `LoginView.swift`. List its exact path in `lite.areas` after checking that the file holds no such logic. A pattern is not enough. A sensitive operation in the edited lines still requires FULL.

## Repeated edits and worktrees

The size estimate compares consecutive versions, so changing one line five times does not count an unchanged block five times. Staged reversals and earlier changes still count.

Use `loomix route debug --with-plan --read` for a bug fix. Committing the checked files unchanged keeps a matching result. A different staged version or intermediate input can invalidate it. Loomix checks every transition in up to 256 linear commits, including reverted edits. An ordinary merge commit is accepted if it only brings in a branch whose files it leaves unchanged. All commits of that branch are still inspected. A merge that combines two different sides or a longer history requires FULL. Commands run on the current files only. Earlier commits may still fail to build.

In a fresh linked worktree at the exact same reviewed commit, run `loomix lite --anchor-from ABSOLUTE_SIBLING_PATH`. The sibling must be clean, have the same engine and map, and already be anchored there. Both must share Git metadata. The new checkout gets a fresh private record with no check or reviewer decision. A baseline belongs to one folder. On macOS Loomix recognizes the disk by its volume ID, so a restart or a reconnected disk keeps the baseline. A copied or renamed folder needs its own.

When a change was accepted elsewhere, for example in a merged pull request, start from the integrated version. Run `git fetch`, switch to the updated main branch in a clean checkout and run `loomix lite --anchor COMMIT` with its full HEAD ID. Loomix accepts it only if the fetched remote main branch already contains this commit. The answer names that branch as `integrated`. An unpublished commit or one on another branch is still pending work.

### Which main branch counts

- A configured `delivery` or `execution` branch takes the place of main.
- Otherwise it is the default branch of the remote, or `main` or `master`. If the remote is another working folder on this computer, only `main` or `master` counts.
- If one remote is named `upstream`, only that one counts. In a fork your own copy proves nothing. Fetch `upstream` first.
- If the default branch has another name and is not known here, run `git remote set-head origin --auto` or set `delivery`.
- With other remotes the main branch of each one must contain the commit. Update or remove a copy that stays behind.

### After managed verification

For an existing baseline and the same binding, use `loomix lite --advance` after managed verification in a clean checkout with no active task. This rechecks the seal for the actual plan before advancing. After a sealed task is archived, the archive record for the same checkout, files, engine, configuration and measured check inputs can stand in for that seal. Keep the same branch. The original sealed run, checkout policy, native reports and delivery ticket are checked again. Native reports and delivery queues retain their exact revision binding. A later review, rerun or reopening invalidates the archive shortcut. Where native acceptance or upgrades use different evidence, retain the old comparison until a clean checkout of the reviewed version is available. Setup and a changed binding still require a trusted human or project process to identify the initial reviewed commit. A local checksum cannot certify that choice.
