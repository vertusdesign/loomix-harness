# Maintain a design system

Start with one decision a person must make. For a draft editor, that might
be whether it is safe to leave after a save. Find the existing control,
its owner, the words it uses and its behavior on each supported platform.
Inspect a successful save, a rejected save and a lost response. Each needs
a clear next action. Keep private screenshots, findings and receipts out
of any portable guide.

## Audit before extending

For affected states compare [rendered colors](render-audit.md) with the semantic contract. Use [ui-stress](ui-stress.md) for layouts that depend on content or response time.

Inventory the running interfaces, native components, design files,
tokens, docs and tests. Group comparable tasks such as create, select,
filter, confirm, cancel and resume. Sample each platform and locale.
Record the evidence and choose one owner for each contract. A screenshot
can establish visual drift. It cannot demonstrate persistence or recovery.

| Layer | Canonical decision | How to detect drift |
| --- | --- | --- |
| Principles | Intended audience, product values, access needs and boundaries | Walk a first-time and a frequent task. Include a failed outcome. |
| Foundations | Color, type, spacing, grid, elevation, iconography, motion and density | Compare source tokens, semantic aliases, themes and platform exports. Reject missing roles or circular dependencies. |
| Components | Purpose, anatomy, slots, variants, content limits, keyboard, accessible semantics, events and state transitions | Compare design variants, public API, real rendered controls, error handling and tests. |
| Patterns | Entry, progress, outcome, escape, return and handoff across components | Replay the same task on another surface. Explain intentional differences. |
| Templates | Required and optional regions, hierarchy, responsive rules, reading order and focus | Exercise empty, loading, mixed results, denied, stale, offline and success states with actual data shapes. |
| Voice | Names, tone, unit and date formatting, instructions, labels, warnings, local equivalents | Compare equivalent messages across states and locales. Preserve the actual consequence. |
| Delivery | Version, owner, consumers, status, migrations and retirement | Rebuild documentation, compare with the package, retest dependents and prove rollback. |

Separate semantic intent from platform rendering. Keep design variables
and code exports traceable to a chosen authority. If both are editable,
define a reconciliation owner and flag conflicts. Never silently
round-trip edits. Keep one source for each value. Review [tokens](tokens.md)
and [team ownership](teams.md) for integration work.

## Write a reusable pattern

Start with a decision and a short title. Name a surface after its subject
and a button after its effect. Reuse a familiar local term for the same
concept. Prefer “Save draft” over “OK” when a confirmation commits data.
Put the primary fact first, its status and time next, and optional detail
where it can be expanded. Align units and precision in comparisons.
Separate absence of data, a measured zero and an unavailable result.
When an action fails, explain what happened, what was retained and which
action is safe now. Keep a calm, direct voice and avoid blame.

For each template list the intended audience, starting state, completion
condition, components, data dependencies, reading order, alternatives
and situations to avoid. Include an annotated correct example, a concrete
failure and the repair. Show narrow and wide arrangements, text expansion,
right-to-left order, error placement and keyboard return. A watch may
show status and continue on the paired phone. A desktop editor can offer
side-by-side comparison. Preserve the decision and the meaning of a save
on both. Document connectivity loss between devices and how to resume.

Classify gaps as missing, inconsistent, inaccessible, obsolete or
unverified. Prioritize blocked tasks, irreversible mistakes and widely
shared controls. Track each exception with a rationale, scope, owner
and review date. Ship a minimal coherent slice across design, code,
documentation and tests before expanding the catalog.

## Build the reference site

[Harbor](../examples/system.json) is a fictional editorial system. With
`loom` set up as in the [README](../README.md), run these commands from
a clean example copy containing that JSON. Choose an unused output name.

~~~sh
loomix system --input examples/system.json
loomix system --input examples/system.json --output index.html
loomix system --input examples/system.json --output index.html --check
~~~

The first command validates and renders in memory. The second creates one
UTF-8 HTML file with inline styles, local fragment links and native controls.
The third compares every byte with a fresh render. All three report the
expected HTML SHA-256, design version, component count and number of
contrast checks. An error returns a nonzero exit code. No command contacts
a service, opens a browser, records acceptance or deploys the site.

