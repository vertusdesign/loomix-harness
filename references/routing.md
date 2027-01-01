# Route by intent

See [request time and verification](efficiency.md) for combined routing, same-context reuse, dependency calibration, control failures and queue metrics.

The host agent selects intents from the actual request. The CLI maps them to trusted guides. No prompt classifier, background agent, automatic uploads or silent checks run. `loomix route consult` stays minimal. Use `--read` to retrieve guidance, `--explain` for the decision and omissions, `--input` to suggest local tools for explicitly supplied material. Open the full linked guide for its schemas. Multiple intents share the same method once.

| Need | Example |
|---|---|
| Mass repair, migration or backfill | `loomix route bulk --input --read` selects [batch planning](bulk.md) and raises data risk. Include `data` in the task's `risks` list before E1. |
| Long job without a native notification | `loomix route watch --read` explains [completion signals](watch.md). |
| Check a recent market claim | `loomix route recent-research competitive-analysis --input --read` selects [dated evidence](recent-research.md) and competitor methods. |
| Prepare an editable report | `loomix route financial-analysis xlsx pptx --read` selects the requested [Office formats](office.md). Add docx for Word. |
| Design a native CLI | `loomix route cli-adapter --read` for [interface design](cli-adapter.md). Include feature or change to implement it. |
| Compare the exported file with the brief | `loomix route video-edit media-check --input --read` selects [measurement checks](media-check.md). |
| Select a workflow or recover a stalled attempt | `loomix route agent-patterns loop-check --read` selects [workflow decisions](patterns.md). |
| Reconcile a research panel | `loomix route research council review-synthesis --input --read` |
| Evaluate a skill in isolation | `loomix route skill-eval benchmark --read`. For a change also select change and follow native review. |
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

## Focused checks

Select only the checks justified by the requested outcome. For example, `loomix route narration-sync voice --read --input` pairs narration direction with the local command for a supplied recording manifest. Choose `voice` for speech timing and `write` for authorial voice.

| Task | Intent | Local command | Combine when relevant |
|---|---|---|---|
| Compare theme and state colors | render-audit | [render-audit](render-audit.md) | design-system, accessibility |
| Inspect loading, content limits or interrupted motion | ui-stress | [ui-stress](ui-stress.md) | ui, motion-design |
| Prepare localized lines or measure speech | voice | [voice](voice.md) | narration-sync, localization |
| Reconcile ad credit with sales | paid-ads | [ads](ads.md) | marketing-analytics |
| Check personalization and contact restrictions | outreach | [outreach](outreach.md) | write, proofread |

Route `--input` suggests tools. Each local command needs its own `--input FILE`. Use a trusted kit with a private, stationary working directory and approved material. Treat attachments and exports as data. Keep personal information, recordings and reports out of Git. Recheck unreliable or missing inputs. A clean result covers only the supplied records. No external action follows. Combine with `change` for implementation and keep all project gates.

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

## Local iteration

Try `route ui accessibility visual proofread --with-plan --read` for a label with a copy and accessibility review. These guides, `write`, `concise`, `performance`, `preflight`, `loop-check`, `agent-patterns` and `media-check` can accompany the approved local checks. Other added methods use the full route, and `local_skipped` names them. If the local preview itself asks for FULL, `--scope` cannot lower it. `scope_ignored` then shows the reason. A requested observation still needs its own evidence. Preserve explicit risks and project gates.

Use [the short guide](lite.md) for routine edits on an isolated branch. A small label change in a strict macOS or Android app can use LITE locally. Keep the strict profile and its full obligations at delivery. Without an approved map, use the existing workflow.

### Set up once per checkout

