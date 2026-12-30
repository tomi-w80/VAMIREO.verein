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
_MEMBERS = "Mitglieder"
_CONTRIB = "Beiträge"
_BILLING = "Abrechnung"
_FINANCE = "Finanzen"
_ACCOUNTING = "Buchhaltung"
_PRIVACY = "Datenschutz"
_DONATIONS = "Spenden"
_MIGRATION = "Datenübernahme"
# Fachliche Rechte kommen mit der jeweiligen Phase hinzu, damit keine Rechte für nicht umgesetzte Funktionen
# sichtbar sind (TA-G09). 0.2: Mitglieder und Import. 0.3.0: Beiträge und Spenden. 0.3.1: Rechnungsentwürfe.
# 0.3.3: Festschreibung und Storno.
# Geplanter Katalog: docs/ROLLEN_RECHTE.md §3.
CATALOG: tuple[PermissionDef, ...] = (
    _p("members.read", _MEMBERS, "Mitglieder und Kontakte ansehen, Liste und Historie"),
    _p("members.write", _MEMBERS, "Mitglieder und Kontakte anlegen und ändern"),
    _p("members.archive", _MEMBERS, "Mitglieder und Kontakte archivieren und wiederherstellen"),
    _p("members.export", _MEMBERS, "Mitglieder- und Kontaktlisten exportieren (CSV mit Formelschutz)"),
    _p(
        "members.import",
        _MEMBERS,
        "WISO-Import (Probelauf und Übernahme) und verlustfreier Rohdatenexport (zusammen mit Export)",
    ),
    _p("members.functions", _MEMBERS, "Liste der Funktionen im Verein pflegen (z. B. Vorstand, Ehrenmitglied)"),
    _p(
        "members.communicate",
        _MEMBERS,
        "Rundschreiben (Vereinsmitteilungen, Newsletter) und Verteiler: Entwurf, Testmail, Versand, Serienbrief "
        "(ab 0.7.4)",
    ),
    _p(
        "portal.applications",
        _MEMBERS,
        "Aufnahmeanträge aus dem Mitgliederportal ansehen, Rückfragen stellen, annehmen (legt Mitglied, Beitrag und "
        "Bankverbindung an) und ablehnen (ab 0.6.1)",
    ),
    _p("members.bank.read", _MEMBERS, "Bankverbindungen der Mitglieder mit vollständiger IBAN ansehen"),
    _p(
        "members.bank.write",
        _MEMBERS,
        "Bankverbindungen der Mitglieder anlegen, ändern, beenden und löschen; SEPA-Mandate erfassen, ändern und "
        "widerrufen (ab 0.4.2)",
    ),
    _p(
        "contributions.read",
        _CONTRIB,
        "Beitrags- und Spendenpool, Zahlungsarten, Textbausteine und die Beiträge einzelner Mitglieder ansehen",
    ),
    _p(
        "contributions.write",
        _CONTRIB,
        "Beitrags- und Spendenpool mit Beträgen, Zahlungsarten und Textbausteine pflegen, Mitgliedern Beiträge "
        "zuordnen, ändern und beenden",
    ),
    _p(
        "billing.prepare",
        _BILLING,
        "Rechnungsentwürfe ansehen, fällige Rechnungen erzeugen, Entwürfe neu berechnen und verwerfen; Rechnungen "
        "über Erlöse anlegen und als Entwurf bearbeiten",
    ),
    _p(
        "billing.approve",
        _BILLING,
        "Rechnungsentwürfe freigeben, Freigaben zurücknehmen und freigegebene Rechnungen festschreiben "
        "(Rechnungsnummer vergeben)",
    ),
    _p(
        "invoices.cancel",
        _BILLING,
        "Festgeschriebene Rechnungen stornieren (Storno mit eigener Nummer)",
    ),
    _p(
        "invoices.send",
        _BILLING,
        "Festgeschriebene Rechnungen und Stornos versenden (E-Mail, sonst Druckliste), erneut versenden und die "
        "Druckliste bearbeiten (Sammel-PDF, als versendet markieren)",
    ),
    _p(
        "revenues.write",
        _BILLING,
        "Erlöse (z. B. Vermietung, Kurse, Sponsoring) mit Einzelpreis und steuerlicher Behandlung pflegen",
    ),
    _p(
        "billing.settings",
        _BILLING,
        "Abrechnungseinstellungen ändern, z. B. das Vier-Augen-Prinzip bei der Freigabe ein- und ausschalten",
    ),
    # Verwaltungsseiten: „ansehen“ und „ändern“ sind getrennte Rechte (TA-S02, Entscheidung OE-12). „Ändern“
    # schließt das Ansehen der Seite ein; „ansehen“ erlaubt keine Änderung.
    _p("system.users.read", "System", "Benutzer ansehen (Liste, Details, Rollenzuweisungen)", _SYS),
    _p(
        "system.users.manage",
        "System",
        "Benutzer anlegen, ändern, sperren, aus dem AD übernehmen, Zwei-Faktor zurücksetzen (schließt Ansehen ein)",
        _SYS,
    ),
    _p(
        "finance.read",
        _FINANCE,
        "Vereinskonten und Kassen, Kontostände, Umsätze und Kassenbuch ansehen (ab 0.4.0)",
    ),
    _p("finance.accounts.manage", _FINANCE, "Vereinskonten und Kassen anlegen, ändern und deaktivieren (ab 0.4.0)"),
    _p("finance.cash.write", _FINANCE, "Kassenbuchungen erfassen und stornieren (ab 0.4.0)"),
    _p(
        "finance.statements.import",
        _FINANCE,
        "Kontoauszüge (CAMT, MT940, CSV) importieren, übernehmen oder verwerfen; importierte Umsätze stornieren "
        "(ab 0.4.1)",
    ),
    _p(
        "finance.debits.prepare",
        _FINANCE,
        "Lastschriftstapel vorbereiten, ändern, verwerfen und nach der Freigabe als Datei exportieren; Gutschriften "
        "zuordnen und Rücklastschriften erfassen (ab 0.4.2)",
    ),
    _p("finance.debits.approve", _FINANCE, "Lastschriftstapel freigeben (ab 0.4.2)"),
    _p(
        "finance.transfers.manage",
        _FINANCE,
        "Umbuchungen zwischen Vereinskonten verknüpfen und lösen; Gegenbuchung in der Kasse nur zusammen mit "
        "Kassenbuchungen (ab 0.4.3)",
    ),
    _p(
        "finance.banking.use",
        _FINANCE,
        "Eigene Bankzugänge einrichten, synchronisieren und Umsätze abrufen; nur die eigenen Zugänge, der Abruf "
        "braucht zusätzlich das Recht für Kontoauszüge (ab 0.4.4)",
    ),
    _p(
        "accounting.read",
        _ACCOUNTING,
        "Buchungen mit Teilpositionen, Kategorien, Kosten-/Erlösarten, Verwendungen und Projekte ansehen (ab 0.5.0)",
    ),
    _p(
        "accounting.write",
        _ACCOUNTING,
        "Umsätze und Kassenbuchungen in Teilpositionen aufteilen und klassifizieren, solange nicht festgeschrieben "
        "(ab 0.5.0)",
    ),
    _p(
        "accounting.master_data",
        _ACCOUNTING,
        "Kategorien, Kosten-/Erlösarten, Verwendungen und Projekte pflegen; Vorschlagsliste einspielen und Vorgaben "
        "für Rechnungen festlegen (ab 0.5.0, Vorgaben ab 0.5.1)",
    ),
    _p(
        "accounting.finalize",
        _ACCOUNTING,
        "Vollständig zugeordnete Buchungen festschreiben (Belegnummer) und festgeschriebene Buchungen mit Grund "
        "korrigieren (ab 0.5.1)",
    ),
    _p("accounting.close", _ACCOUNTING, "Zeiträume abschließen, auch den Jahresabschluss (ab 0.5.1)"),
    _p("accounting.reopen", _ACCOUNTING, "Abgeschlossene Zeiträume mit Begründung wieder öffnen (ab 0.5.1)"),
    _p(
        "accounting.settings",
        _ACCOUNTING,
        "Einstellungen der Buchhaltung ändern, z. B. das Vier-Augen-Prinzip beim Festschreiben (ab 0.5.1)",
    ),
    _p(
        "accounting.export",
        _ACCOUNTING,
        "Auswertungen, interne Umsatzübersicht, Kassenbericht und Export für die Kassenprüfung als PDF oder CSV "
        "herunterladen (ab 0.5.3)",
    ),
    _p(
        "documents.write",
        _ACCOUNTING,
        "Belege hochladen, Angaben pflegen, mit Umsätzen verknüpfen und lösen, Kontoauszüge als PDF ablegen, „Beleg "
        "nicht nötig“ setzen und nie verknüpfte Belege mit Grund verwerfen (ab 0.5.2)",
    ),
    # Datenschutz (0.5.5, OE-15): bewusst in keiner Standardrolle; die Administration erhält sie nie
    _p(
        "privacy.deletions",
        _PRIVACY,
        "Liste „Zur Löschung fällig“ ansehen, Anonymisierung von Personen und Löschung von Bankdaten vorschlagen, "
        "zurückstellen und freigeben; die Freigabe erteilt immer eine zweite Person (ab 0.5.5)",
    ),
    _p(
        "privacy.disclosure",
        _PRIVACY,
        "Auskunft nach Art. 15 DSGVO zu einer Person als PDF erstellen; jeder Abruf wird protokolliert (ab 0.5.5)",
    ),
    _p(
        "receivables.read",
        _FINANCE,
        "Offene Posten mit Zahlungsstatus, Zahlungszuordnungen und Ausgleichen ansehen (ab 0.4.0)",
    ),
    _p(
        "receivables.manage",
        _FINANCE,
        "Zahlungen Rechnungen zuordnen und Zuordnungen lösen; Ausgleich ohne Umsatz (Zahlung ohne erfassten Umsatz, "
        "Erlass, Ausbuchung) mit Begründung erfassen und zurücknehmen (ab 0.4.0)",
    ),
    # Spenden und Zuwendungsbestätigungen (0.7.3, E-8): bei Neuinstallation in der Rolle „Finanzen“
    _p(
        "donations.manage",
        _DONATIONS,
        "Zuwendungen und Zuwendungsbestätigungen ansehen, Spenden aus Zahlungseingängen und Kassenbuchungen erfassen "
        "und mit Grund stornieren, Entwürfe von Bestätigungen erstellen und verwerfen (ab 0.7.3)",
    ),
    _p(
        "donations.confirm",
        _DONATIONS,
        "Zuwendungsbestätigungen freigeben, versenden und mit Grund stornieren; Einstellungen für Bestätigungen "
        "ändern (ab 0.7.3)",
    ),
    # Datenübernahme (0.9.0, M-5): bei Neuinstallation in der Rolle „Finanzen“
    _p(
        "migration.reconcile",
        _MIGRATION,
        "Datenübernahme: Stichtag festlegen, Abstimmungsprotokolle mit Vergleichswerten aus WISO anlegen, vorlegen, "
        "bestätigen oder zurückweisen und als PDF herunterladen (ab 0.9.0)",
    ),
    _p("system.roles.read", "System", "Rollen und Einzelrechte ansehen", _SYS),
    _p(
        "system.roles.manage",
        "System",
        "Rollen und Einzelrechte pflegen, Rollen zuweisen und entziehen (schließt Ansehen ein)",
        _SYS,
    ),
    _p("system.org.read", "System", "Vereinsstammdaten, Logo und Briefpapier ansehen (Sys → Organisation)", _SYS),
    _p(
        "system.org.manage",
        "System",
        "Vereinsstammdaten, Logo und Briefpapier ändern (Sys → Organisation; schließt Ansehen ein)",
        _SYS,
    ),
    _p("system.ldap.read", "System", "Einstellungen von Verzeichnisdienst und Windows-Anmeldung ansehen", _SYS),
    _p(
        "system.ldap.manage",
        "System",
        "Verzeichnisdienst (LDAP/AD) und Windows-Anmeldung ändern, Verbindungstest (schließt Ansehen ein)",
        _SYS,
    ),
    _p("system.smtp.read", "System", "E-Mail-Versand und Versandprotokoll ansehen", _SYS),
    _p(
        "system.smtp.manage",
        "System",
        "E-Mail-Versand ändern, Testmail, Nachrichten erneut senden (schließt Ansehen ein)",
        _SYS,
    ),
    _p("system.settings.read", "System", "Allgemeine Einstellungen ansehen", _SYS),
    _p(
        "system.settings.manage",
        "System",
        "Allgemeine Einstellungen, Sitzungen, VAMIREO-Anwendungen ändern (schließt Ansehen ein)",
        _SYS,
    ),
    _p(
        "system.association.read",
        "System",
        "Vereinseinstellungen ansehen: Zusatzfelder, Nummernkreise (ohne Mitgliederdaten)",
        _SYS,
    ),
    _p(
        "system.association.manage",
        "System",
        "Vereinseinstellungen ändern: Zusatzfelder INDIVIDUELL1–20, Mitgliedsnummernkreis, Dokumentnummern "
        "(ohne Mitgliederdaten; schließt Ansehen ein)",
        _SYS,
    ),
    _p(
        "system.portal.read",
        "System",
        "Portal-Einstellungen und Rechtstexte ansehen (Mitgliederportal, ohne Mitgliederdaten)",
        _SYS,
    ),
    _p(
        "system.portal.manage",
        "System",
        "Portal ein- und ausschalten, Texte, Grenzwerte und Rechtstexte ändern (schließt Ansehen ein)",
        _SYS,
    ),
    _p("system.info.read", "System", "System- und Versionsinformationen", _SYS),
    _p("system.logs.read", "System", "Technische Systemprotokolle (ohne personenbezogene Daten)", _SYS),
    _p("system.api_docs.read", "System", "Interne API-Dokumentation", _SYS),
    _p("config.templates.read", "Konfiguration", "E-Mail-Vorlagen ansehen, Vorschau", _SYS),
    _p("config.templates.manage", "Konfiguration", "E-Mail-Vorlagen ändern (schließt Ansehen ein)", _SYS),
    _p("audit.read", "Protokoll", "Audit-Protokoll lesen (Referenzen, keine Inhalte)", _SYS),
    _p("audit.export", "Protokoll", "Audit-Protokoll exportieren", _SYS),
)

