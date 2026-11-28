import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, setExpectedDevice } from "../../api";
import type { Role } from "../../center-types";
import App from "../app";
import Button from "../../components/button";
import { Alert } from "../../components/feedback";
import Field, { TextField } from "../../components/field";
import Select from "../../components/select";
import Icon from "../../components/icon";
import Panel, { PanelBody, PanelHeader } from "../../components/panel";
import "./index.scss";

interface Session {
  mode: "local" | "local-only" | "portal";
  device: { id: string; name: string; system: string } | null;
  online: boolean;
  requiresHttps?: boolean;
}

export default function PortalEntry() {
  const [session, setSession] = useState<Session>();
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [role, setRole] = useState<Role>("B");
  const [error, setError] = useState("");
  const [connectionError, setConnectionError] = useState("");
  const device = useRef<string | undefined>(undefined);
  const generation = useRef(0);

  function accept(next: Session, fromForm = false) {
    const id = next.device?.id;
    if (!fromForm && device.current && device.current !== id) {
      setChanged(true);
      return;
    }
    if (fromForm) setChanged(false);
    device.current = id;
    setExpectedDevice(id);
    setSession(next);
  }

  useEffect(() => {
    let live = true;
    async function refresh() {
      const current = generation.current;
      try {
        const next = await api<Session>("/portal/session");
        if (live && current === generation.current) {
          setConnectionError("");
          accept(next);
        }
      } catch (failure) {
        if (live && current === generation.current) {
          setConnectionError(
            failure instanceof Error ? failure.message : "连接服务器失败",
          );
        }
      }
    }
    void refresh();
    const timer = setInterval(refresh, 4000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);

  async function update(action: () => Promise<Session>) {
    generation.current++;
    setError("");
    setBusy(true);
    try {
      const next = await action();
      generation.current++;
      accept(next, true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "操作失败");
    } finally {
      setBusy(false);
    }
  }

  function pair(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("pairCode");
    void update(() => api<Session>("/portal/pair", "POST", { code, role }));
  }

  function unpair() {
    void update(() => api<Session>("/portal/session", "DELETE"));
  }

  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(
    location.hostname,
  );
  if (session?.mode === "local" && loopback && !changed) return <App />;
  const localOnly =
    session?.mode === "local-only" || (session?.mode === "local" && !loopback);
  if (session?.device && session.online && !changed) {
    return (
      <App
        key={session.device.id}
        onUnpair={unpair}
        unpairing={busy}
        sessionError={error || connectionError}
      />
    );
  }

  return (
    <main className="portal-entry">
      <div className="portal-brand">
        <span className="brand-mark">
          <Icon name="branch" />
        </span>
        <h1>Commit Bridge</h1>
      </div>
      <Panel>
        <PanelHeader>
          <h2>
            {changed
              ? "设备配对已变更"
              : localOnly
                ? "此网址运行在单机模式"
                : session?.requiresHttps
                  ? "共享页面需要安全连接"
                  : !session
                    ? "正在连接服务器"
                    : session.device
                      ? "本机服务离线"
                      : "配对当前电脑"}
          </h2>
        </PanelHeader>
        <PanelBody>
          {changed ? (
            <div className="form-stack">
              <p>
                另一标签页更改了此浏览器的配对。请刷新页面，核对配对的电脑后再操作。
              </p>
              <div className="actions">
                <Button variant="primary" onClick={() => location.reload()}>
                  刷新页面
                </Button>
              </div>
            </div>
          ) : localOnly ? (
            <p>
              在中转电脑将 <code>BRIDGE_MODE</code> 设为 <code>portal</code>
              ，登记共享网址并重启服务。
              然后在每台电脑打开同一页面，用各自的配对码进入。
            </p>
          ) : session?.requiresHttps ? (
            <p>
              请在中转电脑为共享网址配置 HTTPS，并将{" "}
              <code>BRIDGE_PUBLIC_ORIGIN</code> 设为该地址。 两台电脑都从这个
              HTTPS 网址进入。使用可信加密隧道的 HTTP 配置见部署说明。
            </p>
          ) : !session ? (
            <p role="status">正在读取设备配对状态…</p>
          ) : session.device ? (
            <div className="form-stack">
              <p>
                已配对 {session.device.name}（{session.device.id.slice(0, 8)}
                ）。启动这台电脑的本机服务后，页面会自动恢复。
              </p>
              <div className="actions">
                <Button disabled={busy} onClick={unpair}>
                  解除此浏览器配对
                </Button>
              </div>
            </div>
          ) : (
            <form className="form-stack" onSubmit={pair}>
              <p>
                两台电脑打开同一个网址，各自绑定一次。配对后只管理所绑定电脑的设置和本地仓库。
              </p>
              <Field>
                <span>这台电脑的身份</span>
                <Select
                  value={role}
                  disabled={busy}
                  onChange={(event) => {
                    setRole(event.target.value as Role);
                    setError("");
                  }}
                >
                  <option value="B">开发端 · 编写代码的电脑</option>
                  <option value="A">中转端 · 部署网页的电脑</option>
                </Select>
              </Field>
              {role === "A" ? (
                <p className="form-note">
                  在中转电脑的项目目录运行{" "}
                  <code>python -m bridge.portal.pair</code>
                  ，填写它显示的配对码。
                </p>
              ) : (
                <p className="form-note">
                  在开发电脑的项目目录运行{" "}
                  <code>python -m bridge.portal.agent</code>
                  ，填写它显示的配对码。
                </p>
              )}
              <TextField
                key={role}
                label="本机配对码"
                name="pairCode"
                autoComplete="off"
                required
                pattern="[A-Fa-f0-9]{12}"
                maxLength={12}
              />
              {role === "B" && (
                <details>
                  <summary>首次连接开发电脑</summary>
                  <p>
                    在中转电脑运行{" "}
                    <code>python -m bridge.portal.pair --invite</code>{" "}
                    生成开发端邀请码。
                    在开发电脑的本机服务终端输入服务器首页地址和邀请码，再把开发电脑生成的配对码填到上方。
                  </p>
                  <p>
                    配对码十分钟有效。需要新码时，在开发电脑另开终端运行{" "}
                    <code>python -m bridge.portal.agent pair</code>。
                  </p>
                </details>
              )}
              <div className="actions end">
                <Button type="submit" variant="primary" disabled={busy}>
                  {busy ? "正在配对…" : "配对本机"}
                </Button>
              </div>
            </form>
          )}
          {(error || connectionError) && (
            <Alert className="red">{error || connectionError}</Alert>
          )}
        </PanelBody>
      </Panel>
    </main>
  );
}
