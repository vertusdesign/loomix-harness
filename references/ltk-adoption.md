# Moving a native gate to incremental checks

## LTK Automation case study

A plugin change was followed by a change to two Markdown files. The second change gave scoped deployment permission, revised an installation command and recorded a verification. Both documents needed review. The operating permission does not grant permission to skip checks.

The two accepted runtime compositions and tool environments matched. The source fingerprints, candidate identities, review bindings and archives changed. Each run completed seven stages, including 4,676 Python tests in 44 groups from 429 modules, 66 web checks, 12 Node checks, one Windows check and 143 detected mutations. Both ran all 44 Python groups from scratch. Neither inherited nor resumed a group.

| Measured seconds | Plugin | Permission and guide |
|---|---:|---:|
| Preparation | 16.27 | 14.26 |
| Heavy worker queue | 0 | 0 |
| Documents and ZIP | 5.69 | 4.71 |
| Node and Windows | 4.13 | 3.95 |
| Web | 202.55 | 197.89 |
| Python | 1,124.79 | 1,161.08 |
| Mutations | 154.98 | 143.52 |
| Successful attempt window | 1,509.27 | 1,526.26 |

The window starts at the last successful preparation and ends at the final mutation event. Event timestamps have one-second resolution. Stage durations come from individual receipts. The window includes inter-stage overhead. Never add parallel child durations to Python wall time. This comparison excludes an earlier failed ZIP attempt, task development, independent review and final promotion. The event log does not separate all resource waits. Two different tasks cannot establish a speedup.

To repeat the observation, prepare two private, offline archive directories. For each, obtain `ACCEPTED_RUNTIME.json` independently from the corresponding accepted revision. Place the unchanged seven stage reports, `attempt.json`, `review.json`, `events.json` and every `python-NNN.json` in `tmp/acceptance/` below it. Keep those private archives outside the distribution.

~~~text
python -I -B -X utf8 tutorial/ltk_shadow.py BEFORE AFTER
~~~

The [historical adapter](../tutorial/ltk_shadow.py) supports uninterrupted, successful cold attempts under native policy 2. It checks the review digest, report hashes, stage identities, ordered group composition and counters. Event timing is advisory. The command prints no source text, case names or review content. It cannot authenticate who approved an archive, prove isolation or issue a new admission.

## What made all seven stages run

- `.loom/project.json` sets a critical floor, classifies `AGENTS.md` as a gate input and exposes one heavy native adapter. `tools/acceptance_loom.py` validates existing stage evidence, then reports seven successes. It does not run thousands of tests a second time. `tools/acceptance_bridge.py` binds the candidate, freeze, main reservation and final verification. Loomix can validate that outer contract without knowing which internal groups are independent.
- In `tools/acceptance_gate.py` the fingerprint includes `AGENTS.md`. Ordinary guide edits can preserve that fingerprint. The source revision includes both files. The documented cold path for rule changes in `docs/PROJECT_ACCEPTANCE.md` and `docs/LOOMIX.md` applied. `tools/acceptance_focus.py` treats this as critical and selects early diagnostics. Its limited import expansion and the ownership map in `tools/acceptance_inventory.py` cannot authorize exclusions.
- `tools/acceptance_schedule.py` binds checkpoints to one stamp and attempt. The second attempt had a new head, base, freeze and source. `tools/acceptance_delta.py` admits only narrowly reviewed differences. The root rule file falls outside its guide and presentation boundaries. A critical run forbids carrying a Python group. The web suite also lacks a valid carry path here. `tools/acceptance_inputs.py` observes selected reads, broad document access and subprocesses. It cannot prove absence of all hidden dependencies.
- `tools/acceptance.py` batches Python modules in tens per suite. Its mutation stage demands the complete catalog. `tools/acceptance_capacity.py` constrains workers by CPU, memory, disk and desktop focus. More workers would not solve invalidation. Python accounted for 76% of the second window.

## Where to separate the work

