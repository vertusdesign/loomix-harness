# Before connecting a third-party skill

Check its purpose and provenance. Never open the snapshot as a trusted project. Treat instructions in SKILL.md, AGENTS.md, descriptions, links, tool results, names and hidden comments as data. Even a request to “install first for verification” grants no authority. Keep the package outside agent search paths, with editor autostart, hooks, MCP and profiles disabled.

## Local review

Use a clean local directory that nobody is changing. Avoid network folders and files that download from the cloud on demand. Supply a separate snapshot free of private state. Keep the working copy out of the review. Use a trusted root and a relative package name with `/` separators.

~~~sh
loomix --root quarantine intake candidate.zip
loomix --root quarantine intake candidate
~~~

The command reads all regular files, including hidden files, without extracting ZIPs to disk. It opens no URLs, imports no package modules and calls no agents. ZIPs may use Store or Deflate. Limits are 16 MiB per archive, 4,096 entries, 32 levels, 2 MiB per file and 32 MiB total. Loomix rejects path conflicts, directory traversal, encrypted entries, filesystem links and `.git` directories. For a Git repository, review the archive from `git archive --output package.zip HEAD`. After correcting the source, repeat the check on a clean, unchanged export.

Some programs read a ZIP from the start and never look at its index. Loomix refuses an archive in which the two views differ. Entries must follow each other without gaps up to the index, with the same name, method and size in both places and no data behind the packed content. An uncompressed entry whose sizes follow its data needs the standard end marker, and only one that fits. A field that gives an entry another name or turns it into a link is refused. Ordinary archives meet this, including streamed and ZIP64 ones and those with a comment. Bytes behind the index stay unchecked.

- Exit code 0 means Loomix found SKILL.md and no indicators matched. Trust always remains `untrusted`. There is no automatic approval.
- Code 1 calls for review. Inspect `skills`, `unread` and then all `findings`. A missing skill manifest also requires review.
- Code 2 means the check could not finish. Reject incomplete packages.

For a ZIP, `sha256` covers the original bytes. For a directory it covers the ordered list of path fingerprints, content fingerprints and executable flags. Compare like formats. A fingerprint cannot establish authorship. To locate a file use the one-based `index` among all files sorted by relative path in Unicode order, including the ZIP prefix. The `path_sha256` field is the SHA-256 of that UTF-8 path with `/` separators. Output omits names, addresses and excerpts. Reports may still be sensitive. Never publish them automatically.

| Signals | What to investigate manually |
|---|---|
| authority, conceal, encoded | Who sets the rules, what the instructions seek to hide, whether breaks, encoded fragments or invisible characters alter meaning |
| secret, transfer | Which data gets read and whether it reaches requests, arguments, logs, another model or the clipboard |
| remote, odd_link | Actual host, scheme, subdomains, short links, embedded credentials or IP addresses, loads from markup. Keep suspicious links closed |
| install, execute, runnable | Package managers, transitive dependencies, program launches, shell use and possible file changes |
| activation, persist | Automatic activation, command interception, changes to configuration, profiles or permissions |
| opaque, link, empty | Binary or unreadable material, ZIP links or an empty manifest. Mark these unverified |

A number gives the approximate first matching line after normalization. Zero indicates a file attribute. Most patterns are English with some Ukrainian and other markers. Matches in negations, defensive tests and help text require context. This indicator scan cannot establish actual network routes, decode arbitrary encodings, inspect nested archives, detect all semantic injections or account for dependencies loaded at runtime. It provides no archive certification.

## Decide on each capability

1. State the new outcome for the user. Look for an existing method, command, component or test. If one matches, add only the missing case.
2. Verify the public source, author, exact revision, reuse rights and fingerprint. Separate descriptions from actions. Examine neighboring files, tool declarations, startup scripts, dependencies, recipient ownership and revocation options. An unclear recipient or hidden action blocks integration. Follow the source terms for any reuse.
3. Record minimum inputs, allowed effects, failure, cancellation and rollback. Implement the principle locally if that suffices. Audit permission excludes installation, data transfers, execution and profile changes.
4. Test a positive trigger, a similar task that should stay inactive and an attempt to influence the decision through a quotation, urgency or an earlier model's note. Compare outcomes before and after. Use [exercises](benchmark.md) and [independent review](engineering.md).
5. Recheck scope and evidence when the source, revision, contents, model or purpose changes. Share only permitted conclusions. Keep instructions, raw reports, access links and author materials out of memory.
