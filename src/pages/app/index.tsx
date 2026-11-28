import Button, { ButtonLink } from "../../components/button";
import Field, { Input, TextField, Checkbox } from "../../components/field";
import Select from "../../components/select";
import Panel, { PanelHeader, PanelBody } from "../../components/panel";
import Table from "../../components/table";
import Badge from "../../components/badge";
import { Alert, EmptyState, FormMessage } from "../../components/feedback";
import DirectoryField from "../../components/directory-field";
import DeviceContext from "../../components/device-context";
import MachineSettings from "../../components/machine-settings";
import LegacyProfile from "../../components/legacy-profile";
import { useEffect, useState, type FormEvent } from "react";
import {
  IconGitBranch,
  IconLayoutGrid,
  IconHistory,
  IconPackage,
  IconSettings,
  IconUpload,
  IconDownload,
  IconPlus,
} from "@tabler/icons-react";
import { api as requestApi } from "../../api";
import { canRetry, taskStatus, taskTitle } from "../../task-presentation";
import type { State, Task, Item, Repo } from "../../types";
import Modal, { ModalBody, ModalFooter } from "../../components/modal";
const format = (time?: number | null) =>
  time ? new Date(time * 1000).toLocaleString("zh-CN") : "暂无";
const nav = [
  { key: "sync", label: "同步工作台", Icon: IconLayoutGrid },
  { key: "history", label: "任务记录", Icon: IconHistory },
  { key: "manual", label: "手动交接", Icon: IconPackage },
  { key: "settings", label: "设置", Icon: IconSettings },
];
type Dialog = {
  kind: string;
  repo?: Repo;
  task?: Task;
  item?: Item;
} | null;
export default function App() {
  const [state, setState] = useState<State>();
  function api<T>(path: string, method = "GET", body?: unknown) {
    return requestApi<T>(path, method, body, state?.settings.role);
  }
  function acceptState(result: State) {
    setState((previous) =>
      !previous || result.configRevision >= previous.configRevision
        ? result
        : previous,
    );
  }
  const [page, setPage] = useState("sync");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [dialog, setDialog] = useState<Dialog>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [choices, setChoices] = useState<
    Record<
      string,
      {
        source: string;
        target: string;
        update: string;
      }
    >
  >({});
  const [activeId, setActiveId] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Task>();
  const [diff, setDiff] = useState("");
  const refresh = async () => acceptState(await api<State>("/state"));
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const result = await api<State>("/state");
        if (alive) acceptState(result);
      } catch (e) {
        if (alive) setError(String(e));
      }
    };
    void load();
    const timer = setInterval(load, 2500);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 4000);
    return () => clearTimeout(timer);
  }, [notice]);
  useEffect(() => {
    setSelected([]);
    setChoices({});
    setActiveId("");
    setDialog(null);
    setPreview(undefined);
    setFile(undefined);
    setDiff("");
    setSearch("");
    setFilter("");
  }, [state?.settings.role]);
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const close = () => {
    setDialog(null);
    setPreview(undefined);
    setFile(undefined);
    setError("");
  };
  if (!state)
    return (
      <main>
        <h1>Commit Bridge</h1>
        <p role="status">正在读取本机配置…</p>
        {error && <p role="alert">{error}</p>}
      </main>
    );
  const a = state.settings.role === "A";
  const roleLabel = a ? "中转端" : "开发端";
  const pageDescription = {
    settings: `正在编辑 ${state.device.name} 的${roleLabel}配置，仓库路径位于这台电脑。`,
    sync: a
      ? "从共享目录接收开发端请求，获取或推送 GitLab 代码并回传结果。"
      : "选择本机仓库，上传已提交版本或接收中转端提供的更新。",
    history: a
      ? "查看本中转端接收的任务、GitLab 处理结果与回传记录。"
      : "查看本开发端发起的任务和代码实际应用结果。",
    manual: a
      ? "导入开发端提交包并推送 GitLab，或生成更新包交给开发端。"
      : "导出本机提交包交给中转端，或导入中转端生成的更新包。",
  }[page];
  const active = state.tasks.find((task) => task.id === activeId);
  const choice = (repo: Repo) =>
    choices[repo.key] || {
      source: repo.current,
      target: repo.current,
      update: repo.update,
    };
  const start = (type: "upload" | "update", manual = false) =>
    run(async () => {
      const task = await api<Task>("/tasks", "POST", {
        type,
        manual,
        items: state.repos
          .filter((repo) => selected.includes(repo.key))
          .map((repo) => ({
            key: repo.key,
            source: choice(repo).source,
            target:
              type === "upload" ? choice(repo).target : choice(repo).update,
          })),
      });
      setActiveId(task.id);
      if (manual)
        window.location.assign(
          `/api/tasks/${task.id}/download?role=${state.settings.role}`,
        );
      else setPage("sync");
    });
  const retry = (task: Task, item: Item, target?: string) =>
    run(async () => {
      await api(`/tasks/${task.id}/retry`, "POST", { key: item.key, target });
      setNotice("已重新处理此仓库");
    });
  const rows = (task: Task) => (
    <div className="task-items">
      {task.items.map((item) => (
        <div className="task-row" key={item.key}>
          <div>
            <b>{item.name}</b>
            <small className="cell-meta mono">{item.key}</small>
          </div>
          <div>
            <span className="branch">{item.target}</span>
            <small className="cell-meta mono" title={item.sha}>
              {item.sha || "等待获取"}
            </small>
          </div>
          <div>
            <Badge status={taskStatus(task, item.status, a)} />
            {item.fetched && (
              <p className="cell-meta">中转端获取时间 {format(item.fetched)}</p>
            )}
            {item.error && <p className="cell-meta warn">{item.error}</p>}
            {!a &&
              task.type === "upload" &&
              ["failed", "verify"].includes(item.status) && (
                <p className="cell-meta">
                  请在中转端重试推送或核验，处理结果会回传到此处。
                </p>
              )}
            {!a &&
              task.type === "update" &&
              item.status === "failed" &&
              !item.file && (
                <p className="cell-meta">请在中转端重试获取更新包。</p>
              )}
          </div>
          <div className="actions">
            {canRetry(task, item, a) && (
              <Button
                disabled={busy}
                onClick={() => void retry(task, item)}
                size="small"
              >
                {item.status === "pending"
                  ? "应用已接收的更新"
                  : item.status === "verify"
                    ? "重新核验"
                    : item.status === "conflict"
                      ? "重新检查合并结果"
                      : "重试此仓库"}
              </Button>
            )}
            {a && task.type === "upload" && item.status === "failed" && (
              <Button
                onClick={() => setDialog({ kind: "target", task, item })}
                size="small"
              >
                改推新分支
              </Button>
            )}
            {task.type === "update" && !a && item.sha && item.file && (
              <Button
                onClick={() =>
                  void run(async () => {
                    const result = await api<{
                      commits: string;
                      patch: string;
                    }>(
                      `/tasks/${task.id}/diff?key=${encodeURIComponent(item.key)}`,
                    );
                    setDiff(result.commits + "\n\n" + result.patch);
                    setDialog({ kind: "diff" });
                  })
                }
                variant="text"
              >
                查看差异
              </Button>
            )}
            {["pushed", "contained"].includes(item.status) && (
              <ButtonLink
                variant="text"
                target="_blank"
                rel="noreferrer"
                href={
                  "https://" +
                  item.key +
                  "/-/tree/" +
                  item.target.split("/").map(encodeURIComponent).join("/")
                }
              >
                GitLab 分支
              </ButtonLink>
            )}
          </div>
        </div>
      ))}
    </div>
  );
  const taskTable = (tasks: Task[]) => (
    <div className="table-scroll">
      <Table className="activity-table" role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader">任务</th>
            <th role="columnheader">仓库</th>
            <th role="columnheader">{a ? "GitLab 处理状态" : "开发端结果"}</th>
            <th role="columnheader">创建时间</th>
            <th role="columnheader">操作</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {tasks.map((task) => (
            <tr role="row" key={task.id}>
              <td role="cell">
                <b>{taskTitle(task, a)}</b>
                <small className="cell-meta mono">
                  {task.id.slice(0, 10)} ·{" "}
                  {task.manual ? "手动交接" : "共享目录"}
                </small>
              </td>
              <td data-column="仓库">
                {task.items.map((item) => item.name).join("、")}
              </td>
              <td role="cell">
                {Array.from(new Set(task.items.map((item) => item.status))).map(
                  (status) => (
                    <Badge key={status} status={taskStatus(task, status, a)} />
                  ),
                )}
              </td>
              <td data-column="创建时间">{format(task.created)}</td>
              <td role="cell">
                <Button
                  onClick={() => setDialog({ kind: "detail", task })}
                  size="small"
                >
                  详情
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
      {!tasks.length && <EmptyState>暂无任务记录</EmptyState>}
    </div>
  );
  const repoList = (
    <Panel>
      <PanelHeader>
        <h2>{a ? "为开发端生成更新包" : "开发端仓库"}</h2>
        <Button onClick={() => setPage("settings")} size="small">
          管理仓库
        </Button>
      </PanelHeader>
      <div className="table-scroll">
        <Table className="repo-table" role="table">
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader" className="checkcell">
                <Checkbox
                  type="checkbox"
                  aria-label="全选仓库"
                  checked={
                    !!state.repos.length &&
                    selected.length === state.repos.length
                  }
                  onChange={(e) =>
                    setSelected(
                      e.target.checked
                        ? state.repos.map((repo) => repo.key)
                        : [],
                    )
                  }
                />
              </th>
              <th role="columnheader">仓库</th>
              {!a && <th role="columnheader">当前分支</th>}
              <th role="columnheader">
                {a
                  ? "获取的 GitLab 分支"
                  : page === "manual"
                    ? "上传至 GitLab 分支"
                    : "更新分支"}
              </th>
              <th role="columnheader">操作</th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            {state.repos.map((repo) => (
              <tr role="row" key={repo.key}>
                <td role="cell" className="checkcell">
                  <Checkbox
                    type="checkbox"
                    aria-label={"选择 " + repo.alias}
                    checked={selected.includes(repo.key)}
                    onChange={(e) =>
                      setSelected(
                        e.target.checked
                          ? [...selected, repo.key]
                          : selected.filter((key) => key !== repo.key),
                      )
                    }
                  />
                </td>
                <td role="cell">
                  <b>{repo.alias}</b>
                  <small className="cell-meta mono">{repo.key}</small>
                  {repo.error && (
                    <small className="cell-meta warn">{repo.error}</small>
                  )}
                </td>
                {!a && (
                  <td role="cell">
                    <span className="branch">
                      {repo.current || "分离 HEAD"}
                    </span>
                    {!!repo.dirty && (
                      <small className="cell-meta warn">
                        {repo.dirty} 个文件待提交，仅上传已提交内容
                      </small>
                    )}
                  </td>
                )}
                <td role="cell">
                  <span className="branch">
                    {!a && page === "manual"
                      ? choice(repo).target
                      : choice(repo).update}
                  </span>
                </td>
                <td role="cell">
                  <Button
                    onClick={() => setDialog({ kind: "branch", repo })}
                    size="small"
                  >
                    {a ? "设置获取分支" : "调整分支"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
        {!state.repos.length && (
          <EmptyState>请先在设置中添加本机仓库</EmptyState>
        )}
      </div>
      <div className="op-strip">
        <div className="op-summary">
          <b>已选择 {selected.length} 个仓库</b>
          <div className="preview">
            {state.repos
              .filter((repo) => selected.includes(repo.key))
              .map((repo) => (
                <span key={repo.key}>
                  {a
                    ? `${repo.alias} · GitLab ${choice(repo).update} → 更新包`
                    : `${repo.alias} · 上传 ${choice(repo).source} → ${choice(repo).target}${page === "sync" ? " · 更新 " + choice(repo).update : ""}`}
                </span>
              ))}
          </div>
        </div>
        <div className="actions">
          {page === "manual" ? (
            <Button
              disabled={busy || !selected.length}
              onClick={() => void start(a ? "update" : "upload", true)}
              variant="primary"
            >
              <IconDownload size={16} />
              {a ? "生成更新包" : "导出提交包"}
            </Button>
          ) : (
            <>
              <Button
                disabled={busy || !selected.length || !state.shareAvailable}
                onClick={() => void start("update")}
                variant="secondary"
              >
                <IconDownload size={16} />
                更新代码
              </Button>
              <Button
                disabled={busy || !selected.length || !state.shareAvailable}
                onClick={() => void start("upload")}
                variant="primary"
              >
                <IconUpload size={16} />
                上传我的提交
              </Button>
            </>
          )}
        </div>
      </div>
    </Panel>
  );
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    await run(async () => {
      if (dialog?.kind === "machine") await api("/settings", "PUT", data);
      if (dialog?.kind === "repo")
        await api("/repos", "POST", { ...data, oldKey: dialog.repo?.key });
      if (dialog?.kind === "branch" && dialog.repo)
        setChoices((previous) => ({
          ...previous,
          [dialog.repo!.key]: { ...choice(dialog.repo!), ...data },
        }));
      if (dialog?.kind === "target")
        await api(`/tasks/${dialog.task!.id}/retry`, "POST", {
          key: dialog.item!.key,
          target: data.target,
        });
      close();
      setNotice("已保存");
    });
  }
  const field = (
    label: string,
    name: string,
    value: string,
    required = true,
  ) =>
    name === "path" || name === "share" ? (
      <DirectoryField
        label={label}
        name={name}
        defaultValue={value}
        required={required}
        computer={state.device.name}
      />
    ) : (
      <TextField
        label={label}
        name={name}
        defaultValue={value}
        required={required}
      />
    );
  const title = dialog
    ? {
        machine: "本机设置",
        repo: (dialog.repo ? "编辑" : "添加") + roleLabel + "仓库",
        branch: a
          ? "设置获取分支"
          : page === "manual"
            ? "设置提交包分支"
            : "调整上传与更新分支",
        detail: "任务详情",
        import: a ? "导入提交包" : "导入更新包",
        target: "改推新分支",
        diff: "提交与文件差异",
        remove: "移除仓库配置",
      }[dialog.kind] || ""
    : "";
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <IconGitBranch />
          </span>
          <div>
            <b>Commit Bridge</b>
            <small>Git 离线交接</small>
          </div>
        </div>
        <nav className="nav">
          {nav.map(({ key, label, Icon }) => (
            <Button
              key={key}
              aria-current={page === key ? "page" : undefined}
              onClick={() => setPage(key)}
              variant="navigation"
            >
              <Icon size={18} />
              {a && key === "sync" ? "接收工作台" : label}
            </Button>
          ))}
        </nav>
        <div className="side-foot">
          <p>
            {state.device.name}
            <br />
            {roleLabel} · {state.device.system}
          </p>
        </div>
      </aside>
      <header className="top">
        <strong>
          {a && page === "sync"
            ? "接收工作台"
            : nav.find((item) => item.key === page)?.label}
        </strong>
        <span className="top-device">
          {state.device.name} <Badge className="blue">{roleLabel}</Badge>
        </span>
      </header>
      <main>
        <DeviceContext device={state.device} role={state.settings.role} />
        <div className="page-head">
          <div>
            <h1>
              {a && page === "sync"
                ? "接收工作台"
                : nav.find((item) => item.key === page)?.label}
            </h1>
            <p>{pageDescription}</p>
          </div>
        </div>
        {error && !dialog && (
          <Alert role="alert" className="error">
            {error}
          </Alert>
        )}
        {state.error && <Alert>{state.error}</Alert>}
        {state.legacy && page !== "settings" && (
          <Alert>
            有旧配置等待确认角色归属。
            <Button variant="text" onClick={() => setPage("settings")}>
              前往设置确认
            </Button>
          </Alert>
        )}
        {page === "sync" && (
          <>
            <div className="status-rail">
              <div className="signal">
                <div>
                  <b>共享目录</b>
                  <p>
                    <Badge>{state.shareAvailable ? "可用" : "不可用"}</Badge>
                  </p>
                  <small>{state.settings.share || "尚未配置"}</small>
                </div>
              </div>
              <div className="signal">
                <div>
                  <b>{a ? "本机自动处理" : "中转端"}</b>
                  <p>
                    <Badge>
                      {a
                        ? state.workerRunning
                          ? "运行中"
                          : "已停止"
                        : state.heartbeat &&
                            Date.now() / 1000 - state.heartbeat < 30
                          ? "在线"
                          : "等待连接"}
                    </Badge>
                  </p>
                  <small>
                    {a
                      ? `${state.device.name} · 自动扫描交接请求`
                      : "上次在线 " + format(state.heartbeat)}
                  </small>
                </div>
              </div>
              <div className="signal">
                <div>
                  <b>GitLab 访问</b>
                  <p>
                    {a
                      ? state.connection
                        ? state.connection.ok
                          ? "获取连接正常"
                          : "连接检查失败"
                        : "等待检查"
                      : "由中转端 处理"}
                  </p>
                  {a && (
                    <Button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          await api("/check-gitlab", "POST");
                          setNotice("已完成 GitLab 获取连接检查");
                        })
                      }
                      variant="text"
                    >
                      检查连接
                    </Button>
                  )}
                  <small>
                    {state.connection
                      ? format(state.connection.time)
                      : "沿用中转端的系统 Git 凭据"}
                  </small>
                </div>
              </div>
            </div>
            {!a && repoList}
            {active && (
              <Panel className="task-panel">
                <PanelHeader>
                  <h2>{taskTitle(active, a)}</h2>
                  <Button onClick={() => setActiveId("")} size="small">
                    收起
                  </Button>
                </PanelHeader>
                {rows(active)}
              </Panel>
            )}
            <Panel>
              <PanelHeader>
                <h2>{a ? "中转端接收与处理记录" : "开发端最近任务"}</h2>
              </PanelHeader>
              {taskTable(state.tasks.slice(0, 8))}
            </Panel>
          </>
        )}
        {page === "history" && (
          <Panel>
            <div className="filters">
              <Field>
                <span>搜索任务</span>
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="仓库、分支或提交号"
                />
              </Field>
              <Field>
                <span>操作类型</span>
                <Select
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                >
                  <option value="">全部类型</option>
                  <option value="upload">
                    {a ? "推送开发端提交" : "上传提交"}
                  </option>
                  <option value="update">{a ? "获取更新" : "更新代码"}</option>
                </Select>
              </Field>
            </div>
            {taskTable(
              state.tasks.filter(
                (task) =>
                  (!filter || task.type === filter) &&
                  JSON.stringify(task)
                    .toLowerCase()
                    .includes(search.toLowerCase()),
              ),
            )}
          </Panel>
        )}
        {page === "manual" && (
          <>
            <Panel className="feature">
              <div>
                <h2>{a ? "导入提交包" : "导入更新包"}</h2>
                <p>
                  {a
                    ? "接收开发端导出的提交 ZIP，确认后由本机推送 GitLab。"
                    : "接收中转端生成的更新 ZIP，按本地分支与工作区状态检查和应用。"}
                </p>
              </div>
              <Button
                onClick={() => setDialog({ kind: "import" })}
                variant="secondary"
              >
                选择交接包
              </Button>
            </Panel>
            {repoList}
            <Panel>
              <PanelHeader>
                <h2>{roleLabel}手动交接记录</h2>
              </PanelHeader>
              {taskTable(state.tasks.filter((task) => task.manual))}
            </Panel>
          </>
        )}
        {page === "settings" && (
          <>
            {state.legacy && (
              <LegacyProfile
                legacy={state.legacy}
                busy={busy}
                onAssign={(role) =>
                  void run(async () => {
                    await api("/migrate-profile", "POST", { role });
                    setNotice(
                      "旧配置已归入" + (role === "A" ? "中转端" : "开发端"),
                    );
                  })
                }
              />
            )}
            <Panel>
              <PanelHeader>
                <h2>此电脑的服务设置</h2>
                <Button
                  onClick={() => setDialog({ kind: "machine" })}
                  size="small"
                >
                  编辑本机设置
                </Button>
              </PanelHeader>
              <PanelBody>
                <dl className="details-list">
                  <dt>服务所在电脑</dt>
                  <dd>
                    {state.device.name} · {state.device.system}
                  </dd>
                  <dt>当前服务角色</dt>
                  <dd>{roleLabel}</dd>
                  <dt>共享目录</dt>
                  <dd className="mono">{state.settings.share || "未配置"}</dd>
                </dl>
              </PanelBody>
            </Panel>
            <Panel>
              <PanelHeader>
                <h2>{roleLabel}仓库配置</h2>
                <Button
                  onClick={() => setDialog({ kind: "repo" })}
                  variant="primary"
                >
                  <IconPlus size={16} />
                  添加仓库
                </Button>
              </PanelHeader>
              <div className="table-scroll">
                <Table className="settings-table" role="table">
                  <thead role="rowgroup">
                    <tr role="row">
                      <th role="columnheader">仓库</th>
                      <th role="columnheader">
                        {state.device.name} 上的{roleLabel}路径
                      </th>
                      <th role="columnheader">
                        {a ? "默认获取分支" : "默认更新分支"}
                      </th>
                      <th role="columnheader">操作</th>
                    </tr>
                  </thead>
                  <tbody role="rowgroup">
                    {state.repos.map((repo) => (
                      <tr role="row" key={repo.key}>
                        <td role="cell">
                          <b>{repo.alias}</b>
                          <small className="cell-meta mono">{repo.key}</small>
                        </td>
                        <td role="cell" className="mono">
                          {repo.path}
                        </td>
                        <td role="cell">{repo.update}</td>
                        <td role="cell">
                          <div className="actions">
                            <Button
                              onClick={() => setDialog({ kind: "repo", repo })}
                              size="small"
                            >
                              编辑
                            </Button>
                            <Button
                              onClick={() =>
                                setDialog({ kind: "remove", repo })
                              }
                              size="small"
                            >
                              移除
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            </Panel>
          </>
        )}
      </main>
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
      {dialog && (
        <Modal title={title} close={close}>
          {["machine", "repo", "branch", "target"].includes(dialog.kind) ? (
            <form onSubmit={(e) => void submit(e)}>
              <ModalBody>
                <div className="field-stack">
                  {dialog.kind === "machine" && (
                    <>
                      <MachineSettings state={state} />
                      <Button
                        type="button"
                        disabled={busy}
                        onClick={(e) => {
                          const form = e.currentTarget.form!;
                          void run(async () => {
                            await api("/check-share", "POST", {
                              share: new FormData(form).get("share"),
                            });
                            setNotice("共享目录读写检查通过");
                          });
                        }}
                      >
                        检查共享目录
                      </Button>
                    </>
                  )}
                  {dialog.kind === "repo" && (
                    <>
                      {field("显示名称", "alias", dialog.repo?.alias || "")}
                      {field("GitLab 项目标识", "key", dialog.repo?.key || "")}
                      {field(
                        "本地仓库绝对路径",
                        "path",
                        dialog.repo?.path || "",
                      )}
                      {field(
                        a ? "默认获取分支" : "默认更新分支",
                        "update",
                        dialog.repo?.update || "main",
                      )}
                      <small>
                        此路径属于 {state.device.name}（{state.device.system}
                        ）的{roleLabel}。保存时核对 Git 仓库与 origin 地址。
                      </small>
                    </>
                  )}
                  {dialog.kind === "branch" && dialog.repo && (
                    <>
                      {!a && (
                        <>
                          {field(
                            "上传源分支",
                            "source",
                            choice(dialog.repo).source,
                          )}
                          {field(
                            "GitLab 目标分支",
                            "target",
                            choice(dialog.repo).target,
                          )}
                        </>
                      )}
                      {(a || page !== "manual") &&
                        field(
                          a ? "要获取的 GitLab 分支" : "本次更新分支",
                          "update",
                          choice(dialog.repo).update,
                        )}
                    </>
                  )}
                  {dialog.kind === "target" &&
                    field(
                      "新的 GitLab 目标分支",
                      "target",
                      dialog.item!.target + "-handoff",
                    )}
                  {error && <FormMessage>{error}</FormMessage>}
                </div>
              </ModalBody>
              <ModalFooter>
                <Button type="button" onClick={close}>
                  取消
                </Button>
                <Button type="submit" disabled={busy} variant="primary">
                  {busy ? "处理中…" : "保存"}
                </Button>
              </ModalFooter>
            </form>
          ) : (
            <>
              <ModalBody>
                {dialog.kind === "detail" && (
                  <>
                    <p className="muted">
                      {a
                        ? "本中转端负责获取、推送和回传，开发端负责应用更新。"
                        : "这里显示本开发端收到的处理结果及本地应用状态。"}
                    </p>
                    {rows(
                      state.tasks.find((task) => task.id === dialog.task!.id) ||
                        dialog.task!,
                    )}
                    <h3>处理记录</h3>
                    <ol className="timeline">
                      {(
                        state.tasks.find(
                          (task) => task.id === dialog.task!.id,
                        ) || dialog.task!
                      ).log.map((entry, i) => (
                        <li key={i}>
                          {format(entry.time)} · {entry.text}
                        </li>
                      ))}
                    </ol>
                    {dialog.task!.items.some((item) => item.file) && (
                      <ButtonLink
                        href={`/api/tasks/${dialog.task!.id}/download?role=${state.settings.role}`}
                      >
                        {dialog.task!.type === "upload"
                          ? a
                            ? "下载原提交包"
                            : "下载提交包"
                          : a
                            ? "下载更新包，交给开发端"
                            : "下载已接收的更新包"}
                      </ButtonLink>
                    )}
                  </>
                )}
                {dialog.kind === "diff" && (
                  <pre
                    style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
                  >
                    {diff}
                  </pre>
                )}
                {dialog.kind === "remove" && (
                  <p>
                    确认移除 {dialog.repo?.alias} 在 {state.device.name} 上的
                    {roleLabel}配置？本地仓库文件会保留。
                  </p>
                )}
                {dialog.kind === "import" && (
                  <>
                    <p className="muted">
                      {a
                        ? "请导入开发端的提交包，本机将向清单指定的 GitLab 分支推送。"
                        : "请导入中转端的更新包，目标分支已检出、工作区干净且可快进时自动应用，其他情况保留待处理结果。"}
                    </p>
                    <div
                      className="drop"
                      onDragOver={(e) => e.preventDefault()}
                      onDrop={(e) => {
                        e.preventDefault();
                        setFile(e.dataTransfer.files[0]);
                        setPreview(undefined);
                      }}
                    >
                      <Field>
                        <span>选择交接 ZIP，或拖到此处</span>
                        <Input
                          type="file"
                          accept=".zip"
                          onChange={(e) => {
                            setFile(e.target.files?.[0]);
                            setPreview(undefined);
                          }}
                        />
                      </Field>
                      {file?.name}
                    </div>
                    <Button
                      disabled={busy || !file}
                      onClick={() =>
                        void run(async () => {
                          const data = new FormData();
                          data.append("file", file!);
                          setPreview(await api<Task>("/import", "POST", data));
                        })
                      }
                    >
                      预览并校验
                    </Button>
                    {preview && (
                      <>
                        <p>
                          {preview.items.length} 个仓库 · {preview.id}
                        </p>
                        {preview.items.map((item) => (
                          <p key={item.key}>
                            {item.name} · {item.target} ·{" "}
                            <code>{item.sha}</code>
                          </p>
                        ))}
                      </>
                    )}
                  </>
                )}
                {error && <FormMessage>{error}</FormMessage>}
              </ModalBody>
              <ModalFooter>
                <Button onClick={close}>关闭</Button>
                {dialog.kind === "remove" && (
                  <Button
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await api(
                          "/repos?key=" + encodeURIComponent(dialog.repo!.key),
                          "DELETE",
                        );
                        setSelected((previous) =>
                          previous.filter((key) => key !== dialog.repo!.key),
                        );
                        close();
                      })
                    }
                    variant="danger"
                  >
                    移除配置
                  </Button>
                )}
                {dialog.kind === "import" && (
                  <Button
                    disabled={busy || !preview}
                    onClick={() =>
                      void run(async () => {
                        const data = new FormData();
                        data.append("file", file!);
                        const task = await api<Task>(
                          "/import?confirm=true",
                          "POST",
                          data,
                        );
                        setActiveId(task.id);
                        close();
                        setPage("sync");
                      })
                    }
                    variant="primary"
                  >
                    {a ? "确认并推送" : "确认接收并检查"}
                  </Button>
                )}
              </ModalFooter>
            </>
          )}
        </Modal>
      )}
    </div>
  );
}
