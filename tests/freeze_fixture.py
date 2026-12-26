"""Exercise pre-freeze reviews through the public CLI in disposable fixtures."""

FINDINGS = {
    "product": "Compared the failure case with the expected output.",
    "technical": "Checked the invalid input path and recovery behavior.",
}


def freeze(cli, plan):
    task = plan.get("task")
    if task:
        roles = task["reviewers"]
        author = []
    else:
        roles = ("product", "technical") if plan["review"] else ("product",)
        author = ["--author", "fixture-writer"]
    for role in roles:
        cli("admit", "review", "--candidate", plan["candidate"], "--role", role,
            "--reviewer", "early-" + role, "--finding", FINDINGS[role], *author)


def freeze_relay(fixture, key, prefix="early"):
    for role, provider in (("product", "v1"), ("technical", "v2")):
        actor = prefix + "-" + role
        fixture.assign(actor, role, provider)
        fixture.cli("admit", "review", "--candidate", key, "--role", role,
                    "--reviewer", actor, "--finding", FINDINGS[role], session=actor)


def reopen(cli, reason):
    cli("admit", "reopen", "--cause", "evidence", "--reason", reason)
