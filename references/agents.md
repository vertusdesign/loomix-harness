# Connect agents

Run these commands from a **verified Loom Lite clone** in the terminal of the user who runs the agent. Here `loom` means `python -I -B -X utf8 /path/to/loom-lite/scripts/loom.py`. Use `py -3` on Windows or `python3` on macOS and Linux. Never run an installer from an untrusted project. Verify the clone's version and contents first. The `--root` option selects the project and leaves the installation source unchanged.

## Detect and preview

~~~sh
loom host
loom agents
loom agents --agent codex --agent claude
loom agents --agent codex --agent claude --apply
~~~

`host` works before `init`. The `cli` field indicates a name found in an absolute directory on PATH. The `session` field indicates an environment signal. The `detected` field lists automatic selections. Output uses flags and relative paths. Detection launches no agents and makes no checks of credentials, authorization, active policies or skill loading. PATH names and environment variables can mislead. Specify `--agent` explicitly for apps without a CLI, remote sessions or custom launchers.

By default `agents` selects the detected agents. Repeated `--agent` options replace that list. Check `selected`, `destinations`, `action` and the `package` fingerprint before using `--apply`. A preview leaves files unchanged. Each invocation recalculates the selection and fingerprint. For reproducibility specify the exact agents and keep the clone unchanged.

| Selection | Detection names | Skill directory in profile | Project rules |
|---|---|---|---|
| `codex` | `codex` | `~/.agents/skills/loom-lite` | [AGENTS.md or nonempty AGENTS.override.md](https://developers.openai.com/codex/guides/agents-md/) |
| `claude` | `claude` | `~/.claude/skills/loom-lite` | [CLAUDE.md](https://code.claude.com/docs/en/memory) |
| `gemini` | `gemini` | `~/.agents/skills/loom-lite` | [GEMINI.md](https://geminicli.com/docs/cli/gemini-md/) |
| `antigravity` | `agy`, `antigravity` | `~/.gemini/config/skills/loom-lite` | [AGENTS.md](https://antigravity.google/docs/rules/) |
| `opencode` | `opencode` | `~/.config/opencode/skills/loom-lite` | [AGENTS.md](https://opencode.ai/docs/instructions/) |
| `orca` | `orca-ide`, `orca.cmd` on Windows, `orca` on macOS, session signals | `~/.agents/skills/loom-lite` | Actual provider's rules |

[Codex](https://developers.openai.com/codex/skills/) and [Gemini CLI](https://geminicli.com/docs/cli/skills/) read a shared directory. [Orca](https://orca.dev/docs/cli/skills) displays skills from it. A single installation, update or rollback affects all readers even if you select just one. On Linux a screen reader also uses the name `orca`, so check for [orca-ide](https://orca.dev/docs/install). Managed work requires providers, their own permissions and a [separate handoff workflow](orca.md).

[Claude Code](https://code.claude.com/docs/en/skills), [Antigravity](https://antigravity.google/docs/skills/) and [OpenCode](https://opencode.ai/docs/skills/) use separate directories. The command targets standard local profiles. It does not read agent configuration, move an old clone in `~/.codex/skills` or redirect installation through configuration variables. Check the actual path in the client if you changed the configuration, work in another environment or see duplicate skill names. Open a new session and confirm that the intended copy loaded. Local installation leaves cloud servers and other machines unchanged.

## Bind a project

Review the [onboarding rules](bootstrap.md) first. For a new project start with `inspect` and `init`. For an existing binding check its version with `upgrade`. Substitute your project path in this example.

~~~sh
loom --root ./project agents --bind --agent claude --agent gemini
loom --root ./project agents --bind --agent claude --agent gemini --apply
loom --root ./project adapt
loom --root ./project adapt --apply
loom --root ./project plan
~~~

`--bind` appends brief instructions to project rule files and refers to the effective Codex file. It preserves existing bytes and recognizes its own block on repeat runs. An active task, modified block, link or case conflict stops the write. Review the diff before `adapt --apply`. Rule changes require fresh acceptance. After a crash compare files with the original copy and preview again. To undo changes restore only the agreed instruction edits and check `adapt`. Installation rollback is separate.

If the root lacks `CLAUDE.md` but `.claude/CLAUDE.md` exists, Loom appends to the latter. Personal `CLAUDE.local.md` files stay unchanged.

## Update, roll back and recover

From a new verified clone, repeat `agents` with the same selections. A `current` result means the files match. For `update`, inspect the changes and use `--apply`. After updating the skill, review the project's `upgrade` as described in the [README](../README.md). Coordinate with active sessions. Never replace the skill while its code is running.

~~~sh
loom agents --agent claude --rollback
loom agents --agent claude --rollback --apply
~~~

`restore` goes back one version. After an initial install, `deactivate` moves the copy to a local archive. Each new `--rollback --apply` takes another step. Restore the corresponding project lock version separately.

`~/.loom-lite-installs` holds archives and the pending change journal. If an interruption leaves `pending.json`, run `loom agents --recover`, review the list and run `loom agents --recover --apply` to restore the previous state of all affected directories. If a file has changed, restore an agreed copy from backup. Never edit receipts by hand. Unused copies may remain in the archive after a failure. Use a private home directory and keep the archive and skills on the same filesystem. The package uses an explicit file list. Checksums help detect local changes. Users verify the authenticity of the source.

## Runtime environment

`host` detects Windows, macOS, Linux, WSL and Android. It checks for Python 3.9+, an in-memory SQLite query, a locking function and signs of subprocess support. Tool flags indicate PATH availability only. For WSL and SSH, run the check where the agent runs. Verify write permissions and actual locking behavior with a test project in the same environment.

On [Android](https://docs.python.org/3/using/android.html), distinguish embedded Python from a terminal environment. In Termux use a private home directory. Check `host` and run a trial in a temporary project. Loom conservatively flags the embedded environment as having limited subprocess support. If SQLite, locking, command execution or a required CLI is unavailable, move the checks to a prepared computer. For an Android app separately verify the SDK, [adb](https://developer.android.com/tools/adb), build and actual device. Finding `adb` alone cannot confirm a connection or access permission.
