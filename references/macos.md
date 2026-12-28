# macOS applications

Bind work to one checkout, target and configuration. A public app, private edition and older mirror can have similar names. Keep private implementation, assets and catalogs out of the public tree.

For input or window bugs, reproduce with the smallest relevant combination of focus, screen layout, scale and permissions. Distinguish app behavior from a system denial. For capture, test cancellation and cleanup with non-sensitive fixtures. Avoid recording unrelated content.

For UI changes trace each visible label to the local localization mechanism. Compare keys, placeholder types, plural forms, missing or empty strings and longest labels per supported target. Follow the project’s required checks. Separate a build result from an exercised workflow and from store readiness.

## Build and verify

For a local label or preferences change, adapt [the path map](../examples/lite-macos.json) and [pin the baseline](routing.md#local-iteration). Check missing translations before the debug build. Exercise the longest label, VoiceOver, keyboard focus and reduced motion in the target window. For recording or entitlements take the managed route. Test denial, cancellation and restoration in an approved disposable login. Keep TCC, signing, private keys and actual capture under separate authorization.

For a trusted, isolated Swift 6 package with dependencies available offline, add a check such as the following under `checks`. Adjust coverage to the assertions actually run.

~~~json
{"id":"swift-tests","covers":["swiftpm","regression"],"argv":["{python}","-I","-B","-S","{loom}/scripts/adapter.py","swift"],"timeout_seconds":900}
~~~

The adapter runs `swift test` in parallel mode with one XCTest worker and one build job by default. An isolated build with reserved capacity can append `--build-jobs 2` after `swift`. Choose a ceiling from 1 to 4 within the project budget. The resource estimate can reduce the ceiling. It cannot reserve extra slots or detect every competing process. Keep one job on a shared runner. It compares the XCTest and Swift Testing xUnit files with the verbose English log to catch hidden skips. The adapter reads engine events and summaries separately from application messages and quoted display names. Both reports must be present. One may contain zero tests if the other has complete passes. Unrecognized formats, skips, discrepancies and files or logs above 16 MiB block this adapter. Use a reviewed native adapter for other formats. SwiftPM may execute package code and resolve dependencies. Enforce network isolation separately.

For an Xcode app inspect `xcodebuild -list -project App.xcodeproj`, then select the reviewed scheme and destination, for example `xcodebuild -project App.xcodeproj -scheme App -destination 'platform=macOS' test`. Replace placeholders, isolate Derived Data and keep signed archives separate from local build results. Compare the exact release entitlements with the approved capabilities.
