import React from "react";
import { createRoot } from "react-dom/client";
import PortalEntry from "./pages/portal";
import "./index.scss";
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <PortalEntry />
  </React.StrictMode>,
);
