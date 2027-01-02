import { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { Sidebar } from "./shell/Sidebar";
import { Topbar } from "./shell/Topbar";
import { TrainingBanner } from "./shell/TrainingBanner";
import { useAuth } from "../auth/AuthContext";
import { UpdateBanner } from "./shell/UpdateBanner";

/** Rahmen im VAMIREO-Design: Kopfzeile, Seitennavigation mit App-Umschalter, Inhalt. */
export function Layout() {
  const { pathname } = useLocation();
  const { branding } = useAuth();
  // Auf kleinen Bildschirmen gilt „geöffnet“ nur für die Seite, auf der geöffnet wurde.
  const [openedOn, setOpenedOn] = useState<string | null>(null);
  const navOpen = openedOn === pathname;
  const setNavOpen = (open: boolean) => setOpenedOn(open ? pathname : null);
  return (
    <div className="shell">
      <a className="skip-link" href="#inhalt">
        Zum Inhalt springen
      </a>
      <TrainingBanner training={branding?.training} />
      <Topbar navOpen={navOpen} onToggleNav={() => setNavOpen(!navOpen)} />
      <div className="shell-body">
        <Sidebar open={navOpen} />
        <main id="inhalt" className="content" tabIndex={-1}>
          <UpdateBanner />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
