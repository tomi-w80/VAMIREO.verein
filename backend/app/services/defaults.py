"""Standarddaten, die nach jeder Migration ergänzt werden, falls sie fehlen (nie überschrieben)."""

from sqlalchemy import Connection, text

from app.core.ids import uuid7

# Vorlagen der Grundausstattung. Fachliche Vorlagen (Beitragsrechnung, Mandatsvorabinformation,
# Portal-Bestätigungen) folgen mit ihren Phasen.
TEMPLATES = (
    (
        "benachrichtigung",
        "Benachrichtigung per E-Mail (intern)",
        "intern",
        "{{verein}}: {{betreff}}",
        "Guten Tag {{vorname}} {{nachname}},\n\n"
        "{{hinweis}}\n\n"
        "Nach der Anmeldung finden Sie den Vorgang unter:\n{{link}}\n\n"
        "Diese Nachricht wurde automatisch von VAMIREO.verein erzeugt.\n",
        ["hinweis"],
    ),
    # Rechnungsversand (0.3.4, B-13): Das PDF hängt an; der Text ist unter sys → E-Mail-Vorlagen änderbar.
    (
        "rechnung_versand",
        "Rechnung per E-Mail (an Mitglieder)",
        "extern",
        "{{verein}}: {{dokument}} {{rechnungsnummer}}",
        "Guten Tag {{name}},\n\n"
        "anbei erhalten Sie die {{dokument}} {{rechnungsnummer}} über {{betrag}} als PDF.\n\n"
        "{{zahlungshinweis}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["rechnungsnummer"],
    ),
    (
        "storno_versand",
        "Storno per E-Mail (an Mitglieder)",
        "extern",
        "{{verein}}: Storno {{stornonummer}} zur {{dokument}} {{rechnungsnummer}}",
        "Guten Tag {{name}},\n\n"
        "die {{dokument}} {{rechnungsnummer}} wurde storniert. Anbei erhalten Sie das Storno {{stornonummer}} "
        "als PDF.\n\n"
        "Bitte zahlen Sie den Betrag der stornierten Rechnung nicht. Falls Sie bereits gezahlt haben, wenden Sie "
        "sich bitte an uns.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["rechnungsnummer", "stornonummer"],
    ),
    # Mitgliederportal, Aufnahmeantrag (0.6.1, W-16): keine Bankdaten in E-Mails (W-5).
    (
        "portal_antrag_bestaetigen",
        "Aufnahmeantrag bestätigen (an Antragsteller)",
        "extern",
        "{{verein}}: Bitte bestätigen Sie Ihren Aufnahmeantrag",
        "Guten Tag {{name}},\n\n"
        "über das Mitgliederportal wurde ein Aufnahmeantrag mit Ihrer E-Mail-Adresse gestellt (Referenz {{referenz}}). "
        "Bitte bestätigen Sie den Antrag innerhalb von 24 Stunden über diesen Link:\n{{portallink}}\n\n"
        "Ohne Bestätigung bearbeiten wir den Antrag nicht; er wird nach 7 Tagen gelöscht. Wenn Sie keinen Antrag "
        "gestellt haben, können Sie diese Nachricht ignorieren.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["portallink"],
    ),
    (
        "portal_antrag_zustimmung",
        "Aufnahmeantrag Minderjähriger bestätigen (an gesetzliche Vertretung)",
        "extern",
        "{{verein}}: Bitte stimmen Sie dem Aufnahmeantrag zu",
        "Guten Tag {{name}},\n\n"
        "über das Mitgliederportal wurde ein Aufnahmeantrag für {{antragsteller}} gestellt (Referenz {{referenz}}). "
        "Sie sind darin als gesetzliche Vertretung genannt. Mit der Bestätigung über diesen Link stimmen Sie dem "
        "Antrag zu (gültig 24 Stunden):\n{{portallink}}\n\n"
        "Ohne Bestätigung bearbeiten wir den Antrag nicht; er wird nach 7 Tagen gelöscht. Wenn Sie von diesem Antrag "
        "nichts wissen, können Sie diese Nachricht ignorieren.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["portallink"],
    ),
    (
        "portal_antrag_eingang",
        "Aufnahmeantrag eingegangen (an Antragsteller)",
        "extern",
        "{{verein}}: Ihr Aufnahmeantrag {{referenz}} ist eingegangen",
        "Guten Tag {{name}},\n\n"
        "vielen Dank, Ihr Aufnahmeantrag ist bei uns eingegangen. Ihre Referenz lautet {{referenz}}. Wir prüfen den "
        "Antrag und melden uns bei Ihnen.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["referenz"],
    ),
    (
        "portal_antrag_rueckfrage",
        "Rückfrage zum Aufnahmeantrag (an Antragsteller)",
        "extern",
        "{{verein}}: Rückfrage zu Ihrem Aufnahmeantrag {{referenz}}",
        "Guten Tag {{name}},\n\n"
        "zu Ihrem Aufnahmeantrag {{referenz}} haben wir eine Rückfrage:\n\n{{nachricht}}\n\n"
        "Bitte antworten Sie über diesen Link (gültig 14 Tage):\n{{portallink}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["nachricht", "portallink"],
    ),
    (
        "portal_antrag_annahme",
        "Aufnahmeantrag angenommen (an neues Mitglied)",
        "extern",
        "{{verein}}: Willkommen – Ihr Aufnahmeantrag {{referenz}} wurde angenommen",
        "Guten Tag {{name}},\n\n"
        "wir freuen uns, Sie als Mitglied begrüßen zu dürfen. Ihr Aufnahmeantrag {{referenz}} wurde angenommen.\n\n"
        "Mitgliedsnummer: {{mitgliedsnummer}}\nEintritt: {{eintritt}}\n\n"
        "{{mandatshinweis}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["mitgliedsnummer", "eintritt"],
    ),
    (
        "portal_antrag_ablehnung",
        "Aufnahmeantrag abgelehnt (an Antragsteller)",
        "extern",
        "{{verein}}: Ihr Aufnahmeantrag {{referenz}}",
        "Guten Tag {{name}},\n\n"
        "Ihr Aufnahmeantrag {{referenz}} wurde leider nicht angenommen.\n\n{{nachricht}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["referenz"],
    ),
    (
        "portal_antrag_intern",
        "Neuer Aufnahmeantrag (an das Sammelpostfach des Vereins)",
        "intern",
        "{{verein}}: Neuer Aufnahmeantrag {{referenz}}",
        "Im Mitgliederportal ist ein neuer Aufnahmeantrag eingegangen (Referenz {{referenz}}).\n\n"
        "Nach der Anmeldung finden Sie ihn unter:\n{{link}}\n\n"
        "Diese Nachricht enthält bewusst keine Angaben aus dem Antrag.\n",
        ["referenz", "link"],
    ),
)


def ensure_defaults(conn: Connection) -> None:
    for key, name, audience, subject, body, required in TEMPLATES:
        conn.execute(
            text(
                "INSERT INTO email_templates (id, key, name, audience, subject, body_text, required_placeholders, "
                "version) VALUES (:i, :k, :n, :a, :s, :b, :r, 1) ON CONFLICT (key) DO NOTHING"
            ),
            {"i": uuid7(), "k": key, "n": name, "a": audience, "s": subject, "b": body, "r": required},
        )
    conn.execute(
        text(
            "INSERT INTO smtp_config (id, enabled, host, port, security, from_address, from_name, "
            "ca_certificates_pem, timeout_seconds, max_attempts, version) "
            "VALUES (1, false, '', 587, 'starttls', '', '', '', 20, 6, 1) ON CONFLICT (id) DO NOTHING"
        )
    )
