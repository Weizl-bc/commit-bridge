import type { State as LegacyState } from "./types";
export type Role = "A" | "B";
export type Mode = "shared" | "service" | "portal";
export interface FileChange {
  path: string;
  status: string;
  original?: string | null;
}
export interface Binding {
  path: string;
  branch: string;
  sha: string;
  dirty: FileChange[];
  error: string;
  busy?: boolean;
  branches: { local: string[]; remote: string[] };
  heads?: Record<string, string>;
  remoteHeads?: Record<string, string>;
  remoteError?: string;
}
export interface Project {
  id: string;
  name: string;
  remote: string;
  key: string;
  branch: string;
  description: string;
  revision: [number, string];
  updated: number;
  bindings: Record<Role, Binding | null>;
}
export interface Device {
  id: string;
  name: string;
  hostname: string;
  system: string;
}
export interface Peer extends Device {
  role: Role;
  seen: number;
  online: boolean;
  publicUrl: string;
  workerRunning: boolean;
  bindings: Record<string, Binding>;
}
export interface Connection {
  hasLinkKey?: boolean;
  mode: Mode;
  peerUrl: string;
  publicUrl: string;
  channelLabel: string;
  share: string;
}
export interface CenterState {
  device: Device;
  settings: Connection & {
    role: Role;
    deviceName: string;
    hasLinkKey: boolean;
  };
  profiles: Record<Role, Connection>;
  configRevision: number;
  projects: Project[];
  tasks: Job[];
  peer: Peer | null;
  channelAvailable: boolean;
  channelError: string;
  workerRunning: boolean;
  legacy: LegacyState["legacy"];
  legacyTaskCount: number;
  relayCount?: number;
  connectedDevices?: {
    id: string;
    name: string;
    role: Role;
    online: boolean;
  }[];
}
export interface Job {
  id: string;
  projectId: string;
  projectName: string;
  key: string;
  type: "sync" | "fetch";
  branch: string;
  sha: string;
  created: number;
  updated: number;
  status: string;
  step: number;
  logs: { time: number; text: string }[];
  files: string[];
  commitMessage: string;
  note: string;
  error: string;
  reason: string;
  result: string;
  received?: boolean;
  relayPending?: string;
}
export interface BranchRow {
  name: string;
  A?: boolean;
  B?: boolean;
  gitlab: boolean;
}
export interface BranchList {
  options: BranchRow[];
  current: string;
  remote: string;
  path: string;
  checkedAt: number;
  peerOnline: boolean;
}
export interface Changes {
  files: FileChange[];
  commits: { sha: string; message: string; time: number }[];
  ahead: number;
  remoteHead: string;
  branch: string;
  sha: string;
}
export interface DialogSpec {
  kind: string;
  project?: Project;
  taskId?: string;
}
