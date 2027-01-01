import { useLocation } from "react-router-dom";
import { helpFor, helpPath } from "./help";

/** „?“ neben dem Seitentitel: öffnet den passenden Handbuchabschnitt in einem neuen Tab (TA-H07, NB-4). */
export function HelpLink() {
  const { pathname } = useLocation();
  const target = helpFor(pathname);
  if (!target) return null;
  const book = target.book === "admin" ? "Administrationshandbuch" : "Benutzerhandbuch";
  return (
    <a
      className="help-link no-print"
      href={`${import.meta.env.BASE_URL.replace(/\/$/, "")}${helpPath(target)}`}
      target="_blank"
      rel="noopener"
      title={`Hilfe zu dieser Seite im ${book} (neuer Tab)`}
      aria-label={`Hilfe zu dieser Seite im ${book} (öffnet in neuem Tab)`}
    >
      ?
    </a>
  );
}
