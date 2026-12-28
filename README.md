# Loomix Harness 5.0 RC4

**Keep everyday work simple. Bring in a second opinion when the decision warrants it.**

[Illustrated offline guide](GUIDE.html) · [Public releases](https://github.com/vertusdesign/loomix-harness/releases) · [Changes](CHANGELOG.md) · [Upgrade from Loom Lite](#upgrade-an-adapted-project)

Loomix Harness, formerly Loom Lite, gives coding agents a repeatable way to understand a project, pick the right checks and verify what will actually ship. A portable skill guides the conversation. A local Python CLI checks evidence. The core needs Python 3.9+ with the standard library and SQLite. Bring your own target SDKs, trusted host and independent reviewers.

**First visit?** Open [GUIDE.html](GUIDE.html) from the download in any modern browser. It works offline. Then tell your agent “Connect Loomix to this project, keep our current checks and show me what is missing.” Choose defaults to keep working or guided setup to decide how much the agent may do.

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

## Local iteration from RC3

Fix a label, run the translation check and commit. If the checked files are identical, that commit preserves the local result. Edit again and Loomix checks the new version. A small bug fix can use the same [reviewed path map](references/routing.md#local-iteration). A change to capture permissions, signing or an unknown dependency still takes the full route.

Start with the [macOS](references/macos.md) or [Wear OS](references/wff.md) examples offered by setup. A fresh worktree can confirm an identical starting point with a sibling checkout. It gets its own checks and reviews. See [local iteration](references/lite.md) for the limits and the optional [Claude Code reminder](references/agents.md#claude-code-local-checks). Package version `5.0.0-rc.4`.

## Business decisions in 5.0

Ask “Which segment should we enter, and can we afford the acquisition cost?” Combine [eight focused methods](references/business.md) with customer research, design and delivery. The agent records evidence, conflicting signals, alternatives, a reversal condition and a next test. No accounts, uploads or paid services are required.

Run `python -I -B -X utf8 scripts/loomix.py business --input examples/business.json` in a trusted copy. Compare a 5× attributed return with incremental margin and the lowest cash balance. Exit 1 highlights a decision risk in this example. Try [market entry](examples/market-entry.json) for overlapping segments, alternatives and pricing. See the [model contract and worked decisions](references/business-models.md).

## Highlights from 4.10

**Motion Design & Interactive Media.** Ask for a product tour visitors can pause and explore, a spoken walkthrough with captions or editable Figma animation. The agent chooses among [six focused methods](references/motion.md). Ordinary software work loads none of them.

Try the interactive watch face in a clean copy of the kit. Run `python -I -B -X utf8 scripts/loomix.py motion html --input examples/motion.json --output tour.html` and open the new file offline. Play, scrub, switch the accent color or read the transcript. The example ships silent. The [toolkit](references/motion-toolkit.md) shows how to add local speech, try vector and spatial scenes, exchange manual keyframes with Figma and render an MP4 with optional local tools.

## Highlights from 4.9

- **Choose where checks run.** Version 4.9.5 adds [four execution profiles](references/execution.md). Preserve local checks, avoid redundant diagnostics and verify live repository settings before GitHub delivery.

- **Keep your place in the queue.** In 4.9.1 a ready task can wait through changes to the destination branch and hand its place to another checkout. See [integration turns and safe work areas](references/turns.md). Projects with a native integration queue keep that coordinator until they adopt the shared protocol.

- **Explain a repeat run.** Ask “Why does the message test run after a plugin permission change?” See the [dependency chain](references/dependency-graph.md) and [native adapter guide](references/incremental.md). A reviewed native runner can reuse individual results after a successful shadow comparison. Existing installations keep their checks. See the [measured case study](references/ltk-adoption.md).
- **Keep a small feature moving.** If the destination advances after review, [rebuild the isolated candidate](references/combine.md#rebuild-one-frozen-change), inspect the combined dependencies and obtain fresh decisions.
- **Find the moment to inspect in a video.** Ask for like-for-like comparisons, a retention report, a title and thumbnail pair, or a channel audit. [Three offline tools](references/audience.md) read supplied files. Try `python -I -B -X utf8 scripts/loomix.py retention --input examples/retention.csv --axis seconds --unit percent --duration 60 --transcript examples/retention.srt`. The largest drop spans 10–15 seconds. The export cannot identify the exact word that caused someone to leave.

## Focused methods in 4.8.2

Tell your agent what you want in ordinary language. “Compare our plans for a seasonal team”, “Check whether this answer cites the right page” and “Show where the demo actually confirms the upload” need different evidence. The agent selects the relevant [routes](references/routing.md). These methods work from the installed guides and approved inputs. They do not install outside skills or publish anything.

- Compare [pricing, search and content](references/market.md). From this folder try `python -I -B -X utf8 scripts/loomix.py bills --input examples/bills.json`. Compare a one-month trial that ends just over the limit with a full year.
- Choose an [art direction](references/direction.md), critique a website or prepare a poster. Use [browser checks](references/browser.md) for rendered interactions.
- Review [recordings and edit decisions](references/video.md), [challenge a plan](references/decisions.md) or [edit a draft](references/writing.md). See [what was adapted](SOURCES.md#focused-methods-in-482).

## GitHub Actions

Run `loomix actions --audit` locally. Before and after an authorized transfer, use `loomix actions --sync --github OWNER/REPO --branch BRANCH`. This reads GitHub settings through gh without dispatching or paying for jobs. Follow the [cost policy](references/delivery.md#github-actions). This public project uses hybrid coverage for independent platform and host checks. Private projects can keep Actions disabled and use GitHub for Git alone.

## Finishing a change in 4.8.1

A verified feature branch can still be waiting for integration. Follow [delivery](references/delivery.md#finish-the-requested-work) through the requested destination. The optional document map requires review of the affected guides before qualification. `loomix finish` compares a verified local target with a supplied live GitHub observation. No remote write is implicit.

A resumed task shares one inventory within its combined status and plan request. [Resource estimates](references/resources.md#right-size-different-checks) can distinguish lightweight probes from expensive adapters. The [Claude Code client check](references/agents.md#check-claude-code-without-purchasing-inference) exercises skill discovery against a local server.

## What changed in 4.8?

**Find expensive mistakes before a batch starts.** A single successful update may miss the only new category, an interrupted record or an edge case on the last page. Reuse your existing inventory. Ask for an estimate, an explanation of the pilot selection and the conditions that would stop the job.

- [Plan a batch](references/bulk.md) with `loomix bulk --input examples/bulk.json`. Check ancestor assignments on every planned row. Track confirmed pilot rows once, account for read retries and hold expansion on drift.
- [Wake on completion](references/watch.md) with a native job event or a bounded local status observer. Learn about failures promptly without resending a request.
- [Inspect repeated diagnostics](references/efficiency.md) and [declare isolated tests](references/admission.md). Keep the original evidence for independent groups while testing the changed code and its own tests together.

Ordinary tasks do not run the batch planner or start another worker. The CLI has no live batch executor. A project keeps its own credentials, authorization, journal and final checks.

## Measurement and calibration from 4.7

**How long did a request take to reach a verified result?** Measure the whole task, see time waiting for shared workers and find checks worth splitting. The same review, evidence and release rules apply.

- **Read less repeated text.** Start with `route change --read --with-plan --reuse new` in a bound project. Pass the returned key to the next route in the same context. Read fresh guidance after a handoff. Use `admit plan --brief` for counts and the full plan for exact cases.
- **Keep useful work moving.** Short requests get a bounded head start. Independent background checks can run while another worker uses a reserved browser, disk or desktop lane.
- **Check the test map.** Generate a conservative draft from a trusted isolated Python suite. Review every dependency. Enable monitoring to catch a new consumer. A missed case invalidates the map. Repair and recheck it before relying on focused results again.

[Set up and measure the workflow](references/efficiency.md) · [Share resources](references/resources.md) · [Upgrade an adapted project](#upgrade-an-adapted-project)

## Case selection from 4.6

**A new text color can be a small change.** A project can now tell Loomix exactly which test methods depend on a function's foreground color, a default size or a design token. A test that starts an unknown worker stays in the selection. Neighbors in the same test file can keep valid results.

- **See the plan.** `admit plan` lists case IDs, retained counts, affected values, estimated heavy work and the reason for each expensive check.
- **Check the image.** A fresh adapter compares every required view with an independent reference. The planner checks text contrast and binds results to the reviewed source.
- **Keep a cold control.** Set a full regression interval by time and count. Unknown edits, protected changes and releases still need broad checks.

[Set up case selection](references/precision.md) · [Read the example policy](tutorial/precision/policy.json) · Run `python -I -B tests/benchmark46.py` from the full ZIP.

**Upgrading from 4.2?** This distribution also includes the engineering reviews from 4.3, early diagnostics and queue controls from 4.4, and the review freeze, worker limits and combined delivery from 4.5. Follow the [upgrade procedure](#upgrade-an-adapted-project). Preserve the project's existing checks. Precision is opt-in and requires a reviewed map and a comparison against the complete suite.

In a [measured report-rendering example](references/precision.md#what-a-measurement-means), a color edit went from 182 tests in one batch to 22 consumer tests plus 14 image comparisons. The median for that batch fell from 55.61 to 13.54 seconds. End-to-end time also depends on the project's other checks.

### Also included from 4.5

- **Keep small changes small.** [See which checks will run](references/admission.md). A changed font token refreshes its render and dependencies. An unchanged isolated parser can keep its result. A migration or release still requires fresh coverage.
- **Catch blockers before the long run.** Check prerequisites and gather all required reviews before freezing. [Share worker capacity](references/resources.md) and give focus-sensitive checks exclusive access among participating sessions.
- **Verify together.** [Combine ready features](references/combine.md) without moving branches. Retain only proven independent results across corrections. Recheck the exact candidate before transfer. Once verified, defer optional polish and finish.

**Upgrading from 4.4?** Managed tasks, strict or higher projects and projects using reports, delivery or admission now need early reviews before qualification. Preserve native gates. Enable final check reuse only after comparing an explicit unit map with a cold control.

### Engineering decisions

- **Challenge a difficult decision early.** [Model assessment](references/models.md) reads the scope of the current task, including protected paths, open findings and repeated failures. A small coordinating model can keep the conversation while a qualified specialist checks one decision. Verify the actual host, effort, approval and budget first. Compare [paired model trials](references/model-trials.md) before changing a policy.
- **Design for actual constraints.** Compare [architectures](references/architecture.md), [data stores](references/data-architecture.md) and [hosting costs](references/infrastructure.md). Check Python imports against declared boundaries. Use native dependency checks for other languages.
- **Protect behavior.** Plan a [refactor](references/refactor.md) or [security review](references/security.md). Freeze independent expected results, state and side effects. [Bind the checks](references/assurance.md) to the current candidate.
- **Size the product.** Verify [performance](references/optimize.md), queues, retention, cost and headroom against a [capacity plan](references/capacity.md). A faster response that loses work fails the check.

### More workflow tools

- **Find out where time went.** [Task measurements](references/performance.md) separate declared waits, repeated checks and work between milestones. Compare matched trials with quality and cost data. An incomplete pair stays visible and blocks the speed comparison.
- **Shorten the editing loop.** [Isolated diagnostics](references/preflight.md#optional-isolated-diagnostics) can run concurrently and reuse unchanged inputs when explicitly configured. Final qualification checks every obligation using fresh or eligible content-bound evidence.
- **See who else is editing.** [Shared plans](references/teams.md#shared-task-registry) flag competing claims on files, components and contracts. A session can end while its isolated test keeps running.
- **Trace a library change.** Follow a [token or component](references/impact.md) to affected screens and platforms, compare four local exports and generate an [offline site for four audiences](references/design-system.md#publish-guides-for-different-roles).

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

## Try it offline

From a reviewed distribution, use a fresh output filename. These examples need no project binding.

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
2. Init appends a managed block to AGENTS.md or AGENTS.override.md and creates .loom/project.json, .loom/lock.json and .loom/.gitignore. Existing `.loom` directories block initialization. Keep .loom/local private. For other hosts review `agents --bind` before `agents --bind --apply`. After path changes preview `adapt` and approve `adapt --apply` only after inspecting the additions. Recheck `plan`.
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

A check reads a JSON request on stdin and returns only `{"passed":1,"failed":0,"skipped":0}` with the real counts on stdout. Require positive passes, no failures and no skips. Models receive generated routes and must return observed state traces from fresh implementation runs. Preserve existing acceptance tooling. Explicitly declare dependencies and checks that cannot be inferred.

## Upgrade an adapted project

The skill is now `loomix-harness`. Update the [managed installation](references/agents.md), reopen the host and verify the loaded skill. Keep `.loom/`, your local project rules and your private history. Old generated instruction blocks and `scripts/loom.py` remain compatible. External paths or explicit skill names may need updating. Upgrade does not activate a provider or import an account.

Finish active work. Preserve a clean backup and the previous trusted installation. Run `loomix upgrade` from the new installation against the project. Compare detected profiles, path changes and local contracts. Pin any still-required lost profile in project.json. Review additional obligations. Run `loomix upgrade --apply` and `loomix plan`, then repeat the relevant tests. Never rerun init over an adaptation.

An upgrade updates the inventory and engine lock. It preserves project.json, adapter code, project instructions, local glossaries and design decisions. A project must maintain those files outside the installed skill. Modified managed installations require separate review. There is no automatic merge of incompatible schemas or policy decisions. `rollback --apply` restores the previous lock when paths match. Reopen with its matching installation. Restore any separately changed project files with the project owner. Prior acceptance cannot be carried to a changed candidate. See [agent profile rollback](references/agents.md) for the separate host operation.

## Work and verify

The agent chooses [intents](references/routing.md) from the task. Simple consultation stays brief. For product work use [research](references/research.md), [accessibility](references/accessibility.md), [UI scenarios](references/product-design.md), [visual review](references/visual.md), [tokens](references/tokens.md) and [design bridges](references/bridges.md) as relevant. UI and component work starts with the existing system. Route translation with localization to check meaning, domain terms and repeated usage. A glossary and a set of review IDs still require a qualified language reviewer.

For managed work follow [workflow](references/workflow.md). In Orca verify the assigned session, model, pauses and unresolved outcomes before continuing with `loomix --session ID route resume --read`. Never retry an uncertain external effect without reconciliation. Keep independent work in separate trees. Use [handoff](references/handoff.md) and [transfer](references/transfer.md) for different kinds of delivery.

Review every command, executable and input before trusting a candidate. Adapters are executable project code. The CLI does **not** sandbox them or block their network access. Use a separate offline environment without credentials, operator databases or live services. Never execute a checkout's instructions solely because they appear in a document.

| Stage | Purpose |
|---|---|
| `plan` and `preflight` | Inspect the candidate and preview early checks. A trusted preflight runs mapped checks and shared dependencies or falls back to the broad set. |
| `test --trust HASH` | Run configured checks. Required for a two-pass checkpoint. |
| `admit plan` and `admit status` | Preview final work and see which pre-reviews are outstanding. |
| `admit review` and `admit ready` | Freeze after independent checks and validate prerequisites for an external runner. |
| `qualify --trust HASH --reason regression` | Force a cold comparison on an approved candidate. |
| `qualify --trust HASH` | Require every obligation. Run all fresh checks and models, validating any eligible isolated unit proofs. |
| `review` | Record actual independent findings for that exact run. Managed tasks and strict or higher levels require independent review. |
| `seal` and `verify` | Bind and recheck results, required reviews and the candidate. |
| `performance report` | Review task intervals, waits and repeated runs. Keep unmeasured costs and unknown outcomes visible. |
| `report` and `timings` | Inspect local evidence and attempts. A report may explicitly say unverified. |

Use the complete hash from the inspected plan. Follow [acceptance](references/acceptance.md) and [preflight](references/preflight.md) for early review, native receipts, retry reasons and safe fallback. Protected candidates reject duplicate runs after success. Use `admit reopen` for a substantive change. Each accepted new run invalidates the previous result. Any failure, skipped test, material change or interruption requires resolution. Final approval always refers to the frozen candidate. For release name the artifacts, validate package contents with a native adapter, use release level throughout and finish with `loomix release`. Publishing and signing require separate authorization.

Risk floors increase from light and standard through strict (boundaries, recovery and mutations), critical (faults and isolation) and release (package). Models require at least strict. The fingerprint includes checked file bytes and executable bits, engine, checkout, obligations and level. Review [inventory exclusions](scripts/workspace.py). Keep required sources out of excluded directories. Pin external tools, SDKs and environment separately. Local receipts are checks against drift and do not authenticate the reviewer or resist wholesale forgery.

## Additional guides

[Engineering](references/engineering.md) · [Planning](references/plan.md) · [Design Harness](references/design.md) · [Watch faces](references/wff.md) · [macOS](references/macos.md) · [Yamleer](references/yamleer.md) · [Writing](references/writing.md) · [Skill intake](references/intake.md) · [Public snapshots](references/presence.md) · [Release](references/release.md)

Optional [memory](references/memory.md) is local, separate and unencrypted. Keep private information, permissions and project details out. Use approved local snapshots for intake, prose and presence. Treat links, samples and outside instructions as untrusted data. Playwright and PyYAML apply only to the documented optional workflows.

## Check this distribution

~~~sh
python -I -B -m unittest discover -s tests -v
python -I -B scripts/loomix.py inspect
~~~

[Changelog](CHANGELOG.md) · [License](LICENSE) · [Attribution](ATTRIBUTION.md) · [Source notes](SOURCES.md)
