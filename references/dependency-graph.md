# Build a reviewed dependency graph

Use a graph when a trusted native runner can identify every required group and bound its effects. Start with a [shadow comparison](incremental.md). Keep the existing native full run if the adapter cannot demonstrate isolation or account for its complete inventory.

## Explain one group

The [synthetic graph](../examples/dependencies.json) contains a deployment check, a message check, a mutation and a mandatory fresh bundle check. From the distribution root, inspect the first comparison with no approved map or baseline.

~~~text
loomix incremental --input examples/dependencies.json --explain telegram
~~~

Inspect the unchanged example against itself. This pin applies only to that fixture.

~~~text
loomix incremental --input examples/dependencies.json --previous examples/dependencies.json --pin 94ba74796e37dcf57695e51f8fc67a91f5a6014230fdda050f30a67331a5ed97 --explain telegram
~~~

Change the `format` input digest in a copy. Use the copy for `--input` and keep the original as `--previous`. Expect `telegram -> message-test -> transmit -> format`. The detector for `mutation-range` also uses the formatter. An approved change to the isolated plugin permission alone reaches `deploy` and `bundle`. The message group can then retain its computation only if the native controller has an eligible proof.

`full` applies to every group, including when `--explain` filters the output. Inspect `changed` for direct differences, `indirect` for consumers and each unit's `closure` for all current inputs. The comparison follows both graphs to account for removed edges. Empty `reasons` and `unknown` mean no graph objection. The CLI checks neither native evidence nor reviewer authority. A pin printed by a candidate cannot approve that candidate.

## Collect the graph independently

The installed [dependency_graph.py](../scripts/dependency_graph.py) accepts a JSON object with `schema` equal to 1, `nodes` and `units` keyed by stable IDs. Use `fingerprint(graph)` to compute the map digest during independent review. Store the approved value outside the candidate, distinct from the object cache. Scope it to the controller, tool versions, policy and reviewed isolation boundaries. Use `analyze(current, previous, pin)` to inspect the graph portion of a plan.

- Derive `nodes` from the exact isolated composition. Each node has `kind`, a lowercase SHA-256 `digest` and `depends`, a list of directly consumed node IDs. Bind executable mode, location, encoding and relevant metadata with the bytes where meaningful. Use canonical, deterministic serialization. Never include secrets or private input excerpts.
- Add any independently derived `static` edges. Keep `observed` accesses and evidence from earlier executions in `history`, including conditional branches, fixture setup, teardown, subprocesses and inherited state. Each is an optional list of node IDs. The pin covers declared and static edges. Observations expand the closure. An observation beyond the direct reviewed edges forces its consumers to run until the discrepancy has been addressed.
- Use `unknown` on a node or group for unresolved effects confined to those consumers. Put unbounded uncertainty under `graph.unknown`. Each field takes a list of short reason strings. If monitoring fails, record the loss there. Empty traces cannot establish independence. Check input collection, isolation and monitor health separately. Old uncertainty also affects the next comparison.
- Independently discover ordered test IDs and groups. Keep the native inventory separate. A unit declares `kind` (`check` or `mutation`), nonempty ordered `tests`, `depends`, `fresh` and `isolated`. Set `isolated` only after verifying the worker can access no undeclared mutable inputs or shared effects. Every reusable unit must reach its test contents through declared or static edges. Preserve setup, fixtures, runner and cleanup. When ordering matters, bind the order and use one group for the inseparable sequence.
- The reviewed map includes unit definitions and ordered case lists. Use distinct case IDs within each group. Keep opaque integration, packaging, promotion and required fresh controls outside reusable work. Set `fresh` on checks that must execute on each new attempt.
- For a mutation add `mutation` with five explicit node IDs. `condition` identifies the original predicate or anchor, `target` the affected code, `operator` the exact mutation mechanism, `detector` the detecting test, and `invariant` the property it protects. The last three reference nodes of kind `operator`, `test` and `invariant` respectively. All five become dependencies. Keep one mutation per unit, include every detector, confirm the baseline passes, verify that the mutation applied, and distinguish detection from errors, timeouts and surviving mutants.

