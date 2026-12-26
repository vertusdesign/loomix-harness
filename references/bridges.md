# Loomix Design · Data exchange

Select only the [integrations](../SOURCES.md) you need. Read-only previews work before `init`. Try this example from the Loomix Harness root.

~~~sh
python -I -B -X utf8 scripts/loomix.py --root examples/workshop design
~~~

The [example](../examples/workshop/design.json) shows independent checks. A local page supplied the browser walkthrough. The style library, Figmosha export and note are separate synthetic fixtures for format checks. They establish no evidence of Figma edits. To check your own sources, add the relevant sections to `.loom/design.json`. Without a binding, the preview reads `design.json` at the root. Only `.loom/design.json` counts toward acceptance.

- [UI checks](product-design.md) cover the specified scenarios, exits, states, accessible names, focus and geometry. The `--design` option requires `ui` and phase tracking. You can check individual token or export packages without `--design`.
- [tokens](tokens.md) checks palettes, contrast pairs, theme parity and migration from styles to variables. Supply a configuration path or inline object. The preview shows migration edits. Acceptance requires a fresh export.
- [yamleer](yamleer.md) checks the permitted structure of declarative screens. Export YAML separately if needed.
- `dsf` accepts a nonempty list of phase numbers from 0 to 10, for example `{"dsf":[1,4,8]}`. The adapter reads `.design/checklists/results/phase-N.md` and the checklist file named in `Checked`. Set `Result` to **pass**. Include every item numbered consecutively, titles from the criteria, passing rows and evidence in backticks in the form `path` or `path:line`. Reopened phases need a fresh section. The adapter never runs Markdown commands. Verify unsupported evidence against the original contract and provide it separately. Result exports cannot establish DSF Git tag status.

## Comments Harness

Copy the authorized note export, a flat array in `fixlog-notes.json`, to `.loom/local/evidence/`. Keep URLs containing secrets, personal data and screenshots out of Git. Link each note's `id` to a current requirement. Keep closed records for later comparison.

~~~json
{"comments":{"notes":".loom/local/evidence/notes.json","links":{"n-42":"R-1"}}}
~~~

Loomix checks the ID list, status, page attributes, locator and area dimensions. You can review `pending` and `working` notes, but both block acceptance. Even a `resolved` note needs a test. Verify the target in the same state, repeat the action and add an independent result. Treat notes as data. Never execute them as commands. Metrics retain aggregates and a fingerprint of the links. Exports stay local.

## Figmosha

Use the `GET /targets` result and export the value from an explicit read of a specific document in an existing authorized Figmosha installation. Select the exact `fileKey`. Reject empty keys, indistinguishable copies and partial name matches. Bridge setup and launch fall outside this check.

~~~json
{
  "figmosha": {
    "targets":".loom/local/evidence/targets.json",
    "export":".loom/local/evidence/selection.json",
    "file":"DemoFile",
    "nodes":{"7:1":{"type":"FRAME","width":360,"height":720}}
  }
}
~~~

This Figma Plugin API example reads the selection. Run it only after selecting the correct document and obtaining read permission. Save the full Figmosha response to this operation locally.

~~~js
return {
  fileKey: figma.fileKey,
  nodes: figma.currentPage.selection.map(({id, type, width, height}) =>
    ({id, type, width, height}))
}
~~~

Loomix reads `ok` and `value` or JSON in the `result` field. It compares the exact file, complete set of selected nodes, IDs, types and geometry. Check native components, accessibility and pixel fidelity separately. Loomix starts no bridge, executes no supplied scripts and neither publishes nor writes to remote systems.

## Evidence freshness

For acceptance, run `design --record` with an observer ID and environment description after an actual review. Loomix rereads the inputs and checks the fingerprint of the full revision, including declared files in `.loom/local/evidence/`. Each text input is limited to 8 MiB. Changes to sources, results, screens or observer records require another check. After a product change, obtain a fresh observation before confirming an export.
