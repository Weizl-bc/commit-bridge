import { useState } from "react";
import { useCenter } from "../../context/center";
import { formatTime, statusLabels, taskName } from "../../center-utils";
import Button from "../../components/button";
import Icon from "../../components/icon";
import Panel from "../../components/panel";
import Table from "../../components/table";
import { EmptyState } from "../../components/feedback";
import { Branch, JobStatus, Sha } from "../../components/center-labels";
import { Input } from "../../components/field";
import Select from "../../components/select";
export default function HistoryPage() {
  const ui = useCenter();
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [desc, setDesc] = useState(true);
  const jobs = ui.state.tasks
    .filter(
      (t) =>
        (!type || t.type === type) &&
        (!status || t.status === status) &&
        JSON.stringify(t).toLowerCase().includes(search.toLowerCase()),
    )
    .sort((a, b) => (desc ? b.created - a.created : a.created - b.created));
  return (
    <>
      <div className="page-head">
        <div>
          <h1>任务记录</h1>
          <p>
            两端围绕同一个任务编号，查看自动交接、GitLab 推送与本地应用结果。
          </p>
        </div>
        <Button onClick={() => ui.navigate("repos")}>
          <Icon name="box" />
          返回仓库中心
        </Button>
      </div>
      <Panel>
        <div className="history-toolbar">
          <div className="search">
            <Icon name="search" />
            <Input
              type="search"
              aria-label="搜索任务"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="项目、分支、提交号或任务编号"
            />
          </div>
          <Select
            aria-label="筛选操作类型"
            value={type}
            onChange={(e) => setType(e.target.value)}
          >
            <option value="">全部操作</option>
            <option value="sync">同步并推送</option>
            <option value="fetch">获取最新代码</option>
          </Select>
          <Select
            aria-label="筛选任务状态"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">全部状态</option>
            {Object.entries(statusLabels).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
          <Button
            size="small"
            onClick={() => {
              setSearch("");
              setType("");
              setStatus("");
            }}
          >
            清除筛选
          </Button>
        </div>
        {jobs.length ? (
          <Table className="history-table">
            <thead>
              <tr>
                <th>项目 / 任务</th>
                <th>操作</th>
                <th>状态</th>
                <th>同步分支</th>
                <th aria-sort={desc ? "descending" : "ascending"}>
                  <button onClick={() => setDesc(!desc)}>
                    创建时间
                    <Icon name="chevron" />
                  </button>
                </th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    <b>{job.projectName}</b>
                    <small className="mono">{job.id.slice(0, 12)}</small>
                  </td>
                  <td>{taskName(job)}</td>
                  <td>
                    <JobStatus status={job.status} />
                  </td>
                  <td>
                    <Branch name={job.branch} />
                  </td>
                  <td>
                    {formatTime(job.created)}
                    <small>
                      <Sha value={job.sha} />
                    </small>
                  </td>
                  <td>
                    <Button
                      size="small"
                      onClick={() => ui.open({ kind: "task", taskId: job.id })}
                    >
                      详情
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <EmptyState>
            <Icon name="history" />
            <h3>暂无符合条件的任务</h3>
            <p>从项目页发起操作，或调整筛选条件。</p>
          </EmptyState>
        )}
        <div className="table-foot">
          <span>共 {jobs.length} 条任务</span>
          <span>后台自动保存 · 关闭页面后继续执行</span>
        </div>
      </Panel>
      {ui.state.legacyTaskCount > 0 && (
        <Button size="small" onClick={() => ui.open({ kind: "legacy" })}>
          查看旧版任务记录（{ui.state.legacyTaskCount}）
        </Button>
      )}
    </>
  );
}
