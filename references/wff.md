# Wear OS watch faces

Identify the actual target and its pinned WFF instructions. Read the current project profile before transferring a technique. Reconcile stale handoffs with current source, not a sibling's last release.

- Confirm supported format branches, API level and whether a companion is in scope. Never introduce a legacy branch or copy another project's identity for parity.
- Locate the source generator or editable asset first. Trace a changed value through generated XML, packaged resources and render. Regenerate only through the project's workflow. Avoid edits that disappear on rebuild.
- For a regression, compare one failing and one known-good state at the same size, time, locale and configuration. Separate active, ambient, low-light and customization states only where supported. Test an extreme date or label if fit matters.
- Distinguish schema validation, package inspection, emulator and physical-device results. Do not equate fewer nodes or a successful preview with lower runtime memory. For multiple variants, compare intended shared behavior and allow documented differences. For a shared store identity check the release ledger before allocating anything.

## Daily changes

Adapt the [example area map](../examples/lite-wff.json) to the actual variants and [review its commands](routing.md#local-iteration). For a label, check all required languages, placeholders and cross-variant parity. Run [native catalog comparison](localization.md#read-native-catalogs) with explicitly listed files. A scene change takes STANDARD or higher. Compare paired active and ambient renders at the same scale, locale, time and complication data. Require FULL for manifest, permissions, signing, build logic or companion changes.

Inspect the trusted wrapper and pinned dependencies before using `./gradlew --offline :app:tasks --all`. Select the actual variant, for example `./gradlew --offline :app:assembleDebug`, in an isolated checkout with approved cached dependencies. Check the XML and resource variants inside the built package. Missing SDKs, dependencies, emulator or device coverage remain explicit gaps.

The [local map](../examples/lite-wff.json) allows the documentation and parity scripts to import sibling modules. It ignores Python environment overrides and the user site, and suppresses bytecode files. Review the entire script directory for import shadowing before using it. Keep isolated mode for self-contained scripts.
