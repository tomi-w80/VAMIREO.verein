import { useAuth } from "../auth/AuthContext";

/** Zeigt das Original-Logo unverändert (UI-01). Ohne Branding-Daten wird nichts Ersatzweises gezeigt. */
export function Logo({ className = "" }: { className?: string }) {
  const { branding } = useAuth();
  if (!branding) return <span className={`logo-frame ${className}`} aria-hidden="true" />;
  return (
    <span className={`logo-frame ${branding.logo_custom ? "custom" : "original"} ${className}`}>
      <img src={branding.logo_url} alt={branding.product_name} />
    </span>
  );
}
