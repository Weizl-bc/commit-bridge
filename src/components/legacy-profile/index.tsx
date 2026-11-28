import { useState } from "react";
import type { State } from "../../types";
import Panel, { PanelHeader, PanelBody } from "../panel";
import Field from "../field";
import Select from "../select";
import Button from "../button";
import "./index.scss";

export default function LegacyProfile({
  legacy,
  busy,
  onAssign,
}: {
  legacy: NonNullable<State["legacy"]>;
  busy: boolean;
  onAssign: (role: "A" | "B") => void;
}) {
  const [role, setRole] = useState("");
  return (
    <Panel>
      <PanelHeader>
        <h2>确认旧配置归属</h2>
      </PanelHeader>
      <PanelBody>
        <div className="field-stack legacy-profile">
          <p>
            发现 {legacy.repos.length} 个旧仓库和 {legacy.taskCount}{" "}
            个旧任务。旧版本没有记录角色归属，请确认一次，之后仅加入所选角色。
          </p>
          <details>
            <summary>查看待归属配置</summary>
            <ul>
              {legacy.repos.map((repo) => (
                <li key={repo.key}>
                  <b>{repo.alias}</b> <span className="mono">{repo.path}</span>
                </li>
              ))}
            </ul>
            <p>
              旧共享目录 <code>{legacy.share || "未配置"}</code>
            </p>
          </details>
          <Field>
            <span>这些旧配置属于</span>
            <Select
              value={role}
              onChange={(event) => setRole(event.target.value)}
            >
              <option value="">请选择所属角色</option>
              <option value="A">中转端</option>
              <option value="B">开发端</option>
            </Select>
          </Field>
          <div className="actions start">
            <Button
              variant="primary"
              disabled={busy || !role}
              onClick={() => onAssign(role as "A" | "B")}
            >
              确认归属并恢复配置
            </Button>
          </div>
        </div>
      </PanelBody>
    </Panel>
  );
}
