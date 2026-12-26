# Import Yamleer screens

Review the composition of declarative screens before implementation and after component library changes. The adapter reads the [Yamleer design/screens structure](https://github.com/denysosadchyi/yamleer/tree/36c0ff289db0992ba3d5607d97464804254d86f7/design/screens) as JSON. It never runs repository code or follows links. Add [UI checks](product-design.md) to measure the implemented interface's behavior.

## Input files

If you already have a JSON export, skip to the catalog. For YAML use a separate interpreter with a verified PyYAML installation. The main Loomix process uses only the standard library. Run this command from the skill root with the path to a verified local file.

~~~sh
python -I -B scripts/yamleer.py design/screens/draft.yaml
~~~

The command writes UTF-8 JSON to stdout, including all original text. Save the result in the appropriate local file, review it before use and keep private content out of Git. Repeat for each screen. You can also convert structured style data. Its corresponding adapter checks the schema.

The converter handles parser events without constructing YAML objects. It accepts one UTF-8 document, string keys, lists, mappings, multiline values, JSON decimal numbers, lowercase `true`, `false` and `null`, and empty values or `~` for missing data. The key `on` remains a string. Quote numeric names and values whose exact spelling matters. Tags, directives, anchors, aliases, merges and duplicate keys are forbidden. Limits are 1 MiB each for input and output, 40 levels and 50,000 YAML nodes. Screen semantics require a separate check.

## Catalog and manifest

Reconcile the catalog with the library descriptions before import. Each slot in `templates` lists allowed blocks. In `blocks`, specify nested `slots` and `fields` for particular primitives as needed. List the primitives themselves in `primitives`. Here is an example for `yamleer/catalog.json`.

~~~json
{
  "templates": {"sheet": {"main": ["panel"]}},
  "blocks": {
    "panel": {"slots": {"body": ["entry"]}},
    "entry": {"fields": {"control": ["action"]}}
  },
  "primitives": ["action"]
}
~~~

The `yamleer/draft.json` example includes a single block, a nested list of blocks and a link to a neighboring screen.

~~~json
{
  "template": "sheet",
  "slots": {"main": {
    "block": "panel",
    "slots": {"body": [{
      "block": "entry",
      "href": "/screens/saved.html",
      "control": {"primitive": "action", "label": "View saved items"}
    }]}
  }}
}
~~~

The `yamleer/saved.json` example shows an empty slot in a visible block.

~~~json
{"template": "sheet", "slots": {"main": [{"block": "panel", "slots": {"body": []}}]}}
~~~

Add a `yamleer` section to `.loom/design.json`. Standalone previews can also use `design.json` in the project root.

~~~json
{
  "yamleer": {
    "catalog": "yamleer/catalog.json",
    "screens": {"draft": "yamleer/draft.json", "saved": "yamleer/saved.json"}
  }
}
~~~

IDs start with an ASCII letter and contain at most 64 ASCII letters, digits, hyphens or underscores. Each `href` must take the form `/screens/ID.html` and refer to an existing `screens` key. For a single screen variant, keep every destination screen in the same manifest. Self-links are allowed. Arbitrary URLs and unknown nested objects block import.

## Verify the result

Run `loomix design` from the project root. The example should yield two screens, three blocks, one primitive and one link. Inspect `main[0].body[0]` and its `control` field in the `storyboard` index. The index contains only technical IDs, structure and destinations. Keep confidential names out of IDs.

Each import supports up to 64 screens, 4,096 blocks, 8,192 primitives and 20 levels of nested slots. The adapter checks allowed contents and placement in existing slots. Project tools remain responsible for required slots, template-specific element counts, ordinary attribute values, the full Yamleer schema and rendering. Also check navigation accessibility and the actual outcome of the action.
