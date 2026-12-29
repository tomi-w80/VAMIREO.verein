"""Kontakte, Mitglieder und WISO-Import (Phase 0.2, V-M-01 bis V-M-03, V-I-01 bis V-I-04).

Ein Kontakt ist eine Person oder Organisation. Mitglied ist ein Kontakt mit ``is_member``; Spender,
Lieferanten und andere Nichtmitglieder sind Kontakte ohne dieses Kennzeichen (V-M-03). Alle aus WISO
stammenden Textfelder werden unverändert als Zeichenkette gehalten (PLZ „01234“, Nummern), Datumsfelder
als Datum. Die vier Mitgliedschaftsdaten bleiben getrennt; der Status wird nur aus Eintritt, Austritt und
Archivierung abgeleitet, nicht aus AKTIVVON/AKTIVBIS; diese bleiben als Datum auswertbar (OE-05).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

CONTACT_KINDS = ("person", "organization")
CUSTOM_FIELD_TYPES = ("text", "date", "number", "choice", "bool")
CUSTOM_FIELD_SLOTS = 20
CIRCULAR_PREFERENCES = ("auto", "post", "none")


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        CheckConstraint(check_in("circular_preference", CIRCULAR_PREFERENCES), name="circular_preference"),
        CheckConstraint(
            "newsletter_withdrawn_on IS NULL OR newsletter_consent_on IS NOT NULL", name="newsletter_withdrawal"
        ),
        CheckConstraint(check_in("kind", CONTACT_KINDS), name="kind"),
        CheckConstraint("exit_date IS NULL OR entry_date IS NULL OR exit_date >= entry_date", name="exit_after_entry"),
        # „default“ = Vorgabe des Vereins (Abrechnungseinstellungen, 0.3.9, OE-22); leer = keine E-Rechnung
        CheckConstraint("einvoice_format IN ('xrechnung', 'zugferd', 'default')", name="einvoice_format"),
        Index("uq_contacts_number", "number", unique=True, postgresql_where=text("number IS NOT NULL")),
        Index("ix_contacts_last_name", "last_name"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="person")
    is_member: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Mitglieds- bzw. Kontaktnummer (WISO NUMMER), eindeutig und nie wiederverwendet (number_history)
    number: Mapped[str | None] = mapped_column(String(50))
    debtor_number: Mapped[str | None] = mapped_column(String(50))
    # Originalwert der WISO-Spalte ART; Zuordnung zu Mitglied/Kontakt erfolgt über das Import-Mapping
    art_raw: Mapped[str | None] = mapped_column(String(200))

    salutation: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(200))
    last_name: Mapped[str] = mapped_column(String(500), nullable=False)  # Nachname bzw. Firma/Organisation
    first_name: Mapped[str | None] = mapped_column(String(500))
    name_addition: Mapped[str | None] = mapped_column(String(500))
    street: Mapped[str | None] = mapped_column(String(500))
    country: Mapped[str | None] = mapped_column(String(200))
    postal_code: Mapped[str | None] = mapped_column(String(50))  # Zeichenkette, führende Nullen bleiben
    city: Mapped[str | None] = mapped_column(String(500))
    district: Mapped[str | None] = mapped_column(String(200))  # Ortsteil (ab 0.3.7, nicht in WISO)
    # E-Rechnung (0.3.8, S-5): Vorgabe für Rechnungen über Erlöse an diesen Empfänger; leer = keine E-Rechnung
    einvoice_format: Mapped[str | None] = mapped_column(String(10))
    #: Käuferreferenz bzw. Leitweg-ID (BT-10), z. B. Bestellzeichen oder Kostenstelle des Unternehmens
    einvoice_buyer_reference: Mapped[str | None] = mapped_column(String(200))
    #: E-Mail-Adresse für den Empfang von E-Rechnungen (BT-49); leer = allgemeine E-Mail-Adresse
    einvoice_email: Mapped[str | None] = mapped_column(String(320))
    phone1: Mapped[str | None] = mapped_column(String(200))
    phone2: Mapped[str | None] = mapped_column(String(200))
    fax: Mapped[str | None] = mapped_column(String(200))
    mobile: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(500))
    website: Mapped[str | None] = mapped_column(String(500))
    birth_date: Mapped[date | None] = mapped_column(Date)
    marital_status: Mapped[str | None] = mapped_column(String(200))

    entry_date: Mapped[date | None] = mapped_column(Date)
    exit_date: Mapped[date | None] = mapped_column(Date)
    active_from: Mapped[date | None] = mapped_column(Date)  # WISO AKTIVVON, auswertbar, ohne Wirkung auf Status
    active_to: Mapped[date | None] = mapped_column(Date)  # WISO AKTIVBIS, auswertbar, ohne Wirkung auf Status
    notes: Mapped[str | None] = mapped_column(Text)
    # INDIVIDUELL1–20: Originalwerte als Text, Schlüssel "1" … "20" (V-M-02 Reiter 4)
    custom_values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    #: Rundschreiben (0.7.4, G-2): „auto“ = E-Mail, sonst Brief; „post“ = immer Brief; „none“ = Widerspruch
    circular_preference: Mapped[str] = mapped_column(
        String(10), nullable=False, default="auto", server_default=text("'auto'")
    )
    #: Einwilligung in Newsletter/Werbung (G-1): Datum, Herkunft, Widerruf; gültig nur ohne Widerruf
    newsletter_consent_on: Mapped[date | None] = mapped_column(Date)
    newsletter_consent_source: Mapped[str | None] = mapped_column(String(300))
    newsletter_withdrawn_on: Mapped[date | None] = mapped_column(Date)
    #: anrechenbares Eintrittsdatum für Jubiläen, z. B. bei Wiedereintritt (0.7.5, I-7); leer = Eintrittsdatum
    credited_entry_date: Mapped[date | None] = mapped_column(Date)
    #: Zustimmung der gesetzlichen Vertretung zur Mitgliedschaft erteilt am (0.7.5, I-4)
    guardian_consent_on: Mapped[date | None] = mapped_column(Date)

    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    archive_reason: Mapped[str | None] = mapped_column(String(500))
    #: Anonymisiert nach dem Löschkonzept (0.5.5, OE-15): Personenbezug entfernt, Nummer und Zeiträume bleiben
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anonymized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    contact_persons: Mapped[list["ContactPerson"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan", order_by="ContactPerson.position"
    )


class ContactPerson(Base):
    """Ansprechpartner (alle zehn WISO-Felder). Mehrere je Kontakt, höchstens einer primär."""

    __tablename__ = "contact_persons"
    __table_args__ = (
        Index("uq_contact_persons_primary", "contact_id", unique=True, postgresql_where=text("is_primary")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    salutation: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(200))
    last_name: Mapped[str | None] = mapped_column(String(500))
    first_name: Mapped[str | None] = mapped_column(String(500))
    function: Mapped[str | None] = mapped_column(String(500))  # WISO ANSPRECHPARTNER POSITION
    phone1: Mapped[str | None] = mapped_column(String(200))
    phone2: Mapped[str | None] = mapped_column(String(200))
    fax: Mapped[str | None] = mapped_column(String(200))
    mobile: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(500))

    contact: Mapped[Contact] = relationship(back_populates="contact_persons")


class MemberFunction(Base):
    """Funktion im Verein (V-M-04), z. B. Vorstand, Ehrenmitglied, Mitglied. Die Liste pflegt der Verein."""

    __tablename__ = "member_functions"
    __table_args__ = (Index("uq_member_functions_name", text("lower(name)"), unique=True),)

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ContactFunction(Base):
    """Funktion eines Kontakts mit Zeitraum. Mehrere gleichzeitig möglich; offene Grenzen = unbefristet."""

    __tablename__ = "contact_functions"
    __table_args__ = (
        CheckConstraint("valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from", name="period"),
        Index("ix_contact_functions_contact", "contact_id"),
        Index("ix_contact_functions_function", "function_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    function_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("member_functions.id", ondelete="RESTRICT"), nullable=False
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    function: Mapped[MemberFunction] = relationship(lazy="joined")

    __mapper_args__ = {"version_id_col": version}


class MemberBankAccount(Base):
    """Bankverbindung eines Kontakts (Pflichtenheft §6), mehrere und historisierbar über den Zeitraum.

    Die IBAN wird nur verschlüsselt gespeichert (AES-256-GCM, Kontext = Datensatz-ID); daneben eine maskierte
    Form für die Anzeige und ein HMAC zum Erkennen gleicher IBAN ohne Entschlüsselung. SEPA-Mandate folgen in 0.4.
    """

    __tablename__ = "member_bank_accounts"
    __table_args__ = (
        CheckConstraint("valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from", name="period"),
        # Nach dem Löschen der Bankdaten (0.5.5, OE-15) sind IBAN, maskierte IBAN und HMAC leer, sonst Pflicht
        CheckConstraint(
            "erased_at IS NOT NULL OR (iban_encrypted IS NOT NULL AND iban_masked IS NOT NULL "
            "AND iban_hmac IS NOT NULL)",
            name="iban_present",
        ),  # fmt: skip
        CheckConstraint(
            "erased_at IS NULL OR (iban_encrypted IS NULL AND iban_masked IS NULL AND iban_hmac IS NULL "
            "AND bic IS NULL AND account_holder IS NULL AND bank_name IS NULL)",
            name="erased_empty",
        ),  # fmt: skip
        Index("ix_member_bank_accounts_contact", "contact_id"),
        Index("ix_member_bank_accounts_iban_hmac", "iban_hmac"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    iban_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    iban_masked: Mapped[str | None] = mapped_column(String(50))
    iban_hmac: Mapped[str | None] = mapped_column(String(64))
    bic: Mapped[str | None] = mapped_column(String(11))
    account_holder: Mapped[str | None] = mapped_column(String(200))
    bank_name: Mapped[str | None] = mapped_column(String(200))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    #: Bankdaten gelöscht nach dem Löschkonzept (0.5.5, OE-15); der Datensatz bleibt für Mandate und Historie
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erased_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class NumberHistory(Base):
    """Jede je vergebene Mitglieds-/Kontaktnummer. Eine Nummer gehört für immer zu genau einem Kontakt (V-M-03)."""

    __tablename__ = "number_history"

    number: Mapped[str] = mapped_column(String(50), primary_key=True)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    assigned_at: Mapped[datetime] = created_at()
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # manual | auto | import

    __table_args__ = (CheckConstraint(check_in("source", ("manual", "auto", "import")), name="source"),)


class MemberStatusHistory(Base):
    """Fachliche Historie der Mitgliedschaftsangaben (V-X-03). Werte als Text, Datum ISO."""

    __tablename__ = "member_status_history"
    __table_args__ = (Index("ix_member_status_history_contact", "contact_id", "changed_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    changed_at: Mapped[datetime] = created_at()
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    field: Mapped[str] = mapped_column(String(50), nullable=False)
    old_value: Mapped[str | None] = mapped_column(String(500))
    new_value: Mapped[str | None] = mapped_column(String(500))
    reason: Mapped[str | None] = mapped_column(String(500))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))


class CustomFieldDef(Base):
    """Beschriftung und Typ der Zusatzfelder INDIVIDUELL1–20 (sys → Vereinseinstellungen)."""

    __tablename__ = "custom_field_defs"
    __table_args__ = (
        CheckConstraint(f"slot BETWEEN 1 AND {CUSTOM_FIELD_SLOTS}", name="slot"),
        CheckConstraint(check_in("field_type", CUSTOM_FIELD_TYPES), name="field_type"),
    )

    slot: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    field_type: Mapped[str] = mapped_column(String(20), nullable=False, default="text")
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    choices: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class ExternalIdentity(Base):
    """Quelle + externe Kennung (z. B. WISO DBINDEX) → Kontakt. Grundlage der Dublettenprüfung (V-I-04)."""

    __tablename__ = "external_identities"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    # Zuletzt übernommene Originalwerte der Quelle; ermöglichen den verlustfreien Rundlauf (V-I-01, V-I-06)
    source_values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    last_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


IMPORT_STATUSES = ("analyzed", "applied", "discarded")
IMPORT_MODES = ("skip", "update", "review")
ROW_ACTIONS = ("create", "update", "unchanged", "skip", "review", "error")


class ImportBatch(Base):
    """Ein Importvorgang: Originaldatei (geschützt), Einstellungen, Probelauf und Ergebnis (V-I-04)."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(check_in("status", IMPORT_STATUSES), name="status"),
        CheckConstraint(check_in("mode", IMPORT_MODES), name="mode"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    profile: Mapped[str] = mapped_column(String(50), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    # Originaldatei; wird beim Verwerfen entfernt, sonst nach Löschkonzept aufbewahrt (V-I-04)
    source_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    encoding: Mapped[str] = mapped_column(String(20), nullable=False)
    date_profile: Mapped[str] = mapped_column(String(10), nullable=False)
    had_bom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    line_ending: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="analyzed")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="review")
    confirm_number_matches: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    art_mapping: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Einstellungen je Importprofil, z. B. Zuordnung der Kategorien zu Funktionen und der Tarif (ab 0.3.7)
    options: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    file_issues: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # Kopfzeile, Struktur
    counts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Fingerabdruck des letzten Probelaufs; die Übernahme verlangt denselben Stand
    analysis_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class ImportRow(Base):
    """Eine Datenzeile: Originalwerte unverändert, geplantes bzw. ausgeführtes Ergebnis mit Meldungen."""

    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint(check_in("action", ROW_ACTIONS), name="action"),
        UniqueConstraint("batch_id", "line"),
        Index("ix_import_rows_batch_action", "batch_id", "action"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False)
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(200))
    values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    messages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    changes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # geänderte Felder (Vergleich)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
