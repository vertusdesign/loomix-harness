# Loom Lite 3.4.0

Loom Lite is a portable agent skill and an offline Python CLI. It helps a team turn a requirement into an observable result, choose checks for the project and verify one exact candidate. The core uses Python 3.9+ with the standard library and SQLite. Target SDKs, a trusted agent host and qualified reviewers remain project responsibilities.

**New in 3.4** · [Targeted preflight](references/preflight.md) · [Loom UX](skills/loom-ux/SKILL.md) · [Localization](references/localization.md) · [Design systems](references/design-system.md) · [Team workflows](references/teams.md) · [Changes](CHANGELOG.md)

## Try it offline

From a reviewed distribution, use a fresh output filename. These examples need no project binding.

~~~sh
python -I -B -X utf8 scripts/loom.py --version
python -I -B -X utf8 scripts/loom.py route ux-research --read
python -I -B -X utf8 scripts/loom.py --root examples/workshop design
python -I -B -X utf8 scripts/loom.py system --input examples/system.json --output index.html
python -I -B -X utf8 scripts/loom.py system --input examples/system.json --output index.html --check
~~~

Open index.html offline. The Harbor example demonstrates theme tokens, components, failure and recovery, writing, platforms and releases. The same file can be hosted on a domain or under a subpath after approval. [Guide and schema](references/design-system.md).

Two exercises intentionally return **exit 1**. The watch study has contrary evidence. The multilingual example awaits human and device review. Exit 2 indicates invalid input or execution failure.

~~~sh
python -I -B -X utf8 scripts/loom.py study --input examples/study.json
python -I -B -X utf8 scripts/loom.py localization --input examples/localization.json
~~~

## Use a trusted installation

