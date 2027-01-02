# Test adapters

Review the runner, project code, environment and inputs before [qualification](acceptance.md). The [built-in adapter](../scripts/adapter.py) runs trusted tools locally. Use an isolated environment without credentials, private data or network access. A passing count describes the run the adapter saw. Review the expected coverage separately.

## Read a failure

The adapter keeps test output private. Its exit code identifies the kind of problem. For ordinary Python scripts and built-in discovery, the failure can show a command to run privately. For inline code or custom arguments, inspect the check in `.loom/project.json`. Keep its output out of shared logs.

| Exit code | Reason |
|---|---|
| 1 | Some tests failed, a test file could not be loaded or the test program stopped |
| 20 | A test was skipped, expected to fail or did not finish |
| 21 | Tests that this adapter does not run, such as pytest functions or replaced methods |
| 22 | No tests were found |
| 23 | The test program was not found or could not start |
| 24 | The report is missing, incomplete or lists skipped tests |
| 25 | Wrong adapter arguments. No tests ran |

## Python unittest

Use this check argument list for standard-library discovery.

~~~json
["{python}", "-I", "-B", "{loom}/scripts/adapter.py", "unittest", "--start", "tests"]
~~~

The default pattern is `test*.py`. Use `--pattern` only when the remaining obligations have separate coverage. Each matching file needs discoverable test methods. Keep package markers in nested test directories. Add `--top FOLDER` if the tests belong to a package and use relative imports. It means the same as `-t` of `python3 -m unittest discover`. Together with a plain file name in `--pattern` only that file runs, without files of the same name in folders below. Python runs isolated and ignores `PYTHONPATH`. After the installed packages the adapter also looks in the project folders above the tests and in their `src`. Standalone test functions, duplicate definitions, missing declarations, custom suites, skips, expected failures and incomplete runs cannot pass.

For [selected cases](precision.md#test-adapter-protocol) use the documented `cases` command. It checks declarations across the entire discovered inventory before running the selected methods in discovery order. It does not run unselected cases to validate their behavior. Keep their fixtures and dependencies in the reviewed input map.

| Code | Supported lifecycle |
|---|---|
| Module and class | Synchronous `setUpModule`, `tearDownModule`, `setUpClass`, `tearDownClass` and cleanups |
| `unittest.TestCase` | Synchronous `setUp`, test, `tearDown` and cleanups |
| `unittest.IsolatedAsyncioTestCase` | Synchronous `setUp` and `tearDown`, optional coroutine `asyncSetUp` and `asyncTearDown`, synchronous or coroutine tests and synchronous or async cleanups |

Use assertions and let each test and setup or teardown hook return `None`. Returning `False` fails the check. Generator functions, async generators and unfinished awaitables returned by tests or fixtures cannot pass. If an ordinary test declares `async def setUp`, move the asynchronous work to `asyncSetUp` on `IsolatedAsyncioTestCase`. A synchronous wrapper around an asynchronous test is unsupported. Use a dedicated adapter for custom dispatch, dynamically generated tests or third-party runners.

The adapter checks that setup, each selected test and teardown actually complete. Use standard dispatch or delegate to it. Duplicate case identities, bypassed hooks, unfinished cleanups and observed unawaited coroutine warnings invalidate the run. Keep Python helpers and matching tests in the reviewed discovery tree. An ignored test or module under that root can change what runs. Move generated code elsewhere or explicitly include and review it. Keep unrelated ignored outputs outside the scan when practical.

## Generic JUnit XML

Use a fresh regular report with a single filesystem link. Keep any independently supplied expected case file inside the reviewed checkout. Avoid hard links to old reports.

Configure a reviewed executable after `--`. Directly after `--`, the exact argument `{python}` stands for the current interpreter, for example in `"--", "{python}", "-m", "pytest", "--junitxml={xml}"`. Loomix replaces it in no other place of the tool's command. The adapter replaces `{xml}` in the arguments with a fresh report path. The tool must finish successfully and write that report. In this example replace `project-tests` and its option with the actual offline runner and report option.

~~~json
["{python}", "-I", "-B", "{loom}/scripts/adapter.py", "junit", "--expected-cases", "tests/expected.json", "--", "project-tests", "--junitxml={xml}"]
~~~

When an independent inventory is available, include it in the candidate and in every relevant [isolated input list](preflight.md). Use a regular project-relative UTF-8 JSON file with one unique `[classname, name]` pair per expected test. Use an empty first string for a missing class. Review the list against the required tests independently of the report under check.

~~~json
[
  ["DraftTests", "restore_saved_draft"],
  ["DraftTests", "reject_corrupt_draft"]
]
~~~

The adapter loads the list before starting the runner and compares the exact set regardless of order. Missing, extra, repeated and substituted cases fail even if the totals agree. Omitting both `--expected-cases` and its path retains the counts-only contract. It cannot establish that the runner discovered every required test.

### Supported report format

- Use a nonempty `testsuite` or `testsuites` tree without namespaces or a document type. Each `testsuite` must declare the actual `tests` count, including nested suites. Each `testcase` belongs directly to a `testsuite`. Reports and inventories are limited to 16 MiB each.
- Each case has a nonempty `name` and an optional `classname`. Use exact, case-sensitive strings without surrounding whitespace. The pair must be unique across the report, including sibling suites. Give parameters distinct names. Use a dedicated adapter for dialects that repeat identities.
- Optional case attributes are `file`, `line`, `time`, `assertions`, `status` and `result`. Accepted status values are `run`, `passed` and `success`. Accepted result values are `completed`, `passed` and `success`. Other case attributes, including `skipped="true"`, fail validation.
- Optional suite counts must agree with the cases. `passed` must equal the total. `errors`, `failures`, `failed`, `skipped`, `skips` and `disabled` must be zero. Suite metadata may include `name`, `id`, `package`, `hostname`, `timestamp`, `time`, `file` and `assertions`.
- Suites and cases may contain `properties` with simple `property` entries and text-only `system-out` or `system-err`. Failure, skip, retry and unknown result elements fail validation.

Use the separate [SwiftPM adapter](macos.md) for XCTest and Swift Testing. It checks both native reports and their console summaries.