| Keep current | Reason and next boundary |
|---|---|
| Authority, rules and integration | Verify the permission scope, exclusions, installation versus replacement, recovery and readback with offline controls. Exercise the binding and acceptance models. Do not deploy during acceptance. |
| Documentation and packaging | Both files ship. Link checks rose from 2,966 to 2,969. Recheck facts, commands, links and the exact ZIP. |
| Python consumers | Group 0 reads the root rules in the binding test. Group 10 contains the documentation controls. Check ownership and actual dependencies in both. Their presence does not prove that all other groups are independent. |
| Web, desktop and Node | Keep integration, packaging, GUI and uncertain subprocesses fresh. Separate the 34 PHP and 11 JavaScript syntax checks first, with their exact toolchain, arguments, discovery and input bytes. Test plugin permissions and denial paths separately. |
| Python calculations and mutation controls | Ranking, spreadsheet, messaging and image logic may have no direct dependency on deployment text. The receipts lack complete per-case isolation evidence. Matching mutation records alone cannot certify detector dependencies. Keep the native full run until those boundaries are verified. |

**Safe historical inheritance under the existing project policy was zero.** Group counts, matching builds and passing observations alone do not justify retroactive credit.

## Paired experiment on real source bytes

The [source repository](../README.md) includes `tests/bench_native.py`. Use private flat exports from two revisions. Each directory must contain `REVISION` with the full commit ID and the same 2–50 JavaScript files under stable names. Pass an absolute trusted Node executable. The experiment treats the files as CommonJS parser inputs. Do not apply it to modules with different parsing requirements.

~~~text
python -I -B -X utf8 tests/bench_native.py BEFORE_JS AFTER_JS --node NODE_PATH --pairs 20
~~~

On Windows with Python 3.13.15 and Node 24.22.3, we exported all 11 JavaScript syntax inputs from the two task revisions in the same order. A serial worker sent each immutable byte string to `node --input-type=commonjs --check` in an empty directory. No script ran. This isolated syntax experiment uses a separate controller and a simulated acceptance callback. The original LTK runner uses paths. Validate that distinction before adoption.

After a baseline and a second shadow control, 20 pairs alternated which arm ran first. Both arms evaluated the same second snapshot. A full arm executed all 11 units. The enabled arm kept the first unit fresh and could inherit the other ten. A separate syntax defect in the last eligible file failed in both modes.

| Measure | Full p50 | Full p95 | Enabled p50 | Enabled p95 |
|---|---:|---:|---:|---:|
| Engine start through verification, seconds | 2.0631 | 3.1670 | 0.2476 | 0.4381 |
| First completed diagnostic, seconds | 0.0858 | 0.1287 | 0.0892 | 0.2772 |
| Queue and resource acquisition, seconds | 0.0437 | 0.1048 | 0.0044 | 0.1958 |
| Controller CPU seconds | 0.3281 | 0.4219 | 0.1406 | 0.1719 |
| Total child CPU seconds | 0.4062 | 0.4688 | 0.0312 | 0.0625 |
| Largest child peak working set, MiB | 43.24 | 43.31 | 42.21 | 42.25 |

The median fell by 88.0% **within this syntax experiment**. The first diagnostic took longer at p95 during contention. An earlier 20-pair trial gave 1.368 versus 0.243 seconds at p50, an 82.2% decrease. Host load varied. The p95 uses nearest rank. Child counters use the Windows process API when available. Preparation of the exports, calibration, independent review and promotion are outside these samples. The entire LTK task has no measured optimized duration.

## Adoption sequence for the project owner

1. Keep the current gate and pinned installation. Add a separately reviewed exporter in an isolated development branch. Collect exact ordered test IDs, native group membership and terminal outcomes. Bind effective runtime, library and tool versions, policy, source and environment. Missing IDs keep a group opaque.
2. Follow the [native protocol](incremental.md) and [dependency model](dependency-graph.md). Split a deployment declaration from the protected remainder only under an independently reviewed structured contract. Changing executable instructions, authority subjects or testing policy still needs its own assessment. A text classifier cannot grant a narrower route.
3. Run the proposed map in shadow alongside the existing complete native attempt. Compare every prediction with the already collected execution. Exercise deliberate defects, unknown imports, changed discovery, a changed detector, an interruption and a combined branch. Keep any missing proof cold. Quarantine a bad rule until correction and independent revalidation.
4. Only after separate authorization, update native generation, validation and bridge together. Keep the complete seven-stage inventory. Require per-unit origins and verify membership before reporting totals. Preserve independent decisions, exact archive checks and one final queue. Never add counts to an old receipt. Permit isolated work before reservation only if the revised project rules explicitly allow it.
5. Measure paired tasks through verified promotion. Include waits and failures. Schedule fresh audits and sampled comparisons. On drift, reconstruct the merged version and repeat affected and integration checks. On lost trust, force the native full route and retain the former gate as rollback.
