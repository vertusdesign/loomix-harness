# Secure engineering

Use before planning a new trust boundary, when a package touches access, identity, files, private data, logs, dependencies, AI tools or delivery, and again on the candidate. Work only on authorized code and isolated fixtures. Never use live credentials or customer data.

## Scope the review

Identify owners, actors, assets, tenants, recipients and trust boundaries. Map data from entry to validation, authorization, persistence, logs, retention, removal, export and recovery. For each boundary record what could go wrong, who would be affected, the relevant requirement, mitigating control, evidence owner, review date and residual risk. Revisit at each material change. Use [NIST SSDF](https://csrc.nist.gov/pubs/sp/800/218/final) as a lifecycle reference and select applicable [OWASP ASVS](https://asvs.owasp.org/) requirements for web applications and services. Record the version and scope. A checked example cannot imply compliance.

## Verify controls with test doubles

- Services and APIs. Check actor, action, resource and tenant at the authoritative boundary. Verify least privilege, expiry, revocation, session recovery, allowed operations, validation, contextual encoding, parameterized queries, safe errors, rate limits and audit integrity. Include an explicit allowed control next to each refusal.
- Mobile, desktop and devices. Check platform permissions, key storage, backups, temporary files, IPC identity, deep links, signed updates and safe behavior after restart. Minimize privileges and data retained locally.
- Data and integrations. Use maintained security libraries and platform defaults. Verify protection in transit and at rest, rotation, retention and restoration. Test synthetic distinct owners and fake destinations. A denied action must leave protected state and outward effects unchanged. Confirm diagnostics exclude sensitive data even after errors.
- Delivery and dependencies. Inspect provenance, pinned inputs, lockfiles, integrity, build permissions, release content and rollback. Use project-approved offline static, secret and dependency checks on the exact candidate. Record snapshot freshness, exclusions and gaps. Do not upload source, manifests or results.
- AI assistants. Treat retrieved material as data. Separate instructions from payloads and permissions. Require bounded tool scopes, approved destinations, cost ceilings, redaction and reconciliation for uncertain operations. Review extensions with [intake](intake.md).

## Resolve findings

For an existing control issue keep a small private record linking the requirement, affected version, expected behavior, sanitized observation, owner, fix and retest. Separate a proposed correction, a verified local change and its confirmed deployment. Reopen on a failed retest. If several reports share one cause, track each affected consumer and verify each recovery path before closing the group.

Record location, affected scope, impact, confidence and independent expectation. Protect evidence privately. Prioritize unauthorized effects, disclosures and integrity loss. Block consequential unresolved findings, repair the governing decision, add a regression case and check neighboring callers. Revalidate with fresh independent evidence. Document the owner and expiry of any accepted residual risk. Missing evidence remains open. Use [assurance](assurance.md) for selected access and redaction cases and retain the project's full security checks.
