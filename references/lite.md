# Local iteration

Start from a reviewed Git checkout with an approved [path map](routing.md#local-iteration). A clean PREVIEW is provisional. Recheck after editing. Never choose a new anchor to clear pending work. Use the installed CLI in an isolated checkout without secrets or live access.

1. Run `loomix route change --with-plan --read`. Check the base, affected paths, explanations, mapped commands and their dependencies. Review ignored build inputs separately. With a managed task, explicit risk, shared effects, unknown scope or a release use FULL. Keep specialist decisions and platform requirements.
2. For LITE or STANDARD run `loomix --session WRITER lite --run --trust DIFF` with the exact fingerprint from the preview. Fix the first failed check. Keep long builds under observation in the background. Recompute the preview after any change.
3. STANDARD needs a different reviewer. In their session inspect the exact changes and result, test a counterexample and record `loomix --session REVIEWER lite --approve RUN --trust DIFF --finding "Evidence and counterexample"`. A local name does not prove identity.
4. Confirm `loomix lite --gate`. Report the local result and any open native or visual checks. Continue through the project's required admission, integration and publication steps when requested. Local evidence cannot seal, release, approve a push or authorize external access.

## Repeated edits and worktrees

Use `loomix route debug --with-plan --read` for a bug fix. A commit alone keeps a matching local check. An edit, a different staged version or a new intermediate input can invalidate it. Check the version on disk before delivery. A successful local result for that version says nothing about the buildability of earlier commits.

In a fresh linked worktree at the exact same reviewed commit, run `loomix lite --anchor-from ABSOLUTE_SIBLING_PATH`. The sibling must be clean, have the same engine and map, and already be anchored there. Both must share Git metadata. The new checkout gets a fresh private record with no check or reviewer decision.

For an existing baseline and the same binding, use `loomix lite --advance` after managed verification in a clean checkout with no active task. This rechecks the seal for the actual plan before advancing. Where native acceptance, archived plans or upgrades use different evidence, retain the old comparison until a clean checkout of the reviewed version is available. Setup and a changed binding still require a trusted human or project process to identify the initial reviewed commit. A local checksum cannot certify that choice.
