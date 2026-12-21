// Schlanker API-Client: Sitzungs-Cookie (HttpOnly) + CSRF-Header, einheitliche Fehler.
export const API = "/api/internal/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public fieldErrors: Record<string, string> = {},
  ) {
    super(message);
  }
}

let csrfToken: string | null = null;
export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

type Listener = (err: ApiError) => void;
const authListeners = new Set<Listener>();
export function onAuthError(fn: Listener) {
  authListeners.add(fn);
  return () => {
    authListeners.delete(fn);
  };
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;
  let res: Response;
  try {
    res = await fetch(path.startsWith("/api/") ? path : API + path, {
      method,
      headers,
      body: payload,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "network", "Der Server ist nicht erreichbar. Bitte prüfen Sie Ihre Verbindung.");
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const err = new ApiError(
      res.status,
      data?.code ?? (res.status === 429 ? "rate_limited" : "error"),
      data?.message ??
        (res.status === 429
          ? "Zu viele Anfragen in kurzer Zeit. Bitte warten Sie einen Moment und versuchen Sie es erneut."
          : "Die Aktion ist fehlgeschlagen."),
      data?.field_errors ?? {},
    );
    if (res.status === 401 || res.status === 423 || (res.status === 403 && data?.code?.endsWith("_required")))
      authListeners.forEach((fn) => fn(err));
    throw err;
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  put: <T>(p: string, b?: unknown) => request<T>("PUT", p, b),
  patch: <T>(p: string, b?: unknown) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

/** sessionStorage-Schlüssel: nach dem Abmelden in diesem Tab keine automatische Windows-Anmeldung. */
export const NO_AUTO_WINDOWS_LOGIN = "vamireo.noAutoWindowsLogin";

/** Windows-Anmeldung (Kerberos): Der Browser sendet das Ticket nach der 401-„Negotiate“-Antwort selbst.
 *  Fehler lösen bewusst keine Abmelde-Ereignisse aus – die Anmeldeseite bleibt einfach stehen. */
export async function windowsLogin<T>(): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API + "/auth/kerberos", {
      method: "POST",
      headers: { Accept: "application/json", "X-VAMIREO-Login": "1" },
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "network", "Der Server ist nicht erreichbar. Bitte prüfen Sie Ihre Verbindung.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const message =
      res.status === 401 && data?.code === "negotiate"
        ? "Dieser Rechner hat kein Windows-Anmeldeticket gesendet. Bitte melden Sie sich mit Benutzername und Passwort an."
        : (data?.message ?? "Die Windows-Anmeldung war nicht möglich.");
    throw new ApiError(res.status, data?.code ?? "error", message);
  }
  return data as T;
}
