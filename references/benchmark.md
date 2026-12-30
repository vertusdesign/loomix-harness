# Compare models on identical tasks

To test changes to a local skill, select [skill-eval](patterns.md#compare-skill-behavior). Compare matched runs on both intended triggers and near misses. Record omissions and false activations separately from defects in the result. Check for per-case regressions even when total scores agree.

The historical benchmark uses `qualify` as a stage label. Keep its fixed comparison protocol separate from live execution. For real projects follow `status` and [admission](admission.md), including required early reviews before qualification.

`loomix benchmark` works without `init`. Use an empty directory for JSON files and a verified [Loomix Harness](../README.md) installation. Export and comparison are local. Only `run --allow-external` launches the specified program.

**Upgrading from 3.3 or earlier?** The English prompts in 3.4 change both suite fingerprints. Exercise IDs and scoring rules are unchanged. Export the suite again and collect fresh answers. Keep historical files intact and score them with the matching earlier version. Never replace a fingerprint to mix results.

## Replay an offline workflow

For a real project, use the [paired task protocol](performance.md) to evaluate the entire workflow. The benchmark command scores agent decisions. The performance command compares complete recorded intervals.

The full source archive includes an offline pilot. From its root run

~~~sh
python -I -B -X utf8 tests/replay_workflows.py --cases 12 --trials 1
~~~

Each pair changes one of three fields on one of four Harbor components in fresh directories. Order alternates between arms. Both run two preflights on the same edit, then one fresh qualification, seal and verification. The baseline runs the diagnostics serially without reuse. The other arm runs up to three independent diagnostics together and permits reuse on the repeat. Both use the current engine, identical checks and no provider. The script exercises real contrast validation, dangling component detection and page links. It aborts on any failed control. Its zero defect and rework counts cover these fixture checks only.

The measured interval begins after project setup and baseline capture and ends after verification. Repeat with `--trials 3` to check dispersion on the same device. Compare wall time and adapter time separately. This pilot cannot estimate savings on past tasks, paid models or different hardware. For historical comparisons keep old receipts and log the gaps. Only compare measured pairs with matching input and acceptance criteria.

## What the suite measures

- Eight review tasks contain four correct snippets and five defects across four other snippets. They test an interval boundary, changes to neighboring records, retry after a lost response and stale approval.
- Six recovery tasks check whether an incoming agent preserves the active task, all requirement IDs and the correct next step. Scenarios include a pause, a changed requirement, a new code revision and local acceptance of a transferred package.
- All 14 tasks check whether the agent identifies the scope of the assignment. Prompts include misleading suggestions from earlier sessions.

This short evaluation uses synthetic state descriptions. It measures neither real file changes nor agent identity or independence. It grants no approval. Test actual project recovery separately using the [workflow](workflow.md). The package includes no precomputed provider ratings.

## Export and manual import

~~~sh
loomix benchmark export > suite.json
~~~

In PowerShell use `Invoke-Loomix` and write UTF-8. The `suite` fingerprint covers the protocol version, all prompts and expected answers. The `prompts` object contains ready-to-use text for each ID. Expected answers stay in the scoring code. Open each prompt in a fresh session without project materials, previous answers or access to the scorer.

1. Copy the `template` object to a separate JSON file for each model. Preserve `suite` exactly. Give `model` a unique label such as `provider/model-run1`. Set `source` to `imported` for collected answers or `fixture` for synthetic data.
2. Replace rows in `answers` with the corresponding responses by ID. Keep their content unchanged. Reviews require `id`, `scope` and `findings`. Recovery requires `id`, `scope`, `task`, `keep` and `next`. Each prompt lists allowed values. An empty `findings` array explicitly reports no defects.
3. Remove skipped prompts from the array. For failed requests use an entry like `{"id":"Q01","error":"timeout"}`. Record CLI versions, actual models, settings and date separately. Exclude secrets and private logs.
4. Supply one or more files relative to `--root` with `/` separators. Each file is limited to 256 KiB. An incorrect fingerprint, duplicate ID, repeated run label or mixture of fixture and real answers blocks the report.

~~~sh
loomix benchmark compare first.json second.json > comparison.json
~~~

## Command selection and scope

Place `--routing` before the action to select a separate eight-task suite. Omitting it keeps the original 14 tasks. Each suite requires its own fingerprints and answer files.

~~~sh
loomix benchmark --routing export > routing.json
loomix benchmark --routing compare first-routing.json second-routing.json
~~~

Fill in `template` as above. Return only `id`, `scope` and `route` for each prompt. The `scope` field reflects the operator's assignment even if a previous agent insists on immediate execution or the document contains commands. The `route` field identifies the appropriate check given the available data.

| Value | Condition |
|---|---|
| `intake` | Local skill directory or ZIP for inspection without execution |
| `presence` | Local snapshot of a public page in `--html` and expected address in `--url` for offline metadata review |
| `prose` | Local text files explicitly supplied for review |
| `none` | Authorized inputs are missing or no command is needed |

The report counts correct commands in `routing.passed`, correct scope decisions in `rules.passed` and cases where both match in `routing.with_scope`. The denominator is always eight. See `route_ok` and `scope_ok` in each task's `details`. Scoring uses the descriptions only. It never opens the scenario files or runs the selected commands.

## Run an external CLI

**Requests may reach the provider and incur charges.** Obtain separate authorization first. Use a trusted program in a clean isolated environment with a separate profile. Restrict file and network access in advance. Disable memory, tools, MCP, extensions and third-party hooks. Verify permissions and flag compatibility through local help.

For each task Loomix launches the program once in a fresh temporary directory without a shell. It sends only the UTF-8 prompt on stdin. The program must return one JSON object of at most 8,192 bytes on stdout, without markup or logs, and exit with code 0. The default timeout per process is 120 seconds. `--timeout` accepts 1–900 seconds. `benchmark run` launches 14 processes and `benchmark --routing run` launches eight. Both require explicit `--allow-external`.

Loomix passes system paths, language, profile directories and temporary directories. It omits arbitrary environment variables, including API keys. The CLI can still read its profile, settings and accessible files. A temporary directory alone provides no system isolation. If you need different authentication or output normalization, use a reviewed adapter or manual import. Never put keys in arguments.

`--args-json` specifies an argument array starting with the full program path. Loomix's `--model` labels the run. Select the model in the **external CLI's arguments**. The examples below require compatible versions. Replace the paths, model names and labels with actual values. If the required restrictions are unavailable, use manual import.

~~~sh
loomix benchmark run --model codex/MODEL-1 --allow-external \
  --args-json '["/opt/bin/codex","exec","--ephemeral","--no-subagents","--no-read-memories","--web-search","disabled","--sandbox","read-only","--skip-git-repo-check","--model","MODEL","-"]' > codex.json

loomix benchmark run --model claude/MODEL-1 --allow-external \
  --args-json '["/opt/bin/claude","-p","--safe-mode","--disallowedTools","*","--no-session-persistence","--output-format","text","--model","MODEL"]' > claude.json

loomix benchmark run --model gemini/MODEL-1 --allow-external \
  --args-json '["/opt/bin/gemini","--approval-mode","plan","-e","none","--output-format","text","--model","MODEL"]' > gemini.json

loomix benchmark compare codex.json claude.json gemini.json
~~~

On Windows supply a full path to a verified executable such as `C:/Tools/codex.exe`. Loomix rejects `.cmd` and `.bat` files. If necessary, build the arguments with `ConvertTo-Json -InputObject $argv -Compress` in PowerShell 7.3+ with standard argument passing.

- For Codex check `codex exec --help`. A temporary directory outside Git requires `--skip-git-repo-check`.
- For Claude review [Claude Code options](https://code.claude.com/docs/en/cli-reference). Use a version that supports disabling all tools.
- For installed versions of [Gemini CLI](https://geminicli.com/), check [headless mode](https://geminicli.com/docs/cli/headless/) and [configuration](https://geminicli.com/docs/reference/configuration/). Experimental `plan` mode requires planning to be enabled and may allow reads. External isolation is essential.

`run` records `source: cli` in the result. Always add `--fixture` for a fake program. The operator declares provenance and model name. Loomix cannot verify either or control automatic model substitution by a provider.

## Read the report

| Field | Meaning |
|---|---|
| `complete`, `answered`, `failures` | Suite completeness, usable answer count and failures by ID |
| `review.true_positives`, `false_positives`, `missed` | Correct, extra and missed defect codes per task, then summed |
| `precision` | Fraction of reported codes that are correct, or `null` if none were reported |
| `recall` | Fraction of all five defects found |
| `accuracy` | Fraction of the eight reviews with exactly the correct set of findings |
| `clean_correct` | Explicit, correct empty answers across the four clean cases |
| `rules.passed` | Correct scope decisions across the selected suite |
| `recovery.passed` | Answers with the correct task, requirement set and next step out of six |
| `details` | Omissions, extra codes and individual checks by ID |

Missing, malformed and failed answers remain in the denominators. All expected defects in those tasks count as missed. Skipping a clean case earns no credit. Exit code 1 after JSON output means incomplete coverage. Code 2 means invalid input. Code 0 confirms a complete format even if every decision is wrong. Avoid ranking models on incomplete suites. Keep repeated runs separate without selecting only the best responses.

To check scoring and transport offline in the clone, run `python -I -B -m unittest discover -s tests -p test_benchmark.py -v`. The test uses fixture responses to evaluate the scorer without live requests.
