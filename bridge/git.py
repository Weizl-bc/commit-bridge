"""System Git execution with explicit refs and bounded commands."""
import os
import re
import subprocess
from urllib.parse import urlsplit


def redact(text):
    return re.sub(r"(https?://)[^/@\s]+@", r"\1[redacted]@", str(text))


class GitError(ValueError):
    pass


class Git:
    def __init__(self, path):
        self.path = str(path)

    def run(self, *args, check=True):
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}
        try:
            result = subprocess.run(["git", "-C", self.path, *args], capture_output=True,
                                    encoding="utf-8", errors="replace", timeout=120, env=env)
        except subprocess.TimeoutExpired as error:
            raise GitError("Git 操作超时，请检查连接和凭据后重试") from error
        if check and result.returncode:
            raise GitError(redact(result.stderr or result.stdout).strip())
        return result.stdout.strip() if check else result

    def branch(self, value):
        if not value or value.startswith("-") or value == "HEAD":
            raise GitError("分支名称无效")
        self.run("check-ref-format", "refs/heads/" + value)
        return value

    def head(self, branch):
        return self.run("rev-parse", "--verify", "refs/heads/" + self.branch(branch) + "^{commit}")

    def current(self):
        return self.run("symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()

    def ancestor(self, first, second):
        result = self.run("merge-base", "--is-ancestor", first, second, check=False)
        if result.returncode not in (0, 1):
            raise GitError(redact(result.stderr))
        return result.returncode == 0

    def fetch(self, branch, ref):
        self.run("fetch", "--no-tags", "--no-write-fetch-head", "origin", "refs/heads/" + self.branch(branch) + ":" + ref)
        return self.run("rev-parse", ref)

    def export(self, sha, ref, path):
        self.run("update-ref", ref, sha)
        self.run("bundle", "create", str(path), ref)

    def load(self, path, source, incoming, sha):
        self.run("bundle", "verify", str(path))
        self.run("fetch", "--no-tags", "--no-write-fetch-head", str(path), "+" + source + ":" + incoming)
        if self.run("rev-parse", incoming + "^{commit}") != sha:
            raise GitError("交接包的提交号与清单不一致")


def project_id(remote):
    if re.match(r"^[\w.-]+@[^:]+:", remote):
        remote = remote.split("@", 1)[1].replace(":", "/", 1)
    elif "://" in remote:
        parsed = urlsplit(remote)
        if parsed.password or parsed.query or parsed.fragment or parsed.username and parsed.username != "git":
            raise ValueError("远端地址不能包含密码或访问令牌")
        remote = parsed.netloc.split("@")[-1] + parsed.path
    return remote.removesuffix(".git").rstrip("/").lower()
