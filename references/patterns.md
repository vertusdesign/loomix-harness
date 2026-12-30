# Choosing and checking agent workflows

Start with the user's decision, the simplest useful check and one accountable owner. Follow the relevant section directly. Use the optional `patterns` command only for an existing, approved record or a local rehearsal. It needs the installed Python core and no service, plugin, network, model or separate agent. No background monitoring or automatic delegation is involved.

Keep the mapping to actual sources private. Use short case-sensitive IDs beginning with an ASCII letter, then up to 63 ASCII letters, digits, hyphens or underscores. Inputs are local UTF-8 JSON up to 1 MiB. Use the exact fields in the linked examples. The checker reports counts, positions starting at 1 and reasons without echoing IDs. Exit 0 means no listed concern, 1 calls for review and 2 rejects the input. A report cannot verify its own inputs, change a gate, grant authority or establish independence.

## Choose a workflow

Use one pass when a direct check can settle the question. Before adding steps, compare expected value of additional evidence with time, token cost, dependency on a particular model, consequences of an error, reversibility and verification effort. Keep a manual fallback. Avoid a persistent loop for a one-off judgment call.

Check context at the decision boundary. Record the goal and exclusions, authoritative version, missing inputs, conflicts, freshness, relevant evidence and remaining room for the next result. Resolve contradictions at the source. Keep raw material outside the instruction layer. Preserve the current requirement, a contrary example and a locator for every decisive figure when reducing context. Recheck the assumptions after a handoff.

| Shape | Start here | Test before adding complexity |
|---|---|---|
| single | One direct action or answer | Does a direct lookup or deterministic calculation settle it? |
| sequence | Ordered stages | State the input, expected result and independent check at each boundary. Stop propagation of an unproven premise. |
| independent | Separate work by evidence or component | Keep one writer per resource. Agree on IDs, units and merge criteria. Verify the combined outcome. |
| alternatives | Compare distinct approaches against one rubric | Hide previous verdicts. Change an assumption or evidence source. Retest the assembled recommendation. |
| adaptive | Bounded refinement against an observable target | Define a stopping test, limits and a reversible fallback before the first attempt. |

Run `loomix patterns choose --input examples/pattern-choice.json` for a [planning example](../examples/pattern-choice.json). `context` is current, missing, stale or conflicting. `verification` is objective, review or none. `effects` is read-only, reversible, external or unknown. Set `isolated` only if attempts cannot interfere. Set `bounded` only with explicit resource and stop limits. Missing context takes precedence. Unknown effects or weak controls call for manual checkpoints. The last three shapes require isolation and bounds for the suggested division of work. An adaptive task with human judgment keeps a person at the checkpoints.

Partitioning can mean separate passes in the same session. Name that limitation. Start no agent, change no model and spend nothing based on a suggestion. Follow [team coordination](teams.md) and [budget controls](budgets.md). For example, examine orders and cash receipts separately, then reconcile returns by cohort before changing a campaign budget.

## Recover a stalled task

Record the observable task state after each attempt. Use durable evidence such as unresolved acceptance cases. A longer explanation or another file edit alone does not reduce the remaining work. Distinguish a slow running process from repeated work. Use [completion events](watch.md) for a process still running.

Run `loomix patterns loop --input examples/pattern-loop.json` on a [bounded trace](../examples/pattern-loop.json). Start with 1–100 distinct requirement IDs. Supply 1–1,000 ordered steps. Each contains the tool ID, a stable state ID, the subset still open, an event and nondecreasing cumulative elapsed milliseconds and tokens. Use measured nonnegative integers. Keep the state ID stable for equivalent evidence. Never include conversation text. Record positive limits for steps (up to 1,000), elapsed milliseconds, tokens and patience in steps (at most the step limit). Measurements and limits cannot exceed 10¹². Without measurements use the method manually.

