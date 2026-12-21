import { useEffect, useId, useRef, useState, type ReactNode } from "react";

/**
 * Kopfzeilen-Menü nach dem Disclosure-Muster: Schaltfläche mit aria-expanded und ein Bereich darunter.
 * Schließt mit Escape (Fokus zurück auf die Schaltfläche) und bei Klick außerhalb.
 */
export function Disclosure({
  buttonClass,
  buttonLabel,
  title,
  button,
  panelLabel,
  children,
}: {
  buttonClass: string;
  buttonLabel?: string;
  title?: string;
  button: ReactNode;
  panelLabel: string;
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    };
    const onClick = (e: MouseEvent) => {
      if (wrapper.current && !wrapper.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);
  return (
    <div className="topbar-item" ref={wrapper}>
      <button
        ref={trigger}
        className={buttonClass}
        aria-expanded={open}
        aria-controls={id}
        aria-label={buttonLabel}
        title={title}
        onClick={() => setOpen(!open)}
      >
        {button}
      </button>
      {open && (
        <div className="popover" id={id} role="region" aria-label={panelLabel}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}