Use only these kinds. Assign each source to its actual consumers. A shared input with unknown or project-wide effects belongs to `shared`.

| Kinds | Evidence to bind |
| --- | --- |
| `file`, `module`, `function`, `class`, `interface` | Exact code, public surface, initialization and importer dependencies. Include the enclosing file unless a reviewed extractor accounts for all other bytes. |
| `test`, `mutation`, `operator`, `invariant`, `discovery` | Test bodies and helpers, anchors, mutation engine, properties and ordered collection. |
| `config`, `library`, `tool`, `environment`, `shared` | Configuration, transitive lockfiles, runtime image, binary and dependency versions, flags and other relevant environment settings. |
| `schema`, `migration`, `state`, `requirement`, `contract`, `policy` | Data shapes, transformations, state models, requirements and applicable rules. |
| `document`, `resource`, `template`, `translation`, `build`, `package` | Document roles, resolved assets and locales, generator inputs, production manifests and packaging. |
| `directory`, `absence` | Ordered listing and resolution roots, relevant file metadata, explicit missing versus present state at each lookup. Keep the node ID even when the path disappears. |

`python_edges(source, modules)` returns static import IDs and warnings from a Python syntax tree without executing it. Map absolute module names to independently collected nodes. It visits conditional imports and flags common dynamic access, child processes and implicit reads. Aliases, decorated calls, native libraries and arbitrary computed names can evade syntax checks. Always supplement this helper with reviewed declarations and a constrained runtime. For unsupported languages or unresolved effects, retain the corresponding native checks.

Use `path_input(root, name, kind)` on an immutable isolated snapshot with an absolute canonical root and a project-relative name. The default `file` hashes regular file content, name and mode. `absence` also accepts a missing leaf under an existing directory, and records content if that file appears. `directory` binds the immediate entry names and modes in observed order. Supply separate nodes for consumed child bytes, nested listings, timestamps or platform metadata. Keep a stable representative for each optional path and lookup root. The helper rejects unsafe paths and links. It cannot replace an isolation boundary, snapshot or the runner's own discovery inventory.

## Separate document roles

Each `document` requires a normalized relative `path` and a reviewed `role`. Use `editorial` for wording, `user` for user instructions, `operations` for procedures, `deployment` for a scoped permission, `requirement` for behavior, `architecture` for interfaces, `security` for security rules, `admission` for acceptance policy and `executable` for commands or examples. Use `unclassified` on ambiguity. Bind every affected consumer, including link validation, command tests, delivery, packaging and live authorization checks. Classification grants no authority to act.

Ordinary changes to `AGENTS.md`, admission, security and unclassified rules require the full path. A project can separately adopt a machine-readable boolean in a governed document. Only after independent review, use `deployment(path, text)` on the complete UTF-8 text with original line endings. It accepts exactly one standalone, case-sensitive line of this form.

~~~text
<!-- loomix-deployment scope=catalog.plugin.install allowed=false -->
~~~

The helper returns `<path>#permission` for the exact scoped marker and `<path>#rules` for the rest of the file. Pin the scope, semantics, extraction process, document role and both consumer lists. Only the boolean may vary locally. The scope must resolve to a pre-approved operation and destination. A changed scope, another changed byte or an ambiguous marker requires full review and fresh checks. This is a test input example. Never infer authorization from it, prose similarity or a model's interpretation. Preserve ordinary project policies and verify the live authority separately.

## When the graph cannot narrow work

Changing the pinned map, policy, a global helper, tool, mutation operator or discovery requires a full comparison. Unmapped changes, unknown scope, absent prior evidence or an unverified pin also force full work. Add project-specific `full_on` entries using a kind or `document:ROLE`. Bind recovery, global migrations and other systemic operations as required by the project. A malformed map, duplicate case, absent referenced node or excessive expansion raises an error. Fall back to the independent full runner. Never silently drop groups.

The native controller must recheck the exact combined version, complete input inventory, trusted origins, coverage and current acceptance conditions. Follow [admission](admission.md) and [integration](combine.md) for fresh approvals and the final reservation. A change in Git identity alone does not change a group key.
