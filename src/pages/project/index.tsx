import { useEffect, useRef, useState } from "react";
import type { CenterState, Changes, Project, Role } from "../../center-types";
import { useCenter } from "../../context/center";
import { active, formatTime, issues, roleName } from "../../center-utils";
import Button, { ButtonLink } from "../../components/button";
import Badge from "../../components/badge";
import Icon from "../../components/icon";
import Panel, { PanelBody, PanelHeader } from "../../components/panel";
import { Alert } from "../../components/feedback";
import { Branch, Sha } from "../../components/center-labels";
import JobPanel from "../../components/job-panel";

export default function ProjectPage({ project: p }: { project: Project }) {
  const ui = useCenter();
  const { state } = ui;
  const role = state.settings.role;
  const [changes, setChanges] = useState<Changes>();
  const [loadError, setLoadError] = useState("");
  const loadSequence = useRef(0);
  const own = p.bindings[role];
  const currentTask = state.tasks.find(
    (t) => t.projectId === p.id && active(t),
  );
  const latest = currentTask || state.tasks.find((t) => t.projectId === p.id);
  const pending = issues(p);
  useEffect(() => {
    setChanges(undefined);
  }, [p.id, role]);
  useEffect(() => {
    const sequence = ++loadSequence.current;
    setLoadError("");
    if (
      role !== "B" ||
      !own ||
      own.error ||
      currentTask ||
      own.branch !== p.branch
    ) {
      setChanges(undefined);
      return;
    }
    ui.api<Changes>(`/projects/${p.id}/changes`)
      .then((value) => {
        if (loadSequence.current === sequence) setChanges(value);
      })
      .catch((e) => {
        if (loadSequence.current === sequence)
          setLoadError(String(e.message || e));
      });
    return () => {
      loadSequence.current++;
    };
  }, [
    p.id,
    p.branch,
    role,
    own?.branch,
    own?.sha,
    JSON.stringify(own?.dirty),
    latest?.status,
  ]);
  function prepare(kind: "sync" | "fetch") {
    if (pending.length) ui.open({ kind: "issues", project: p });
    else ui.open({ kind, project: p });
  }
  function endpoint(endpointRole: Role) {
    const binding = p.bindings[endpointRole],
      local = role === endpointRole;
    const peer = state.peer?.role === endpointRole ? state.peer : null;
    const computer = local ? state.device : peer;
    return (
      <article
        className={"endpoint " + (local ? "current" : "")}
        aria-label={roleName(endpointRole) + "仓库绑定"}
      >
        <div className="endpoint-title">
          <div className="endpoint-role">
            <Icon name="monitor" />
            <div>
              <b>{computer?.name || roleName(endpointRole) + "电脑"}</b>
              <small>
                {roleName(endpointRole)} · {computer?.system || "等待连接"}
              </small>
            </div>
          </div>
          <Badge className={local ? "blue" : peer?.online ? "green" : "amber"}>
            {local ? "当前电脑" : peer?.online ? "已连接" : "离线 / 未连接"}
          </Badge>
        </div>
        <div className="path-box">
          <Icon name="folder" />
          <code>{binding?.path || "尚未绑定此项目的本地目录"}</code>
        </div>
        <dl className="endpoint-details">
          <dt>当前分支</dt>
          <dd>
            {binding?.branch ? <Branch name={binding.branch} /> : "等待绑定"}
          </dd>
          <dt>当前提交</dt>
          <dd>
            <Sha value={binding?.sha} />
          </dd>
          <dt>工作区</dt>
          <dd>
            {binding ? (
              binding.busy ? (
                <Badge className="amber">正在合并 / 变基</Badge>
              ) : binding.dirty.length ? (
                <Badge className="amber">
                  {binding.dirty.length} 个文件有未提交改动
                </Badge>
              ) : (
                <Badge className="green">干净</Badge>
              )
            ) : (
              "—"
            )}
          </dd>
        </dl>
        {binding?.error && <Alert className="red">{binding.error}</Alert>}
        {binding?.remoteError && (
          <Alert>GitLab 读取连接失败：{binding.remoteError}</Alert>
        )}
        <div className="endpoint-foot">
          <span>
            {local
              ? "此路径属于当前电脑"
              : `由对应电脑维护${peer?.seen ? " · 上次上报 " + formatTime(peer.seen) : ""}`}
          </span>
          {local ? (
            <Button
              size="small"
              disabled={ui.busy}
              onClick={() => ui.open({ kind: "bind", project: p })}
            >
              <Icon name="folder" />
              {binding ? "修改本机路径" : "绑定本机路径"}
            </Button>
          ) : peer?.publicUrl ? (
            <ButtonLink href={peer.publicUrl} target="_blank" rel="noreferrer">
              打开对端页面
            </ButtonLink>
          ) : !binding ? (
            <small>请在对应电脑上完成配置</small>
          ) : null}
        </div>
      </article>
    );
  }
  return (
    <>
      <div className="page-head">
        <div>
          <div className="actions" style={{ marginBottom: 6 }}>
            <Button
              size="small"
              variant="text"
              onClick={() => ui.navigate("repos")}
            >
              <Icon name="back" />
              仓库中心
            </Button>
          </div>
          <h1>{p.name}</h1>
          <p>
            {p.description || "GitLab 项目"} · {p.key}
          </p>
          <div className="project-meta">
            <Branch name={p.branch} />
            <span>
              项目编号 <code>{p.id.slice(0, 12)}</code>
            </span>
          </div>
        </div>
        <div className="actions">
          {role === "B" ? (
            <>
              <Button
                disabled={
                  ui.busy ||
                  !!currentTask ||
                  (state.relayCount !== undefined && state.relayCount !== 1)
                }
                onClick={() => prepare("fetch")}
              >
                <Icon name="download" />
                获取最新代码
              </Button>
              <Button
                variant="primary"
                disabled={
                  ui.busy ||
                  !!currentTask ||
                  (state.relayCount !== undefined && state.relayCount !== 1)
                }
                onClick={() => prepare("sync")}
              >
                <Icon name="push" />
                同步并推送
              </Button>
            </>
          ) : (
            <Button
              disabled={ui.busy}
              onClick={() =>
                void ui.run(async () => {
                  const result = await ui.api<{ state: CenterState }>(
                    "/check",
                    "POST",
                  );
                  const binding = result.state.projects.find(
                    (project) => project.id === p.id,
                  )?.bindings.A;
                  if (!binding) throw new Error("请先绑定中转端本机仓库路径");
                  if (binding.error || binding.remoteError)
                    throw new Error(binding.error || binding.remoteError);
                }, "当前项目 GitLab 读取连接通过，推送权限在执行时核验")
              }
            >
              <Icon name="refresh" />
              检查 GitLab 连接
            </Button>
          )}
        </div>
      </div>
      {role === "A" && (
        <Alert className="blue">
          开发端发起请求后，本机自动接收、更新对应代码目录并推送
          GitLab，无需再次确认。
        </Alert>
      )}
      {!!pending.length && (
        <Alert>
          {pending.map((item) => item.message).join("；")}{" "}
          <Button
            size="small"
            onClick={() => ui.open({ kind: "issues", project: p })}
          >
            查看并处理
          </Button>
        </Alert>
      )}
      <Panel>
        <PanelHeader>
          <div>
            <h2>两端仓库绑定</h2>
            <p>项目资料共用，每台电脑维护自己的绝对路径。</p>
          </div>
          <div className="actions">
            <Button
              size="small"
              onClick={() => ui.open({ kind: "edit", project: p })}
            >
              <Icon name="settings" />
              项目设置
            </Button>
            <Button
              size="small"
              disabled={ui.busy}
              onClick={() =>
                void ui.run(async () => {
                  const result = await ui.api<{ ok: boolean; detail: string }>(
                    "/check",
                    "POST",
                  );
                  ui.notify(result.detail);
                })
              }
            >
              <Icon name="refresh" />
              检查两端状态
            </Button>
          </div>
        </PanelHeader>
        <PanelBody>
          <div className="endpoint-grid">
            {endpoint("B")}
            {endpoint("A")}
          </div>
        </PanelBody>
        <div className="branch-check">
          <div>
            <b>
              <Icon name={pending.length ? "alert" : "check"} />
              {pending.length
                ? "路径或分支仍需确认"
                : "两端使用同一同步分支"}{" "}
              <Branch name={p.branch} />
            </b>
            <p>执行前重新核对仓库、分支与历史，所有代码交接在后台完成。</p>
          </div>
          <div className="actions">
            <Button
              size="small"
              disabled={ui.busy}
              onClick={() => ui.open({ kind: "branch", project: p })}
            >
              设置同步分支
            </Button>
            {own && own.branch !== p.branch && (
              <Button
                size="small"
                onClick={() => ui.open({ kind: "align", project: p })}
              >
                对齐本机分支
              </Button>
            )}
          </div>
        </div>
      </Panel>
      {latest && <JobPanel job={latest} />}
      <Panel>
        <PanelHeader>
          <div>
            <h2>{role === "B" ? "本机待同步内容" : "自动处理规则"}</h2>
            <p>
              {role === "B"
                ? "已有提交沿用原说明，未提交文件可在同步弹窗中选择。"
                : "只按已确认项目、分支和提交处理请求。"}
            </p>
          </div>
          {role === "B" && (
            <Badge className="blue">{changes?.ahead ?? "—"} 条待推送记录</Badge>
          )}
        </PanelHeader>
        <PanelBody>
          {role === "B" ? (
            <>
              {loadError && <Alert className="red">{loadError}</Alert>}
              {changes?.commits.length ? (
                <div className="commit-list">
                  {changes.commits.map((commit) => (
                    <div className="commit-row" key={commit.sha}>
                      <Sha value={commit.sha} />
                      <div>
                        <b>{commit.message}</b>
                        <p>{formatTime(commit.time)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ fontSize: 12 }}>
                  {currentTask
                    ? "当前任务处理中，完成后会更新待同步内容。"
                    : "暂无待推送提交，或尚未读取本机仓库。"}
                </p>
              )}
              {!!own?.dirty.length && (
                <Alert>
                  本机还有 {own.dirty.length}{" "}
                  个未提交文件，可在“同步并推送”中选择文件并填写新提交说明。
                </Alert>
              )}
            </>
          ) : (
            <dl className="definition">
              <dt>请求来源</dt>
              <dd>{state.peer?.name || "等待开发端连接"}</dd>
              <dt>本机处理</dt>
              <dd>自动接收 → 更新本机代码 → 推送 GitLab → 回传结果</dd>
              <dt>凭据来源</dt>
              <dd>当前系统用户已配置的 Git 凭据</dd>
              <dt>失败恢复</dt>
              <dd>保留本次提交和进度，从失败步骤重试</dd>
            </dl>
          )}
        </PanelBody>
      </Panel>
      <div className="page-note">
        <Icon name="info" />
        同步过程自动交接，全程无需手动下载、上传或导入 ZIP。
      </div>
    </>
  );
}
