# Loomix Harness 5.0 RC8

**Keep everyday work simple. Bring in a second opinion when the decision warrants it.**

[Illustrated offline guide](GUIDE.html) · [Public releases](https://github.com/vertusdesign/loomix-harness/releases) · [Changes](CHANGELOG.md) · [Sources and authors](SOURCES.md) · [Upgrade from Loom Lite](#upgrade-an-adapted-project)

Loomix Harness, formerly Loom Lite, gives coding agents a repeatable way to understand a project, pick the right checks and verify what will actually ship. A portable skill guides the conversation. A local Python CLI checks evidence. The core needs Python 3.9+ with the standard library and SQLite. Bring your own target SDKs, trusted host and independent reviewers.

**First visit?** Open [GUIDE.html](GUIDE.html) from the download in any modern browser. It works offline. Then tell your agent “Connect Loomix to this project, keep our current checks and show me what is missing.” Choose defaults to keep working or guided setup to decide how much the agent may do.

**Start here** · [Install](#use-a-trusted-installation) · [Connect](#connect-and-adapt) · [Upgrade or roll back](#upgrade-an-adapted-project) · [Verify a change](#work-and-verify) · [Try the examples](#try-it-offline)

## What changes in RC8

An unchanged file operation with simple quoted arguments can use STANDARD when you edit another line. The scanner recognizes selected escapes, simple Swift interpolation, Python byte strings and dollar-prefixed identifiers. Changed arguments and uncertain call boundaries still require FULL. See [the routing guide](references/routing.md#local-iteration).

## What changes in RC7

A label edit next to an unchanged, clearly bounded file operation can use STANDARD with an independent reviewer. Changing a write destination or leaving the end of the call uncertain requires FULL. This includes punctuation inside a nested template or regular expression on the first line. [See the routing examples](references/lite.md#check-inputs-and-effects).

On macOS, a sandbox that refuses two process probes must still provide evidence that the process group has disappeared. If the check cannot confirm shutdown, [preserve the pending marker](references/workers.md). On Windows, the adapter now accepts a valid test inventory when the system reports the project folder by its short name.

Before opting in to broader [editor exclusions](references/lite.md), keep a copy of the previous project settings for rollback. Existing projects keep their rules.

## What changes in RC6

A short UI edit can keep its mapped checks when you also request proofreading or accessibility review. Loomix counts the lines changed at each step. It still checks earlier versions, including a risky edit that was later undone.

Before starting costly work, use `admit status` to see missing obligations. After qualification, look at `final_pending` for outstanding reviewers. A local pass covers the listed checks. Only `verify` confirms the sealed candidate and its required evidence. Delivery and remote synchronization need separate confirmation.

An incomplete Python test or a changed qualification record blocks acceptance. If a native check fails on identical inputs, its older result cannot be used to finish an interrupted run. See [how to interpret the results](references/admission.md#read-the-result).

## What changes in RC5

A label edit can include a rendered color check and a gesture review in the same local plan. Loomix reads a bounded Git history in batches, including intermediate edits that were later undone. The local route preserves every configured check. Unknown inputs, sensitive effects and release work keep their stronger requirements.

A passing result now depends on [the runner and its inputs](references/check-inputs.md). Recheck after changing an SDK. [Test adapters](references/test-adapters.md) catch unfinished Python fixtures and can verify a JUnit report against a separate case list. If a timed-out child cannot be confirmed stopped, follow [worker recovery](references/workers.md) before retrying.

## Where to verify

| Environment | What the kit checks | What needs its own evidence |
|---|---|---|
| Windows | Local Python suite, contained workers, Git and temporary installations | GUI, device and application checks on the target |
| macOS and Linux | Portable fixtures and platform-specific paths | Native process cleanup, Swift on macOS and the actual installed SDKs. See the release notes for runs on this build. |
| Codex, Claude Code, Gemini, Antigravity and OpenCode | Managed files and project bindings | Client discovery, permissions and actual runtime behavior for each host |
| Orca | Shared state, handoff and simulated provider decisions | A live compatible worktree, real catalog and authorized budget for dispatch |
| Mobile or remote clients | Project guides and exported examples | A separate supported execution host or independently verified local setup |

Use a maintained Python runtime for everyday work. Keep compatibility tests on older interpreters isolated. Read the [current release evidence](https://github.com/vertusdesign/loomix-harness/releases) before relying on a platform.

## Use a trusted installation

Keep Loomix outside the target project. Verify the source, version and dependencies before any execution. Use an approved local checkout of the [repository](https://github.com/vertusdesign/loomix-harness) or a reviewed extracted distribution. Set the path for the current shell.

**Windows PowerShell**

~~~powershell
$dir = 'C:\Tools\loomix-harness'
function Invoke-Loomix { py -3 -I -B -X utf8 "$dir/scripts/loomix.py" @args }
Invoke-Loomix host
Invoke-Loomix agents
~~~

**Linux or macOS**

~~~sh
dir="$HOME/tools/loomix-harness"
loomix() { python3 -I -B -X utf8 "$dir/scripts/loomix.py" "$@"; }
loomix host
loomix agents
~~~

Use `Invoke-Loomix` in place of `loomix` in PowerShell. `host` reports hints. `agents` previews installation. Review the destination and use `agents --agent codex --apply` only when authorized. See [install, update and recover](references/agents.md) for Claude, Gemini, Codex, Antigravity, OpenCode and Orca. Agent hosts differ in how they discover skills. The root [skill](SKILL.md) selects the nested [Loom UX](skills/loom-ux/SKILL.md) skill via routing, even if the host does not enumerate nested skills.

Use a supported local Python environment. Test OS-specific behavior and devices on their real targets. Android as a development host and remote mobile access require separate environment validation. An installed CLI, a declared model and a successful switch provide different kinds of evidence. Use [Orca coordination](references/orca.md) for mixed-provider work and [benchmarking](references/benchmark.md) to evaluate actual answers.

## Connect and adapt

Choose a clean, isolated checkout with no private state. Run from its root or put `--root PATH` before each command. Example for a Python project with offline tests follows.

~~~sh
loomix inspect
loomix setup
loomix init --goal "Restore the latest saved draft after restart" --profile python
loomix doctor
loomix plan
loomix audit
~~~

1. Inspect identifies signals, modules and local instructions. The agent verifies platform, actual product surfaces, audience, languages, devices, state, external effects and risks with the owner. Detection sets a lower bound. See [bootstrap](references/bootstrap.md), [profiles](PROFILES.md) and [rules](scripts/profiles.py).
2. Init appends a managed block to AGENTS.md or AGENTS.override.md and creates .loom/project.json, .loom/lock.json and .loom/.gitignore. Existing `.loom` directories block initialization. Keep .loom/local private. For other hosts review `agents --bind` before `agents --bind --apply`. Added or deleted files need no further step. When the detected languages or profiles change, or a module or rule file appears, preview `adapt` and approve `adapt --apply` only after inspecting the additions. Recheck `plan`.
3. Configure the project goal, explicit profiles, minimum level, native checks, models and artifacts. Add the optional [preflight map](examples/preflight.json) only after tracing actual dependencies. `doctor` reports available tools. `plan` lists checks and gaps. `audit` reports structure and declared coverage and exits 1 for missing obligations. It never proves implementation correctness.

Example of a basic Python configuration with unittest discovery follows. Use this only if the suite actually satisfies both declared obligations.

~~~json
{
  "goal": "Restore the latest saved draft after restart",
  "profiles": ["python"],
  "floor": "standard",
  "checks": [{
    "id": "unit",
    "argv": ["{python}", "-I", "-B", "{loom}/scripts/adapter.py", "unittest", "--start", "tests"],
    "covers": ["python", "regression"]
  }],
  "models": [],
  "artifacts": []
}
~~~

A check reads a JSON request on stdin and returns only `{"passed":1,"failed":0,"skipped":0}` with the real counts on stdout. Require positive passes, no failures and no skips. Models receive generated routes and must return observed state traces from fresh implementation runs. Preserve existing acceptance tooling. For supported fixtures, case selection and XML coverage see [test adapters](references/test-adapters.md).

## Upgrade an adapted project

The skill is now `loomix-harness`. Update the [managed installation](references/agents.md), reopen the host and verify the loaded skill. Keep `.loom/`, your local project rules and your private history. Old generated instruction blocks and `scripts/loom.py` remain compatible. External paths or explicit skill names may need updating. Upgrade does not activate a provider or import an account.

Finish active work. A local task can stay open and repeats its facts and reviews with the new version. Close a shared one first. Preserve a clean backup and the previous trusted installation. Run `loomix upgrade` from the new installation against the project. Compare detected profiles, path changes and local contracts. Pin any still-required lost profile in project.json. On macOS a folder is now identified by the ID of its volume, because the device number can change after a restart. Open tasks and earlier spending are recognized as long as the disk still has the same number. A private model policy keeps its limits until you apply another one. An exact file path in `lite.areas` now also states that somebody checked a sensitive name such as `LoginView.swift`. Look through these entries once. Review additional obligations. Run `loomix upgrade --apply` and `loomix plan`, then repeat the relevant tests. Never rerun init over an adaptation.

An upgrade updates the inventory and engine lock. It preserves project.json, adapter code, project instructions, local glossaries and design decisions. A project must maintain those files outside the installed skill. Modified managed installations require separate review. There is no automatic merge of incompatible schemas or policy decisions. `rollback --apply` restores the previous lock when its technology, modules and rule files still match. Reopen with its matching installation. Restore any separately changed project files with the project owner. Prior acceptance cannot be carried to a changed candidate. See [agent profile rollback](references/agents.md) for the separate host operation.

## What happens in a real task?

| You ask for | Loomix helps the agent |
| --- | --- |
| “Bring our README up to date.” | Check changed claims and links in this session. Escalate only the parts that depend on uncertain behavior. |
| “Can a retry send this notification twice?” | Trace recovery, capture a counterexample and involve an approved specialist for the risky decision. |
| “Start once the other sessions finish.” | [Check session state and background jobs separately](references/teams.md#parallel-work). Continue in a separate worktree when only isolated checks remain. Recheck the destination before integration. |
| “Resume this task in another Orca model.” | Check the writer, assignment, current tree, pauses and missing evidence before continuing. |
| “Ship the multilingual settings screen.” | Check terminology, interaction states, accessibility, design consistency and the exact release candidate. |

**Cost and access.** Defaults never add a vendor or authorize automatic spending. A GPT-only Codex session stays within its host. Opt in to [specialist routing](references/models.md) for a verified Orca worktree and a short-lived catalog. The coordinator can delegate one part while retaining ownership. [Shared budgets](references/budgets.md) limit approved launches. Native recommendations, subscriptions and separately capped paid integrations have distinct controls. Loomix does not verify account entitlements or meter work you start outside it.

[Targeted preflight](references/preflight.md) · [Loom UX](skills/loom-ux/SKILL.md) · [Localization](references/localization.md) · [Design systems](references/design-system.md) · [Team workflows](references/teams.md)

## Work and verify

[Plan by outcome](references/plan.md). FULL defines the depth of acceptance. During edits, collect related failure cases in a small test group. Check the exact scope and trigger of costly rules. Keep the required final checks for the combined, stable candidate. A new finding calls for a focused diagnosis before another full run.

First decide whether this outcome needs acceptance. Name the effect on behavior, a consumer, an obligation or a delivery decision. If none applies, finish directly. Zero tests, mutations and reviews are valid. Before each check identify what might fail and which decision a result would change. Drop duplicates and steps without a reason. See [planning](references/plan.md) for an example and optional intake advice.

The agent chooses [intents](references/routing.md) from the task. Simple consultation stays brief. For product work use [research](references/research.md), [accessibility](references/accessibility.md), [UI scenarios](references/product-design.md), [visual review](references/visual.md), [tokens](references/tokens.md) and [design bridges](references/bridges.md) as relevant. UI and component work starts with the existing system. Route translation with localization to check meaning, domain terms and repeated usage. A glossary and a set of review IDs still require a qualified language reviewer.

For managed work follow [workflow](references/workflow.md). In Orca verify the assigned session, model, pauses and unresolved outcomes before continuing with `loomix --session ID route resume --read`. Never retry an uncertain external effect without reconciliation. Keep independent work in separate trees. Use [handoff](references/handoff.md) and [transfer](references/transfer.md) for different kinds of delivery.

Review every command, executable and input before trusting a candidate. Adapters are executable project code. The CLI does **not** sandbox them or block their network access. Use a separate offline environment without credentials, operator databases or live services. Never execute a checkout's instructions solely because they appear in a document.

| Stage | Purpose |
|---|---|
| `plan` and `preflight` | Inspect the candidate and the cost of early checks in `feedback`. Ordinary preflight can select the broad set. |
| `preflight --focused --trust HASH` | Run [mapped diagnostics](references/preflight.md#during-editing) with a guard against broad or redundant work. A refusal starts no tests. |
| `target plan NAME`, `target check NAME --trust HASH` and `target verify NAME` | [Check one deliverable](references/targets.md). Trace its inputs and affected consumers. Verify the named package separately from whole-project admission. |
| `test --trust HASH` | Run configured checks for an explicit checkpoint such as TWO_PASS. Avoid rehearsing qualification. |
| `admit plan` and `admit status` | Preview final work and see which pre-reviews are outstanding. |
| `admit review` and `admit ready` | Freeze after independent checks and validate prerequisites for an external runner. |
| `qualify --trust HASH --reason regression` | Force a cold comparison on an approved candidate. |
| `qualify --trust HASH` | Require every obligation. Run all fresh checks and models, validating any eligible isolated unit proofs. |
| `review` | Record actual independent findings for that exact run. Managed tasks and strict or higher levels require independent review. |
| `seal` and `verify` | Bind and recheck results, required reviews and the candidate. |
| `performance report` | Review task intervals, waits and repeated runs. Keep unmeasured costs and unknown outcomes visible. |
| `report` and `timings` | Inspect local evidence and attempts. A report may explicitly say unverified. |

Use the complete hash from the inspected plan. Follow [acceptance](references/acceptance.md) and [preflight](references/preflight.md) for early review, native receipts, retry reasons and safe fallback. Protected candidates reject duplicate runs after success. Use `admit reopen` for a substantive change. Each accepted new run invalidates the previous result. Any failure, skipped test, material change or interruption requires resolution. Final approval always refers to the frozen candidate. For release name the artifacts, validate package contents with a native adapter, use release level throughout and finish with `loomix release`. Publishing and signing require separate authorization.

Risk floors increase from light and standard through strict (boundaries, recovery and mutations), critical (faults and isolation) and release (package). Models require at least strict. The fingerprint includes checked file bytes and executable bits, engine, checkout, obligations and level. Review [inventory exclusions](scripts/workspace.py). Keep required sources out of excluded directories. Declare [material inputs](references/check-inputs.md) and pin transitive tools, SDK contents and dependencies separately. Local receipts are checks against drift and do not authenticate the reviewer or resist wholesale forgery.

## Try it offline

From a reviewed distribution, use a fresh output filename. These examples need no project binding. Where only `python3` exists, as on macOS and many Linux systems, use it in place of `python`. On Windows you can use `py -3`.

~~~sh
python -I -B -X utf8 scripts/loomix.py --version
python -I -B -X utf8 scripts/loomix.py route ux-research --read
python -I -B -X utf8 scripts/loomix.py architecture --input examples/architecture.json
python -I -B -X utf8 scripts/loomix.py capacity --input examples/capacity.json
python -I -B -X utf8 scripts/loomix.py assurance --input examples/assurance.json
python -I -B -X utf8 scripts/loomix.py model-trials --input examples/trials.json
python -I -B -X utf8 scripts/loomix.py --root examples/workshop design
python -I -B -X utf8 scripts/loomix.py system --input examples/system.json --output index.html
python -I -B -X utf8 scripts/loomix.py system --input examples/system.json --output index.html --check
~~~

Open index.html offline. The Harbor example demonstrates theme tokens, components, failure and recovery, writing, platforms and releases. The same file can be hosted on a domain or under a subpath after approval. [Guide and schema](references/design-system.md).

Try these additional offline examples in a fresh copy. The comparison uses fictional data to explain the report. To run a measured paired pilot with the full source checkout, see [the replay instructions](references/benchmark.md#replay-an-offline-workflow).

~~~sh
python -I -B -X utf8 scripts/loomix.py performance compare examples/performance-baseline.json examples/performance-loomix.json
python -I -B -X utf8 scripts/loomix.py impact --input examples/impact.json --system examples/system.json --change blue-600 --check
python -I -B -X utf8 scripts/loomix.py system --input examples/system.json --site harbor
python -I -B -X utf8 scripts/loomix.py system --input examples/system.json --site harbor --check
~~~

The watch study and multilingual examples intentionally return **exit 1**. The watch study has contrary evidence. The multilingual example awaits human and device review. Passing `examples/impact-code.json` as the code snapshot with `--check` also returns **exit 1** because its component API differs. Exit 2 indicates invalid input or execution failure.

~~~sh
python -I -B -X utf8 scripts/loomix.py study --input examples/study.json
python -I -B -X utf8 scripts/loomix.py localization --input examples/localization.json
~~~

## Local iteration with Git

Fix a label, run the translation check and commit. If the checked files are identical, that commit preserves the local result. Edit again and Loomix checks the new version. A small bug fix can use the same [reviewed path map](references/routing.md#local-iteration). A change to capture permissions, signing or an unknown dependency still takes the full route.

Start with the [macOS](references/macos.md) or [Wear OS](references/wff.md) examples offered by setup. A fresh worktree can confirm an identical starting point with a sibling checkout. It gets its own checks and reviews. See [local iteration](references/lite.md) for the limits and the optional [Claude Code reminder](references/agents.md#claude-code-local-checks). Package version `5.0.0-rc.8`.

## What changes in RC4

Ask about a specific failure. Loomix selects the relevant guide and can check a local example with the supplied data. You can try each command from the extracted kit with `python -I -B -X utf8 scripts/loomix.py` followed by the arguments below.

| Question | Try it |
|---|---|
| Did the dark theme change the label on the busy button? | [Compare four states](references/render-audit.md) with `render-audit --input examples/render-audit.json --system examples/system.json`. Explore the [offline UI lab](examples/ui-lab.html) in your browser. |
| Can a late response move the button under my finger? | [Check layout and interaction](references/ui-stress.md) with `ui-stress --input examples/ui-stress.json`. For a moving control add the gesture profile. |
| Will a translated line fit its scene? | [Check a script](references/voice.md) with `voice --input examples/voice.json`. Add approved local WAV files to measure real timing. |
| Did two ad platforms take credit for one sale? | [Reconcile claims](references/ads.md) with `ads --input examples/ads.csv`. The example exits 1 to flag a shared order. |
| Is the draft still the one I reviewed? | [Check a fictional draft](references/outreach.md) with `outreach --input examples/outreach.json`. Try editing the subject. |

The five checks run offline. They use no external accounts and grant no permission to send, synthesize, spend or publish. See [routing](references/routing.md#focused-checks) and [sources](SOURCES.md#five-local-checks-in-50-rc4).

## Business decisions in 5.0

Ask “Which segment should we enter, and can we afford the acquisition cost?” Combine [eight focused methods](references/business.md) with customer research, design and delivery. The agent records evidence, conflicting signals, alternatives, a reversal condition and a next test. No accounts, uploads or paid services are required.

Run `python -I -B -X utf8 scripts/loomix.py business --input examples/business.json` in a trusted copy. Compare a 5× attributed return with incremental margin and the lowest cash balance. Exit 1 highlights a decision risk in this example. Try [market entry](examples/market-entry.json) for overlapping segments, alternatives and pricing. See the [model contract and worked decisions](references/business-models.md).

## Check an agent workflow offline

In the development source after RC8, ask “We keep trying the same change. What evidence would let us move on?” Use [four focused methods](references/patterns.md) directly or supply local observations. The optional checks run without setup, third-party packages, external services or model calls.

~~~sh
python -I -B -X utf8 scripts/loomix.py route agent-patterns loop-check --read
python -I -B -X utf8 scripts/loomix.py patterns choose --input examples/pattern-choice.json
python -I -B -X utf8 scripts/loomix.py patterns loop --input examples/pattern-loop.json
python -I -B -X utf8 scripts/loomix.py patterns reviews --input examples/pattern-reviews.json
python -I -B -X utf8 scripts/loomix.py patterns eval --input examples/pattern-eval.json
~~~

The last three examples intentionally return 1 for repeated work, a missing reviewer and a regression hidden by an equal overall score. They are independent commands. No action is started or approved.

## Recent evidence and editable outputs

In the development source after RC8, try `loomix route recent-research competitive-analysis xlsx pptx --read`. Trace a claim from [dated evidence](references/recent-research.md) into a source workbook and slides. Add docx for a [Word brief](references/office.md). For a software integration start with [cli-adapter](references/cli-adapter.md). For a video compare targets with a [measurement report](references/media-check.md).

~~~sh
python -I -B -X utf8 scripts/loomix.py signals --input examples/signals.json
python -I -B -X utf8 scripts/loomix.py media-check --input examples/media-check.json
~~~

Both examples intentionally exit 1. One contains repeated and contrary evidence. The other has a rate mismatch, missing audio peak and no matching export. The tools operate on supplied reports. They do not search platforms or decode video.

## Motion Design & Interactive Media

Ask for a product tour visitors can pause and explore, a spoken walkthrough with captions or editable Figma animation. The agent chooses among [six focused methods](references/motion.md). Ordinary software work loads none of them.

Try the interactive watch face in a clean copy of the kit. Run `python -I -B -X utf8 scripts/loomix.py motion html --input examples/motion.json --output tour.html` and open the new file offline. Play, scrub, switch the accent color or read the transcript. The example ships silent. The [toolkit](references/motion-toolkit.md) shows how to add local speech, try vector and spatial scenes, exchange manual keyframes with Figma and render an MP4 with optional local tools.

## Execution, delivery and reuse

- **Choose where checks run.** Version 4.9.5 adds [four execution profiles](references/execution.md). Preserve local checks, avoid redundant diagnostics and verify live repository settings before GitHub delivery.

- **Keep your place in the queue.** In 4.9.1 a ready task can wait through changes to the destination branch and hand its place to another checkout. See [integration turns and safe work areas](references/turns.md). Projects with a native integration queue keep that coordinator until they adopt the shared protocol.

- **Explain a repeat run.** Ask “Why does the message test run after a plugin permission change?” See the [dependency chain](references/dependency-graph.md) and [native adapter guide](references/incremental.md). A reviewed native runner can reuse individual results after a successful shadow comparison. Existing installations keep their checks. Inspect [component boundaries](references/components.md) with `loomix components --changed src/price.py`.
- **Keep a small feature moving.** If the destination advances after review, [rebuild the isolated candidate](references/combine.md#rebuild-one-frozen-change), inspect the combined dependencies and obtain fresh decisions.
- **Find the moment to inspect in a video.** Ask for like-for-like comparisons, a retention report, a title and thumbnail pair, or a channel audit. [Three offline tools](references/audience.md) read supplied files. Try `python -I -B -X utf8 scripts/loomix.py retention --input examples/retention.csv --axis seconds --unit percent --duration 60 --transcript examples/retention.srt`. The largest drop spans 10–15 seconds. The export cannot identify the exact word that caused someone to leave.

## Focused methods

Tell your agent what you want in ordinary language. “Compare our plans for a seasonal team”, “Check whether this answer cites the right page” and “Show where the demo actually confirms the upload” need different evidence. The agent selects the relevant [routes](references/routing.md). These methods work from the installed guides and approved inputs. They do not install outside skills or publish anything.

- Compare [pricing, search and content](references/market.md). From this folder try `python -I -B -X utf8 scripts/loomix.py bills --input examples/bills.json`. Compare a one-month trial that ends just over the limit with a full year.
- Choose an [art direction](references/direction.md), critique a website or prepare a poster. Use [browser checks](references/browser.md) for rendered interactions.
- Review [recordings and edit decisions](references/video.md), [challenge a plan](references/decisions.md) or [edit a draft](references/writing.md). See [what was adapted](SOURCES.md#focused-methods-in-482).

## GitHub Actions

Run `loomix actions --audit` locally. Before and after an authorized transfer, use `loomix actions --sync --github OWNER/REPO --branch BRANCH`. This reads GitHub settings through gh without dispatching or paying for jobs. Follow the [cost policy](references/delivery.md#github-actions). This public project uses hybrid coverage for independent platform and host checks. Private projects can keep Actions disabled and use GitHub for Git alone.

## Engineering decisions

- **Challenge a difficult decision early.** [Model assessment](references/models.md) reads the scope of the current task, including protected paths, open findings and repeated failures. A small coordinating model can keep the conversation while a qualified specialist checks one decision. Verify the actual host, effort, approval and budget first. Compare [paired model trials](references/model-trials.md) before changing a policy.
- **Design for actual constraints.** Compare [architectures](references/architecture.md), [data stores](references/data-architecture.md) and [hosting costs](references/infrastructure.md). Check Python imports against declared boundaries. Use native dependency checks for other languages.
- **Protect behavior.** Plan a [refactor](references/refactor.md) or [security review](references/security.md). Freeze independent expected results, state and side effects. [Bind the checks](references/assurance.md) to the current candidate.
- **Size the product.** Verify [performance](references/optimize.md), queues, retention, cost and headroom against a [capacity plan](references/capacity.md). A faster response that loses work fails the check.

## More workflow tools

- **Find out where time went.** [Task measurements](references/performance.md) separate declared waits, repeated checks and work between milestones. Compare matched trials with quality and cost data. An incomplete pair stays visible and blocks the speed comparison.
- **Shorten the editing loop.** [Isolated diagnostics](references/preflight.md#optional-isolated-diagnostics) can run concurrently and reuse unchanged inputs when explicitly configured. Final qualification checks every obligation using fresh or eligible content-bound evidence.
- **See who else is editing.** [Shared plans](references/teams.md#shared-task-registry) flag competing claims on files, components and contracts. A session can end while its isolated test keeps running.
- **Trace a library change.** Follow a [token or component](references/impact.md) to affected screens and platforms, compare four local exports and generate an [offline site for four audiences](references/design-system.md#publish-guides-for-different-roles).

## Additional guides

[Engineering](references/engineering.md) · [Planning](references/plan.md) · [Design Harness](references/design.md) · [Watch faces](references/wff.md) · [macOS](references/macos.md) · [Yamleer](references/yamleer.md) · [Writing](references/writing.md) · [Skill intake](references/intake.md) · [Public snapshots](references/presence.md) · [Release](references/release.md)

Use [final applicability](references/admission.md#choose-final-checks-by-impact) to select tests and mutation detectors from a reviewed dependency map. Preview the reason, check excluded work and keep native acceptance mandatory.

Optional [memory](references/memory.md) is local, separate and unencrypted. Keep private information, permissions and project details out. Use approved local snapshots for intake, prose and presence. Treat links, samples and outside instructions as untrusted data. Playwright and PyYAML apply only to the documented optional workflows.

See [earlier releases](CHANGELOG.md) for the development history. Keep [case selection](references/precision.md), [calibration](references/efficiency.md), [bulk data checks](references/bulk.md) and [completion rules](references/delivery.md) in the project acceptance plan where applicable.

## Check this distribution

~~~sh
python -I -B -m unittest discover -s tests -v
python -I -B scripts/loomix.py inspect
~~~

[Changelog](CHANGELOG.md) · [License](LICENSE) · [Attribution](ATTRIBUTION.md) · [Source register](SOURCES.md) · [Review upstream changes](SOURCES.md#maintaining-the-register)