- Use observed for a normal result. A new low in the number of open requirements resets patience. When patience runs out, recheck the plan. If the latest state and open set already appeared since the last reduction, check for cycling. Otherwise check the measure or approach. Patience is an advisory threshold. In the example two views alternate while cash evidence stays missing. Seek the settlement statement.
- A requirement absent from an earlier open list counts as closed at that step. If it is open again in the latest step, the last changes may have undone finished work. The report counts such requirements in `reopened`. Unless a stronger signal applies, it advises inspecting the regression without waiting for patience to run out. Compare the last state that had it closed with the current one before the next edit.
- Use transient only for a confirmed temporary failure with known effects. Check retry safety, service backoff and remaining budget. Two unresolved transient failures of the same tool suggest pausing that tool. Unrelated successes do not clear it. Check an approved alternative against the same contract or continue unaffected work.
- Use uncertain-write when an action may have taken effect. Reconcile with the authoritative record before any retry. This warning survives later entries. A blocked result needs a concrete blocker, evidence and the smallest missing input. Continue unrelated work.
- Use verified only with separate outcome evidence and no open requirements. Reaching the step, time or token limit ends the attempt. A verified last step that first reaches the limit is in budget. Any step after reaching a limit or after verified, blocked or uncertain-write calls for review. A clean intermediate trace can still have open requirements. Check the returned next step.

For a changed requirement, map the change to the earliest affected decision, recover from the last compatible checkpoint and recheck dependents. An addition can build on compatible work. A withdrawal may invalidate the earlier assumption. Record the last verified observation, missing evidence and next safe check in the [handoff](handoff.md). Do not restore approvals, reset a real budget or drop an unknown effect by splitting traces.

## Reconcile independent reports

Ask one bounded question about one subject revision. Use different evidence paths for the deciding premise. A citation and its syndicated copy share an origin. Two independent calculations over one ledger can check arithmetic but cannot corroborate the ledger. In a chain, verify the information where it was produced and again at the consumer. Two paths that split before a faulty transformation can repeat the same error.

Run `loomix patterns reviews --input examples/pattern-reviews.json` for an [example disagreement](../examples/pattern-reviews.json). List 2–100 distinct required roles, with at most one report per role. Match the revision, role, actor, verdict (support, object or unavailable) and distinct evidence origins (up to 100). Use an empty report list if nobody returned. Slot numbers follow required role order. A stale, unavailable or unsupported verdict is excluded. Shared origins and repeated actors flag the later reports for inspection. Counts describe reports, not independent votes. A single valid objection needs a response even without a competing verdict.

Return the strongest objection with the requirement, source locator, concrete observation, impact and deciding check. Keep missing reviews open. Test a competing explanation against a different primary record. In the example growth sees orders, finance also sees delayed receipts and operations has not responded. State what would change the decision. Preserve the unresolved dependency in the [decision memo](business.md). Keep [native review and admission](admission.md) separate.

## Compare skill behavior

Choose a changed skill, pinned baseline and common rubric before testing. Include intended uses, near misses, quoted commands that must stay inactive, adverse data, a prior failure and held-out tasks. Verify activation in an isolated installation. Pasting instructions into a chat exercises a different path. Keep the host, data, permissions, limits and grading fixed. Alternate order, reset state and compare the same case and trial positions. For local replay use fixed fixtures at unchanged boundaries and actually exercise the changed component. Recheck end-to-end effects separately.

Run `loomix patterns eval --input examples/pattern-eval.json` on [paired observations](../examples/pattern-eval.json). Supply 1–500 distinct case IDs, a boolean expected activation and 2–50 trials per arm in the same order. Record pass for an activated, correct result, fail for an activated wrong result, inactive for no activation, and unknown for missing evidence. Keep every attempt. Either activation on a negative control is an extra trigger. Missing either control class raises a flag.

Read missed triggers, extra triggers and wrong outputs separately. Any-success counts cases with at least one correct attempt. All-success counts those correct in every attempt. These are observed counts among complete cases for that arm, including correct inactivity. Compare denominators. Pairs with an unknown outcome contribute no gain or regression. Each coordinate is [case position, trial position]. One gain never cancels a regression. The example has eight correct results per arm but loses a cash-risk case while improving activation elsewhere.

Inspect the earliest changed decision on a regression. Add the discriminating example, rerun the held-out set and report residual gaps. These counts cannot establish statistical significance or select a winner. Use [benchmarks](benchmark.md) for built-in tasks and [model trials](model-trials.md) for resource comparisons.
