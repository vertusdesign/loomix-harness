# Trace design changes

When a team changes an accent color or removes a button property, start
with the last agreed catalog and the products using it. The `impact`
command follows their declared dependencies, compares four local exports
and lists where to test. It reads only explicit JSON inputs. It never
contacts a design tool or registry, runs an export, changes a project,
approves a migration or publishes a library.

## Try the Harbor example

Use a clean project copy containing [the manifest](../examples/impact.json),
[the guide contract](../examples/system.json) and
[a changed code export](../examples/impact-code.json). Run from that root
with the trusted `loomix` command described in the [README](../README.md).

~~~sh
loomix impact --input examples/impact.json --system examples/system.json --change blue-600 --check
loomix impact --input examples/impact.json --change save-draft --change save-primary
loomix impact --input examples/impact.json --snapshot code=examples/impact-code.json --check
~~~

The first command exits 0. The primitive feeds `light.accent` and then
`save-draft`. Two variants carry that change to the editor and review
screen. The history screen uses `revision-list`, which embeds `save-primary`.
This gives four checks across three screens because the editor ships in
two products. Search uses only the title field and stays outside the trace.
The second command demonstrates overlapping changes. The editor still
counts once for each product.

The third command intentionally exits 1. The new code export changes the
public arguments to `SaveDraft`. Look for `sources.code.changed` and
`impact.placements`. Confirm the contract with the library owner, then
review call sites, adapt the three screens or restore the previous API.
Refresh exports independently and rerun. Preserve the previous package
and migration instructions until consumers have been verified.

## Prepare local evidence

Only use authorized, de-identified exports. Normalize the agreed contract
and each observation independently to the format below. Use the same ID
for the same item in the design export, implementation, documentation
and published package. For example, map a Figma variable ID and its
alias to the same public roles used in code. Map component properties
and variant labels to a shared API vocabulary. Preserve exact signatures,
alias targets and dependencies. Keep export provenance and original
files with the owner.
Copying the authority into every observation would conceal real drift.

A project can embed observations under `snapshots` as in the example, or
keep that object empty and supply separate files. Each file contains the
same object as a single embedded snapshot, with `source`, `version`,
`revision` and `catalog`. Use one override per source.

~~~sh
loomix impact --input catalog.json --snapshot design=exports/design.json --snapshot code=exports/code.json --snapshot documentation=exports/docs.json --snapshot library=exports/published.json --check
~~~

An override replaces that observation for one invocation. If its file is
absent the result reports missing evidence, even with an embedded copy.
A mismatched source label fails validation. No path inside JSON triggers
another read. Use a stationary tree and the [guide path rules](design-system.md).
Each UTF-8 JSON file is limited to 1 MiB. Duplicate keys, links, hidden
paths, traversal, unexpected fields and malformed records fail validation.

### Manifest schema 1

- Set `schema` to integer 1. Set `version` to the release string and
  `revision` to a unique identifier for the exact candidate under review.
  Use a new identifier for any change to the contract or usage inventory.
  Both are trimmed, printable strings of at most 96 characters.
- Supply `catalog`, `snapshots` and, when available, `usage`. A catalog is
  an object keyed by unique IDs. Use one to 2,048 authority entries. IDs
  start with a lowercase ASCII letter and continue with lowercase letters,
  digits, dots or hyphens, with at most 64 characters in total.
- `snapshots` may contain `design`, `code`, `documentation` and `library`.
  Each observation describes the same scope as the authority. A supplied
  empty catalog means all expected entries are missing. Omit an unavailable
  source so the result reflects the gap in evidence.

| Catalog kind | Fields in addition to `kind` |
| --- | --- |
| `primitive` | `value` holds the exact normalized string, including units where needed. |
| `alias` | `target` names a primitive or another alias. |
| `component` | `api` holds a canonical signature. `uses` lists dependencies, including composed controls. Set `status` to `stable`, `trial` or `retiring`. |
| `variant` | Include the component fields and `of` for the owning component. The variant already depends on its owner. |

Use trimmed printable strings up to 256 characters for values and APIs.
`uses` contains zero to 64 distinct IDs. Order is immaterial. Mark
deprecated controls and variants as `retiring`, as in the guide. A retiring
component or variant may name a non-retiring `replacement` of the same
kind. This expresses a migration proposal and creates no dependency.
The authority must resolve every reference. Cycles fail even outside the
selected trace. Source exports can differ or omit entries. The comparison
lists the changed fields against the valid authority.

### Usage and the guide

In `usage`, supply the inventory `revision`, a `screens` object mapping
up to 512 screen IDs to one to 64 distinct component or variant IDs,
and up to 4,096 `placements`. Each placement gives a `screen` ID, a
`consumer` ID and the exact public `platform` name, up to 64 printable
characters. A placement is one screen in one consuming product on one
platform. Use separate screen IDs if their dependencies differ. Repeated
triples fail validation. Integrate shared wrappers through component
dependencies. Include a control even if it has no known adopters.

Optional `--system` validates the [guide](design-system.md) and compares
release version, the complete component ID set, component status and the
platform names of declared placements. Use token IDs such as
`light.accent`, `dark.ink`, `body`, `space` or `radius` for guide bindings.
The check resolves those tokens through any alias chain and compares
hex colors without regard to case and pixel bases as integer strings.
`tokens_checked` counts mapped values. Guide copy, behavior, rendered
screens and unbound tokens require separate review. The guide supplements
the four export observations.

## Read the report

- `sources` shows missing and extra IDs plus changed field names per
  source. `evidence` is `current` for matching release and revision,
  `stale` on mismatch, and `missing` for unavailable observations. Stale
  observations can still reveal differences. Labels alone cannot verify
  freshness or provenance.
- `impact.roots` defaults to all missing or changed catalog items across
  available observations and the optional guide. Repeat `--change ID` to
  focus the trace without narrowing comparison. Extra IDs and unknown
  platforms still flag drift. They have no known downstream graph.
- Follow `impact.screens` from a screen to one affected control, then
  `impact.via` back to a selected root marked `null`. Each node records
  one shortest route. `nodes` groups affected IDs by kind. `placement_count`
  totals the distinct checks in `placements`. Use `by_consumer` and
  `by_platform` to assign checks across teams.
  Actual effort depends on the change and the implementation.
- `adoption` counts distinct screens and placements per control, including
  indirect use. Missing screen inventory produces `null`. Treat counts
  as provisional for stale inventory or any `usage.unassigned` screens.
  Zero known uses alone cannot justify removing a component.
- `duplicates` groups identical primitive values, exact component signatures
  or identical variant signatures under one owner. Review intent and
  semantics before merging anything. `retiring` names proposed replacements
  or `null` where undecided. `migration` traces all retiring controls,
  independently of selected changes. Check compatibility, fallback and
  rollback with each consumer before retirement.

A successful analysis prints local JSON and exits 0 by default. With
`--check`, drift or incomplete evidence sets `attention` and exits 1.
An absent or stale source, a missing or stale inventory and unassigned
screens all leave the check incomplete. Duplicate candidates and retirement
work are advisory. Invalid inputs exit 2. Keep the report private until
reviewed. It contains IDs, platform names and relationships.

This command does not scan repositories or infer runtime adoption.
Retain [token and contrast checks](tokens.md), device tests, independent
review and the project's [acceptance requirements](acceptance.md).
