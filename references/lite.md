# Local iteration

Start from a reviewed Git checkout with an approved [path map](routing.md#local-iteration). A clean PREVIEW is provisional. Recheck after editing. Never choose a new anchor to clear pending work. Use the installed CLI in an isolated checkout without secrets or live access.

1. Run `loomix route change --with-plan --read`. Check the base, affected paths, explanations, mapped commands and their dependencies. Review ignored build inputs separately. With a managed task, explicit risk, shared effects, unknown scope or a release use FULL. Keep specialist decisions and platform requirements.
2. For LITE or STANDARD run `loomix --session WRITER lite --run --trust DIFF` with the exact fingerprint from the preview. Fix the first failed check. Keep long builds under observation in the background. Recompute the preview after any change.
3. STANDARD needs a different reviewer. In their session inspect the exact changes and result, test a counterexample and record `loomix --session REVIEWER lite --approve RUN --trust DIFF --finding "Evidence and counterexample"`. A local name does not prove identity.
4. Confirm `loomix lite --gate`. Report the local result and any open native or visual checks. Continue through the project's required admission, integration and publication steps when requested. Local evidence cannot seal, release, approve a push or authorize external access.
