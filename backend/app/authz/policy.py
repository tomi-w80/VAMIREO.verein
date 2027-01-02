"""Objektbezogene Berechtigungsprüfung (TA-R03, V-R-03).

Rollen gelten vereinsweit (ein Verein je Installation). Zusätzlich zur Rechteprüfung über
``app.authn.deps`` prüfen fachliche Endpunkte hier den Bezug zum einzelnen Objekt, z. B. dass ein
Bankzugang der anfragenden Person gehört oder ein Portalkonto nur das eigene Mitglied sieht.
Ein Objekt ohne Berechtigung ist für die anfragende Person nicht existent (404 statt 403), damit
sich das Vorhandensein fremder Datensätze nicht erraten lässt.

Die Regeln entstehen mit den fachlichen Phasen ab 0.2 (docs/ROLLEN_RECHTE.md §6).
"""

from app.authz.principal import Principal
from app.core.errors import not_found


def visible_or_404[T](principal: Principal, permission: str, obj: T | None) -> T:
    """Objekt nur zurückgeben, wenn es existiert und die Person das Recht hält; sonst 404."""
    if obj is None or not principal.holds(permission):
        raise not_found()
    # Nach dem Löschkonzept bereinigte Rechnungen, Mahnungen, Zuwendungen und Bestätigungen haben keinen Kontakt
    # mehr (0.9.3, LB-2); sie sind nur noch in Auswertungen enthalten, nicht als einzelner Vorgang abrufbar
    if getattr(obj, "purged_at", None) is not None and getattr(obj, "contact_id", True) is None:
        raise not_found()
    return obj
