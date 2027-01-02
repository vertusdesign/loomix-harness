# Discover the scope of a change

First decide whether acceptance serves a decision. Reading a question or removing repeated prose can finish without running anything. For applicable work start with the change, its consumers and a failure they could observe.

## Start and adapt

Run `loomix components` even before binding. It reads inventoried files without loading project code. New `init` bindings opt in to live discovery, including empty directories. Add the first sources and tests, inspect `loomix adapt` and apply a reviewed inventory change with `loomix adapt --apply`. Plans rebuild edges even when filenames stay the same. A version lock, trust in code and permission to run it remain separate decisions.

For example, suppose `store/price.py` imports `common/rate.py` and the invoice worker imports the same rate. Run these read-only queries in the project.

```sh
loomix components --changed store/price.py
loomix components --changed common/rate.py
```

The first query should reach the store test. Only the second should also reach the invoice test. Repeat `--changed` for multiple inputs. Look for direct imports, transitive readers, package entry points, includes and assets. A shared directory, language, test runner or unmodified input alone cannot establish impact. Paths in `routes` show one shortest chain per reader. The component list groups files by package or directory and shows technologies. File edges drive selection. Python resources opened only under `if __name__ == "__main__"` appear in `entry_inputs`. Trace those to actual launchers. Importing the library alone does not consume those inputs. Map command-line data explicitly in a native producer.

## What runs

The automatic policy derives individual unittest modules and Node test files using `node:test`. It changes the effective plan in memory. The only unittest file of a project keeps the check ID `unit`. Two or more files get IDs such as `unit-test_left-ce0ac588`. A suite can lie in `tests`, in `test`, beside the code or in a package, and two of them can share a file name. Files that certainly hold no test need no check and appear under `without_tests`. Compare that list in a review, because a file that lost its tests shows up there. A requirement can name either form. In it `unit` means the whole default suite, so an accepted task keeps its meaning when test files come or go. Review discovery counts and runner inputs. Existing manual commands, models, native reports, targets and explicit acceptance rules keep their authority. Customize the policy by supplying reviewed checks and mappings. Use [impact selection](preflight.md) and [final scope](admission.md) to preserve required checks and pair mutation commands with their detectors. Unknown runners and mutation tools require a reviewed contract. A name alone never establishes a detector.

For automatically mapped independent commands a compatible sealed baseline can support selective final acceptance. Untouched runtimes appear under `unchanged_profiles` when relevant. They receive no new pass. Shared inputs reach every mapped consumer. A changed test file that no other file reads concerns only its own check. New inventory, graph drift, changes to controls or requirements, critical work and absent evidence can require a fresh baseline. Read the reported reason. A diagnostic run grants no approval.

For a project with a native producer and impact preflight, `"components": {"mode":"native","sources":["lib/api.py","app/main.py"]}` enables observed consumers in impact preflight. List production readers, excluding tests and tooling. Keep generic `final_scope` off in this mode. The native producer must implement its own equivalent selection and the validator must replay it. `scripts/component_map.py` exposes `analyze(names, load)` and `observed(edges, changed, sources)` for that purpose. Read only verified candidate bytes. Preserve notices and the license when copying the module. Inspect nested subprocesses, discovery patterns and child test IDs. Never treat a smaller list of wrapper names as proof that a smaller workload ran.

## When the map is incomplete

Static discovery cannot prove runtime dispatch, arbitrary build rules, conditional exports, aliases, generated code or service contracts. The map follows an import to the files beside the reader, in the project folder and in `src`. Without a match there, or if `sys.path` changes, it takes every file of that name. In Python, a text that names a file, a folder or a dotted module of the project counts as an input too, wherever it stands. So a list, a constant, `data/%s.ini` and `app.core.Short` in a logging table reach their files. One plain word such as `data` counts only where the code deals with paths. The issue `computed file name` marks a read whose name is known only at run time or comes from `__file__`, `__dirname` or `import.meta.url`. Settings files that a reader opens are searched for dotted modules. The map cannot see a name that comes from outside the project or that an installed framework derives by itself. A test that reaches such a reader stays in every selection. Inspect `question`, `commands` and `graph.issues`. Trace the actual runner and record explicit consumers, required controls and detector pairs. Repeat positive and negative examples on a move, deletion, new technology, contract change, increased fan-out, slow feedback or an escaped defect. Split unrelated work only with evidence. Preserve the previous safe boundary while investigating.

When the remaining choice matters, ask the operator in their language. For example, “A runtime option may send invoices to the export worker. Does that worker consume this schema? I recommend checking the handler and one export fixture because that settles the compatibility risk. We can instead keep the broader contract check for this delivery or isolate the worker behind a versioned schema.” Continue independent work while waiting.