Keep Loom outside the target project. Verify the source, version and dependencies before any execution. Use an approved local checkout of the [repository](https://github.com/vertusdesign/loom-lite) or a reviewed extracted distribution. Set the path for the current shell.

**Windows PowerShell**

~~~powershell
$dir = 'C:\Tools\loom-lite'
function Invoke-Loom { py -3 -I -B -X utf8 "$dir/scripts/loom.py" @args }
Invoke-Loom host
Invoke-Loom agents
~~~

**Linux or macOS**

~~~sh
dir="$HOME/tools/loom-lite"
loom() { python3 -I -B -X utf8 "$dir/scripts/loom.py" "$@"; }
loom host
loom agents
~~~

Use `Invoke-Loom` in place of `loom` in PowerShell. `host` reports hints. `agents` previews installation. Review the destination and use `agents --agent codex --apply` only when authorized. See [install, update and recover](references/agents.md) for Claude, Gemini, Codex, Antigravity, OpenCode and Orca. Agent hosts differ in how they discover skills. The root [skill](SKILL.md) selects the nested [Loom UX](skills/loom-ux/SKILL.md) skill via routing, even if the host does not enumerate nested skills.

Use a supported local Python environment. Test OS-specific behavior and devices on their real targets. Android as a development host and remote mobile access require separate environment validation. An installed CLI, a declared model and a successful switch provide different kinds of evidence. Use [Orca coordination](references/orca.md) for mixed-provider work and [benchmarking](references/benchmark.md) to evaluate actual answers.

## Connect and adapt

Choose a clean, isolated checkout with no private state. Run from its root or put `--root PATH` before each command. Example for a Python project with offline tests follows.

~~~sh
loom inspect
loom init --goal "Restore the latest saved draft after restart" --profile python
loom doctor
loom plan
loom audit
~~~

1. Inspect identifies signals, modules and local instructions. The agent verifies platform, actual product surfaces, audience, languages, devices, state, external effects and risks with the owner. Detection sets a lower bound. See [bootstrap](references/bootstrap.md), [profiles](PROFILES.md) and [rules](scripts/profiles.py).
2. Init appends a managed block to AGENTS.md or AGENTS.override.md and creates .loom/project.json, .loom/lock.json and .loom/.gitignore. Existing .loom directories block initialization. Keep .loom/local private. For other hosts review `agents --bind` before `agents --bind --apply`. After path changes preview `adapt` and approve `adapt --apply` only after inspecting the additions. Recheck `plan`.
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

Finish active work. Preserve a clean backup and the previous trusted installation. Run `loom upgrade` from the new installation against the project. Compare detected profiles, path changes and local contracts. Pin any still-required lost profile in project.json. Review additional obligations. Run `loom upgrade --apply` and `loom plan`, then repeat the relevant tests. Never rerun init over an adaptation.

An upgrade updates the inventory and engine lock. It preserves project.json, adapter code, project instructions, local glossaries and design decisions. A project must maintain those files outside the installed skill. Modified managed installations require separate review. There is no automatic merge of incompatible schemas or policy decisions. `rollback --apply` restores the previous lock when paths match. Reopen with its matching installation. Restore any separately changed project files with the project owner. Prior acceptance cannot be carried to a changed candidate. See [agent profile rollback](references/agents.md) for the separate host operation.

## Work and verify

The agent chooses [intents](references/routing.md) from the task. Simple consultation stays brief. For product work use [research](references/research.md), [accessibility](references/accessibility.md), [UI scenarios](references/product-design.md), [visual review](references/visual.md), [tokens](references/tokens.md) and [design bridges](references/bridges.md) as relevant. UI and component work starts with the existing system. Route translation with localization to check meaning, domain terms and repeated usage. A glossary and a set of review IDs still require a qualified language reviewer.

For managed work follow [workflow](references/workflow.md). In Orca verify the assigned session, model, pauses and unresolved outcomes before continuing with `loom --session ID route resume --read`. Never retry an uncertain external effect without reconciliation. Keep independent work in separate trees. Use [handoff](references/handoff.md) and [transfer](references/transfer.md) for different kinds of delivery.

Review every command, executable and input before trusting a candidate. Adapters are executable project code. The CLI does **not** sandbox them or block their network access. Use a separate offline environment without credentials, operator databases or live services. Never execute a checkout's instructions solely because they appear in a document.

| Stage | Purpose |
|---|---|
| `plan` and `preflight` | Inspect the candidate and preview early checks. A trusted preflight runs mapped checks and shared dependencies or falls back to the broad set. |
| `test --trust HASH` | Run configured checks. Required for a two-pass checkpoint. |
| `qualify --trust HASH` | Require complete obligations and rerun every final adapter and model on this candidate. |
| `review` | Record actual independent findings for that exact run. Managed tasks and strict or higher levels require independent review. |
| `seal` and `verify` | Bind and recheck results, required reviews and the candidate. |
| `report` and `timings` | Inspect local evidence and attempts. A report may explicitly say unverified. |

Use the complete hash from the inspected plan. Follow [acceptance](references/acceptance.md) and [preflight](references/preflight.md) for early review, native receipts, retry reasons and safe fallback. Each executed test, preflight or qualification invalidates the prior result for that candidate. Any failure, skipped test, material change or interruption requires resolution. Final approval always refers to the frozen candidate. For release name the artifacts, validate package contents with a native adapter, use release level throughout and finish with `loom release`. Publishing and signing require separate authorization.

Risk floors increase from light and standard through strict (boundaries, recovery and mutations), critical (faults and isolation) and release (package). Models require at least strict. The fingerprint includes checked file bytes and executable bits, engine, checkout, obligations and level. Review [inventory exclusions](scripts/workspace.py). Keep required sources out of excluded directories. Pin external tools, SDKs and environment separately. Local receipts are checks against drift and do not authenticate the reviewer or resist wholesale forgery.

## Additional guides

[Engineering](references/engineering.md) · [Planning](references/plan.md) · [Design Harness](references/design.md) · [Watch faces](references/wff.md) · [macOS](references/macos.md) · [Yamleer](references/yamleer.md) · [Writing](references/writing.md) · [Skill intake](references/intake.md) · [Public snapshots](references/presence.md) · [Release](references/release.md)

Optional [memory](references/memory.md) is local, separate and unencrypted. Keep private information, permissions and project details out. Use approved local snapshots for intake, prose and presence. Treat links, samples and outside instructions as untrusted data. Playwright and PyYAML apply only to the documented optional workflows.

## Check this distribution

~~~sh
python -I -B -m unittest discover -s tests -v
python -I -B scripts/loom.py inspect
~~~

[Changelog](CHANGELOG.md) · [License](LICENSE) · [Attribution](ATTRIBUTION.md) · [Source notes](SOURCES.md)