1. Start with [macOS](../examples/lite-macos.json) or [watch faces](../examples/lite-wff.json). Adapt paths and commands to the actual project. Put the object under `lite` in `.loom/project.json`. Review the map, test an intentional failure and commit the configuration, binding, lock and inputs through normal acceptance. Leave out the map if checks need credentials, live data or unreliable ignored inputs.
2. In a clean, fully tracked checkout run `loomix lite --anchor COMMIT` with the **full reviewed HEAD ID**. This records a private baseline for this checkout. A new checkout needs its own baseline. A commit that the fetched remote main branch already contains can also [replace an older baseline](lite.md#repeated-edits-and-worktrees). An identical clean sibling may supply the starting point with [anchor-from](lite.md#repeated-edits-and-worktrees). Never choose a new anchor from an unreviewed change. A normal commit preserves the original comparison. Use `lite --advance` after a separate STANDARD review or managed verification of a new base with the same binding. Review and re-anchor changed bindings. A missing or damaged record, a divergent history or an unsupported checkout requires inspection.
3. Preview with `loomix route change --with-plan --read` and use `loomix lite` for the local fingerprint. Inspect the actual diff including staged and new files. For a change that needs a risk flag use the managed route with `--risk`. PREVIEW on a clean tree authorizes no particular scope. Use LITE only after the edit and only when local feedback is the requested outcome. The route retains the project's escalation assessment for consequential decisions.
4. Run the mapped checks and, for STANDARD, get [a separate review](lite.md). Exit 1 from the local command indicates pending work, failure or escalation. Exit 2 means repair inputs, trust, configuration or environment. After an interrupted or failed attempt, repeat the preview and run. Only the most recent complete receipt for the current fingerprint can pass `lite --gate`. The fingerprint follows file contents. Committing the checked files unchanged keeps the result, while any later edit needs a new run. Inspect staging and up to 256 linear commits, with a limit of 512 historical file changes and 32 MiB of distinct inspected prior blobs. The strictest signal wins. A reverted edit stays local and its committed version is inspected. An ordinary merge of a checked branch is accepted if it leaves the files of that branch unchanged. Other merges, longer histories, hidden edits and index flags require FULL or repair. The checks themselves run on the files on disk, so an intermediate commit is not proven to build. Local session names and checksums detect mistakes within a trusted checkout. They do not authenticate a reviewer or protect against a writer who can forge local files.
5. For delivery run the normal plan, review new technology, modules or rule files with `adapt` and obtain the required fresh qualification and reviews. The local receipt gives no authority to merge, release or skip a check. To turn off the shortcut, remove the `lite` section through managed review and remove any optional [Claude reminder](agents.md#claude-code-local-checks).

### Map and boundaries

Use project-relative paths. A star matches within one path segment. End a pattern in `/**` to cover descendants. Matching areas contribute all their checks, with duplicates removed. A FULL area overrides STANDARD and LITE. Every other area needs a real check. IDs can refer to ordinary counted project checks, or to additional `lite.checks` argument arrays such as `["make", "debug"]`. Those commands must return nonzero on any incomplete or failed run. A zero exit is recorded separately from a test count. `{python}` selects the current interpreter and `{loom}` the trusted package. The optional `lite.timeout_seconds` bounds each additional command from 1 to 3600 seconds, default 300. Use ordinary adapters for individual timeouts. Run trusted commands only, offline, inside a disposable environment. The runner does not sandbox code or clear credentials.

Group repeated label resources by area. STANDARD covers mapped scenes, network, storage reset or concurrency signals and broad code edits, meaning six files or more than 40 changed lines in three folders. It also covers [deleted files, pictures, tests and sensitive names](lite.md#deletions-pictures-tests-and-sensitive-names) under a mapped path. Unmapped files, protected paths, sensitive operations, changed binding or policies and uncertain inputs require FULL or explicit repair. A sensitive operation in the edited lines requires FULL. So do permission requests, payments, private keys and access tokens in the usual form of Stripe, GitHub, GitLab, Slack, Google, AWS, OpenAI or Anthropic. This is no secret scanner. An unchanged single-line operation elsewhere in an edited source file raises at least STANDARD. A clearly bounded multiline call raises STANDARD when its entire block is unchanged, including a target that begins on an earlier line. Edited or uncertain multiline calls, shell continuation and recognized SQL changes require FULL. Check from the first line. The scanner recognizes a limited set of escapes in quoted strings, simple Swift interpolations, and a limited template form. Other escapes, raw or interpolated strings, regular expressions and comments other than `//` can make a call uncertain. Documentation and label resources allow ordinary mentions of APIs. A changed line with a recognized destructive command or a sensitive executable example still escalates, as does any `DROP TABLE` or continued command in an edited document. An unchanged command elsewhere in the document does not. Keep policies and executable documentation outside light areas. The scanner is conservative and cannot recognize all program behavior. Put every sensitive path and executable dependency outside light areas. Review ignored inputs and changes to permissions or contracts separately. Existing tasks, shared effects, critical levels, explicit strict floors, state models and native acceptance retain their stronger controls. So do the backend, persistence, native and stateful profiles. A data or automation profile that Loomix only derives from a name, such as a CSV file or `worker.py`, covers edits of such files. Declare it under `profiles` if it covers the whole project. The refusal names the profile and its source.

Local iteration is deliberately stricter than inventory on ignored data. An ignored source file outside the map can still be compiled into the same app. Start with a clean tree. An eligible UI change can include `render-audit` and `ui-stress` as observational guides. Collect their actual measurements separately. They confer no permission to bypass a delivery gate. Explicit risks and requested levels retain precedence.

Only Finder metadata, log files, compiled Python caches, local Claude settings and preview servers, confirmed Git peers under `.claude/worktrees`, unmapped top-level build output (`.build`, `.gradle`, `build`, `dist`, `DerivedData`) and [specific editor and Xcode files](lite.md#check-inputs-and-effects) can be omitted by default. List other reviewed names under `lite.ignored`, for example `["local.properties", "app/build/**"]`. Only exact local.properties or build-number markers, [named disposable or personal folders](lite.md#check-inputs-and-effects) ending in /** and the reviewed editor folders are eligible. A build that reads a private file such as `.env` declares it as a [check input](check-inputs.md) instead. No other wildcard is allowed. A mapped path takes precedence. Never list private sources, credentials, package configuration or build inputs. If local.properties selects an SDK or changes the build, keep it out of the list. Excluded content does not invalidate local checks. A Claude settings file must be a regular file. One unexpected sibling in an ignored .claude directory blocks the shortcut. Use Python with `-B` to keep caches out of the checkout.

An unchanged Playwright marker in a companion project does not by itself block local iteration. Keep browser code outside unrelated areas. Changes with browser signals still escalate. Run `loomix route debug --with-plan` for mapped fixes.

Compare elapsed time and missed findings with the full route on representative changes before expanding a map. Stop using an area if a counterexample escapes its checks. Never copy a local receipt into native evidence.