Open the file offline in a modern browser. Switch themes with the keyboard,
inspect the swatches and expand the CSS. Follow a pattern to its components.
Use **Save draft** to open the example result, dismiss it with Escape and
check focus. Clear the title to see the correction. Compare the two notices
and expand the HTML for each component. The button uses the native
[HTML popover](https://html.spec.whatwg.org/multipage/popover.html).
The examples simulate interface states without saving a draft.

For a domain or a subdirectory, the same bytes work as `index.html` with
a static host that serves HTML as UTF-8. No bundle, base URL, external
fonts or scripts are needed. The document permits only its exact inline
stylesheet by hash. Host policies or automatic rewriting may change the
result. Review every visible value for disclosure, obtain separate approval
before publication and verify any authorized delivery against the local
artifact. Keep unreviewed output outside a served directory.

- Use a stationary project tree and forward slashes. Paths are relative
  to the project root and end in `.json` or `.html`. Each segment starts
  with an ASCII letter, digit, underscore or hyphen. Interior dots are
  allowed. Hidden paths, traversal, device names, links and special files
  are rejected. Use at most 32 segments of 127 characters each and 1,024
  characters overall.
- The parent directory must exist. Creation is exclusive. If interrupted,
  inspect the existing file with `--check`. Build into a fresh filename
  and review differences before a deliberate replacement. Retain the
  previous approved artifact for rollback.
- Put a checked-in guide and its manifest in the change scope. Review
  new paths with the project owner. Run `--check` alongside the existing
  project gates for the same candidate. An exact match says only that
  the artifact reproduces from these inputs and this generator.

## Publish guides for different roles

Use the same JSON for a standalone HTML file and a linked site. In an isolated copy choose a new folder under an existing parent.

~~~sh
loomix system --input examples/system.json --site harbor
loomix system --input examples/system.json --site harbor --check
~~~

Open `harbor/index.html`. Follow the role links to choose a control, implement an accessible component, compare every state label or plan a migration. The four paths are `design.html`, `code.html`, `content.html` and `owners.html`. Each selects relevant sections and provides a role-specific index. Links stay relative under a domain subpath or offline. The original `--output` mode remains a portable single file.

The build writes the overview last and never replaces a directory. After interruption, inspect the partial files and rebuild in a new folder. Check compares the exact five filenames and bytes. Review the rendered pages and [trace affected consumers](impact.md) before publishing. Hosting and access controls stay with the project owner.

## Define the contract

Copy the [example JSON](../examples/system.json) into the target project.
Schema 1 accepts UTF-8 up to 1 MiB. All fields are required. Unexpected
fields and duplicate keys fail. Lists hold 1 to 64 entries. Text is plain,
printable (no-break spaces included) and trimmed, with up to 640 characters per value. Treat public
copy as content. HTML, CSS, scripts and links embedded in text stay literal.
The guide itself is in English.

| Section | What to record |
| --- | --- |
| Identity | `schema` as integer 1, `name`, `purpose`, `owner` and the current `version`. |
| `tokens` | Both `light` and `dark` palettes using the ten semantic roles in the example. Use opaque six-digit hex colors. Specify integer pixel bases for `body` (16–20, rendered in rem), `space` (4–12) and `radius` (0–24). |
| `components` | A unique `id` with a lower-case ASCII letter first, then lower-case letters, digits or hyphens, up to 48 characters. Add a unique `name`, `kind`, adoption `status`, `use`, `avoid`, `access` and `states`. |
| `patterns` | A unique `name`, entry condition in `when`, ordered `steps`, `recovery` and distinct existing component IDs in `components`. |
| `writing` | A `naming` rule, preferred copy in `do`, a counterexample in `avoid` and instructions for `localization`. |
| `platforms` | A unique `name`, the behavior to `adapt` and how to `verify` it on the device. |
| Review | List concrete checks in `qa`. Describe the contribution and approval process in `governance`. |
| `releases` | Record `version`, `date` in YYYY-MM-DD format, `change` and `migration`. Put the current release first. Versions have three numeric parts of up to nine digits each and decrease strictly. Dates may repeat. |

The three built-in sample kinds have fixed states. A `button` uses
`ready`, `busy` and `done`. A `field` uses `label`, `filled` and `error`.
A `notice` uses `success` and `error`. For a native view, custom control or
a workflow template, use `reference` with 1 to 64 entries in `states`. Map
each unique label (up to 80 characters) to a description of the visible
state, next action and result. It renders documentation only. Use the
product's component catalog and state tests for actual controls. Never
substitute executable markup for data.

The generator reuses the [token checker](tokens.md) for both palettes.
It checks normal text roles against canvas and surface, the action label
against both action colors and the outline against both backgrounds.
The floors are 4.5 to 1 for text and 3 to 1 for boundaries. The checks
cover these named pairs only. Keep full product token, design and
[interaction checks](product-design.md), including native observations.

## Evolve the system

1. Record the task and failing example. Distinguish observed problems
   from hypotheses. Inventory reusable patterns and affected screens.
   Explain why a proposed addition improves on the closest existing one.
   The [GOV.UK contribution criteria](https://design-system.service.gov.uk/community/contribution-criteria/)
   give practical checks for usefulness and reuse.
2. Define the role before choosing a color. Map primitives to semantic
   roles and then to component states. Name controls by the outcome.
   Test empty, busy, success, error, cancellation and uncertain outcomes,
   including keyboard order, announcements, focus return and reopening.
3. Record platform differences explicitly. On the web, check reflow at
   320 CSS pixels and visible focus against [WCAG 2.2](https://www.w3.org/TR/WCAG22/).
   On Apple platforms test [larger text and VoiceOver](https://developer.apple.com/design/human-interface-guidelines/accessibility).
   Check [Android touch targets](https://developer.android.com/guide/topics/ui/accessibility/apps)
   and [Windows keyboard navigation](https://learn.microsoft.com/en-us/windows/apps/design/accessibility/keyboard-accessibility).
   Keep native units and input conventions. For other surfaces add the
   actual device, input method, environmental limits and test procedure.
4. Check long translations, mixed-direction user content and mirrored
   layouts using [W3C direction guidance](https://www.w3.org/International/questions/qa-html-dir).
   Review narrow and wide views, light to dark and back, zoom, forced
   colors and reduced motion. Compare rendered components with their
   documented states. Record unresolved checks separately.
5. Mark a proposal `trial` until the owner reviews evidence from intended
   workflows. For `stable` adoption, align implementation, tests, copy,
   design files and the guide in one change. For `retiring` components,
   document the replacement, affected consumers, removal window and
   rollback. Verify consumers before removal.
6. Preserve release history. Increment the major version for incompatible
   contracts, minor for compatible capabilities and patch for corrections.
   Keep the version for identical rebuilds. Explain the visible change,
   affected surfaces and migration even when no code update is needed.
   Rebuild and verify the portable file before independent review.
