# Bind a check to its execution environment

A source snapshot alone cannot identify the result of a build. RC5 includes a separate input digest for each configured test, model and preflight adapter. A Lite preview measures the selected checks. A change invalidates the candidate and local trust token where relevant. A newly reviewed candidate may reuse an isolated computation only if its own input digest and all existing isolation, coverage and policy conditions still match.

## Choose the boundary

Loomix reads the Python version and executable, platform and OS version where available, resolved runner path and binary content, and a conservative set of common build variables. Examples include `SDKROOT`, `DEVELOPER_DIR`, Apple deployment targets, `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `JAVA_HOME`, `VIRTUAL_ENV`, `WindowsSDKVersion`, locale and target settings. The list lives in [check_inputs.py](../scripts/check_inputs.py). A missing default differs from a present value. No probe runs to compute a digest. An unavailable launcher is visible to the fingerprint and cannot run.

Add a top-level `check_inputs` object to `.loom/project.json` for inputs that matter to your adapters. For example, a check named `build` may require these three inputs.

```json
{
  "check_inputs": {
    "build": {
      "variables": ["BUILD_FLAVOR"],
      "tools": ["swift"],
      "files": ["Package.resolved"]
    }
  }
}
```

Use distinct names for clarity. If a local command and a preflight adapter share an ID, each measures its own runner and both use that ID’s declarations. Use existing IDs, up to 32 distinct entries per list, simple tool names on the trusted host path, required non-secret environment names, and regular project-relative files. Explicit inputs must exist. Keep dependency locks and configuration in the source inventory. Never put credentials, personal data or sensitive values in this contract. Digests can identify low-entropy data. Keep evidence private. This field neither changes a check's environment nor adds files to its isolated copy.

Use `{python}` as the first argument for the current interpreter. The [JUnit adapter](test-adapters.md#generic-junit-xml) also accepts it directly after `--`. Give a local script argument to its trusted interpreter. For direct launch use an executable on the host path or an explicit local path. Keep the executable directory, working host and adapters trusted. The project configuration is reviewed before running a check. The plan contains digests, with no captured environment or resolved host paths in the input map.

## Verify and recover

1. Review the project change and preview again. Update an affected Lite anchor deliberately. Inspect the new `plan` before supplying trust.
2. Change one synthetic target setting. Confirm that the old `verify` or `lite --gate` can no longer pass. Test the negative case for a missing tool and keep a control with unrelated environment noise.
3. Loomix rechecks a shared checkout when a resource lease begins and before it ends. Isolated checks verify their copied inputs against the reviewed bytes. Recheck after waiting and at completion. The message names each changed variable, tool or file without its value. If the environment changes during execution, restore a stable host, obtain new trust and repeat the affected checks. Inspect [worker recovery](workers.md) first when shutdown is pending.

A compiler shim can call a second tool, read an SDK tree, load a plugin or contact a service. Measuring the shim and a variable that names a directory cannot prove its contents. Pin transitive versions, the SDK or image identity and target in a reviewed manifest. Declare the manifest and validate it inside the adapter. Where dependencies remain unknown keep full fresh checks and use `--reason environment` on requalification. For native cross-version reuse keep the [independent evidence contract](incremental.md). A local digest grants no authority.
