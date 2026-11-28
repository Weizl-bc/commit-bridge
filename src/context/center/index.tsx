import { createContext, useContext } from "react";
import type { CenterState, DialogSpec } from "../../center-types";
export interface CenterUI {
  state: CenterState;
  page: string;
  projectId: string;
  dialog: DialogSpec | null;
  busy: boolean;
  error: string;
  api: <T>(path: string, method?: string, body?: unknown) => Promise<T>;
  refresh: () => Promise<void>;
  run: (action: () => Promise<void>, message?: string) => Promise<void>;
  navigate: (page: string, projectId?: string) => void;
  open: (dialog: DialogSpec) => void;
  close: () => void;
  notify: (message: string) => void;
}
export const CenterContext = createContext<CenterUI | null>(null);
export function useCenter() {
  const value = useContext(CenterContext);
  if (!value) throw new Error("Repository center provider missing");
  return value;
}
