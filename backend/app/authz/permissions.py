"""Berechtigungskatalog und Standardrollen (docs/ROLLEN_RECHTE.md).

Der Katalog ist die einzige Quelle für Rechte. Er wird bei jeder Migration in die Tabelle
`permissions` synchronisiert. Standardrollen werden nur angelegt, wenn sie fehlen; ihre Rechte
können danach in der Administration angepasst werden und werden nicht überschrieben.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    key: str
    category: str
    description: str
    kind: str  # "system" (objektunabhängig) | "object" (gegen Geltungsbereich geprüft)


def _p(key: str, category: str, description: str, kind: str = "object") -> PermissionDef:
    return PermissionDef(key, category, description, kind)


_SYS = "system"
# Version 0.1.0 enthält nur die Rechte der Grundausstattung (Sys-Bereich). Fachliche Rechte (Mitglieder,
# Beiträge, Finanzen, Bankzugang, Freigaben …) kommen mit der jeweiligen Phase hinzu, damit keine Rechte für
# nicht umgesetzte Funktionen sichtbar sind (TA-G09). Geplanter Katalog: docs/ROLLEN_RECHTE.md §4.
CATALOG: tuple[PermissionDef, ...] = (
    _p(
        "system.users.manage",
        "System",
        "Benutzer anlegen, sperren, aus dem AD übernehmen, Zwei-Faktor zurücksetzen",
        _SYS,
    ),
    _p("system.roles.manage", "System", "Rollen und Einzelrechte pflegen, Rollen zuweisen und entziehen", _SYS),
    _p("system.org.manage", "System", "Vereinsstammdaten und Logo (Sys → Organisation)", _SYS),
    _p("system.ldap.manage", "System", "Verzeichnisdienst (LDAP/AD) und Windows-Anmeldung, Verbindungstest", _SYS),
    _p("system.smtp.manage", "System", "E-Mail-Versand: SMTP, Testmail, Versandprotokoll", _SYS),
    _p("system.settings.manage", "System", "Allgemeine Einstellungen, Sitzungen, VAMIREO-Anwendungen", _SYS),
    _p("system.info.read", "System", "System- und Versionsinformationen", _SYS),
    _p("system.logs.read", "System", "Technische Systemprotokolle (ohne personenbezogene Daten)", _SYS),
    _p("system.api_docs.read", "System", "Interne API-Dokumentation", _SYS),
    _p("config.templates.manage", "Konfiguration", "E-Mail-Vorlagen", _SYS),
    _p("audit.read", "Protokoll", "Audit-Protokoll lesen (Referenzen, keine Inhalte)", _SYS),
    _p("audit.export", "Protokoll", "Audit-Protokoll exportieren", _SYS),
)

BY_KEY: dict[str, PermissionDef] = {p.key: p for p in CATALOG}
SYSTEM_PERMISSIONS = frozenset(p.key for p in CATALOG if p.kind == "system")
OBJECT_PERMISSIONS = frozenset(p.key for p in CATALOG if p.kind == "object")
# Rechte, deren Vergabe Zugriff auf Mitglieder-, Bank- oder Förderdaten eröffnet – Vergabe erfordert eine
# Begründung. Wird mit den fachlichen Rechten ab Phase 0.2 gefüllt.
PERSONAL_DATA_PERMISSIONS: frozenset[str] = frozenset()
# Rechte, die nur Administratoren zugeschrieben werden und für die die MFA-Richtlinie greift.
MFA_SENSITIVE_PREFIX = "system."
#: Administrationsrechte: nur für lokale Konten wirksam und nur mit Zwei-Faktor-Anmeldung (TA-P01, TA-P03).
ADMIN_PERMISSION_PREFIX = MFA_SENSITIVE_PREFIX
ADMIN_ONLY_LOCAL_MESSAGE = (
    "Rollen mit Administrationsrechten können nur lokalen Konten zugewiesen werden. Die Anmeldung als "
    "Administration muss auch ohne Active Directory funktionieren. Legen Sie dafür ein eigenes lokales Konto an."
)


def admin_permissions(perms: frozenset[str] | set[str]) -> set[str]:
    """Administrationsrechte innerhalb einer Rechtemenge."""
    return {p for p in perms if p.startswith(ADMIN_PERMISSION_PREFIX)}


def _with_prefix(prefix: str) -> set[str]:
    return {p.key for p in CATALOG if p.key.startswith(prefix)}


@dataclass(frozen=True)
class RoleDef:
    key: str
    name: str
    description: str
    permissions: frozenset[str]


DEFAULT_ROLES: tuple[RoleDef, ...] = (
    RoleDef(
        "administrator",
        "Systemadministration",
        "Technische Administration und Benutzerverwaltung – keine fachlichen Rechte (TA-A04).",
        frozenset(_with_prefix("system.") | {"config.templates.manage", "audit.read"}),
    ),
)

assert all(p in BY_KEY for r in DEFAULT_ROLES for p in r.permissions), "Unbekanntes Recht in Standardrolle"
