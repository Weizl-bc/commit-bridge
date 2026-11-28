"""Read-only working-copy inspection and validated branch checkout."""
import os
from pathlib import Path
from ..git import Git, GitError, project_id


def repository(path, remote=None, relay=False):
    target = Path(path).expanduser()
    if not target.is_absolute() or not target.is_dir():
        raise ValueError("请选择存在的仓库绝对路径")
    git = Git(target)
    actual = Path(git.run("rev-parse", "--show-toplevel")).resolve()
    if actual != target.resolve():
        raise ValueError("请选择 Git 仓库根目录，而不是仓库的子文件夹")
    urls = git.run("remote", "get-url", "--all", "origin").splitlines()
    if relay:
        urls += git.run("remote", "get-url", "--push", "--all", "origin").splitlines()
    if not urls or remote and any(project_id(url) != project_id(remote) for url in urls):
        raise ValueError("仓库 origin 与这个 GitLab 项目不一致")
    return git, urls[0]


def changes(git):
    raw = git.run("status", "--porcelain=v1", "-z", "--untracked-files=all", check=False)
    if raw.returncode:
        raise GitError(raw.stderr)
    entries = raw.stdout.split("\0")
    rows, index = [], 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry:
            continue
        row = {"path": entry[3:], "status": entry[:2], "original": None}
        if "R" in entry[:2] or "C" in entry[:2]:
            row["original"] = entries[index]
            index += 1
        rows.append(row)
    return rows


def busy(git):
    directory = Path(git.run("rev-parse", "--git-dir"))
    if not directory.is_absolute():
        directory = Path(git.path) / directory
    return any((directory / marker).exists() for marker in
               ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"))


def branches(git, network=False):
    local = git.run("for-each-ref", "--format=%(refname:strip=2)", "refs/heads").splitlines()
    tracked = git.run("for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/origin").splitlines()
    remote = [name for name in tracked if name != "HEAD"]
    if network:
        remote = [line.split("refs/heads/", 1)[1] for line in git.run("ls-remote", "--heads", "origin").splitlines()]
    return {"local": local, "remote": remote}


def snapshot(path, remote, relay=False, network=False):
    git, _ = repository(path, remote, relay)
    current = git.current()
    return {"path": str(Path(path).resolve()), "branch": current,
            "sha": git.head(current) if current else git.run("rev-parse", "HEAD"),
            "dirty": changes(git), "busy": busy(git), "branches": branches(git, network), "error": ""}


def checkout(git, branch):
    git.branch(branch)
    if changes(git) or busy(git):
        raise ValueError("本机有未提交改动或正在合并，请先在 Git 中处理后再切换分支")
    available = branches(git)
    if branch in available["local"]:
        git.run("switch", branch)
    elif branch in available["remote"]:
        git.run("switch", "--track", "-c", branch, "refs/remotes/origin/" + branch)
    else:
        return False
    return True


def preview_diff(git, paths):
    safe = []
    for value in paths:
        path = Path(value)
        if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
            raise ValueError("文件路径不合法")
        safe.append(value)
    return git.run("diff", "HEAD", "--no-ext-diff", "--no-textconv", "--", *safe)[:150000]
