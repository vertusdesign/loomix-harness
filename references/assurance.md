# Check behavior and protected effects

Use this offline check for a [refactor](refactor.md), an [optimization](optimize.md) or a defensive [security review](security.md). The checker compares observations supplied by reviewed local tests. It does not collect evidence, run the product, discover vulnerabilities or grant approval.

~~~sh
loomix assurance --input examples/assurance.json
~~~

The [fixture](../examples/assurance.json) contains invented digests. Declare `scope` as `refactor`, `security` or both in a list. The case map uses stable lowercase IDs. Include at least one case per required kind and cover each affected boundary separately. Before measuring, freeze expected SHA-256 digests of canonical synthetic results, resulting state including neighboring records, and ordered external effects with counts. Use no secrets, real personal data or low-entropy private values. Preserve the independent oracle and full local evidence for review.

- Refactoring needs normal, boundary, failure, recovery and rollback cases. Each `before` and `after` trace must match the expected triple. An intentional behavior change needs a separate contract.
- Access tests need allowed, denied, other-owner, redaction and revoked cases. Freeze the exact protected write count as `writes` in each security case. Supply an `after` trace, decision, protected write count and unauthorized disclosure count. Redaction is an allowed request with sanitized output. No case may disclose protected data. Denied actions may perform no protected writes.

Exit 0 means all declared controls match, 1 flags missing cases or discrepancies and 2 means malformed input. No output includes the trace contents.

## Make checks mandatory for a project

Select just the applicable checks in `.loom/project.json` under the optional `engineering` object. Use the exact paths below. The [architecture](architecture.md) rule file can be used alone. Either measurement requires `contract`. Remove unused keys.

~~~json
{
  "engineering": {
    "architecture": ".loom/architecture.json",
    "contract": ".loom/contract.json",
    "assurance": ".loom/assurance.json",
    "capacity": ".loom/capacity.json"
  }
}
~~~

1. Agree on ownership, threat scope, behavior, resource limits and normalized inputs first. Set `.loom/contract.json` to an object with exactly the enabled measurement keys. Under `assurance` place the input's `contract` object. Under `capacity` place only `schema`, `limits`, `prices` and `cases` from the [capacity input](capacity.md). Review these rules before E1. Changing the contract invalidates E1.
2. Check `loomix plan` after the implementation. Missing reports are expected at first. Supply `engineering.revision` to the test harness and record it as `revision` alongside `source` set to `measured` in each report. This fingerprint covers the current inventory including policy but excludes the two enabled measurement outputs. Never relabel a fixture. Regenerate after any source change.
3. Run `plan` again. Missing, stale, changed-contract, fixture and failing evidence block qualification. Invalid files stop planning. The full candidate includes report bytes. The native adapter must independently verify measurements, scope, provenance and freshness. A fingerprint alone cannot authenticate a report. Keep mandatory native checks, approval and seal. Never put sensitive diagnostic artifacts in the candidate.
4. Apply the same rules to each linked checkout. Missing data stays open. If another platform needs special tooling, retain its native checks and use these formats only for supported evidence.
