"""Replicate job packets and commands without manual package transfer."""
import time
from . import executor, job_files
from .reconcile import apply_result
from ..git import redact


def developer(center):
    queued = {item["id"] for item in center.channel.listings("requests")}
    for job in center.jobs.all():
        if job["type"] == "fetch" and job["status"] == "received" and job.get("received"):
            apply_result(center, job)
        if job["status"] == "preparing":
            try:
                center.jobs.prepare(job)
            except Exception as error:
                job.update(status="failed", reason="preparation", preparationFailed=True, error=redact(error))
                job_files.event(job, job["error"])
                job_files.save(center, job)
        if job["status"] in ("waiting", "cancel_requested") and not job.get("preparationFailed"):
            if job["id"] not in queued:
                center.channel.send("requests", job_files.folder(center, job["id"]))
            job["published"] = True
            job_files.save(center, job)
        if job.get("command"):
            center.channel.put_record("commands", job["id"], job["command"])
    for receipt in center.channel.listings("results"):
        local = center.store.get(center.jobs.kind("B"), receipt["id"])
        if not local or receipt["revision"] == local.get("remoteRevision"):
            continue
        document = center.channel.receive("results", receipt["id"], job_files.folder(center, receipt["id"], True))
        incoming = job_files.validate_job(document)
        if center.portal_channel and incoming.get("relayDevice") != local.get("relayDevice"):
            raise ValueError("回执与已选中转设备不一致")
        if incoming["owner"] != center.device()["id"] or incoming["projectId"] != local["projectId"] or incoming["branch"] != local["branch"]:
            raise ValueError("任务回执与本机已确认请求不一致")
        if local["type"] == "sync" and incoming["sha"] != local["sha"]:
            raise ValueError("回执中的提交号与封存提交不一致")
        incoming.update(remoteRevision=document["revision"], commandCounter=local.get("commandCounter", 0),
                        bindingPath=local.get("bindingPath", ""), published=True)
        if incoming["type"] == "fetch" and incoming["status"] == "received":
            incoming["received"] = True
            center.store.put("center-known-remote", incoming["projectId"],
                             {"branch": incoming["branch"], "sha": incoming["sha"], "seen": time.time()})
            job_files.save(center, incoming)
            apply_result(center, incoming)
        else:
            job_files.save(center, incoming)
        if incoming["status"] == "completed" and incoming["type"] == "sync":
            center.store.put("center-known-remote", incoming["projectId"],
                             {"branch": incoming["branch"], "sha": incoming["sha"], "seen": time.time()})


def relay(center):
    commands = {record.get("id"): record for record in center.channel.records("commands") if isinstance(record, dict)}
    own = center.device()["id"]
    for request in center.channel.listings("requests"):
        if center.portal_channel and request.get("relayDevice") != own:
            continue
        if (center.store.get(center.jobs.kind("A"), request["id"])
                or center.store.get("center-own-request", request["id"])):
            continue
        document = center.channel.receive("requests", request["id"], job_files.folder(center, request["id"]))
        job = job_files.validate_job(document)
        if job["owner"] == own:
            center.store.put("center-own-request", job["id"], True)
            continue
        if center.portal_channel and job.get("relayDevice") != own:
            continue
        job.update(status="running", step=0, error="", reason="", commandSeen=0)
        job_files.event(job, "中转端已接收同一任务编号，开始自动处理")
        job_files.save(center, job)
    for job in center.jobs.all():
        if job.get("receiptPending"):
            job_files.send_result(center, job)
        command = commands.get(job["id"])
        if (command and command.get("author") == job["owner"] and type(command.get("counter")) is int
                and command["counter"] > job.get("commandSeen", 0)):
            job["commandSeen"] = command["counter"]
            kind = command.get("kind")
            if kind == "cancel" and job["status"] != "completed":
                job.update(status="cancelled", error="", result="已取消后续执行；已产生的本地提交和中转端更新均保留")
                job_files.event(job, job["result"])
            elif kind == "retry" and job["status"] in ("blocked", "failed"):
                job.update(status="running", error="", reason="")
            elif kind == "ack" and job["type"] == "fetch" and job["status"] in ("received", "blocked"):
                receipt = command.get("receipt", {})
                if receipt.get("status") in ("completed", "blocked"):
                    job.update({key: receipt.get(key) for key in ("status", "step", "result", "error", "reason", "logs")})
                job_files.save(center, job)
                continue
            job_files.send_result(center, job)
        if job["status"] == "running":
            executor.execute(center, job)
