import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { NO_AUTO_WINDOWS_LOGIN, api, onAuthError, setCsrfToken } from "../api/client";
import type { Branding, Me } from "../api/types";
import { trainingTitle } from "../components/shell/TrainingBanner";

interface AuthState {
  me: Me | null;
  loading: boolean;
  branding: Branding | null;
  notice: string | null;
  setMe: (me: Me | null) => void;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
  can: (permission: string) => boolean;
  canAny: (...permissions: string[]) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

/** Rechteprüfung der Oberfläche; „a|b“ heißt: mindestens eines der Rechte (z. B. Rechnungsentwürfe für
 * Vorbereitung oder Freigabe). Die verbindliche Prüfung erfolgt immer serverseitig. */
export function holds(perms: ReadonlySet<string>, permission: string): boolean {
  return permission.split("|").some((p) => perms.has(p));
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMeState] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [branding, setBranding] = useState<Branding | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const signedIn = useRef(false);
  const setMe = useCallback((value: Me | null) => {
    signedIn.current = value !== null;
    setCsrfToken(value?.csrf_token ?? null);
    setMeState(value);
    if (value) setNotice(null);
  }, []);

  // Lädt auch Logo-Angaben neu (Logo unter sys → Organisation geändert)
  const refresh = useCallback(async () => {
    api.get<Branding>("/api/public/v1/branding").then(setBranding, () => undefined);
    try {
      setMe(await api.get<Me>("/auth/me"));
    } catch {
      setMe(null);
    }
  }, [setMe]);

  useEffect(() => {
    api
      .get<Branding>("/api/public/v1/branding")
      .then(setBranding)
      .catch(() => undefined);
    api
      .get<Me>("/auth/me")
      .then(setMe, () => setMe(null))
      .finally(() => setLoading(false));
  }, [setMe]);

  useEffect(() => {
    // Übungsinstallation (0.9.4): Kennzeichnung auch im Fenstertitel
    if (branding?.training) document.title = trainingTitle(document.title, true);
  }, [branding?.training]);

  useEffect(
    () =>
      onAuthError((err) => {
        if (err.status === 401 || err.status === 423) {
          // Hinweis nur, wenn eine bestehende Sitzung endet – nicht beim ersten Aufruf.
          if (signedIn.current) setNotice(err.message);
          setMe(null);
        } else refresh();
      }),
    [refresh, setMe],
  );

  const logout = useCallback(async () => {
    // Nach dem Abmelden nicht sofort wieder automatisch per Windows-Anmeldung anmelden (gilt für diesen Tab).
    sessionStorage.setItem(NO_AUTO_WINDOWS_LOGIN, "1");
    try {
      await api.post("/auth/logout");
    } finally {
      setMe(null);
    }
  }, [setMe]);

  const value = useMemo<AuthState>(() => {
    const perms = new Set(me?.permissions ?? []);
    return {
      me,
      loading,
      branding,
      notice,
      setMe,
      refresh,
      logout,
      can: (p) => holds(perms, p),
      canAny: (...ps) => ps.some((p) => perms.has(p)),
    };
  }, [me, loading, branding, notice, setMe, refresh, logout]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider fehlt");
  return v;
}
