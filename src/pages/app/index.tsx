import Button, { ButtonLink } from "../../components/button";
import Field, { Input, TextField, Checkbox } from "../../components/field";
import Select from "../../components/select";
import Panel, { PanelHeader, PanelBody } from "../../components/panel";
import Table from "../../components/table";
import Badge from "../../components/badge";
import { Alert, EmptyState, FormMessage } from "../../components/feedback";
import DirectoryField from "../../components/directory-field";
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
import { api } from "../../api";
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
  const refresh = async () => setState(await api<State>("/state"));
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const result = await api<State>("/state");
        if (alive) setState(result);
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
      if (manual) window.location.assign(`/api/tasks/${task.id}/download`);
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
            <Badge status={item.status} />
            {item.fetched && (
              <p className="cell-meta">中转端获取时间 {format(item.fetched)}</p>
            )}
            {item.error && <p className="cell-meta warn">{item.error}</p>}
          </div>
          <div className="actions">
            {(["pending", "conflict", "failed", "verify"].includes(
              item.status,
            ) ||
              (a && task.type === "upload")) && (
              <Button
                disabled={busy}
                onClick={() => void retry(task, item)}
                size="small"
              >
                {item.status === "pending"
                  ? "应用已接收的更新"
                  : item.status === "verify"
                    ? "重新核验"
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
            {task.type === "update" && !a && item.sha && (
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
            <th role="columnheader">状态</th>
            <th role="columnheader">创建时间</th>
            <th role="columnheader">操作</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {tasks.map((task) => (
            <tr role="row" key={task.id}>
              <td role="cell">
                <b>{task.type === "upload" ? "上传提交" : "更新代码"}</b>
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
                    <Badge key={status} status={status} />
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
        <h2>仓库列表</h2>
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
              <th role="columnheader">当前分支</th>
              <th role="columnheader">更新分支</th>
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
                <td role="cell">
                  <span className="branch">{repo.current || "分离 HEAD"}</span>
                  {!!repo.dirty && (
                    <small className="cell-meta warn">
                      {repo.dirty} 个文件待提交，仅上传已提交内容
                    </small>
                  )}
                </td>
                <td role="cell">
                  <span className="branch">{choice(repo).update}</span>
                </td>
                <td role="cell">
                  <Button
                    onClick={() => setDialog({ kind: "branch", repo })}
                    size="small"
                  >
                    调整分支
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
                  {repo.alias} {choice(repo).source} → {choice(repo).target} ·
                  更新 {choice(repo).update}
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
          [dialog.repo!.key]: data as {
            source: string;
            target: string;
            update: string;
          },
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
        repo: dialog.repo ? "编辑仓库" : "添加仓库",
        branch: "调整分支",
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
          <p>{roleLabel} · 本机服务</p>
        </div>
      </aside>
      <header className="top">
        <strong>
          {a && page === "sync"
            ? "接收工作台"
            : nav.find((item) => item.key === page)?.label}
        </strong>
        <Badge className="blue">{roleLabel}</Badge>
      </header>
      <main>
        <div className="page-head">
          <div>
            <h1>
              {a && page === "sync"
                ? "接收工作台"
                : nav.find((item) => item.key === page)?.label}
            </h1>
            <p>
              {page === "settings"
                ? "登记本机路径，通过 GitLab 项目标识匹配仓库。"
                : "通过共享目录或手动交接，在两台电脑之间同步 Git 提交。"}
            </p>
          </div>
        </div>
        {error && !dialog && (
          <Alert role="alert" className="error">
            {error}
          </Alert>
        )}
        {state.error && <Alert>{state.error}</Alert>}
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
                  <b>中转端</b>
                  <p>
                    <Badge>
                      {state.heartbeat &&
                      Date.now() / 1000 - state.heartbeat < 30
                        ? "在线"
                        : "等待连接"}
                    </Badge>
                  </p>
                  <small>上次在线 {format(state.heartbeat)}</small>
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
                  <h2>{active.type === "upload" ? "上传提交" : "更新代码"}</h2>
                  <Button onClick={() => setActiveId("")} size="small">
                    收起
                  </Button>
                </PanelHeader>
                {rows(active)}
              </Panel>
            )}
            <Panel>
              <PanelHeader>
                <h2>{a ? "最近接收任务" : "最近任务"}</h2>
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
                  <option value="upload">上传提交</option>
                  <option value="update">更新代码</option>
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
                <p>选择或拖入交接 ZIP，核对清单后确认处理。</p>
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
                <h2>手动交接记录</h2>
              </PanelHeader>
              {taskTable(state.tasks.filter((task) => task.manual))}
            </Panel>
          </>
        )}
        {page === "settings" && (
          <>
            <Panel>
              <PanelHeader>
                <h2>本机设置</h2>
                <Button
                  onClick={() => setDialog({ kind: "machine" })}
                  size="small"
                >
                  编辑本机设置
                </Button>
              </PanelHeader>
              <PanelBody>
                <dl className="details-list">
                  <dt>本机角色</dt>
                  <dd>{roleLabel}</dd>
                  <dt>共享目录</dt>
                  <dd className="mono">{state.settings.share || "未配置"}</dd>
                </dl>
              </PanelBody>
            </Panel>
            <Panel>
              <PanelHeader>
                <h2>仓库配置</h2>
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
                      <th role="columnheader">本机路径</th>
                      <th role="columnheader">默认更新分支</th>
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
                      <Field>
                        <span>本机角色</span>
                        <Select name="role" defaultValue={state.settings.role}>
                          <option value="B">
                            开发端（提交代码、应用更新）
                          </option>
                          <option value="A">
                            中转端（连接 GitLab、处理交接）
                          </option>
                        </Select>
                      </Field>
                      {field("共享目录", "share", state.settings.share, false)}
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
                        "默认更新分支",
                        "update",
                        dialog.repo?.update || "main",
                      )}
                      <small>
                        保存时检查仓库及 origin 地址，中转端使用本机 Git 凭据。
                      </small>
                    </>
                  )}
                  {dialog.kind === "branch" && dialog.repo && (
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
                      {field(
                        "本次更新分支",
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
                    <ButtonLink
                      href={`/api/tasks/${dialog.task!.id}/download`}
                    >
                      下载交接 ZIP
                    </ButtonLink>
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
                    确认移除 {dialog.repo?.alias}{" "}
                    的本机配置？本地仓库文件会保留。
                  </p>
                )}
                {dialog.kind === "import" && (
                  <>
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
                    确认{a ? "并推送" : "更新"}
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
