"""Auskunft nach Art. 15 DSGVO als PDF (Phase 0.5.5, OE-15, Festlegungen Q-8 und Q-9).

Das PDF enthält alle in der Anwendung zu einer Person gespeicherten Angaben: Stammdaten, Ansprechpartner,
Zusatzfelder, Funktionen, Gruppen, Haushalt, gesetzliche Vertretung, Ehrungen, Beitragszuordnungen, Bankverbindungen
(IBAN nur maskiert), SEPA-Mandate, Rechnungen mit Zahlungen und Versand, Lastschriften, Anträge aus dem
Mitgliederportal (Aufnahme, Beitragsänderung), die Historie der Mitgliedschaftsangaben und die Herkunft der Daten
(Import).
Danach folgen allgemeine Angaben zu Zwecken, Empfängern, Speicherdauer und Rechten, die der Verein prüft.

Nicht enthalten sind Audit-Protokoll und technische Protokolle; sie dienen der Sicherheit des Systems und werden nach
24 Monaten gelöscht (docs/DATENSCHUTZ.md §4).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.core.time import berlin_today, format_berlin
from app.domain import contributions as cdom
from app.models import (
    AccountTransaction,
    Circular,
    CircularRecipient,
    Contact,
    ContactFunction,
    ContactHonor,
    ContactPerson,
    ContributionChangeRequest,
    ContributionType,
    DirectDebitBatch,
    DirectDebitItem,
    ExternalIdentity,
    Invoice,
    InvoiceDelivery,
    MemberBankAccount,
    MemberContribution,
    MembershipApplication,
    MemberStatusHistory,
    PaymentAllocation,
    SepaMandate,
)
from app.models.portal import APPLICATION_STATUS_LABELS, CHANGE_STATUS_LABELS
from app.services import billing
from app.services import direct_debits as ddsvc
from app.services import finance as fin
from app.services import mandates as mandsvc
from app.services import members as msvc
from app.services import report_pdf as rpdf
from app.services import reports as rp
from app.services.circulars import CHANNEL_LABELS as CIRCULAR_CHANNELS
from app.services.circulars import PREFERENCE_LABELS

CONTACT_FIELDS: tuple[tuple[str, str], ...] = (
    ("number", "Mitglieds- bzw. Kontaktnummer"),
    ("debtor_number", "Debitorennummer"),
    ("salutation", "Anrede"),
    ("title", "Titel"),
    ("first_name", "Vorname"),
    ("last_name", "Name bzw. Organisation"),
    ("name_addition", "Namenszusatz"),
    ("street", "Straße"),
    ("postal_code", "PLZ"),
    ("city", "Ort"),
    ("district", "Ortsteil"),
    ("country", "Land"),
    ("phone1", "Telefon"),
    ("phone2", "Telefon 2"),
    ("mobile", "Mobil"),
    ("fax", "Fax"),
    ("email", "E-Mail"),
    ("website", "Internet"),
    ("birth_date", "Geburtsdatum"),
    ("marital_status", "Familienstand"),
    ("entry_date", "Eintritt"),
    ("exit_date", "Austritt"),
    ("active_from", "Aktiv von"),
    ("active_to", "Aktiv bis"),
    ("einvoice_email", "E-Mail für E-Rechnungen"),
    ("einvoice_buyer_reference", "Käuferreferenz (E-Rechnung)"),
    ("notes", "Notizen"),
    ("credited_entry_date", "Anrechenbares Eintrittsdatum"),
    ("guardian_consent_on", "Zustimmung der gesetzlichen Vertretung am"),
)

HISTORY_LABELS = {
    "is_member": "Mitglied",
    "kind": "Personenart",
    "number": "Nummer",
    "entry_date": "Eintritt",
    "exit_date": "Austritt",
    "active_from": "Aktiv von",
    "active_to": "Aktiv bis",
    "archived": "Archiviert",
    "function": "Funktion",
    "circular_preference": "Rundschreiben",
    "newsletter_consent_on": "Einwilligung in Newsletter",
    "newsletter_consent_source": "Herkunft der Einwilligung",
    "newsletter_withdrawn_on": "Widerruf der Einwilligung",
    "circular": "Rundschreiben erhalten",
    "group": "Gruppe",
    "household": "Haushalt",
    "guardian": "Gesetzliche Vertretung",
    "guardian_consent_on": "Zustimmung der Vertretung",
    "honor": "Ehrung",
    "credited_entry_date": "Anrechenbares Eintrittsdatum",
}

SOURCE_LABELS = {"wiso": "WISO Mein Verein (Import)", "member_list": "Mitgliederliste (CSV-Import)"}
CHANNEL_LABELS = {"email": "E-Mail", "print": "Post (Druck)"}

GENERAL_INFO: tuple[tuple[str, str], ...] = (
    (
        "Zwecke der Verarbeitung",
        "Verwaltung der Mitgliedschaft bzw. der Geschäftsbeziehung, Beitrags- und Rechnungsstellung, "
        "Zahlungsabwicklung einschließlich SEPA-Lastschrift sowie Erfüllung gesetzlicher Aufbewahrungspflichten.",
    ),
    (
        "Empfänger",
        "Kreditinstitute des Vereins bei Lastschriften und Überweisungen; der E-Mail-Dienst des Vereins beim Versand "
        "von Rechnungen; Kassenprüfung und steuerliche Beratung, soweit erforderlich.",
    ),
    (
        "Speicherdauer",
        "Stammdaten bis 3 Jahre nach Ende des Jahres, in dem die Mitgliedschaft bzw. der letzte Vorgang endete; "
        "Bankverbindungen und Mandate bis 14 Monate nach dem letzten Einzug bzw. dem Ende des Mandats; Rechnungen und "
        "Buchungsbelege 8 Jahre nach Ende des Jahres ihrer Erstellung. Gelöscht wird nach Prüfung durch zwei Personen.",
    ),
    (
        "Ihre Rechte",
        "Sie haben das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung der Verarbeitung, "
        "Datenübertragbarkeit und Widerspruch sowie das Recht auf Beschwerde bei einer Datenschutz-Aufsichtsbehörde.",
    ),
)


def get_contact(db: Session, contact_id: uuid.UUID) -> Contact:
    c = db.get(Contact, contact_id)
    if c is None:
        raise not_found()
    return c


def _v(value: object) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return format_berlin(value, with_time=False)
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, bool):
        return "ja" if value else "nein"
    return str(value)


def _relation_sections(db: Session, c: Contact) -> list[rpdf.Section]:
    """Gruppen, Haushalt, gesetzliche Vertretung und Ehrungen (0.7.5)."""
    from app.services import guardians, households, member_groups

    out: list[rpdf.Section] = []
    groups = member_groups.contact_groups(db, c.id)
    if groups:
        rows = [[member_groups.path(db, g.group), _period(g.valid_from, g.valid_to)] for g in groups]
        out.append(rpdf.Section("Gruppen und Abteilungen", table=rpdf.Table(["Gruppe", "Zeitraum"], rows)))
    h = households.of_contact(db, c.id)
    if h is not None:
        rows = [
            [
                households.contact_label(x) if (x := db.get(Contact, m.contact_id)) else "–",
                households.ROLE_LABELS[m.role],
            ]
            for m in households.sorted_members(h)
        ]
        out.append(rpdf.Section(f"Haushalt: {h.name}", table=rpdf.Table(["Person", "Rolle"], rows)))
    own = guardians.guardians_of(db, c.id)
    if own:
        rows = [
            [
                guardians.label(db, g),
                g.relation or "",
                ", ".join(x for x in (g.street, " ".join(y for y in (g.postal_code, g.city) if y), g.email, g.phone)
                          if x),
            ]
            for g in own
        ]  # fmt: skip
        out.append(rpdf.Section("Gesetzliche Vertretung", table=rpdf.Table(["Name", "Beziehung", "Kontakt"], rows)))
    wards = guardians.wards_of(db, c.id)
    if wards:
        rows = [[households.contact_label(w)] for w in wards]
        out.append(rpdf.Section("Gesetzliche Vertretung für", table=rpdf.Table(["Person"], rows)))
    honors = list(
        db.scalars(select(ContactHonor).where(ContactHonor.contact_id == c.id).order_by(ContactHonor.awarded_on))
    )
    if honors:
        rows = [[x.honor_type.name, _v(x.awarded_on), x.note or ""] for x in honors]
        out.append(rpdf.Section("Ehrungen", table=rpdf.Table(["Ehrung", "Verliehen am", "Bemerkung"], rows)))
    return out


def _period(a: date | None, b: date | None) -> str:
    if a is None and b is None:
        return "unbefristet"
    return f"{_v(a) or '…'} – {_v(b) or 'unbefristet'}"


def sections(db: Session, c: Contact, today: date) -> list[rpdf.Section]:
    out: list[rpdf.Section] = []
    m = rp.fmt_money

    base: list[list[str]] = [["Art", "Person" if c.kind == "person" else "Organisation"]]
    base.append(["Status", msvc.STATUS_LABELS.get(msvc.status_of(c, today), "")])
    for attr, label in CONTACT_FIELDS:
        value = getattr(c, attr)
        if attr == "marital_status" and value:
            value = msvc.MARITAL_STATUS_LABELS.get(value, value)
        if (text := _v(value)) != "":
            base.append([label, text])
    if c.archived_at:
        base.append(["Archiviert am", _v(c.archived_at)])
    if c.anonymized_at:
        base.append(["Anonymisiert am", _v(c.anonymized_at)])
    out.append(rpdf.Section("Stammdaten", table=rpdf.Table(["Angabe", "Wert"], base, widths=("35%", "65%"))))

    persons = list(
        db.scalars(select(ContactPerson).where(ContactPerson.contact_id == c.id).order_by(ContactPerson.position))
    )
    if persons:
        rows = [
            [
                " ".join(x for x in (p.salutation, p.title, p.first_name, p.last_name) if x),
                p.function or "",
                ", ".join(x for x in (p.phone1, p.phone2, p.mobile, p.email) if x),
            ]
            for p in persons
        ]
        out.append(rpdf.Section("Ansprechpartner", table=rpdf.Table(["Name", "Funktion", "Kontakt"], rows)))

    if c.custom_values:
        defs = msvc.custom_defs(db)
        rows = [
            [defs[int(k)].label if k.isdigit() and int(k) in defs else f"Zusatzfeld {k}", str(v)]
            for k, v in sorted(c.custom_values.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 99)
            if v not in (None, "")
        ]
        if rows:
            out.append(rpdf.Section("Zusatzfelder", table=rpdf.Table(["Feld", "Wert"], rows, widths=("35%", "65%"))))

    functions = list(
        db.scalars(
            select(ContactFunction).where(ContactFunction.contact_id == c.id).order_by(ContactFunction.valid_from)
        )
    )
    if functions:
        rows = [[f.function.name, _period(f.valid_from, f.valid_to)] for f in functions]
        out.append(rpdf.Section("Funktionen im Verein", table=rpdf.Table(["Funktion", "Zeitraum"], rows)))
    out.extend(_relation_sections(db, c))

    contribs = list(
        db.execute(
            select(MemberContribution, ContributionType)
            .join(ContributionType, ContributionType.id == MemberContribution.contribution_type_id)
            .where(or_(MemberContribution.contact_id == c.id, MemberContribution.payer_contact_id == c.id))
            .order_by(MemberContribution.valid_from)
        ).tuples()
    )
    if contribs:
        rows = []
        for mc, ct in contribs:
            role = "zahlt für ein anderes Mitglied" if mc.contact_id != c.id else ""
            rows.append(
                [
                    ct.name,
                    cdom.INTERVAL_LABELS.get(mc.interval, mc.interval),
                    m(mc.additional_amount) if mc.additional_amount else "",
                    _period(mc.valid_from, mc.valid_to),
                    role or (mc.note or ""),
                ]
            )
        out.append(
            rpdf.Section(
                "Beiträge und Spenden",
                table=rpdf.Table(
                    ["Beitrag/Spende", "Intervall", "zzgl. Betrag", "Zeitraum", "Hinweis"], rows, align="lllll"
                ),  # fmt: skip
            )
        )

    accounts = list(db.scalars(select(MemberBankAccount).where(MemberBankAccount.contact_id == c.id)))
    if accounts:
        rows = [
            [
                a.iban_masked or "gelöscht",
                a.bic or "",
                a.account_holder or "",
                a.bank_name or "",
                _period(a.valid_from, a.valid_to),
            ]
            for a in accounts
        ]
        out.append(
            rpdf.Section(
                "Bankverbindungen",
                table=rpdf.Table(["IBAN (maskiert)", "BIC", "Kontoinhaber", "Bank", "Gültig"], rows),
                notes=["Die IBAN ist verschlüsselt gespeichert und hier nur teilweise wiedergegeben."],
            )
        )

    mandates = list(db.scalars(select(SepaMandate).where(SepaMandate.contact_id == c.id)))
    if mandates:
        rows = [
            [
                md.reference,
                "wiederkehrend" if md.mandate_type == "recurring" else "einmalig",
                _v(md.signed_on),
                mandsvc.STATUS_LABELS.get(mandsvc.status(md, today), ""),
                _v(md.last_used_on),
                _v(md.revoked_on),
            ]
            for md in mandates
        ]
        out.append(
            rpdf.Section(
                "SEPA-Lastschriftmandate",
                table=rpdf.Table(["Referenz", "Art", "Unterschrieben", "Status", "Letzter Einzug", "Widerruf"], rows),
            )
        )

    invoices = list(
        db.scalars(
            select(Invoice)
            .where(or_(Invoice.contact_id == c.id, Invoice.recipient_contact_id == c.id), Invoice.status != "discarded")
            .order_by(Invoice.invoice_date, Invoice.number)
        )
    )
    if invoices:
        sums = fin.receivable_sums(db, [i.id for i in invoices if i.status == "finalized"])
        rows = []
        for inv in invoices:
            open_text = ""
            if inv.id in sums:
                open_text = m(sums[inv.id].open_amount(inv.total))
            rows.append(
                [
                    inv.number or "(Entwurf)",
                    _v(inv.invoice_date),
                    _period(inv.period_start, inv.period_end),
                    billing.STATUS_LABELS.get(inv.status, inv.status),
                    m(inv.total),
                    open_text,
                ]
            )
        out.append(
            rpdf.Section(
                "Rechnungen",
                table=rpdf.Table(["Nummer", "Datum", "Zeitraum", "Status", "Betrag", "Offen"], rows, align="llllrr"),
            )
        )
        ids = [i.id for i in invoices]
        numbers = {i.id: i.number or "(Entwurf)" for i in invoices}
        pays = list(
            db.execute(
                select(PaymentAllocation, AccountTransaction)
                .join(AccountTransaction, AccountTransaction.id == PaymentAllocation.transaction_id)
                .where(PaymentAllocation.invoice_id.in_(ids), PaymentAllocation.released_at.is_(None))
                .order_by(AccountTransaction.booking_date)
            ).tuples()
        )
        if pays:
            rows = [[_v(t.booking_date), numbers[a.invoice_id], m(a.amount)] for a, t in pays]
            out.append(
                rpdf.Section("Zahlungen", table=rpdf.Table(["Buchungstag", "Rechnung", "Betrag"], rows, align="llr"))
            )
        deliveries = list(
            db.scalars(
                select(InvoiceDelivery)
                .where(InvoiceDelivery.invoice_id.in_(ids))
                .order_by(InvoiceDelivery.requested_at)
            )
        )
        if deliveries:
            rows = [
                [
                    numbers[d.invoice_id],
                    CHANNEL_LABELS.get(d.channel, d.channel),
                    d.to_address or "",
                    _v(d.requested_at),
                ]
                for d in deliveries
            ]
            out.append(
                rpdf.Section("Versand von Rechnungen", table=rpdf.Table(["Rechnung", "Weg", "Adresse", "Datum"], rows))
            )
        debits = list(
            db.execute(
                select(DirectDebitItem, DirectDebitBatch)
                .join(DirectDebitBatch, DirectDebitBatch.id == DirectDebitItem.batch_id)
                .where(DirectDebitItem.invoice_id.in_(ids))
                .order_by(DirectDebitBatch.collection_date)
            ).tuples()
        )
        if debits:
            rows = [
                [
                    _v(b.collection_date),
                    numbers[i.invoice_id],
                    m(i.amount),
                    ddsvc.ITEM_STATUS_LABELS.get(i.status, i.status),
                ]
                for i, b in debits
            ]
            out.append(
                rpdf.Section(
                    "Lastschriften",
                    table=rpdf.Table(["Einzugstag", "Rechnung", "Betrag", "Status"], rows, align="llrl"),
                )
            )

    portal_rows = [
        (a.created_at, [_v(a.created_at), "Aufnahmeantrag", a.reference, APPLICATION_STATUS_LABELS[a.status]])
        for a in db.scalars(select(MembershipApplication).where(MembershipApplication.contact_id == c.id))
    ]
    for r in db.scalars(select(ContributionChangeRequest).where(ContributionChangeRequest.contact_id == c.id)):
        t = db.get(ContributionType, r.contribution_type_id)
        what = f"Beitragsänderung: {t.name if t else '–'}"
        if r.additional_amount:
            what += f" zuzüglich {m(r.additional_amount)}"
        what += f" ab {_v(r.effective_from or r.desired_from)}"
        portal_rows.append((r.created_at, [_v(r.created_at), what, r.reference, CHANGE_STATUS_LABELS[r.status]]))
    if portal_rows:
        out.append(
            rpdf.Section(
                "Anträge aus dem Mitgliederportal",
                table=rpdf.Table(
                    ["Datum", "Antrag", "Referenz", "Status"],
                    [row for _, row in sorted(portal_rows, key=lambda r: r[0])],
                ),
            )
        )

    comm = [["Rundschreiben", PREFERENCE_LABELS.get(c.circular_preference, c.circular_preference)]]
    if c.newsletter_consent_on:
        comm.append(
            ["Einwilligung in Newsletter", f"{_v(c.newsletter_consent_on)} ({c.newsletter_consent_source or '–'})"]
        )
    if c.newsletter_withdrawn_on:
        comm.append(["Widerruf der Einwilligung", _v(c.newsletter_withdrawn_on)])
    circ_rows = [
        [_v(circ.sent_at), circ.number or "", circ.subject, CIRCULAR_CHANNELS[r.channel], r.to_address or ""]
        for r, circ in db.execute(
            select(CircularRecipient, Circular)
            .join(Circular, Circular.id == CircularRecipient.circular_id)
            .where(CircularRecipient.contact_id == c.id)
            .order_by(Circular.sent_at)
        ).tuples()
    ]
    out.append(
        rpdf.Section(
            "Rundschreiben",
            table=rpdf.Table(["Angabe", "Wert"], comm, widths=("35%", "65%")),
        )
    )
    if circ_rows:
        out.append(
            rpdf.Section(
                "Erhaltene Rundschreiben",
                table=rpdf.Table(["Versand", "Nummer", "Betreff", "Weg", "Adresse"], circ_rows),
            )
        )

    history = list(
        db.scalars(
            select(MemberStatusHistory)
            .where(MemberStatusHistory.contact_id == c.id)
            .order_by(MemberStatusHistory.changed_at)
        )
    )
    if history:
        rows = [
            [
                _v(h.changed_at),
                HISTORY_LABELS.get(h.field, h.field),
                h.old_value or "",
                h.new_value or "",
                h.reason or "",
            ]
            for h in history
        ]
        out.append(
            rpdf.Section(
                "Historie der Mitgliedschaftsangaben",
                table=rpdf.Table(["Datum", "Angabe", "Vorher", "Nachher", "Grund"], rows),
            )
        )

    sources = list(db.scalars(select(ExternalIdentity).where(ExternalIdentity.contact_id == c.id)))
    origin = [f"Angelegt am {_v(c.created_at)}."]
    origin += [f"Übernommen aus: {SOURCE_LABELS.get(s.source, s.source)} am {_v(s.created_at)}." for s in sources]
    out.append(rpdf.Section("Herkunft der Daten", paragraphs=origin))

    for heading, text in GENERAL_INFO:
        out.append(rpdf.Section(heading, paragraphs=[text]))
    return out


def pdf(db: Session, contact: Contact, org_name: str, today: date | None = None) -> bytes:
    today = today or berlin_today()
    label = ", ".join(p for p in (contact.last_name, contact.first_name) if p)
    if contact.number:
        label += f" (Nr. {contact.number})"
    return rpdf.render(
        org_name=org_name,
        title="Auskunft nach Art. 15 DSGVO",
        subtitle_lines=[f"Betroffene Person: {label}", f"Stand: {today.strftime('%d.%m.%Y')}"],
        created=rp.created_label(),
        sections=sections(db, contact, today),
    )
