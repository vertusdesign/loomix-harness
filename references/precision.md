# Verify a small change at the level of individual tests

See [request time and verification](efficiency.md) for combined routing, same-context reuse, dependency calibration, control failures and queue metrics.

Suppose a single foreground color changes in a file that also calculates column widths. A test for the new foreground must run. A test for an unrelated title formatter in the same file can keep its previous result if its inputs and environment are unchanged. The render check always runs.

Use this extension when an established suite is too coarse. It works with [admission](admission.md), [early feedback](preflight.md), [native evidence](acceptance.md) and [worker limits](resources.md). The framework itself requires no new dependency.

## Start with a small experiment

Run `python -I -B tests/benchmark46.py` from the extracted distribution. The script copies the [glyph example](../tutorial/precision/card.py) to a temporary directory. It simulates reviewers only inside that disposable test. It warms the cache, alternates two approved colors and measures four differential and four cold qualifications. Each trial checks a real 5 × 7 RGB image and all three obligations, then verifies its own seal. The median includes qualification overhead. Startup often dominates this small fixture.

For an existing application, measure a real edit in an isolated export. Start with its exact normal test inventory. Record the original run, inputs, pass counts, failures, peak worker limit and elapsed time. Collect coverage per test, including setup, teardown, shared fixtures and subprocesses. Trace every consumer of the named value, including exports and generated views. An import alone cannot establish which value was read. Absence from a trace cannot prove independence. Review static consumers and failure paths as well.

Before activation, run the same candidate with and without selection. Inject a wrong color, a contrast failure, a shifted boundary, a missing case and an unrelated logic edit. Verify which checks catch each defect. Match outcomes, scope and resources across repeated runs. Inspect the slowest group separately from the total workflow. A 30–120 second feedback goal for a small edit is a planning aid. A time limit never excuses missing evidence.

### What a measurement means

In a private, offline Python report renderer on Windows, the old batch contained 182 tests in ten modules. A foreground edit selected 22 consumer tests. Over three paired runs the median elapsed time was 55.61 seconds for that original batch and 13.54 seconds for the selection including 14 independent image comparisons. The two paths alternated execution order. The comparison included the original test runner and the new selection and image work. Queue waits, first-time mapping, the rest of the project and release gates are outside that measurement. Different workloads can have much smaller savings.

## How the agent chooses a route

1. Inspect the real diff, the [design-system impact](impact.md), native rules and the test map. Use `loomix preflight` for cheap feedback and `loomix admit plan` for the projected full obligation set. A precision suite is deferred during early diagnostics. Configure at least one cheap early adapter if using preflight.
2. Inspect `targets`, `change_types`, `cases` (fresh IDs per suite), `kept` (counts), `costs` and `reason`. A fresh suite can contain retained cases. A suite's final pass count covers the union. For a retained test, `execution.proofs` carries the original run ID and its current input key.
3. Use the [normal freeze, qualification and review process](admission.md). Full release checks, TWO_PASS checkpoints, native reports, models, current requirement checks, render guards and protected checks keep their existing requirements. An unrecognized presentation change loses the short path. A missing guard blocks admission.
4. Stop at a verified result. Keep improvement ideas separate. Record measured waits, fresh checks, retained evidence and any discrepancy with a cold control. A regression discovered later requires `admit reopen --cause evidence --reason "..."`, a corrected map, fresh reviews and a new control.

## Declare a contract

The [complete example](../tutorial/precision/policy.json) is a policy for the sample project. Merge reviewed fields into your project configuration. Preserve existing obligations, stronger adapters and project-specific instructions. An upgrade alone does not infer dependencies or rewrite a project's scheduler.

Under `admission`, keep the [isolated areas and units](admission.md). Add `precision` with these fields.

| Field | Meaning |
| --- | --- |
| `targets` | Stable IDs naming a file, literal, value category and a mandatory render adapter |
| `suites` | Isolated unit ID → complete case inventory → list of consumed target IDs |
| `views` | Fresh guard ID → exact view IDs to check on every qualification |
| `costs` | Adapter ID → estimated `seconds` and a specific `why` for every heavy check, render guard and check covering mutation |
| `boundaries` | Optional exact paths classified as `behavior`, `algorithm` or `contract`. A change to any of them demands fresh coverage |
| `full_after` and `max_hours` | Positive integer limits. The next qualification runs cold when either limit is reached |

Use a separate exact ID for each test, regardless of its position in a source file. A list such as `["ink", "face"]` means that either change requires that test. An empty list is an explicit, reviewed declaration of independence from all mapped literals. Record `["*"]` for a case that may invoke an untraced child or has other uncertain inputs. That case runs on each new qualification. If a dependency cannot be assigned to a bounded set of cases, leave the whole suite outside precision until its boundary is understood. Shared setup, imported state, parameterization and generated variants all count.

