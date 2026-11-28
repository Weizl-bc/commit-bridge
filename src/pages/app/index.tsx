import { useEffect, useRef, useState } from "react";
import type { CenterState, DialogSpec } from "../../center-types";
import { api as requestApi } from "../../api";
import { CenterContext } from "../../context/center";
import { roleName } from "../../center-utils";
import Button from "../../components/button";
import Icon from "../../components/icon";
import Badge from "../../components/badge";
import { Alert } from "../../components/feedback";
import Repositories from "../repositories";
import ProjectPage from "../project";
import HistoryPage from "../history";
import SettingsPage from "../settings";
import Dialogs from "../../components/center-dialogs";

function locationState() {
  const [page, id] = location.hash.slice(1).split("/");
  return {
    page: ["repos", "history", "settings"].includes(page) ? page : "repos",
    id: id || "",
  };
}
export default function App({
  onUnpair,
  unpairing,
  sessionError,
}: {
  onUnpair?: () => void;
  unpairing?: boolean;
  sessionError?: string;
}) {
  const [state, setState] = useState<CenterState>();
  const stateRef = useRef<CenterState | undefined>(undefined);
  const [route, setRoute] = useState(locationState);
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, notify] = useState("");
  function api<T>(path: string, method = "GET", body?: unknown) {
    return requestApi<T>(
      "/center" + path,
      method,
      body,
      stateRef.current?.settings.role,
    );
  }
  function accept(next: CenterState) {
    if (
      !stateRef.current ||
      next.configRevision >= stateRef.current.configRevision
    ) {
      stateRef.current = next;
      setState(next);
    }
  }
  const refresh = async () => accept(await api<CenterState>("/state"));
  useEffect(() => {
    let live = true;
    const load = async () => {
      try {
        const next = await api<CenterState>("/state");
        if (live) accept(next);
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : String(e));
      }
    };
    void load();
    const timer = setInterval(load, 2000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    const pop = () => {
      setRoute(locationState());
      setDialog(null);
      setError("");
    };
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, []);
  useEffect(() => {
    setDialog(null);
    setError("");
  }, [state?.settings.role]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => notify(""), 4500);
    return () => clearTimeout(timer);
  }, [notice]);
  const close = () => {
    setDialog(null);
    setError("");
  };
  const open = (spec: DialogSpec) => {
    setError("");
    setDialog(spec);
  };
  const navigate = (page: string, projectId = "") => {
    close();
    const hash = "#" + page + (projectId ? "/" + projectId : "");
    if (location.hash !== hash) history.pushState(null, "", hash);
    setRoute({ page, id: projectId });
    window.scrollTo({ top: 0 });
  };
  const run = async (action: () => Promise<void>, message?: string) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh();
      if (message) notify(message);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  if (!state)
    return (
      <main className="main-loading">
        <h1>Commit Bridge</h1>
        <p role="status">正在读取当前电脑的仓库中心…</p>
        {error && <Alert className="red">{error}</Alert>}
      </main>
    );
  const project = state.projects.find((p) => p.id === route.id);
  const labels = {
    repos: "仓库中心",
    history: "任务记录",
    settings: "本机设置",
  };
  return (
    <CenterContext.Provider
      value={{
        state,
        page: route.page,
        projectId: route.id,
        dialog,
        busy,
        error,
        api,
        refresh,
        run,
        navigate,
        open,
        close,
        notify,
      }}
    >
      <a className="skip" href="#main">
        跳到主要内容
      </a>
      <div className="shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="brand-mark">
              <Icon name="branch" />
            </span>
            <div>
              <b>Commit Bridge</b>
              <small>代码协作与自动同步</small>
            </div>
          </div>
          <nav className="nav" aria-label="主导航">
            {(["repos", "history", "settings"] as const).map((page) => (
              <Button
                key={page}
                variant="navigation"
                aria-current={route.page === page ? "page" : undefined}
                onClick={() => navigate(page)}
              >
                <Icon
                  name={
                    page === "repos"
                      ? "box"
                      : page === "history"
                        ? "history"
                        : "settings"
                  }
                />
                {labels[page]}
              </Button>
            ))}
          </nav>
          <div className="side-bottom">
            <Button
              className="side-btn"
              variant="navigation"
              onClick={() => open({ kind: "help" })}
            >
              <Icon name="help" />
              使用说明
            </Button>
            <p className="side-caption">
              {state.device.name}
              <br />
              {roleName(state.settings.role)} · 本机服务
            </p>
          </div>
        </aside>
        <header className="topbar">
          <div className="breadcrumb">
            {route.page === "repos" && project ? (
              <>
                <button onClick={() => navigate("repos")}>仓库中心</button>
                <Icon name="chevron" />
                <strong>{project.name}</strong>
              </>
            ) : (
              <strong>{labels[route.page as keyof typeof labels]}</strong>
            )}
          </div>
          <div className="top-tools">
            <span className="muted" style={{ fontSize: 12 }}>
              {state.device.name}
            </span>
            <Badge className="blue">{roleName(state.settings.role)}</Badge>
            {onUnpair && (
              <Button
                size="small"
                onClick={onUnpair}
                disabled={busy || unpairing}
              >
                解除此浏览器配对
              </Button>
            )}
          </div>
        </header>
        <main className="workspace" id="main">
          <div className="device-strip">
            <div className="device-identity">
              <Icon name="monitor" />
              <span>{onUnpair ? "已配对电脑" : "当前服务电脑"}</span>
              <strong title={state.device.hostname}>{state.device.name}</strong>
              <Badge className="blue">{roleName(state.settings.role)}</Badge>
              <span>{state.device.system}</span>
            </div>
            <div className="strip-right">
              <span>
                <i
                  className={"live-dot " + (state.peer?.online ? "" : "off")}
                />{" "}
                对端{state.peer?.online ? "在线" : "等待连接"}
              </span>
              <span>
                <Icon name="link" /> 自动交接通道
                {state.channelAvailable ? "可用" : "待配置 / 恢复"}
              </span>
            </div>
          </div>
          {error && !dialog && <Alert className="red">{error}</Alert>}
          {sessionError && <Alert className="red">{sessionError}</Alert>}
          {state.relayCount !== undefined && state.relayCount !== 1 && (
            <Alert>
              {state.relayCount === 0
                ? "当前没有电脑设为中转端。"
                : "目前有多台电脑设为中转端。"}{" "}
              发起新任务前，请保留一台中转端。
            </Alert>
          )}
          {state.channelError && route.page !== "settings" && (
            <Alert>
              {state.channelError}{" "}
              <Button
                size="small"
                variant="text"
                onClick={() => navigate("settings")}
              >
                配置自动交接
              </Button>
            </Alert>
          )}
          {state.legacy && route.page !== "settings" && (
            <Alert>
              有旧配置等待确认归属。
              <Button
                size="small"
                variant="text"
                onClick={() => navigate("settings")}
              >
                前往设置确认
              </Button>
            </Alert>
          )}
          {route.page === "repos" ? (
            project ? (
              <ProjectPage project={project} />
            ) : (
              <Repositories />
            )
          ) : route.page === "history" ? (
            <HistoryPage />
          ) : (
            <SettingsPage key={state.configRevision} />
          )}
        </main>
      </div>
      {dialog && (
        <Dialogs
          key={dialog.kind + (dialog.project?.id || dialog.taskId || "")}
        />
      )}
      {notice && (
        <div className="toast-stack">
          <div className="toast" role="status">
            <Icon name="check" />
            {notice}
          </div>
        </div>
      )}
    </CenterContext.Provider>
  );
}
