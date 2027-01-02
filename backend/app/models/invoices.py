"""Rechnungen zu Beitragszuordnungen (Phase 0.3.1, V-B-04; Entscheidung B-12 vom 21.12.2026).

Die nächste Rechnung einer Zuordnung entsteht automatisch als **Entwurf** und wird erst nach Freigabe
weiterverarbeitet. Festschreibung mit Rechnungsnummer, PDF und Versand folgen mit 0.3.3; bis dahin kennt
die Tabelle nur die Zustände ``draft``, ``approved`` und ``discarded``.

Je Zuordnung und Zeitraumbeginn gibt es höchstens eine nicht verworfene Rechnung (partieller Unique-Index,
Migration 0004) – Schutz gegen Doppelabrechnung auch bei parallelen Läufen (AT-03).

Beträge ``numeric(12,2)`` (V-K-01). Die Rechnung hält ihre Beträge selbst fest; spätere Änderungen an Pool oder
Zuordnung wirken nur nach „Neu berechnen“ eines Entwurfs.

Anteilige Zeiträume (B-4, Abrechnung nach Geschäftsjahr, 0.3.2): ``share_*`` hält den angewandten Anteil fest
(z. B. 5 von 12 Monaten); ``base_amount`` und ``additional_amount`` sind dann bereits die anteiligen Beträge.

Festschreibung (0.3.3, Festlegungen S-1/S-3 vom 21.12.2026): Eine freigegebene Rechnung erhält beim Festschreiben
eine lückenlose Nummer aus dem Nummernkreis ihres Dokumenttyps (``number_counters``) und hält Empfänger, Verein,
Texte und Verwendungszweck als Momentaufnahme fest. Danach ist sie unveränderlich (Datenbank-Trigger, Migration
0007); korrigiert wird nur über ein **Storno** (``invoice_cancellations``) mit eigener Nummer.

Rechnungen über Erlöse (0.3.5, S-2): Dokumenttyp ``invoice`` ohne Beitragszuordnung, von Hand angelegt, mit
Positionen (``invoice_lines``) aus den hinterlegten Erlösen. ``base_amount`` ist dort die Summe netto,
``tax_total`` die Umsatzsteuer und ``tax_summary`` der Steuerausweis je Satz; ``period_*`` ist der
Leistungszeitraum (bei einem Leistungstag Beginn = Ende). Bei Beitragsrechnungen ist ``tax_total`` immer 0.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.domain.revenue import TAX_CATEGORIES
from app.models._types import check_in, created_at, updated_at, uuid_pk
from app.models.contributions import ContributionType, MemberContribution

INVOICE_STATUSES = ("draft", "approved", "finalized", "cancelled", "discarded")
#: Rechnungen in diesen Zuständen rechnen ihren Zeitraum nicht (mehr) ab
INACTIVE_STATUSES = ("discarded", "cancelled")
#: Dokumenttypen (S-1): Beitragsrechnung für den Pool, Rechnung für Erlöse (ab 0.3.5), Storno
DOCUMENT_TYPES = ("contribution_invoice", "invoice", "cancellation")
#: Nummernkreise: Dokumenttypen und Mahnungen (ab 0.7.1)
NUMBER_TYPES = (*DOCUMENT_TYPES, "dunning", "donation_receipt")
#: Rechnungen über Erlöse (0.3.5)
REVENUE_DOCUMENT = "invoice"
INVOICE_ORIGINS = ("automatic", "manual")
SHARE_UNITS = ("month", "day")
RENDERED_KINDS = ("invoice", "cancellation")
#: E-Rechnung (0.3.8): XRechnung = XML-Datei, ZUGFeRD = XML im PDF (ADR 0003)
EINVOICE_FORMATS = ("xrechnung", "zugferd")
#: Versand (B-13, 0.3.4): E-Mail mit PDF, sonst Druckliste für den Postversand
DELIVERY_CHANNELS = ("email", "print")
#: pending = wartet auf Vorbereitung (PDF, E-Mail) im Hintergrund; queued = E-Mail in der Outbox (weiterer Stand
#: dort); print_open = auf der Druckliste; printed = als gedruckt/versendet markiert; withdrawn = von der
#: Druckliste genommen; failed = Vorbereitung fehlgeschlagen
DELIVERY_STATUSES = ("pending", "queued", "print_open", "printed", "withdrawn", "failed")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(check_in("status", INVOICE_STATUSES), name="status"),
        CheckConstraint(check_in("origin", INVOICE_ORIGINS), name="origin"),
        CheckConstraint("period_end >= period_start", name="period_range"),
        CheckConstraint("base_amount >= 0 AND additional_amount >= 0", name="amounts_not_negative"),
        CheckConstraint("total = base_amount + additional_amount + tax_total", name="total_sum"),
        CheckConstraint(
            "(document_type = 'contribution_invoice' AND member_contribution_id IS NOT NULL AND "
            "contribution_type_id IS NOT NULL AND interval IS NOT NULL AND tax_total = 0) OR "
            "(document_type = 'invoice' AND member_contribution_id IS NULL AND contribution_type_id IS NULL AND "
            "interval IS NULL AND additional_amount = 0 AND share_numerator IS NULL AND tax_summary IS NOT NULL "
            "AND contact_id = recipient_contact_id AND origin = 'manual')",
            name="document_kind",
        ),
        CheckConstraint("tax_total >= 0", name="tax_total"),
        CheckConstraint(check_in("einvoice_format", EINVOICE_FORMATS), name="einvoice_format"),
        CheckConstraint(
            f"einvoice_format IS NULL OR document_type = '{REVENUE_DOCUMENT}'", name="einvoice_revenue_only"
        ),
        CheckConstraint(
            "(share_numerator IS NULL AND share_denominator IS NULL AND share_unit IS NULL) OR "
            "(share_numerator >= 0 AND share_denominator > 0 AND share_numerator < share_denominator AND "
            + check_in("share_unit", SHARE_UNITS)
            + ")",
            name="share",
        ),
        CheckConstraint("status <> 'approved' OR approved_at IS NOT NULL", name="approved_has_time"),
        CheckConstraint(check_in("document_type", DOCUMENT_TYPES[:2]), name="document_type"),
        CheckConstraint(
            "(status IN ('finalized', 'cancelled')) = (number IS NOT NULL) AND (number IS NULL OR ("
            "finalized_at IS NOT NULL AND issue_date IS NOT NULL AND recipient_snapshot IS NOT NULL AND "
            "issuer_snapshot IS NOT NULL AND text_snapshot IS NOT NULL))",
            name="finalized_complete",
        ),
        CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name="discarded_has_reason",
        ),
        CheckConstraint(
            "(contact_id IS NOT NULL AND recipient_contact_id IS NOT NULL) OR purged_at IS NOT NULL",
            name="contact_or_purged",
        ),
        Index(
            "uq_invoices_assignment_period",
            "member_contribution_id",
            "period_start",
            unique=True,
            postgresql_where=text("status NOT IN ('discarded', 'cancelled')"),
        ),
        Index("ix_invoices_status", "status", "invoice_date"),
        Index("ix_invoices_contact", "contact_id"),
        Index("ix_invoices_recipient", "recipient_contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Beitragszuordnung (nur Beitragsrechnungen)
    member_contribution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("member_contributions.id", ondelete="RESTRICT")
    )
    #: Mitglied, für das der Beitrag anfällt; bei Rechnungen über Erlöse der Empfänger
    #: Leer nur nach der Bereinigung nach dem Löschkonzept (0.9.3, LB-2)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    #: Rechnungsempfänger: der abweichende Zahler der Zuordnung, sonst das Mitglied
    recipient_contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    contribution_type_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="RESTRICT")
    )
    interval: Mapped[str | None] = mapped_column(String(20))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    base_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    additional_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: Umsatzsteuer (nur Rechnungen über Erlöse, sonst 0)
    tax_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0"
    )
    #: Steuerausweis je Kategorie und Satz, siehe ``app.domain.revenue.TaxGroup.as_dict``
    tax_summary: Mapped[list | None] = mapped_column(JSONB)
    #: Texte eines Entwurfs über Erlöse (Betreff, Einleitung, Schluss; mit Platzhaltern)
    draft_texts: Mapped[dict | None] = mapped_column(JSONB)
    #: Angewandter Anteil bei unterjährigem Beginn (None: voller Betrag)
    share_numerator: Mapped[int | None] = mapped_column(Integer)
    share_denominator: Mapped[int | None] = mapped_column(Integer)
    share_unit: Mapped[str | None] = mapped_column(String(10))
    payment_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment_terms.id", ondelete="RESTRICT"))
    text_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("text_templates.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    #: automatic = täglicher Lauf, manual = „Fällige jetzt erzeugen“
    origin: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: None beim automatischen Lauf
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    #: Wer den Entwurf zuletzt neu berechnet hat (Vier-Augen-Prinzip, B-11)
    recalculated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # ---- Festschreibung (0.3.3); nach dem Festschreiben unveränderlich (Trigger)
    document_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="contribution_invoice", server_default="contribution_invoice"
    )
    number: Mapped[str | None] = mapped_column(String(40), unique=True)
    #: Datum des Dokuments (= Tag der Festschreibung, Europe/Berlin); bestimmt das Jahr im Nummernkreis
    issue_date: Mapped[date | None] = mapped_column(Date)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Verwendungszweck der Überweisung (B-14: „Rechnungsnummer, Mitgliedsnummer“)
    payment_reference: Mapped[str | None] = mapped_column(String(140))
    recipient_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    # ---- E-Rechnung (0.3.8, S-5): nur bei Rechnungen über Erlöse; vom Empfänger übernommen, im Entwurf änderbar
    einvoice_format: Mapped[str | None] = mapped_column(String(10))
    buyer_reference: Mapped[str | None] = mapped_column(String(200))
    einvoice_email: Mapped[str | None] = mapped_column(String(320))
    issuer_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    text_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    contribution_type: Mapped[ContributionType | None] = relationship(lazy="joined")
    assignment: Mapped[MemberContribution | None] = relationship(lazy="select")
    lines: Mapped[list["InvoiceLine"]] = relationship(
        lazy="selectin", order_by="InvoiceLine.position", cascade="all, delete-orphan"
    )

    @property
    def is_revenue(self) -> bool:
        return self.document_type == REVENUE_DOCUMENT


class InvoiceLine(Base):
    """Position einer Rechnung über Erlöse (0.3.5). Bezeichnung, Preis und steuerliche Behandlung sind eine Kopie des
    Erlöses zum Zeitpunkt der Erfassung. Nach der Festschreibung unveränderlich (Trigger, Migration 0010)."""

    __tablename__ = "invoice_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("unit_price >= 0 AND net_amount >= 0", name="amounts"),
        CheckConstraint(check_in("tax_category", TAX_CATEGORIES), name="tax_category"),
        CheckConstraint(
            "(tax_category = 'S' AND tax_rate > 0 AND tax_rate < 100) OR "
            "(tax_category <> 'S' AND tax_rate = 0 AND tax_note IS NOT NULL)",
            name="tax_consistent",
        ),
        Index("uq_invoice_lines_position", "invoice_id", "position", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    revenue_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("revenue_items.id", ondelete="RESTRICT"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(30))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_category: Mapped[str] = mapped_column(String(1), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    tax_note: Mapped[str | None] = mapped_column(String(300))


class NumberCounter(Base):
    """Lückenloser Zähler je Dokumenttyp und Jahr (S-3). Vergabe unter Zeilensperre in derselben Transaktion wie
    die Festschreibung; keine Datenbank-Sequenz, die bei einem Abbruch Lücken ließe."""

    __tablename__ = "number_counters"
    __table_args__ = (
        CheckConstraint(check_in("document_type", NUMBER_TYPES), name="document_type"),
        CheckConstraint("next_value >= 1", name="next_value"),
    )
    document_type: Mapped[str] = mapped_column(String(30), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class InvoiceCancellation(Base):
    """Storno einer festgeschriebenen Rechnung (S-1): eigenes Dokument mit eigener Nummer und Verweis auf das
    Original. Unveränderlich (Trigger); das Original erhält den Zustand ``cancelled``."""

    __tablename__ = "invoice_cancellations"
    __table_args__ = (CheckConstraint("total > 0", name="total_positive"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    #: stornierter Betrag (positiv gespeichert, im Dokument als Gutschrift mit Minus)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: ob der Zeitraum erneut abgerechnet wird („Nächste Rechnung“ zurückgesetzt)
    rebill: Mapped[bool] = mapped_column(nullable=False, default=False)
    #: Briefpapier und Satzspiegel zum Zeitpunkt des Stornos (Grundlage des Storno-PDF, 0.3.3)
    layout_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class InvoiceDelivery(Base):
    """Versand einer festgeschriebenen Rechnung oder ihres Stornos (B-13, 0.3.4).

    Je Dokument gibt es höchstens einen Erstversand (``sequence = 1``, Unique-Index); erneutes Versenden legt eine
    weitere Zeile mit der nächsten Nummer an. Eine E-Mail entsteht über die zentrale Outbox (``email_messages``)
    mit dem archivierten PDF als Anhang; ohne gültige E-Mail-Adresse landet das Dokument auf der Druckliste."""

    __tablename__ = "invoice_deliveries"
    __table_args__ = (
        CheckConstraint(check_in("kind", RENDERED_KINDS), name="kind"),
        CheckConstraint(check_in("channel", DELIVERY_CHANNELS), name="channel"),
        CheckConstraint(check_in("status", DELIVERY_STATUSES), name="status"),
        CheckConstraint("sequence >= 1", name="sequence"),
        CheckConstraint("channel <> 'email' OR to_address IS NOT NULL", name="email_has_address"),
        CheckConstraint("status <> 'queued' OR email_message_id IS NOT NULL", name="queued_has_message"),
        CheckConstraint("status <> 'printed' OR printed_at IS NOT NULL", name="printed_has_time"),
        Index("uq_invoice_deliveries_sequence", "invoice_id", "kind", "sequence", unique=True),
        Index("ix_invoice_deliveries_open", "status", postgresql_where=text("status IN ('pending', 'print_open')")),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    to_address: Mapped[str | None] = mapped_column(String(320))
    #: Warum die Druckliste gewählt wurde (z. B. keine E-Mail-Adresse); frei bei ausdrücklicher Wahl
    reason: Mapped[str | None] = mapped_column(String(200))
    email_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("email_messages.id", ondelete="RESTRICT"), unique=True
    )
    error: Mapped[str | None] = mapped_column(String(500))
    requested_at: Mapped[datetime] = created_at()
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    printed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Letterhead(Base):
    """Briefpapier des Vereins als PDF (Festlegung S-4): Seite 1 für die erste Seite, optional Seite 2 für
    Folgeseiten. Einträge werden nie gelöscht, sondern nur deaktiviert: Festgeschriebene Rechnungen verweisen über
    ihre Momentaufnahme auf das Briefpapier, das bei der Festschreibung galt."""

    __tablename__ = "letterheads"
    __table_args__ = (
        CheckConstraint("page_count IN (1, 2)", name="page_count"),
        Index("uq_letterheads_active", "active", unique=True, postgresql_where=text("active")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class RenderedDocument(Base):
    """Archiviertes PDF einer festgeschriebenen Rechnung bzw. eines Stornos. Beim ersten Abruf aus der
    Momentaufnahme erzeugt und danach unverändert ausgeliefert (Trigger: weder änderbar noch löschbar)."""

    __tablename__ = "rendered_documents"
    __table_args__ = (
        CheckConstraint(check_in("kind", RENDERED_KINDS), name="kind"),
        Index("uq_rendered_documents_invoice_kind", "invoice_id", "kind", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    #: invoice = Rechnung, cancellation = Storno
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = created_at()


class EInvoiceDocument(Base):
    """Archivierte E-Rechnung (0.3.8, ADR 0003): das geprüfte XML einer Rechnung über Erlöse bzw. ihres Stornos
    (Gutschrift) samt Prüfbericht des Prüfwerkzeugs der KoSIT. Entsteht beim Festschreiben bzw. Stornieren nur,
    wenn das Prüfwerkzeug die Datei angenommen hat. Unveränderlich (Trigger)."""

    __tablename__ = "einvoice_documents"
    __table_args__ = (
        CheckConstraint(check_in("kind", RENDERED_KINDS), name="kind"),
        CheckConstraint(check_in("format", EINVOICE_FORMATS), name="format"),
        Index("uq_einvoice_documents_invoice_kind", "invoice_id", "kind", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    #: invoice = Rechnung (380), cancellation = Storno als Gutschrift (381)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    xml: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    #: Prüfbericht (XML mit lesbarer HTML-Fassung) und Name des Prüfwerkzeugs
    report: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    validator: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
