# Choose profiles and checks

The proof of concept covered the structure, descriptions and rules of 12 of the owner's repositories. Names, private data and release identifiers stay in the original projects. These cases informed the architecture. The review covered project structure only and included no product builds.

| Scenario | Profiles | Additional checks |
|---|---|---|
| Generated watch face | wff, android, python | Trace source → XML → package → active and ambient modes. Check every supported format |
| Companion app and prototype | mobile, android, web, node | Check nested rules, distinct artifacts and signing. Collect separate evidence for phone, watch and prototype |
| macOS app | swiftpm or xcode, macos, localization | Check accessibility, system permissions, focus, multiple displays and differences between editions |
| Media portfolio | web, media, python | Check geometry, contrast, missing assets and exported output. Use Node.js only for a real dependency |
| Automated feed processing | automation, data, web | Test duplicates, rate limits and interrupted collection. Use synthetic data for automated jobs |
| Localization | localization, python, data | Check integers, fractions, variables, addresses and consistency before and after the build. Add php or migration for other checkouts with those components |
| Desktop automation | windows, automation, desktop, persistence, delivery | Use a fake recipient. Simulate a lost response, reopen the app and check for duplicate delivery |
| The skill itself and other CLIs | python, persistence | Test an isolated profile, earlier modes, interrupted writes and unsafe permissions |

Structural detection is conservative. Loom counts rules inside nested documentation and example directories, but their manifests do not add platforms. A SwiftPM manifest alone cannot establish macOS support. A Gradle build cannot identify the target device. Declare actual operating systems and domain risks in `profiles`. Review the contract for changes in impact at unchanged paths. Use `custom` and your own adapter to support a new technology without changing the core.

## Adapter interface

- A check receives one JSON object containing `id` on stdin. Write only an object like `{"passed":8,"failed":0,"skipped":0}` to stdout, using actual integer counts. Success requires at least one pass, zero failures and skips, and exit code 0. Each run has a 300-second limit. The maximum accepted result is 16 MiB.
- `{loom}` expands to the verified skill directory. As the first argument, `{python}` selects the current interpreter, UTF-8 and a separate cache. Pass an argument array without a shell.
- The built-in unittest adapter expects explicit classes and `test*` methods in files matching a pattern. Check the pattern and discovery root for each package. Use a separate adapter for dynamic suites and other tools.
- The following `argv` example runs a tool that produces JUnit XML. The tool must write a fresh file at `{xml}`. Each `testcase` needs a name and each `testsuite` needs a `tests` count. Verify compatibility with the specific format. Loom does not install pytest, SDKs or utilities.

~~~json
["{python}", "-I", "-B", "{loom}/scripts/adapter.py", "junit", "--", "pytest", "-p", "no:cacheprovider", "--junitxml={xml}"]
~~~

Review each local command separately. When adapting an existing acceptance process, read its complete fresh report for the same revision, verify all required stages, preserve local promotion rules and return the actual counts. A single success line cannot establish that the entire process passed.

## State models

Add one object to `models` per algorithm. The `stateful` profile requires at least one model. Any model raises the minimum level to `strict`. Implement mutation and recovery scenarios in `checks`.

~~~json
{
  "id": "queue",
  "argv": ["{python}", "-I", "qa/replay.py"],
  "graph": {
    "name": "Queue",
    "initial": "ready",
    "states": ["ready","unknown","done"],
    "terminal": ["done"],
    "edges": [
      ["ready","confirmed","done",true],
      ["ready","lost","unknown",true],
      ["unknown","pending","unknown",true],
      ["unknown","found","done",true]
    ]
  }
}
~~~

Each edge lists the starting state, event, destination state and a boolean for an external condition. Use `false` for an automatic transition. A cycle requires an actual external signal, elapsed time or action. Every state must be reachable and have a path to completion.

The adapter receives all routes on stdin, for example `{"id":"queue","routes":[["lost","pending","found"]]}`. For each route start a fresh instance of the product, send the events and read the state after each event. Return an array of arrays on stdout, here `[["unknown","unknown","done"]]`. Never derive responses from the graph. Independently count real external effects at a fake recipient.

Each graph can have up to 64 states, 128 transitions, 1,024 ordered pairs and 16,384 events across generated routes. Split larger models by responsibility and test the boundaries between them. The generator cannot find states missing from the contract. Compare graphs with write sites, journals, the interface, actual logic and user decisions.
