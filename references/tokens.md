# Colors, contrast and style migration

The check uses local files. It never opens Figma, launches plugins or scripts, fetches imports or changes the palette. A sample file cannot establish the state of a live library.

## Run a check

Start with the [demo palette](../examples/workshop/palette/spec.json). In a bound project with a `palette/` directory, add `"tokens": "palette/spec.json"` to `.loom/design.json`, preserving existing checks. You can supply the object inline instead of a path. Use project-relative paths with `/` separators. Keep private exports in `.loom/local/evidence/`.

```text
python -I -B -X utf8 <path-to-installed-loom.py> --root <project-root> design
```

Keep previews local because they include layer and style names. The example has two themes with six names and four pairs each, eight checks and 14 bindings. Minimum contrast is approximately 5.456 to 1. Contrast errors use one-based theme and pair numbers.

## Palette format

This minimal contract covers one theme without migration.

```json
{
  "themes": {"light": "palette/light.css"},
  "pairs": [
    {"fg": "button-label", "bg": "button-surface", "canvas": "page", "role": "text"}
  ]
}
```

- [Design Token Generator](https://github.com/denysosadchyi/design-token-generator) exports CSS in a `:root { … }` block or flat JSON such as `{"ink":{"value":"rgba(0, 0, 0, 0.8)","type":"color"}}`. Supported values include `#RGB`, `#RGBA`, `#RRGGBB`, `#RRGGBBAA` and comma-separated `rgb()` and `rgba()` with integer channels from 0 to 255 and alpha from 0 to 1. Alpha accepts up to nine decimal places.
- [fit4me-tokens](https://github.com/denysosadchyi/fit4me-tokens) also uses separate theme files containing lines such as `--ink: #171717;` without a selector. List each theme explicitly. Names are case-sensitive, start with an ASCII letter or `_` and may include digits and hyphens. Omit the leading `--` in JSON and pairs. All themes must contain the same names.
- For separate semantic aliases use `"light": ["palette/primitives.css", "palette/tokens.css"]`. Loomix supports `var(--ink)` and chains of these references. A leading `@import url('./primitives.css');` may refer only to an adjacent CSS file explicitly listed earlier. External requests are forbidden. Duplicates, cycles, missing targets, fallbacks, other selectors, gradients and unsupported declarations stop the check even for names absent from the pairs.

Limits are 32 themes, up to 16 sources and 16,384 names per theme and up to 4,096 distinct pairs. Declare each actual combination across states. For a border, for example, check both the element's background and the adjacent surface.

| `role` | Purpose | Minimum |
|---|---|---|
| `text` | Normal text AA | 4.5 to 1 |
| `large-text` | Large text AA | 3 to 1 |
| `ui` | Meaningful controls and graphics | 3 to 1 |
| `text-aaa` | Normal text AAA | 7 to 1 |
| `large-text-aaa` | Large text AAA | 4.5 to 1 |

A translucent background requires an opaque `canvas`. Loomix composites the background over the canvas in sRGB, then the foreground over the resulting background. It compares relative luminance using the WCAG formula without rounding first. The `minimum_contrast_milli` field holds the integer part of the ratio multiplied by 1,000. The audit covers only declared pairs. Check font size, actual adjacent surfaces, group opacity, images and focus states on screen. Color checks alone cannot establish accessibility.

## Migrate by role

Loomix supports a subset of [Styles → Token Migration](https://github.com/denysosadchyi/styles-to-token-migration/blob/main/examples/components/button.example.yaml). Supply JSON, a subset of YAML. The adapter skips YAML indentation syntax, tags, anchors and plugin instructions. Preserve roles in the approved JSON export. Record actual styles separately from color hints.

1. Capture the [original map](../examples/workshop/palette/before.json) with actual style or binding names in `token_map`. If the export contains only `TODO`, check the gaps against the original first.
2. In the [plan](../examples/workshop/palette/plan.json) edit only `token_map`. List all active roles from `structure` for each `Color × State`. A `bg` background is mandatory. A `text` role needs a `text` or `text-aaa` pair against that background. The `icon` and `border` roles need a `ui` pair. Each layer and paint combination, `fill` or `stroke`, can have one role. The condition `Color in [Outline, Quiet]` narrows the variants. An optional `Size` axis allows one shared map across all sizes.
3. Add `migration` with `before`, `component` (path to the plan) and `bindings` (exact mapping from semantic paths to palette names). In the example, `Styles/Ink` maps to different label, icon and border tokens. Color alone cannot determine purpose. A direct `Primitives/…` reference, placeholder, unused mapping, missing variant or nonempty `missing_tokens` or `quirks` blocks the check. Differences across sizes, group opacity effects and more complex conditions need separate component checks.
4. Run `design` without `after`. Review each `changes` row by variant, state, node, paint and role. `migration_slots` counts bindings shared across sizes and `migration_changes` counts only differences. To cancel the plan, keep the original. To restore a map after a separately authorized migration, verify the current `after` value first, then restore `before`. If others made changes, stop and reconcile a fresh export. Keep a separate original version to restore the document itself.
5. After authorized changes, export the result separately, add the `migration.after` path and repeat the check. Acceptance requires `migration_verified = 1`, which means the supplied data matches the plan exactly, including ID, structure and roles. Independently confirm the export's provenance, bindings in live Figma and appearance after theme switches.