BY_KEY: dict[str, PermissionDef] = {p.key: p for p in CATALOG}
SYSTEM_PERMISSIONS = frozenset(p.key for p in CATALOG if p.kind == "system")
OBJECT_PERMISSIONS = frozenset(p.key for p in CATALOG if p.kind == "object")
# Rechte, deren Vergabe Zugriff auf Mitglieder-, Bank- oder Förderdaten eröffnet – Vergabe erfordert eine
# Begründung.
PERSONAL_DATA_PERMISSIONS: frozenset[str] = frozenset(
    p.key
    for p in CATALOG
    if p.key.startswith(
        (
            "members.",
            "contributions.",
            "billing.",
            "invoices.",
            "finance.",
            "receivables.",
            "accounting.",
            "documents.",
            "portal.",
            "donations.",
            "migration.",
        )
    )
)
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
        frozenset(_with_prefix("system.") | {"config.templates.read", "config.templates.manage", "audit.read"}),
    ),
    RoleDef(
        "member_management",
        "Mitgliederverwaltung",
        "Mitglieder und Kontakte pflegen, archivieren, importieren und exportieren; Funktionen und Bankverbindungen; "
        "Aufnahmeanträge aus dem Portal bearbeiten; Rundschreiben und Verteiler.",
        frozenset(_with_prefix("members.") | {"portal.applications"}),
    ),
    RoleDef(
        "contribution_management",
        "Beitragsverwaltung",
        "Beitrags- und Spendenpool, Zahlungsarten und Textbausteine pflegen, Mitgliedern Beiträge zuordnen; "
        "Mitglieder ansehen.",
        frozenset(_with_prefix("contributions.") | {"members.read"}),
    ),
    RoleDef(
        "billing",
        "Abrechnung",
        "Rechnungsentwürfe prüfen, neu berechnen, verwerfen, freigeben und festschreiben, Rechnungen stornieren und "
        "versenden, Erlöse pflegen und Rechnungen über Erlöse anlegen, Zahlungserinnerungen und Mahnungen vorbereiten, "
        "freigeben und versenden (ab 0.7.1); Beiträge und Mitglieder ansehen. Für ein "
        "Vier-Augen-Prinzip lassen sich Vorbereiten und "
        "Freigeben auf getrennte Rollen verteilen. Die Abrechnungseinstellungen (billing.settings) gehören bewusst "
        "nicht dazu.",
        frozenset(
            {
                "billing.prepare",
                "billing.approve",
                "invoices.cancel",
                "invoices.send",
                "revenues.write",
                "contributions.read",
                "members.read",
            }
        ),
    ),
    RoleDef(
        "finance",
        "Finanzen",
        "Vereinskonten und Kassen pflegen, Kassenbuch führen, Kontoauszüge importieren, Lastschriften vorbereiten und "
        "freigeben, offene Posten ansehen, "
        "Zahlungen zuordnen und Forderungen mit Begründung ausgleichen; Mitglieder ansehen (Schatzmeister, ab 0.4.0); "
        "Spenden erfassen und Zuwendungsbestätigungen ausstellen (ab 0.7.3); Abstimmungsprotokolle der "
        "Datenübernahme (ab 0.9.0).",
        frozenset(
            _with_prefix("finance.")
            | _with_prefix("receivables.")
            | _with_prefix("donations.")
            | {"members.read", "migration.reconcile"}
        ),
    ),
    RoleDef(
        "accounting",
        "Buchhaltung",
        "Umsätze und Kassenbuchungen in Teilpositionen aufteilen und klassifizieren, Kategorien, Kosten-/Erlösarten, "
        "Verwendungen und Projekte pflegen (ab 0.5.0), Buchungen festschreiben und korrigieren, Zeiträume "
        "abschließen (ab 0.5.1), Belege ablegen und verknüpfen (ab 0.5.2), Auswertungen herunterladen (ab 0.5.3), "
        "Budgets und Kontonummern für die Steuerberatung pflegen (ab 0.7.6). "
        "Wiederöffnen (accounting.reopen) und die Einstellungen (accounting.settings) gehören bewusst nicht dazu.",
        frozenset((_with_prefix("accounting.") - {"accounting.reopen", "accounting.settings"}) | {"documents.write"}),
    ),
    RoleDef(
        "cash_audit",
        "Kassenprüfung",
        "Buchungen, Belege und Auswertungen ansehen und als PDF oder CSV herunterladen, Export für die Kassenprüfung "
        "(ab 0.5.3); nur lesend, keine Änderungen.",
        frozenset({"accounting.read", "accounting.export"}),
    ),
)

assert all(p in BY_KEY for r in DEFAULT_ROLES for p in r.permissions), "Unbekanntes Recht in Standardrolle"
