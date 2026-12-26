# Route by intent

The host agent selects intents from the actual request. The CLI maps them to trusted guides. No prompt classifier, background agent, automatic uploads or silent checks run. `loom route consult` stays minimal. Use `--read` to retrieve guidance, `--explain` for the decision and omissions, `--input` to suggest local tools for explicitly supplied material. Open the full linked guide for its schemas. Multiple intents share the same method once.

| Need | Example |
|---|---|
| Resume or change provider | `loom --session ID route resume switch --read` |
| Implement or debug | `loom route change debug preflight --risk shared --read` |
| Discovery, audit or service | `loom route ux-research service-design --read` or `loom route ux-audit design-audit --read` |
| UI or design platform work | `loom route ui design-system accessibility --read` |
| Language work | `loom route translate localization --input --read` |
| Editorial or outside material | `loom route proofread --input` or `loom route intake --input` |
| Design engineering | `loom route team feature ui --read` |
| Release | `loom route release --explain` |

Combine review-only topics with change, feature or ui for implementation. The agent selects UX for research and audit work, localization for resource changes and design-system for component contracts. UI receives a reuse reminder and localized UI gets terminology guidance. Simple prose needs no UX package. `route --help` lists all intents. Tools are suggestions. Only run a reviewed tool with an approved input and authority.

Mode reflects scope and risk. Use `--scope mechanical` for one reversible change or `--scope local` with evidence. Unknown scope defaults to FULL for builds. Declared risks, shared effects, higher levels or active work can raise the mode. Record any rescope in the task. Detected profiles set a minimum. Check hints manually. Use `plan --brief` and `status --brief` for navigation. Open complete records for decisions. On mismatch, pause or UNKNOWN resolve that state before more work. Follow [workflow](workflow.md) and [Orca](orca.md).
