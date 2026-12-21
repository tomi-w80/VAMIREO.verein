import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Branding } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";

/** Hinweis, wenn auf dem Server eine neue Version läuft – wichtig für die installierte App, die selten neu lädt. */
export function UpdateBanner() {
  const { branding } = useAuth();
  const server = useQuery({
    queryKey: ["server-version"],
    queryFn: () => api.get<Branding>("/api/public/v1/branding"),
    refetchInterval: 5 * 60_000,
    refetchOnWindowFocus: true,
    enabled: !!branding,
  });
  const latest = server.data?.version;
  if (!branding || !latest || latest === branding.version) return null;
  return (
    <div className="update-banner" role="status">
      <span>Version {latest} ist verfügbar. Bitte laden Sie die Seite neu, um sie zu verwenden.</span>
      <button className="btn small" onClick={() => window.location.reload()}>
        Jetzt neu laden
      </button>
    </div>
  );
}