The automated checks bind every ordinary input, transitive area, test file, adapter, active policy, engine, environment and executable mode. The per-case key replaces only declared, unrelated literal values with a fingerprint of the unchanged structure. It retains the values of every target that case consumes. Candidate changes outside those spans invalidate the short path for that file. A test relying on file bytes, import side effects, source line numbers or dynamic dispatch needs a wildcard or full coverage.

### Supported targets

- Use `source: binding` for an exact assignment to a named Python variable in a named top-level function or module scope. A tuple assignment can declare multiple independent colors.
- Use `source: parameter` for an exact positional or keyword-only Python default. Set `function` to the unique undecorated top-level function and `binding` to its parameter name. Method bodies, decorators, generated values and ambiguous statements require a broader route.
- Use `source: token` for a named member of a flat JSON object and set `function` to the empty string. The planner preserves the other members, their spelling and order. Nested or complex data needs its own reviewed adapter.
- Use `kind: color` for a six-digit opaque foreground and declare `against` and `role` from the [contrast rules](tokens.md). Unreadable colors or insufficient contrast block qualification. A project that uses multiple backgrounds, gradients, alpha or states must verify each effective combination in its guard.
- Use `kind: geometry` for dimensions and `kind: typography` for a font family or size. Neither is interchangeable with a color edit. Test reflow, wrapping, clipping, long translations, accessibility settings, scaling, export and device-specific layout as applicable.

The source match is structural. It cannot establish that a variable named `ink` is used only for paint. Validate that property and the consumer map during independent review. Keep data, permissions and recovery outside the presentation map.

## Test adapter protocol

For a standard-library Python suite, use `["{python}", "-I", "-B", "-S", "{loom}/scripts/adapter.py", "cases"]`. List every input including matching files in `tests/`. Loomix discovers the complete inventory, checks declarations, preserves discovery order and module/class fixtures, and runs the selected methods. Use a dedicated adapter for custom test suites, third-party runners, device harnesses or additional SDKs. Never bypass a project's offline guard.

For a project-owned isolated adapter follow the existing unit invocation contract. It receives a JSON packet with `id` and a sorted `cases` list. Return the complete sorted `inventory` from independent discovery and one success row per requested ID in request order.

~~~json
{
  "inventory": ["card.foreground", "card.width"],
  "results": [{"id": "card.foreground", "status": "pass"}]
}
~~~

Missing tests, extra or repeated IDs, skips, expected failures and aggregate-only responses cannot pass. A failure invalidates the affected suite before retry. Ordinary adapters keep the existing counts protocol.

### Render guard

A named guard runs outside the reuse map. Its input contains `id` and the configured `views`. Return the standard counts and a `renders` object. Each view has `actual` and `expected` SHA-256 digests of the dimensions and decoded RGB bytes. The [sample guard](../tutorial/precision/render.py) builds the expected glyph from an independent mask and the declared approved ink. The framework checks every pair and binds it to the run. Trust still depends on the reviewed adapter and approved references.

For a real font color, render the same fixture before and after the edit. Recolor only the approved text in the original renderer or use a reviewed coverage mask, including antialiased edges. Compare the resulting expected pixels to the actual render. Check the palette and all affected sizes, themes, locales, empty states and pages. Test a stale approved color and a one-pixel shift. Never use the candidate's output as its own reference.

## Periodic and native regression

A first run, expired baseline, explicit reset, unknown change, protected input or release requires broad checks. Use `loomix qualify --trust HASH --reason regression` on a newly reviewed candidate for a forced cold control. The cycle advances on completed qualifications, including the initial cold pass. Retaining a test does not renew the original full-run time. Checks run on an invocation. There is no background scheduler. An existing CI schedule can submit a candidate for the same controlled process.

Cost estimates do not extend adapter timeouts. A check or model can set `timeout_seconds` to an integer from 1 to 3600. The default is 300. Split longer work into reviewed checks or keep it in the native runner with its own receipt.

Keep mandatory mutations fresh. Review the purpose, likely failure and measured cost of each expensive stage. An optional exploratory campaign can run in a separate periodic job only when local policy permits. A declared mandatory stage can never be silently postponed.

For a native gate, use the same selection rules within the native runner. The pure helpers `examine`, `changed`, `affected`, `check_results` and `pixels` live in [precision.py](../scripts/precision.py). Call them only after confirming the baseline, policy, environment, inventory and all other inputs. A missing comparison means full selection. The helpers alone grant no admission. Produce fresh signed-off native evidence and retain the ordinary review, packaging and destination checks. Existing opaque native reports cannot be split from outside their runner.
