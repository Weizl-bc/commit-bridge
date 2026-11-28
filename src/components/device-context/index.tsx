import { IconDeviceDesktop } from "@tabler/icons-react";
import type { State } from "../../types";
import Badge from "../badge";
import "./index.scss";

export default function DeviceContext({
  device,
  role,
}: {
  device: State["device"];
  role: "A" | "B";
}) {
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(
    window.location.hostname,
  );
  return (
    <section className="device-context" aria-label="正在配置的电脑">
      <IconDeviceDesktop size={22} />
      <div className="device-context-copy">
        <div>
          <span>正在配置的电脑</span>
          <strong>{device.name}</strong>
          <Badge className="blue">{role === "A" ? "中转端" : "开发端"}</Badge>
        </div>
        <p>
          {device.system} · 设备实例 {device.id.slice(0, 8)} ·{" "}
          {local ? "本机地址连接" : "远程地址连接"}
          。仓库路径和目录浏览均属于这台电脑。
        </p>
        <p>配置另一台电脑的仓库时，请打开那台电脑运行的服务页面。</p>
      </div>
    </section>
  );
}
