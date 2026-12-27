import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/app.css";
import { PortalApp } from "./PortalApp";

// Öffentliches Mitgliederportal (0.6.0): eigener Einstieg, teilt keine Seiten und keine Sitzung mit /app.
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <PortalApp />
  </StrictMode>,
);
