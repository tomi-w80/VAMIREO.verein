import { useEffect, useState } from "react";
import { tokenFromHash } from "../api/portal";

/**
 * Token aus dem Fragment des Links (#t=…). Ein Link aus der E-Mail kann in einem Tab geöffnet werden, der das Portal
 * schon zeigt; dann ändert sich nur das Fragment ohne Neuladen – der Hook folgt dieser Änderung.
 */
export function useHashToken(): string | null {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return tokenFromHash(hash);
}
