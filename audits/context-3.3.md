# Loom Lite 3.2.0 and 3.3.0 comparison

This study measured how much Loom itself contributed to startup time and the amount of data an agent received for a specific task. It involved no external models. The study excluded API costs, response quality and actual client context usage.

## Context

| Input or result | 3.2 | 3.3 | Reduction |
|---|---:|---:|---:|
| SKILL.md, whitespace-separated words | 1,014 | 443 | 56% |
| SKILL.md, tokens | 1,453 | 653 | 55% |
| Proofreading, startup instructions and method, tokens | 2,274 | 892 | 61% |
| Initial session check, tokens | 2,240 | 178 | 92% |
| Session check with method selection, tokens | 2,240 | 207 | 91% |

The measurements used tiktoken 0.12.0 with o200k_base. Loom has no dependency on this package. Claude, Gemini and other tokenizers may yield different counts. The proofreading comparison includes the full references/writing.md in 3.2 and the JSON from `route proofread --read` in 3.3. It excludes the manuscript, model response and conversation history.

For reentry, 3.2 used `relay show` together with `--session S6 status`. The two corresponding 3.3 cases each used a single request, `--session S6 status --brief` or `--session S6 route resume`. Brief results omit the full journal, free-form explanations and full requirement text. The agent reads relevant requirements and open findings separately. Retrieving the full history costs more. Some responses grew. For example, `inspect` returned 67 tokens compared with 61 due to the new hints field.

## Runtime

The measurements used Windows and Python 3.13.15. Values are medians of end-to-end time from child process launch to receiving the result. The earlier session check combines two sequential calls. The study used a small test project and excluded the runtime of user project checks.

| Operation | 3.2, ms | 3.3, ms |
|---|---:|---:|
| --version | 122.14 | 55.51 |
| inspect | 122.68 | 56.87 |
| Initial session check | 296.03 | 101.49 |
| Session check and method selection | 292.89 | 128.37 |

## Reproduce the measurements

1. Use verified clones of both tags, the same Python interpreter with `-I -B -X utf8` and separate empty temporary directories. In each directory prepare an independent Git repository with app.py and tests/test_math.py containing one passing unittest. Use the corresponding external scripts/loom.py for each repository.
2. Run `init --goal "Small demonstration"`, `start --task T1` and then `relay open` for A0 and S0. Make six switches using `--session PREVIOUS_SESSION relay switch` with a new worker Ai, session Si and the same reason, “Fixture change”. Number the participants from 0 to 6. Cycle through adapter names codex, claude and gemini and synthetic IDs v0, v1, v2 and fixture-0, fixture-1, fixture-2. Stay at INTAKE without running project programs. No external provider processes are required.
3. For each timing row, warm up each version once. Then measure 15 pairs, alternating version order. Use the monotonic perf_counter and a new process per command. Check for successful completion. Measure the two session checks in separate series. Use an empty unbound directory for the proofreading control.
4. Count tokens with encode_ordinary after converting CRLF to LF. For CLI output strip outer whitespace and join the earlier pair with one LF. Preserve the trailing LF for Markdown. [Individual results](context-3.3.json) include two arrays ordered by version, 3.2 then 3.3. For each version, core lists words, tokens and bytes.

See the [routing rules](../references/routing.md) and [session tests](../tests/test_brief.py) for applicability. Timing gains play no part in acceptance. Fingerprint, evidence freshness and acceptance completeness checks run independently of output length.
