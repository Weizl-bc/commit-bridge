import { useState } from "react";
import { useCenter } from "../../context/center";
import { active, issues } from "../../center-utils";
import type { Project, Role } from "../../center-types";
import Button from "../../components/button";
import Icon from "../../components/icon";
import Badge from "../../components/badge";
import Panel from "../../components/panel";
import Table from "../../components/table";
import { EmptyState } from "../../components/feedback";
import { Branch, JobStatus } from "../../components/center-labels";
import { Input } from "../../components/field";
import Select from "../../components/select";

export default function Repositories() {
  const ui = useCenter();
  const { state } = ui;
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const projects = state.projects.filter(
    (p) =>
      (p.name + p.key).toLowerCase().includes(search.toLowerCase()) &&
      (!filter ||
        (filter === "ready" ? !issues(p).length : !!issues(p).length)),
  );
  function status(project: Project) {
    const task = state.tasks.find(
      (t) => t.projectId === project.id && active(t),
    );
    if (task) return <JobStatus status={task.status} />;
    const missing = issues(project);
    if (missing.length)
      return (
        <Badge className="amber">
          {missing.some((i) => i.type === "path") ? "待绑定路径" : "分支待对齐"}
        </Badge>
      );
    const local = project.bindings.B,
      relay = project.bindings.A;
    if (!state.channelAvailable || !state.peer?.online)
      return <Badge className="amber">等待连接</Badge>;
    if (relay?.dirty.length || relay?.busy)
      return <Badge className="amber">中转端有本地改动</Badge>;
    if (local?.sha === relay?.sha)
      return <Badge className="green">两端本地版本一致</Badge>;
    return <Badge className="blue">有版本待同步 / 获取</Badge>;
  }
  const deviceName = (role: Role) =>
    state.settings.role === role
      ? state.device.name
      : (state.peer?.role === role ? state.peer.name : undefined) ||
        (role === "A" ? "中转端电脑" : "开发端电脑");
  return (
    <>
      <div className="page-head">
        <div>
          <h1>仓库中心</h1>
          <p>同一个项目，两端各自绑定目录，围绕同一个分支自动同步。</p>
        </div>
        <Button variant="primary" onClick={() => ui.open({ kind: "create" })}>
          <Icon name="plus" />
          新建项目
        </Button>
      </div>
      <Panel aria-label="项目列表">
        <div className="toolbar">
          <div className="toolbar-left">
            <div className="search">
              <Icon name="search" />
              <Input
                type="search"
                aria-label="搜索项目"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="搜索项目名称或 GitLab 地址"
              />
            </div>
            <Select
              aria-label="筛选项目状态"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="">全部状态</option>
              <option value="ready">可同步项目</option>
              <option value="pending">待完善配置</option>
            </Select>
          </div>
          <small>共 {state.projects.length} 个项目</small>
        </div>
        {projects.length ? (
          <Table className="repo-table">
            <thead>
              <tr>
                <th>项目</th>
                <th>同步分支</th>
                <th>开发端本地目录</th>
                <th>中转端本地目录</th>
                <th>状态 / 操作</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id}>
                  <td>
                    <div className="repo-name">
                      <span className="repo-icon">
                        <Icon name="box" />
                      </span>
                      <div>
                        <button
                          className="repo-link"
                          onClick={() => ui.navigate("repos", p.id)}
                        >
                          {p.name}
                        </button>
                        <small>{p.description || "GitLab 项目"}</small>
                        <small>{p.key}</small>
                      </div>
                    </div>
                  </td>
                  <td>
                    <Branch name={p.branch} />
                  </td>
                  {(["B", "A"] as Role[]).map((role) => (
                    <td key={role}>
                      <b style={{ fontSize: 12 }}>{deviceName(role)}</b>
                      <small className="mono path">
                        {p.bindings[role]?.path || "尚未绑定本机路径"}
                      </small>
                      <small>
                        {p.bindings[role]?.branch
                          ? "当前分支 " + p.bindings[role]!.branch
                          : "在对应电脑完成绑定"}
                      </small>
                    </td>
                  ))}
                  <td>
                    <div className="status-cell">
                      {status(p)}
                      <Button
                        size="small"
                        onClick={() => ui.navigate("repos", p.id)}
                      >
                        <Icon name="arrow" />
                        进入项目
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <EmptyState>
            <Icon name="box" />
            <h3>
              {state.projects.length ? "没有匹配的项目" : "创建你的第一个项目"}
            </h3>
            <p>
              {state.projects.length
                ? "调整搜索或筛选条件后重试。"
                : "项目只需建立一次，再分别绑定两端路径。"}
            </p>
            <Button
              onClick={() =>
                state.projects.length
                  ? (setSearch(""), setFilter(""))
                  : ui.open({ kind: "create" })
              }
            >
              {state.projects.length ? "清除筛选" : "新建项目"}
            </Button>
          </EmptyState>
        )}
        <div className="table-foot">
          <span>项目资料两端共用，本地目录由对应电脑维护。</span>
          <span>本机实例 {state.device.id.slice(0, 8)}</span>
        </div>
      </Panel>
      <div className="page-note">
        <Icon name="info" />
        首次配置：连接自动交接通道 → 创建项目 → 两端分别绑定路径 →
        检查统一分支。
      </div>
    </>
  );
}
