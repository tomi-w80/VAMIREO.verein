// App-Installation (PWA, 0.5.5): Service Worker registrieren und das Installationsangebot des Browsers merken.
import { useSyncExternalStore } from "react";

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferred: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((fn) => fn());

export function registerPwa() {
  if (!("serviceWorker" in navigator) || !import.meta.env.PROD) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/app/sw.js", { scope: "/app/", updateViaCache: "none" }).catch(() => {
      // Ohne Service Worker funktioniert die Anwendung unverändert, nur ohne Offline-Seite.
    });
  });
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // Angebot selbst im Benutzermenü zeigen statt als Browser-Leiste
    deferred = e as InstallPromptEvent;
    emit();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    emit();
  });
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

/** Liefert eine Installationsfunktion, solange der Browser die Installation anbietet (Chrome, Edge, Android). */
export function useInstallPrompt(): (() => Promise<void>) | null {
  const available = useSyncExternalStore(subscribe, () => deferred !== null);
  if (!available) return null;
  return async () => {
    const e = deferred;
    if (!e) return;
    deferred = null;
    emit();
    await e.prompt();
  };
}

/** Läuft die Anwendung als installierte App (eigenes Fenster)? */
export const isStandalone = () => window.matchMedia?.("(display-mode: standalone)").matches ?? false;
