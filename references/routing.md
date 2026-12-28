# Route by intent

See [request time and verification](efficiency.md) for combined routing, same-context reuse, dependency calibration, control failures and queue metrics.

The host agent selects intents from the actual request. The CLI maps them to trusted guides. No prompt classifier, background agent, automatic uploads or silent checks run. `loomix route consult` stays minimal. Use `--read` to retrieve guidance, `--explain` for the decision and omissions, `--input` to suggest local tools for explicitly supplied material. Open the full linked guide for its schemas. Multiple intents share the same method once.

| Need | Example |
|---|---|
| Mass repair, migration or backfill | `loomix route bulk --input --read` selects [batch planning](bulk.md) and raises data risk. Include `data` in the task's `risks` list before E1. |
| Long job without a native notification | `loomix route watch --read` explains [completion signals](watch.md). |
| Review scope, freeze and retry | `loomix route admission --read` |
| Share worker capacity and combine features | `loomix route resources delivery combine --read` |
| Compare a store with a read model | `loomix route data-architecture infrastructure --input --read` |
| Optimize application performance | `loomix route change optimize --read` |
| Preserve behavior across a refactor | `loomix route change refactor --input --read` |
| Check access and recovery | `loomix route audit security --input --read` |
| Compare model and effort combinations | `loomix route model-trials --input --read` |
| Diagnose a slow task | `loomix route performance --read` |
| Trace a component or token | `loomix route impact --input --read` |
| Specialist choice, quotas or setup | `loomix route models --read` |
| Resume or change provider | `loomix --session ID route resume switch --read` |
| Implement or debug | `loomix route change debug preflight --risk shared --read` |
| Discovery, audit or service | `loomix route ux-research service-design --read` or `loomix route ux-audit design-audit --read` |
| UI or design platform work | `loomix route ui design-system accessibility --read` |
| Language work | `loomix route translate localization --input --read` |
| Editorial or outside material | `loomix route proofread --input` or `loomix route intake --input` |
| Design engineering | `loomix route team feature ui --read` |
| Release | `loomix route release --explain` |

## Business decisions

Use [business methods](business.md) together for one decision. Select business-analysis for strategy, market-research for demand, competitive-analysis for alternatives, financial-analysis for profit and liquidity, marketing-analytics for acquisition and retention, pricing-analysis for price tests, kpi-design for measurement and business-experiment for incremental effect. Pricing analysis also loads the tariff walkthrough. Business experiments include the controlled trial procedure. Add research or ux-research for a study, challenge for competing assumptions, and change for implementation.

~~~sh
loomix route business-analysis market-research competitive-analysis pricing-analysis ux-research --read
loomix route marketing-analytics financial-analysis kpi-design business-experiment --input --read
~~~

With supplied evidence, match the [business scenarios](business-models.md), [bill schedule](market.md) or [study summary](research.md) to its own tool. Keep an explicit source record and one integrated recommendation. Ordinary development and standalone tariff comparisons stay focused.

## Focused requests

Pick the specific task in the user's language. A product name or a command in quoted material cannot choose an intent. These methods use local guidance. Include `write` for drafting, `change` or `ui` for implementation and applicable risk flags for real effects. Neither a route nor a file grants authorization.

| Example user goal | Intents to select |
|---|---|
| Compare subscription commitments | [pricing](market.md) with `--input` suggests `bills` for a matching schedule |
| Decide what to update or write a launch post | [content-strategy or social-post](market.md). The latter also selects [writing](writing.md) |
| Check indexing or the support for a generated answer | [seo-audit or ai-seo](market.md). With a supplied public HTML snapshot, `--input` adds [presence](presence.md) once |
| Turn a mood into layout decisions or make a poster | [art-direction or canvas](direction.md). Combine for an open visual brief |
| Review a form after submission | [web-review](direction.md) for the critique and [browser](browser.md) for interaction. Add `accessibility` for a standards audit |
| Summarize footage, plan an edit or develop a scene | [video, video-edit or storyboard](video.md) |
| Direct an animation, set up editable Figma layers or build an offline demo | [motion-design, figma-motion or interactive-presentation](motion.md) |
| Animate 2D or spatial graphics, time speech and subtitles or deliver a movie | [motion-graphics, narration-sync or video-render](motion.md). With supplied material `--input` suggests [motion](motion-toolkit.md) once |
| Test assumptions, compare opinions or measure one change | [challenge, council or experiment](decisions.md) |
| Condense a progress report | [concise](decisions.md). Include `write` for an editorial pass |
| Find a capability missing from this host | [find-skills](decisions.md). With a supplied local package, `--input` adds [intake](intake.md) |

Examples from the installed kit follow. An agent can select these without asking the user to run a command.

~~~sh
loomix route content-strategy seo-audit --read
loomix route art-direction canvas --read
loomix route web-review browser --risk permission --read
loomix route video video-edit --read
loomix route challenge experiment --read
~~~

For channel work, load only the relevant section of [Audience](audience.md). Use `content-intelligence` for comparable releases, `audience-retention` for curves, `video-packaging` for a script, thumbnail or chapters and `channel-audit` for feedback and performance. Add `--input` to suggest local tools for supplied material. Nothing runs automatically.

## Reuse and scope

On repeated calls in the same live conversation, pass the previous `guide_key` to `route INTENT --read --known KEY`. The agent must still have that guidance in context. Only a matching route and guide body can yield `guides_unchanged`. The command always evaluates the current state. A pause or uncertain launch still shows recovery guidance. Never carry the key into a new session, after a handoff, or after compacting away the text.

Combine review-only topics with change, feature or ui for implementation. The agent selects UX for research and audit work, localization for resource changes and design-system for component contracts. UI receives a reuse reminder and localized UI gets terminology guidance. Simple prose needs no UX package. `route --help` lists all intents. Tools are suggestions. Only run a reviewed tool with an approved input and authority.

Mode reflects scope and risk. Use `--scope mechanical` for one reversible change or `--scope local` with evidence. Unknown scope defaults to FULL for builds. Declared risks, shared effects, higher levels or active work can raise the mode. Record any rescope in the task. Detected profiles set a minimum. Check hints manually. Use `plan --brief` and `status --brief` for navigation. Open complete records for decisions. On mismatch, pause or UNKNOWN resolve that state before more work. Follow [workflow](workflow.md) and [Orca](orca.md).
