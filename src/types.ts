export interface Repo {
  key: string;
  alias: string;
  path: string;
  update: string;
  current: string;
  dirty: number;
  sha: string;
  branches: string[];
  error: string;
}
export interface Item {
  key: string;
  name: string;
  source: string;
  target: string;
  sha: string;
  status: string;
  error: string;
  fetched?: number;
  file?: string;
}
export interface Task {
  id: string;
  type: "upload" | "update";
  created: number;
  manual: boolean;
  items: Item[];
  log: { time: number; text: string }[];
}
export interface State {
  configRevision: number;
  device: { id: string; name: string; system: string };
  profiles: Record<"A" | "B", { share: string }>;
  legacy: { repos: Repo[]; taskCount: number; share: string } | null;
  settings: { role: "A" | "B"; share: string };
  repos: Repo[];
  tasks: Task[];
  heartbeat: number | null;
  shareAvailable: boolean;
  connection?: {
    time: number;
    ok: boolean;
    items: { key: string; ok: boolean; error: string }[];
  };
  error: string;
  workerRunning: boolean;
}
