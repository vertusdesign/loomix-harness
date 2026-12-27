# Check an interface journey

Begin with one decision. In the [workshop](../examples/workshop/ui/index.html), a person can retry saving a draft after failure or leave without retrying. At each width verify both paths by keyboard. All data is synthetic. No actual writes or sends.

## Visual references

Use authorized examples to isolate one useful property and its boundary. Compare it to an existing component first. For example, keep the unchanged draft and place the failure explanation beside it. Use a theme duration if the message animates, interrupt safely and expose it immediately with reduced motion. Verify a single announcement, stable focus, keyboard access, a long translation and the actual retry count. Record provenance and rights with the decision. Avoid copying layouts, illustrations, prompts or code. For public discoverability add [snapshot review](presence.md). When the brief calls for a new visual language, route `art-direction`. For a website critique use `web-review` and tie each finding to an observable task.

## Limits

Fixture observations teach the schema and cannot qualify a release. Verify real devices, keyboard, accessibility, breakpoints, theme, interruption and recovery. Use safe substitutes for external effects. Distinguish design observations from conversion evidence. Keep untested branches open. See [accessibility](accessibility.md) and [system governance](design-system.md).

## Sources and scope

Adapted from [Denys Osadchyi](https://denys-make-design.dev/). [UX Auditor](https://github.com/denysosadchyi/ux-auditor) informs task-based findings. [Design Spec Framework](https://github.com/denysosadchyi/design-spec-framework) informs decisions and state coverage. [Yamleer](https://github.com/denysosadchyi/yamleer) informs composition rules. Loomix needs its own mapped JSON subset. [web-starter](https://github.com/denysosadchyi/web-starter) informs token reuse and breakpoint testing. See [sources](../SOURCES.md).

## Contract and evidence

Run `python -I -B -X utf8 scripts/loomix.py --root examples/workshop design` from a trusted distribution. Map the ui section of [design.json](../examples/workshop/design.json) into .loom/design.json. Use 2 to 16 distinct integer widths in CSS pixels for web or logical client units for native. Web needs at least one width up to 480 and one from 768. Include the narrowest supported state, both sides of breakpoints and return to wide.

1. In [catalog](../examples/workshop/ui/catalog.json) link tokens to primitives by role and token. Blocks constrain primitives. Templates constrain required slots and blocks. Review other consumers.
2. In [storyboard](../examples/workshop/ui/storyboard.json) give each screen an id, job, template and populated slots with block and controls. Map each control to primitive and expected accessible name. IDs start with a Latin letter and contain at most 64 letters, digits, dots, underscores or hyphens. Keep regular text within 240 characters.
3. Declare ordered Tab actions per state, e.g. `"error":[["retry","success"],["cancel","exit"]]`. Restore the state before each action. Allow self-transitions. Provide a route to exit from every state and a route to ready or success from error. Include ready. Justify omitted empty, loading, error or success. Describe external entry triggers separately.
4. In [observations](../examples/workshop/ui/observations.json) record exactly one sample for each screen, width and state. Use browser, native or fixture as source. Keep within 64 screens and 4096 samples. Compare actual roles, names, focus order, visibility, enabled states, bounds, overflow and outcomes. Verify persistence after reopen.

See the [example capture](../examples/capture_ui.py) and [probe](../scripts/probe.js). Inspect Playwright, browser, accessible snapshots and the approved offline page before capture. Never run a third-party page to collect evidence automatically. Adapt instrumentation for each product. Check semantics, clipping, overlap, text clarity and recovery manually as well. Record findings by role, task, step, screen, state, width, control, expectation, observation, impact, severity and reproduction steps.
