"""Relay-side Git stages: verify, import, update working tree, push and verify."""
from . import job_files
from .repository import repository, changes, busy
from ..git import GitError
from ..operations import push


class Blocked(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def check_project(center, job):
    project = center.catalog.get(job["projectId"])
    if project["key"] != job["key"] or project["branch"] != job["branch"]:
        raise Blocked("configuration", "项目资料或同步分支已改变，请核对原任务与项目配置")
    binding = center.catalog.binding(project["id"])
    if not binding:
        raise Blocked("configuration", "中转端尚未绑定这个项目的本机路径")
    git, _ = repository(binding["path"], project["remote"], True)
    git.branch(job["branch"])
    if not job.get("checkout") and git.current() != job["branch"]:
        raise Blocked("configuration", "中转端实际分支不一致，请在中转端对齐分支后继续")
    return git


def clean(git):
    if changes(git) or busy(git):
        raise Blocked("relayDirty", "中转端有未提交改动或正在合并，本机代码保持原样，请在中转端处理后继续")


def apply_relay(git, sha, branch):
    clean(git)
    if git.current() != branch:
        raise Blocked("configuration", "中转端分支已变化，请对齐后重试")
    local = git.head(branch)
    if local == sha:
        return
    if not git.ancestor(local, sha):
        raise Blocked("relayAhead", "中转端存在额外提交或历史分叉，无法自动覆盖，请先核对并合并")
    git.run("merge", "--ff-only", sha)
    if git.head(branch) != sha:
        raise GitError("中转端更新后的提交号不一致")


def stage(center, job):
    git = check_project(center, job)
    task_id = job["id"]
    incoming = "refs/git-transfer/center/" + task_id
    folder = job_files.folder(center, task_id)
    bundle = folder / "bundles" / (task_id + ".bundle")
    source = "refs/git-transfer/export/" + task_id
    if job["type"] == "sync":
        if job["step"] == 0:
            clean(git)
            job_files.event(job, "两端项目与统一分支已核对，中转端工作区干净")
            job["step"] = 1
        elif job["step"] == 1:
            git.load(bundle, source, incoming, job["sha"])
            job_files.event(job, "已自动接收并校验开发端提交 " + job["sha"][:12])
            job["step"] = 2
        elif job["step"] == 2:
            apply_relay(git, job["sha"], job["branch"])
            job_files.event(job, "中转端分支与本地代码目录已更新到 " + job["sha"][:12])
            job["step"] = 3
        else:
            clean(git)
            if git.head(job["branch"]) != job["sha"]:
                raise Blocked("relayAhead", "推送前中转端提交已变化，任务未推送，请核对本机历史")
            result = push(git, {"target": job["branch"], "sha": job["sha"]}, incoming)
            if result == "verify":
                raise Blocked("verify", "推送已发出但远端暂无法核验，请恢复连接后重新核验")
            job.update(status="completed", step=4, result="已更新中转端本地代码并推送 GitLab，远端已核对包含本次提交")
            job_files.event(job, job["result"])
    else:
        if job["step"] == 0:
            job["sha"] = git.fetch(job["branch"], source)
            bundle.parent.mkdir(parents=True, exist_ok=True)
            if bundle.exists():
                bundle.unlink()
            git.export(job["sha"], source, bundle)
            job_files.event(job, "中转端已从 GitLab 获取并封存提交 " + job["sha"][:12])
            job["step"] = 1
        elif job["step"] == 1:
            if not job.get("checkout"):
                try:
                    apply_relay(git, job["sha"], job["branch"])
                    job_files.event(job, "中转端本地代码已更新到本次获取的版本")
                except Blocked as error:
                    job["relayPending"] = str(error)
                    job_files.event(job, "中转端本地内容已保留；仍回传 GitLab 版本供开发端检查和合并")
            job.update(status="received", step=2, result="已自动回传最新代码，等待开发端检查并应用")
            job_files.event(job, job["result"])


def execute(center, job):
    try:
        stage(center, job)
        job["error"] = ""
        job["reason"] = ""
    except Blocked as error:
        job.update(status="failed" if job["type"] == "sync" and error.reason == "relayAhead" else "blocked", reason=error.reason, error=str(error))
        job_files.event(job, str(error))
    except Exception as error:
        from ..git import redact
        job.update(status="failed", reason="git", error=redact(error))
        job_files.event(job, job["error"])
    job_files.send_result(center, job)
