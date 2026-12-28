"""Separate qualification of a checkout from completion of the requested delivery."""
import re

import workspace as ws
from workspace import need


def register(sub):
    cmd = sub.add_parser("finish", help="Check delivery or record a document review", allow_abbrev=False)
    cmd.add_argument("--level", choices=ws.LEVELS)
    cmd.add_argument("--candidate")
    cmd.add_argument("--docs", nargs="+", help="Exact list of mapped documents checked against code")
    cmd.add_argument("--reason", help="What was checked and what changed or stayed true")
    cmd.add_argument("--verified", help="Revision independently verified in the destination")
    cmd.add_argument("--github", help="Observed GitHub owner/repository")
    cmd.add_argument("--branch")
    cmd.add_argument("--observed", help="Live remote revision from an authorized read")
    cmd.add_argument("--free-digest", help="Review digest for the exact public GitHub transfer")


def validate(cfg, files):
    policy = cfg["completion"]
    need(type(policy) is dict and policy and policy.keys() <= {"github", "documents"},
         "Check completion policy")
    if "github" in policy:
        name = policy["github"]
        need("delivery" in cfg and type(name) is str
             and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", name)
             and not name.lower().endswith(".git") and ".." not in name, "Use delivery and owner/repository")
    if "documents" in policy:
        links = policy["documents"]
        need(type(links) is dict and 0 < len(links) <= 4096, "Map sources to maintained documents")
        for source, docs in links.items():
            need(source in files and not source.startswith(".loom/") and type(docs) is list
                 and 0 < len(docs) <= 64 and all(type(d) is str and d != source and d in files
                 and not d.startswith(".loom/") for d in docs) and len(docs) == len(set(docs)),
                 "Check the mapped sources and documents")


def retain(book, cfg, files):
    """Do not let refreshed facts silently remove a promised document or target."""
    if "completion" in cfg:
        validate(cfg, files)
    prior = book.get("completion", {})
    policy = cfg.get("completion", {})
    for src, docs in prior.get("documents", {}).items():
        need(set(docs) <= set(policy.get("documents", {}).get(src, ())), "Retain mapped documentation")
    if "github" in prior:
        need(prior["github"] == policy.get("github") and prior["branch"] == cfg.get("delivery"),
             "Retain the approved repository and branch")
    if prior.get("execution"):
        need(prior["execution"] == cfg.get("execution"), "Retain the reviewed execution policy")
    book["completion"] = dict(policy, branch=cfg.get("delivery"), execution=cfg.get("execution"))


def documentation(root, plan, files, cfg, baseline):
    links = cfg.get("completion", {}).get("documents", {})
    touched = {d for src, docs in links.items() if baseline.get(src) != files[src] for d in docs}
    if not touched:
        return
    docs = sorted(touched)
    pending = docs
    key = plan["candidate"]
    path = ws.CACHE + "docs/" + key + ".json"
    if ws.safe(root, path).is_file():
        review = ws.read(root, path)
        need(review.get("candidate") == key and review.get("docs") == docs
             and valid(review.get("reason")), "Check documentation evidence")
        plan["candidate"] = ws.digest([key, review])
        pending = []
    else:
        plan["missing"].append("documentation review")
    plan["documentation"] = dict(pending=pending, documents=docs, receipt=None if pending else path,
                                 changed=[d for d in docs if files[d] != baseline.get(d)])


def valid(text):
    return type(text) is str and 12 <= len(text.strip()) <= 1000 and text.isprintable()


def after_verify(root, cfg):
    if "delivery" not in cfg:
        return "native-delivery" if "reports" in cfg else "handoff"
    import lanes
    head, target = lanes.Queue(root, cfg["delivery"]).revisions()
    return "promote" if head != target else "verify-destination"


def command(root, a):
    import gate
    import lanes
    p, cfg = ws.plan(root, a.level)
    remote = (a.github, a.branch, a.observed)
    if a.docs is not None:
        expected = p.get("documentation", {}).get("pending", [])
        need(a.candidate == p["candidate"] and expected and sorted(a.docs) == expected
             and valid(a.reason) and not any(x is not None for x in (*remote, a.verified)),
             "Review all mapped documents against this exact candidate and record a reason")
        ws.save(root, ws.CACHE + "docs/" + a.candidate + ".json",
                dict(candidate=a.candidate, docs=expected, reason=a.reason))
        return dict(next="plan", complete=False, admission=False)
    need(a.reason is None and a.candidate is None and "delivery" in cfg,
         "For native delivery follow the project's own transfer and verification protocol")
    branch = cfg["delivery"]
    queue = lanes.Queue(root, branch)
    before = queue.revisions()
    gate.evidence(root, p, cfg, "verify")
    head, dest = before
    policy = cfg.get("execution", {})
    github = cfg.get("completion", {}).get("github", policy.get("github"))
    live = None
    need(not lanes.git(root, "status", "--porcelain=v1", "--untracked-files=normal"),
         "Inspect the worktree and commit the exact reviewed changes")
    supplied = any(value is not None for value in remote)
    if supplied:
        need(github and a.github == github and a.branch == branch and
             ((policy and a.observed is None) or (a.observed and lanes.OID.fullmatch(a.observed)
                                                  and len(a.observed) == len(head))),
             "Check the exact observed repository, branch and revision")
    need(a.verified is None or a.verified == head == dest, "Verify the actual promoted destination")
    if head != dest:
        step = "promote"
    elif not a.verified:
        step = "verify-destination"
    elif github and not supplied:
        step = "check-github"
    elif policy and github:
        import execution
        from github_read import observe
        live = observe(root, cfg, github, branch, a.free_digest, execution.summary(root, cfg))
        if a.observed and a.observed != live["remote"]:
            step = "reconcile-remote"
        elif live["confirmed"]:
            step = "done"
        else:
            step = "sync-if-authorized" if live["ready"] else "inspect-github"
    elif github and a.observed != head:
        step = "reconcile-remote"
    elif policy.get("profile") == "ci-required" or any(x.get("required") for x in policy.get("hosted", [])):
        step = "bind-required-checks"
    else:
        step = "done"
    need(queue.revisions() == before, "Destination drift. Reconcile before continuing")
    return dict(next=step, candidate=p["candidate"], revision=head, branch=branch,
                complete=step == "done", admission=False, network=bool(live), github=github, execution=live,
                remote_observation="github" if live else "caller" if supplied else None)
