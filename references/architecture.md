# Architecture decisions and regression checks

Start with the people affected, the actions they take and the rules that
must hold when a dependency fails. Draw the boundary around each owner of
state. Name the callers, ports, storage and external services. Agree on
what must remain possible during cancellation, rollback and migration.
Choose a design against those constraints before implementing it.

For example, a shop can keep pricing and cart rules together. A browser
screen and a SQLite adapter can depend on those rules. The pricing module
has no reason to open a database or import the screen. Put that decision
into reviewable rules and test the failure paths separately. A static
import check can detect a new connection from pricing to storage. A
native test still needs to demonstrate what the shopper sees if storage
fails after checkout.

## Try the offline example

Use a clean copy containing [the decision](../examples/architecture.json)
and [the browser example](../examples/capture_ui.py). Run the installed
CLI with that copy as the project root.

~~~sh
loomix architecture --input examples/architecture.json
~~~

The decision compares two ways to check keyboard recovery. The example
driver imports six external packages, including Playwright inside a
function. Loomix reads the Python source without importing it, running a
browser, installing dependencies or writing a report file. In a
disposable copy, adding `import socket` produces an `external` finding.
Removing the Playwright import produces `missing-edge` even if another
package can perform the same job.

## Record the decision

Use a UTF-8 JSON file with exactly five fields. Set `schema` to integer
1. Copy the shape of `decision` from the example and write the rationale
for the project under review.

* Choose a stable `id`. Describe the business action in `domain` and
  list 1 to 32 distinct `constraints`. Include measurable limits for
  latency, storage, availability, access and cost where they affect the
  choice.
* Give 2 to 16 `options` with a tradeoff for each. Compare them under
  the same assumptions. `chosen` identifies one option. In `rationale`,
  explain the deciding evidence and the remaining uncertainty.
* Describe ownership, data flow, failure behavior and upgrade order in
  `consequences`. Name the trigger for `rollback` and a safe recovery
  action. Use `verify` to identify the observable outcome and native test.
  Reviewers check these claims against the source and evidence.
* Use lowercase ASCII IDs beginning with a letter, followed by letters,
  digits or hyphens, up to 64 characters. Keep each text entry printable
  and trimmed, between 1 and 1,024 characters. Keep private material out.

The remaining fields describe the import policy. A shop with five
modules could use the following fragment alongside `schema` and
`decision`.

~~~json
{
  "source": "src",
  "layers": {
    "ui": {"modules": ["ui"], "allows": ["domain"], "external": []},
    "domain": {
      "modules": ["shop", "shop.cart", "shop.price"],
      "allows": [],
      "external": ["decimal"]
    },
    "adapter": {
      "modules": ["storage"], "allows": ["domain"], "external": ["sqlite3"]
    }
  },
  "requires": [["ui", "shop.cart"], ["shop.cart", "shop.price"], ["storage", "sqlite3"]]
}
~~~

`source` is one import root under the project. Here
`src/shop/__init__.py` owns the module `shop`, with `cart.py` and
`price.py` in the same directory. The two other files are
`src/ui.py` and `src/storage.py`. Use `.` to include the project root
itself. Place the root above the top-level packages and include every
local dependency in scope. Use a stationary copy with no private state.

Assign every module to exactly one layer. Each layer needs at least one
module. A module can use its own layer and the other layers explicitly
listed in `allows`. Permissions apply to direct edges. List external
top-level import names in `external`, including standard-library modules.
The `__future__` directive is ignored. List required direct dependencies
as distinct pairs of source module and local module or external name in
`requires`. An empty list is valid. Every required dependency must also
be permitted. Changing the rule requires reviewing the decision again.

## Bind the check to acceptance

Put the reviewed decision and rules in `.loom/architecture.json`.
Include the following setting in `.loom/project.json`, merging with any
other engineering checks.

~~~json
{
  "engineering": {"architecture": ".loom/architecture.json"}
}
~~~

For managed changes, record the rules before E1. The rules are bound to
E1, so a change requires fresh planning. Run `loomix plan` before and
after implementation. The plan reads current source and reports
`engineering.checks.architecture`. Missing rules and findings block
qualification. Invalid input stops planning. Keep all existing adapters,
independent reviews and [acceptance](acceptance.md) steps. A standalone
run is useful for diagnostics. Only the project setting makes the check
mandatory.

## Read a finding

The CLI exits 0 when all rules hold, 1 when `attention` is true and 2
for invalid or unsafe input. The digest covers the rules, source bytes
and observed edges. Counts include all findings. The report lists at
most 100 and shows one witness per cyclic graph. Long witnesses show
the first 31 nodes and the closing node. Inspect the actual imports
before deciding which edge to change.

| Code | What to inspect |
| --- | --- |
| `missing-module`, `unassigned-module` | Restore the expected file or review the change in ownership. |
| `boundary`, `external` | Move the dependency behind the agreed interface or reopen the decision. |
| `missing-edge` | Check why a required dependency disappeared. |
| `module-cycle`, `layer-cycle` | Break the reported loop. Opposite directions across different module pairs can create a layer cycle. |
| `unresolved`, `relative-outside-root` | Check the import root, package names and relative levels. |
| `unsupported-import`, `wildcard`, `dynamic`, `unparsed` | Inspect the source and parser support. Explicit imports make the boundary testable. |

## Coverage and limits

The scanner inspects visible `.py` files under the selected root, skipping
hidden paths and the same dependency and build directories ignored by
Loomix inventory. Use visible project-relative paths with forward
slashes. Only the fixed `.loom/architecture.json` is allowed as a hidden
input. Links, special files, ambiguous module names and duplicate JSON
keys are rejected. Use UTF-8 and dotted ASCII Python identifiers up to
192 characters. The limits are 128 layers, 2,048 modules, 4,096 visible
entries, 512 KiB per file, 32 MiB of source and 65,536 import references.

The check includes aliases, relative imports, nested functions, optional
imports and type-checking branches. It accounts for package initializers
loaded from outside their package. In `from shop import cart`, a known
`shop.cart` takes precedence. Otherwise the name is treated as a symbol
of `shop`. The parser cannot verify exports or tell which branch runs.
Common calls to `__import__`, `import_module`, `exec` and `eval`
produce findings, including some unrelated methods with those names.

Review runtime loading, indirect aliases, plugins, generated code,
namespace packages, other languages and sources outside the root with
project-native checks. Test service contracts, permissions, data
migration and performance independently. This command cannot establish
runtime isolation or prove architectural fitness from a written decision.
