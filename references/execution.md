# Where checks run

Choose a profile for the project in `.loom/project.json`. This controls placement and delivery. It cannot change the risk floor, drop a model, replace an adapter, approve a review, grant Git access or authorize a charge.

| Profile | Local work | Extra work |
|---|---|---|
| local-only | All native checks on trusted local systems | Use GitHub for Git. Disable Actions in repository settings, including old branches. |
| local-first | All native checks. Default for new projects | Consider a permitted diagnostic only for an unresolved risk. |
| hybrid | All native checks | Allocate distinct coverage to trusted external systems. Mark any mandatory check explicitly. |
| ci-required | All native checks | Require every listed external check plus any branch requirements before declaring completion. |

A private desktop project normally uses local-only. For this public cross-platform framework use hybrid. A clean platform image, a different interpreter and native file locking each address a distinct risk. A local test on another OS cannot certify them. Use the existing CI scope filter for proven simple prose. Avoid extra dispatches, repeated runs and new matrices by default.

## Connect or update

Run from a clean isolated copy. The project policy is reviewed as code. With no network arguments, setup, binding, init and upgrade inspect local inputs only. Supply an independently verified repository and branch on init or upgrade to include a fresh read of GitHub. No checkout file can authorize that read. Keep GitHub CLI and its configuration outside the checkout.

~~~text
loomix setup --guided
loomix init --execution local-only --goal "Review changes to the desktop client"
loomix actions --audit
loomix upgrade --github example/project --branch main
loomix upgrade --apply
loomix plan
~~~

Use init once. For an existing project review the execution block separately, preserve adapters and add it before a new task. Upgrade refreshes the lock, preserving project.json. Older projects without the block retain the legacy finish protocol until adopted. Never redirect a target or remove an obligation by refreshing E1. Reopen with a separately reviewed policy if the delivery contract changes.

A minimal private project can add this field.

~~~json
{
  "execution": {
    "profile": "local-only",
    "github": "example/project",
    "branch": "main",
    "platforms": ["windows", "linux"],
    "host": "windows",
    "clean": true
  }
}
~~~

Use `host` for a mandatory native qualification system. Use `clean` when qualification requires a committed Git checkout free of extra files. The private .loom/local cache and untracked task.json, incoming.json and design.json under .loom may accompany it. The three metadata files remain bound to the candidate. Isolate the checkout in a new worktree, verify HEAD and source inventory and keep private inputs outside Git. Native systems with their own source manifests can retain their isolation checks.

Declare supported or conditional targets in `platforms`. This list alone proves no coverage. Gate any mandatory second platform in the native adapter or require an external check. For server changes, run the relevant portable cases against just the approved code in a local Linux environment. A missing local target stays open. Keep real desktop and GUI tests on the appropriate system.

For distinct hosted checks choose hybrid or ci-required. For example, use these fields within the project configuration, replacing all example values including the verified application ID.

~~~json
{
  "execution": {
    "profile": "hybrid",
    "github": "example/project",
    "branch": "main",
    "platforms": ["windows", "linux"],
    "hosted": [
      {"name": "portable", "platform": "linux", "risk": "Case-sensitive package imports", "app_id": 123, "required": true}
    ]
  }
}
~~~

Always give the exact check run name and the concrete uncovered risk. For optional coverage only, a reviewed `equivalent` may name a mandatory native adapter on the same required host. Verify identical tools, parameters, cases, inputs, artifact and result on this candidate before relying on the local check. This avoids a second diagnostic. No evidence is created by the declaration. The planner never filters mandatory checks. Investigate genuine failures even in optional diagnostics.

## GitHub transfer

Use the following command immediately before and after an authorized single-branch fast-forward. Native projects use the same command in a clean Git copy of the actual transfer commit after their own delivery checks. Compare its revision to the approved destination. A native receipt commit must pass native verification separately.

~~~text
loomix actions --sync --github example/project --branch main
~~~

For the unbound public Loomix source use `loomix actions --audit --profile hybrid` and `loomix actions --sync --profile hybrid --github vertusdesign/loomix-harness --branch main`. Repeat the latter after transfer. For ci-required, arrange a permitted pre-merge run on the exact SHA. A check that runs only after pushing to the destination cannot supply pre-transfer evidence. Reconcile that policy before transferring.

This is a GET-only inspection through trusted gh on github.com. Exit 1 indicates unresolved controls. Exit 2 means invalid input or failed inspection. Require `ready` plus actual delivery authority, the right push URL, a matching live base and the exact accepted SHA. Push only this ref without force, tags or mirror options. Recheck `confirmed` afterwards. For delivery-managed projects with execution and a GitHub target, `finish --verified FULL_SHA --github example/project --branch main` runs the same live check. A caller's claimed SHA cannot complete it. For a local destination keep the existing native procedure.

* Compare the outgoing commit, remote default branch, target and older branch tips. Read repository Actions permission separately from workflow state. Inspect unknown YAML and reusable calls manually. Static recognition is deliberately limited. Keep workflows manual or inert for local projects. A skip directive, budget alert, manual workflow or disabled job cannot replace repository-wide shutdown for local-only.
* With active public automation inspect all workflow sources, invoked scripts, credentials, indirect triggers, storage and cost. Only after independent confirmation of free standard runners and no chargeable effects, supply `--free-digest HASH` using the exact cost_scope from inspection. The hash binds an operator assertion to these revisions and workflows. It does not establish pricing. Never echo a digest blindly. No paid override exists. Private automatic jobs or unknown runners require resolving the risk first.
* If branch protection requires a PR or a queue, use that process. Mandatory checks require a successful completed check run on the exact SHA from the named app. Unbound legacy statuses, unknown rules and unavailable required evidence remain unresolved. Use the provider's native process for unsupported protections. Do not push first to satisfy a required check on a protected destination.
* Missing optional results never block local tests or a demonstrably safe sync. When repository Actions are off, an incomplete historical listing is reported separately. When an independent cost or branch control cannot be established, keep working locally and resolve that control before transferring. No remote observation is a reservation. Repeat after drift or delay.

The older `actions --state ...` interface simulates cost decisions offline. It cannot confirm the state of GitHub. See [delivery](delivery.md#github-actions) for bounded optional diagnostics.
