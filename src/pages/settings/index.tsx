import { useState, type FormEvent } from "react";
import { useCenter } from "../../context/center";
import type { Role } from "../../center-types";
import { api as legacyApi } from "../../api";
import { formatTime, roleName } from "../../center-utils";
import Panel, { PanelBody, PanelHeader } from "../../components/panel";
import Button from "../../components/button";
import Field, { TextField } from "../../components/field";
import Select from "../../components/select";
import DirectoryField from "../../components/directory-field";
import Badge from "../../components/badge";
import Icon from "../../components/icon";
import { Alert } from "../../components/feedback";
import LegacyProfile from "../../components/legacy-profile";

export default function SettingsPage() {
  const ui = useCenter();
  const { state } = ui;
  const hosted = state.settings.mode === "portal";
  const [draft, setDraft] = useState({ ...state.settings, linkKey: "" });
  const [revealed, setRevealed] = useState("");
  const [check, setCheck] = useState("");
  const changeRole = (role: Role) => {
    setDraft((old) => ({ ...old, ...state.profiles[role], role, linkKey: "" }));
    setCheck("");
    setRevealed("");
  };
  const changed = <K extends keyof typeof draft>(
    key: K,
    value: (typeof draft)[K],
  ) => {
    setDraft((old) => ({ ...old, [key]: value }));
    setCheck("");
  };
  function payload(form: HTMLFormElement) {
    return { ...draft, ...Object.fromEntries(new FormData(form)) };
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = payload(event.currentTarget);
    void ui.run(
      async () => {
        await ui.api("/settings", "PUT", data);
        setDraft((old) => ({ ...old, linkKey: "" }));
        setRevealed("");
      },
      hosted
        ? "已保存当前电脑的设置"
        : "本机设置已保存，仓库路径按角色独立保留",
    );
  }
  return (
    <>
      <div className="page-head">
        <div>
          <h1>本机设置</h1>
          <p>
            {hosted
              ? `当前浏览器已绑定「${state.device.name}」，设备编号 ${state.device.id.slice(0, 8)}。`
              : `配置 ${state.device.name} 的服务角色与自动交接通道。`}
          </p>
        </div>
      </div>
      {state.legacy && (
        <LegacyProfile
          legacy={state.legacy}
          busy={ui.busy}
          onAssign={(role) =>
            void ui.run(async () => {
              await legacyApi(
                "/migrate-profile",
                "POST",
                { role },
                state.settings.role,
              );
              await ui.api("/check", "POST");
            }, "旧配置已归属，项目已加入仓库中心")
          }
        />
      )}
      <div className="settings-layout">
        <div>
          <Panel>
            <PanelHeader>
              <div>
                <h2>当前电脑与连接</h2>
                <p>
                  {hosted
                    ? "保存只更新这台电脑。其他电脑使用各自的配对码和仓库目录。"
                    : "修改只作用于这台服务电脑，远程打开页面也一样。"}
                </p>
              </div>
              <Badge className="blue">{roleName(state.settings.role)}</Badge>
            </PanelHeader>
            <form onSubmit={submit}>
              <PanelBody>
                <div className="form-stack">
                  <div className="form-row">
                    <TextField
                      label="电脑名称"
                      name="deviceName"
                      value={draft.deviceName}
                      required
                      maxLength={80}
                      onChange={(event) =>
                        changed("deviceName", event.target.value)
                      }
                    />
                    {hosted ? (
                      <TextField
                        label="已绑定的设备身份"
                        value={roleName(state.settings.role)}
                        readOnly
                      />
                    ) : (
                      <Field>
                        <span>本机服务角色</span>
                        <Select
                          value={draft.role}
                          onChange={(event) =>
                            changeRole(event.target.value as Role)
                          }
                        >
                          <option value="B">开发端</option>
                          <option value="A">中转端</option>
                        </Select>
                      </Field>
                    )}
                  </div>
                  {draft.role !== state.settings.role && (
                    <Alert>
                      保存后，这台电脑将运行{roleName(draft.role)}
                      服务，加载该角色保存的连接设置和仓库路径。
                    </Alert>
                  )}
                  {hosted ? (
                    <Alert className="blue">
                      两端通过当前服务器自动交接。浏览和选择仓库目录时，使用{" "}
                      {state.device.name} 上的文件夹。
                    </Alert>
                  ) : (
                    <>
                      <Field>
                        <span>自动交接方式</span>
                        <Select
                          value={draft.mode}
                          onChange={(event) =>
                            changed(
                              "mode",
                              event.target.value as "service" | "shared",
                            )
                          }
                        >
                          <option value="shared">共享目录</option>
                          <option value="service">中转端服务连接</option>
                        </Select>
                      </Field>
                      <TextField
                        label="通道名称"
                        name="channelLabel"
                        value={draft.channelLabel}
                        maxLength={100}
                        onChange={(event) =>
                          changed("channelLabel", event.target.value)
                        }
                      />
                      {draft.mode === "shared" ? (
                        <>
                          <DirectoryField
                            key={draft.role}
                            label="本机可访问的共享目录"
                            name="share"
                            defaultValue={draft.share}
                            computer={state.device.name}
                            onValueChange={(value) => changed("share", value)}
                          />
                          <Alert className="blue">
                            两台电脑选择同一个共享位置各自可访问的路径。系统自动交接项目资料、Git
                            提交和处理结果；这里不是代码仓库目录。
                          </Alert>
                        </>
                      ) : (
                        <>
                          {draft.role === "B" ? (
                            <TextField
                              label="中转端服务地址"
                              name="peerUrl"
                              value={draft.peerUrl}
                              required
                              type="url"
                              placeholder="http://中转端地址:8765"
                              onChange={(event) =>
                                changed("peerUrl", event.target.value)
                              }
                            />
                          ) : (
                            <Alert className="blue">
                              本机接收开发端请求并运行
                              Git。请生成连接密钥，保存设置，再将本机可访问的服务地址和密钥填写到开发端。
                            </Alert>
                          )}
                          <TextField
                            label={
                              state.profiles[draft.role].hasLinkKey
                                ? "连接密钥（留空保留已保存值）"
                                : "连接密钥"
                            }
                            name="linkKey"
                            type="password"
                            autoComplete="new-password"
                            value={draft.linkKey}
                            onChange={(event) =>
                              changed("linkKey", event.target.value)
                            }
                          />
                          {draft.role === "A" && (
                            <div className="actions">
                              <Button
                                disabled={ui.busy}
                                onClick={() =>
                                  void ui.run(async () => {
                                    const result = await ui.api<{
                                      key: string;
                                    }>("/link-key", "POST");
                                    setRevealed(result.key);
                                  })
                                }
                              >
                                生成 / 查看本机连接密钥
                              </Button>
                            </div>
                          )}
                          {revealed && (
                            <Field>
                              <span>请复制到开发端的连接密钥</span>
                              <input
                                readOnly
                                value={revealed}
                                aria-label="本机连接密钥"
                                onFocus={(event) =>
                                  event.currentTarget.select()
                                }
                              />
                              <small className="helper">
                                此值只在当前弹出时显示，不会进入项目资料。
                              </small>
                            </Field>
                          )}
                        </>
                      )}
                      <TextField
                        label="本机页面入口（可选）"
                        name="publicUrl"
                        value={draft.publicUrl}
                        type="url"
                        placeholder="另一台电脑可以打开的本机页面地址"
                        onChange={(event) =>
                          changed("publicUrl", event.target.value)
                        }
                      />
                      <small className="form-note">
                        目录属于运行本服务的电脑 {state.device.hostname}
                        。连接密钥只保存在本机，不随项目资料交换。
                      </small>
                    </>
                  )}
                  {check && <Alert className="green">{check}</Alert>}
                </div>
              </PanelBody>
              <footer className="form-actions">
                <Button
                  disabled={ui.busy}
                  onClick={(event) => {
                    const form = event.currentTarget.closest("form")!;
                    if (!hosted && !form.reportValidity()) return;
                    const data = payload(form);
                    void ui.run(async () => {
                      const result = await ui.api<{
                        detail: string;
                        ok?: boolean;
                      }>(
                        hosted ? "/check" : "/check-config",
                        "POST",
                        hosted ? undefined : data,
                      );
                      if (result.ok === false) throw new Error(result.detail);
                      setCheck(result.detail);
                    });
                  }}
                >
                  <Icon name="link" />
                  {hosted ? "检查服务器连接" : "检查连接配置"}
                </Button>
                <Button type="submit" variant="primary" disabled={ui.busy}>
                  保存本机设置
                </Button>
              </footer>
            </form>
          </Panel>
        </div>
        <div>
          <Panel>
            <PanelHeader>
              <h2>当前服务状态</h2>
            </PanelHeader>
            <PanelBody>
              <dl className="definition">
                <dt>服务电脑</dt>
                <dd>{state.device.name}</dd>
                <dt>系统主机名</dt>
                <dd>{state.device.hostname}</dd>
                <dt>当前角色</dt>
                <dd>{roleName(state.settings.role)}</dd>
                <dt>后台任务</dt>
                <dd>
                  <Badge className={state.workerRunning ? "green" : "amber"}>
                    {state.workerRunning ? "运行中" : "未启动"}
                  </Badge>
                </dd>
                <dt>自动交接通道</dt>
                <dd>{state.channelAvailable ? "可用" : "待配置 / 恢复"}</dd>
                {hosted ? (
                  <>
                    <dt>其他电脑</dt>
                    <dd>
                      {state.connectedDevices?.length
                        ? state.connectedDevices.map((device) => (
                            <div key={device.id}>
                              {device.name} · {roleName(device.role)}{" "}
                              <Badge
                                className={device.online ? "green" : "amber"}
                              >
                                {device.online ? "在线" : "离线"}
                              </Badge>
                            </div>
                          ))
                        : "等待连接"}
                    </dd>
                  </>
                ) : (
                  <>
                    <dt>对端电脑</dt>
                    <dd>{state.peer?.name || "尚未发现"}</dd>
                    <dt>对端角色</dt>
                    <dd>{state.peer ? roleName(state.peer.role) : "—"}</dd>
                    <dt>最后上报</dt>
                    <dd>{state.peer ? formatTime(state.peer.seen) : "—"}</dd>
                  </>
                )}
              </dl>
              {state.channelError && (
                <div className="section-gap">
                  <Alert>{state.channelError}</Alert>
                </div>
              )}
            </PanelBody>
          </Panel>
          <Panel>
            <PanelHeader>
              <h2>配置说明</h2>
            </PanelHeader>
            <PanelBody>
              <div className="form-stack">
                <p className="form-note">
                  项目名称、GitLab
                  地址和统一分支在仓库中心维护。仓库绝对路径进入项目后，在对应电脑上绑定。
                </p>
                <p className="form-note">
                  中转端使用当前系统用户的 Git 凭据访问 GitLab，页面不接收
                  GitLab 密码。
                </p>
                <p className="form-note">
                  {hosted
                    ? "保持本机服务运行，就可以在同一服务器页面提交或获取代码。"
                    : "使用服务连接时，中转端需监听开发端可访问的网络地址。部署方式及离线恢复见使用说明。"}
                </p>
                <Button onClick={() => ui.open({ kind: "help" })}>
                  查看使用说明
                </Button>
              </div>
            </PanelBody>
          </Panel>
        </div>
      </div>
    </>
  );
}
