"""Create a selected-file commit without disturbing other staged files."""
import os
from pathlib import Path
from .repository import busy, changes
from ..git import Git, GitError


def selected_paths(git, selected):
    available = {row["path"]: row for row in changes(git)}
    if not selected or len(set(selected)) != len(selected):
        raise ValueError("请至少选择一个有效文件，且不能重复选择")
    result = []
    for name in selected:
        value = Path(name)
        if value.is_absolute() or ".." in value.parts or ".git" in value.parts or name not in available:
            raise ValueError("选择的文件已变化，请重新查看本机改动")
        result.append(name)
        if available[name]["original"]:
            result.append(available[name]["original"])
    return list(dict.fromkeys(result))


def prepare(git, files, index_path):
    if busy(git):
        raise ValueError("本机正在合并或变基，请先完成 Git 操作")
    paths = selected_paths(git, files)
    parent = git.run("rev-parse", "HEAD")
    index = GitIndex(git.path, index_path)
    index.run("read-tree", parent)
    specs = pathspec(index_path, paths)
    index.run("--literal-pathspecs", "add", "-A", "--pathspec-from-file=" + str(specs), "--pathspec-file-nul")
    tree = index.run("write-tree")
    if tree == git.run("rev-parse", "HEAD^{tree}"):
        raise ValueError("选定文件没有可提交的变化")
    return {"parent": parent, "tree": tree, "paths": paths}


def commit_prepared(git, task, index_path):
    prepared = task["prepared"]
    current = git.run("rev-parse", "HEAD")
    if current != prepared["parent"]:
        details = git.run("show", "-s", "--format=%P%n%T%n%B", current).splitlines()
        if (details[0] != prepared["parent"] or details[1] != prepared["tree"]
                or "\n".join(details[2:]).strip() != task["commitMessage"].strip()):
            raise ValueError("创建提交期间本机 HEAD 已改变，请先核对任务和本机历史")
        sha = current
    else:
        index = GitIndex(git.path, index_path)
        index.run("read-tree", prepared["tree"])
        index.run("commit", "-m", task["commitMessage"])
        sha = git.run("rev-parse", "HEAD")
        details = git.run("show", "-s", "--format=%P%n%T", sha).splitlines()
        if details != [prepared["parent"], prepared["tree"]]:
            raise ValueError("新提交的内容与已确认快照不同，请检查本机 Git 操作")
    specs = pathspec(index_path, prepared["paths"])
    git.run("--literal-pathspecs", "reset", "-q", "--pathspec-from-file=" + str(specs), "--pathspec-file-nul", sha)
    return sha


def pathspec(index_path, paths):
    target = Path(str(index_path) + ".paths").resolve()
    target.write_bytes(b"\0".join(name.encode("utf-8") for name in paths) + b"\0")
    return target


class GitIndex(Git):
    def __init__(self, path, index_path):
        super().__init__(path)
        self.index_path = str(Path(index_path).resolve())

    def run(self, *args, check=True):
        import subprocess
        env = {**os.environ, "GIT_INDEX_FILE": self.index_path, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}
        try:
            result = subprocess.run(["git", "-C", self.path, *args], capture_output=True,
                                    encoding="utf-8", errors="replace", timeout=120, env=env)
        except subprocess.TimeoutExpired as error:
            raise GitError("创建提交超时，请检查 Git 配置后重试") from error
        if result.returncode and check:
            from ..git import redact
            raise GitError(redact(result.stderr or result.stdout).strip())
        return result.stdout.strip() if check else result
