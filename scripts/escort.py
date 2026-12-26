"""Only verified launch surfaces. The user pins an external executable and approves its access."""

import os
from pathlib import Path
import re
import subprocess

import model_policy as mp
import time
import orca
import workspace as ws
from workspace import need


def executable(root, path):
    binary = Path(path)
    need(binary.is_absolute() and not str(binary).startswith(("\\\\", "//")) and binary.is_file()
         and not binary.drive.startswith("\\\\")
         and binary.suffix.lower() not in (".cmd", ".bat", ".ps1")
         and (os.name != "nt" or binary.suffix.lower() == ".exe")
         and ".." not in binary.parts and not binary.is_relative_to(root)
         and not any(ws.link(p.lstat()) for p in [binary, *binary.parents])
         and not binary.resolve().is_relative_to(root),
         "Use a trusted direct executable path outside the checkout")
    return binary


def pinned(root, policy):
    binary = executable(root, policy["executable"])
    need(ws.checksum(binary) == policy["sha256"], "Executable changed. Review the new installation")
    return binary


def gateway(binary, request):
    """A trusted local broker must independently enforce per-operation charges before calling a model."""
    try:
        result = subprocess.run(
            [str(binary), "loomix-v1"], input=ws.raw(request), capture_output=True,
            shell=False, cwd=binary.parent, timeout=45, check=True,
        )
        need(len(result.stdout) <= 65536, "Oversized receipt")
        answer = ws.parse(result.stdout.decode("utf8"))
        need(type(answer) is dict and type(answer.get("protocol")) is int and answer["protocol"] == 1, "Wrong protocol")
        return answer
    except (ValueError, OSError, subprocess.SubprocessError, RecursionError):
        raise ValueError("Gateway did not confirm the request") from None


def probe(root, policy):
    binary = pinned(root, policy)
    if policy["transport"] == "gateway":
        status = gateway(binary, {"action": "inventory", "protocol": 1})
        need(status["hard_limit"] is True and status["idempotent"] is True
             and status["restricted"] is True, "A restricted, capped and idempotent broker is required")
        models = status["models"]
        need(type(models) is list and len(models) <= 256, "Invalid gateway inventory")
        verified = {(r["provider"], r["agent"], r["model"], r["effort"], r["billing"]) for r in models}
        allowed = [r for r in policy["models"] if
                   (*selector(r), r["billing"]) in verified]
        return None, {selector(r) for r in allowed}
    wid, agents = orca.probe(root, binary)
    # Orca's installed list attests agent availability, not account/model entitlement.
    # Require an unexpired owner-verified catalog *as well as* the live installed list.
    return wid, {selector(r) for r in policy["models"] if r["agent"] in agents}


def selector(row):
    return row["provider"], row["agent"], row["model"], row["effort"]


def receipt_id(value):
    need(type(value) is str and re.fullmatch(r"[A-Za-z0-9_:-]{1,128}", value),
         "Invalid host operation ID")
    return value


def dispatch(root, policy, row, wid, packet, prompt):
    binary = pinned(root, policy)
    need(time.time() < policy["expires"], "Policy expired")
    method = policy["transport"]
    if method == "gateway":
        reply = gateway(binary, dict(protocol=1, action="start", request=packet,
                                     limit_cents=row["cents"], provider=row["provider"],
                                     agent=row["agent"], model=row["model"], effort=row["effort"],
                                     billing=row["billing"]))
        need(reply["id"] == packet["id"] and reply["accepted"] is True
             and reply["hard_limit"] is True and reply["model"] == row["model"]
             and reply["provider"] == row["provider"] and reply["effort"] == row["effort"]
             and reply["agent"] == row["agent"]
             and reply["billing"] == row["billing"]
             and mp.number(reply["limit_cents"]) and reply["limit_cents"] <= row["cents"],
             "Unconfirmed capped dispatch")
        return {"surface": "gateway", "operation": packet["id"]}
    need(method in ("orchestration", "launch") and len(prompt.encode()) <= 320,
         "Unsupported launch surface or prompt")
    options = ["--agent", row["agent"], "--model", row["model"]]
    if row["effort"] != "default":
        options += ["--effort", row["effort"]]
    if method == "orchestration":
        created = orca.invoke(root, binary, "orchestration", "task-create",
                              "--spec", prompt, "--task-title", "Loomix " + packet["role"], "--full")
        task = receipt_id(created["task"]["id"])
        need(created["task"]["status"] == "ready", "Worker task not ready")
        need(time.time() < policy["expires"] and pinned(root, policy) == binary,
             "Review worker host and entitlement")
        result = orca.invoke(root, binary, "orchestration", "worker-start", "--task", task,
                             "--worktree", "id:" + wid, *options, "--full")
        need(result.get("worktreeId", wid) == wid and orca.probe(root, binary)[0] == wid,
             "Worker worktree mismatch")
        need(result["state"] == "ready" and result["taskId"] == task,
             "Unconfirmed worker")
        receipt = dict(surface="orchestration", operation=receipt_id(result["dispatchId"]), task=task)
        actual = result["launch"]["effective"]
    else:
        result = orca.invoke(root, binary, "agent", "launch", "--worktree", "path:" + str(root),
                             *options, "--prompt", prompt)
        out = result["outcome"]
        need(result["worktreeId"] == wid and out["kind"] in ("chat", "terminal", "structured")
             and isinstance(out["handle"], str) and out["handle"].strip(), "Unconfirmed worktree")
        receipt = dict(surface=out["kind"])
        if result.get("operationId"):
            receipt["operation"] = receipt_id(result["operationId"])
        actual = result.get("launch", {}).get("effective")
    if actual is not None:
        need(actual["model"] == row["model"]
             and all(actual.get(k, row[k]) == row[k] for k in ("agent", "provider", "billing"))
             and (row["effort"] == "default" or actual.get("effort") == row["effort"]),
             "Unexpected effective model")
    receipt["model_receipt"] = "reported" if actual is not None else "check-in-host"
    return receipt
