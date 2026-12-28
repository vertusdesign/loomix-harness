# Compare semantic tokens with the rendered interface

For a token or component change, compare the approved design with the actual consuming view. A passing [palette](tokens.md) can still leave a label unreadable on hover. Test the affected component and its consumers at their real sizes. Use the project's supported themes, variants, interaction states, densities and platforms. Keep preference and style suggestions separate from accessibility findings.

## Try it offline

Open the [UI lab](../examples/ui-lab.html) from the extracted package with its sibling scripts folder. Change the state and theme. A low-contrast fault should report both token drift and a contrast failure. A gradient requires manual inspection. This demo has no upload step. Or use the [four-case fixture](../examples/render-audit.json).

~~~sh
loomix render-audit --input examples/render-audit.json --system examples/system.json
loomix render-audit --input examples/render-audit.json --plan
~~~

## Collect the right evidence

1. Freeze a separate expectation for each component, state, theme and viewport. Include focus, hover, pressed, disabled, validation and loading states where applicable. Record the source token and its alias chain with [impact](impact.md). Use opaque IDs, keep originals private and record the renderer, fonts, scale and build in the local evidence ledger.
2. Capture an actual instance. On an isolated trusted browser fixture, mark the measured control with data-component, data-state and data-theme. Supply the [read-only probe](../scripts/ui_probe.js) to the test harness and call `loomixObserve(element)` after fonts and layout settle. It reports viewport width in CSS pixels. A browser without checkVisibility leaves visibility unconfirmed. Check overlays, disabled states and visibility separately. Computed values are useful only for a confirmed flat pair. They do not prove what each pixel displays. For native controls use platform inspection and record normalized sRGB samples.
3. Inspect the worst adjacent colors for gradients, images, translucent layers, overlays and text over video. Include the underlying background, before anti-aliasing, in a representative capture. When reliable samples are unavailable, set method to unknown. Do not average a passing and a failing area. Audit the final states and follow [accessibility](accessibility.md) for exceptions and non-color cues. The command evaluates supplied pairs only.
4. Record the view, state, size, token, expected and observed result, method, reproduction steps and correction. Verify the repaired state and a neighboring unaffected one. Treat a deliberate token exception as a design-system decision. Never change an expectation just to pass.

## Data contract

Use the fixture's exact JSON structure, up to 1 MiB. The revision identifies the product snapshot. Renderer and layout identify the measured environment and non-color inputs. Colors hold semantic sRGB values grouped by theme. Cases are the expected inventory, one to 256, independent of observations. Use short lower-case IDs. Each case specifies foreground and background token names and one of `text`, `large-text`, `text-aaa`, `large-text-aaa` or `ui`. The optional system file checks the component and expected token values against a validated [guide](design-system.md).

Observations use case IDs and repeat the component, state, theme and width. Record visibility, font size in CSS pixels, numeric weight for text, measured foreground and one to 64 opaque backgrounds. Methods are computed, pixels, native and unknown. For unknown colors use null foreground and an empty background list. Large text needs 24 CSS pixels or 14 points at bold weight. Ratios use the [WCAG text](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) and [non-text](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) thresholds before rounding.

## Limit repeated capture

For a proven color-only diff add `--plan --baseline previous.json --token-only`. Supply a complete prior packet. Confirm all consumers, including inherited styles, generated themes and state changes, before using this option. Use distinct renderer or layout IDs after any relevant change. Unknown scope, a missing prior sample, changed keys, map drift or a different renderer keeps the broad plan. A narrowed plan names future captures only. It never manufactures observations, reuses an approval or waives native tests. Supply every required observation for an actual audit.

Exit 0 means a plan or no open issues in supplied cases. Exit 1 identifies gaps or failures. Exit 2 indicates invalid inputs or an inconsistent system. No result certifies accessibility or completeness of a caller's map.
