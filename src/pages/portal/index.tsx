import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, setExpectedDevice } from "../../api";
import App from "../app";
import Button from "../../components/button";
import { Alert } from "../../components/feedback";
import { TextField } from "../../components/field";
import Icon from "../../components/icon";
import Panel, { PanelBody, PanelHeader } from "../../components/panel";
import "./index.scss";

interface Session {
  mode: "local" | "portal";
  device: { id: string; name: string; system: string } | null;
  online: boolean;
}

export default function PortalEntry() {
  const [session, setSession] = useState<Session>();
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [connectionError, setConnectionError] = useState("");
  const device = useRef<string | undefined>(undefined);
  const generation = useRef(0);

  function accept(next: Session) {
    const id = next.device?.id;
    if (device.current && id && device.current !== id) {
      setChanged(true);
      return;
    }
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
      accept(next);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "操作失败");
    } finally {
      setBusy(false);
    }
  }

  function pair(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("pairCode");
    void update(() => api<Session>("/portal/pair", "POST", { code }));
  }

  function unpair() {
    void update(() => api<Session>("/portal/session", "DELETE"));
  }

  if (session?.mode === "local") return <App />;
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
                在这台电脑启动 Commit Bridge
                本机服务，然后填写它显示的一次性配对码。
              </p>
              <TextField
                label="本机配对码"
                name="pairCode"
                autoComplete="off"
                required
                pattern="[A-Fa-f0-9]{12}"
                maxLength={12}
              />
              <small className="form-note">
                配对后，此浏览器操作这台电脑的仓库。每台电脑使用自己的配对码。
              </small>
              <details>
                <summary>如何获取配对码</summary>
                <p>
                  开发电脑在项目目录运行{" "}
                  <code>python -m bridge.portal.agent</code>
                  ，按提示填写服务器地址。
                </p>
                <p>
                  中转电脑在服务器终端运行{" "}
                  <code>python -m bridge.portal.pair</code>。
                </p>
              </details>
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
