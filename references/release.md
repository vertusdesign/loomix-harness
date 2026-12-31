# Release checks

Resolve app, repository, branch, environment, audience and exact artifact from current sources. For related apps compare identities before copying a process. For several deliverables sharing a release, check allocation against the authoritative ledger and parallel work. Do not reserve a value merely to assess readiness.

For a [named target](targets.md), compare the verified package hashes against the actual files to be delivered. Recheck shared contracts and required approvals. Record installation and readback separately from package verification and whole-project integration.

Trace one requirement through source, build, resulting package and intended distribution. Verify only the layers material to the claim. Check version, identity, required locales, signing status, content and relevant regressions without displaying secrets. Record missing evidence as a specific limit.

Separate preparation, upload, submission and rollout. Only carry out effects within actual authorization. Inspect current state before retrying a consequential write. A completed upload does not prove availability to users.

## Checking Loomix sources

For changes that draw on external work, update the [source register](../SOURCES.md) alongside the affected feature. Follow the [review procedure](../SOURCES.md#maintaining-the-register). Check the credit, terms, revision and scope against the original evidence. Resolve pending dates and versions from the integration history before release. Keep attribution, earlier records and license notices intact. In a full source checkout run `python -I -B -X utf8 tests/source_register.py --history` and the source register tests.

## Verifying a Loomix candidate locally

1. Freeze the integrated revision after independent product and technical review. Exercise negative controls for unfinished fixtures, missing cases, a changed SDK and an interrupted worker. Preserve the native qualification path. Repeat the review and affected checks after a material fix.
2. Run the distribution suite from the candidate with `python -I -B -X utf8 -m unittest discover -s tests -v`. Exercise the declared Python floor separately. Record actual hosts and exclusions. Confirm Windows job cleanup on Windows, process groups on Linux and macOS, and Swift reports on a native Mac. Keep untested platforms explicit in a prerelease. Close outstanding platform checks before declaring stable support.
3. Verify clean installation, an adapted project upgrade, a repeated upgrade and rollback using disposable profiles. Distinguish a file installation, a client startup, a simulated handoff and an actual provider call. Never spend or access private projects to fill a test gap.
4. For a paired comparison from a full RC5 source kit, run `python -I -B -X utf8 tests/benchmark_rc5.py PATH_TO_TRUSTED_RC4 7 350`. Both kits execute code. Use verified sources. The fixture uses 24 catalogs and adds 350 inert files. It alternates the order of the two builds. It times preview, two local Python checks and the final local gate using real Git, with zero and 32 new commits. It reports median and nearest-rank p95. With seven observations per build p95 is the maximum. Setup, commit creation, native builds, external review and publication are outside this interval.
For the RC6 comparison, run the same script from RC6 with a trusted RC5 source folder. Also exercise a sequence of small revisions, a reverted file operation, missing documentation, a diagnostic relabelled as qualification and a failing native rerun after an earlier success. Keep the timing sample separate from those correctness controls.

5. Match the ZIP manifest and contents to the exact commit, verify installed links, compare the standalone guide and check the published checksum. Confirm the destination commit and tag. Report timings only for the steps actually timed.
