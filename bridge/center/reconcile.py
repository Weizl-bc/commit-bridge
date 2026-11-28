"""Developer-side application and verification of user-completed Git merges."""
from . import job_files
from .repository import repository, changes, busy, checkout


def apply_result(center, job):
    document = center.catalog.get(job["projectId"])
    binding = center.catalog.binding(job["projectId"])
    try:
        if not binding or document["branch"] != job["branch"]:
            raise ValueError("请先核对当前项目的本机路径与统一同步分支")
        git, _ = repository(binding["path"], document["remote"])
        folder = job_files.folder(center, job["id"], True)
        ref = "refs/git-transfer/center/" + job["id"]
        git.load(folder / "bundles" / (job["id"] + ".bundle"),
                 "refs/git-transfer/export/" + job["id"], ref, job["sha"])
        if job.get("checkout"):
            if changes(git) or busy(git):
                job.update(reason="devDirty")
                raise ValueError("开发端有未提交改动或正在合并，请处理后重新检查")
            if not checkout(git, job["branch"]):
                git.run("switch", "-c", job["branch"], ref)
        if git.current() != job["branch"]:
            job.update(reason="configuration")
            raise ValueError("开发端分支已变更，最新代码已接收，请切回任务分支后继续")
        local = git.head(job["branch"])
        if local == job["sha"]:
            result = "已是本次从 GitLab 获取的版本"
        elif git.ancestor(job["sha"], local):
            if busy(git) or changes(git):
                job.update(reason="devDirty")
                raise ValueError("请先完成本机 Git 操作，再核验合并结果")
            result = "开发端已包含本次更新，本地额外提交已保留，可继续同步并推送"
        elif not git.ancestor(local, job["sha"]):
            job.update(reason="conflict")
            raise ValueError("最新代码已接收，提交历史已分叉，请在开发端完成合并后重新检查")
        else:
            if changes(git) or busy(git):
                job.update(reason="devDirty")
                raise ValueError("最新代码已接收，开发端有未提交改动，当前代码文件保持原样")
            git.run("merge", "--ff-only", job["sha"])
            if git.head(job["branch"]) != job["sha"]:
                raise ValueError("更新后的本地提交号核验失败")
            result = "开发端本地代码已更新到本次 GitLab 获取的提交"
        job.update(status="completed", step=4, result=result, error="", reason="")
        job_files.event(job, result)
        center.inspect_local(force=True)
    except Exception as error:
        from ..git import redact
        job.update(status="blocked", error=redact(error))
        job_files.event(job, job["error"])
    center.jobs.command(job, "ack")
    job_files.save(center, job)
