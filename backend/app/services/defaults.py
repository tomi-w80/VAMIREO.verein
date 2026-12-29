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
    # Mahnwesen (0.7.1, C-8): Das Schreiben hängt als PDF an; keine Bankdaten des Mitglieds in der E-Mail.
    (
        "mahnung_versand",
        "Zahlungserinnerung und Mahnung per E-Mail (an Mitglieder)",
        "extern",
        "{{verein}}: {{dokument}} {{mahnnummer}}",
        "Guten Tag {{name}},\n\n"
        "anbei erhalten Sie unsere {{dokument}} {{mahnnummer}} als PDF. Offen sind insgesamt {{summe}}; bitte "
        "zahlen Sie den Betrag bis zum {{frist}}.\n\n"
        "Falls Sie in den letzten Tagen bereits gezahlt haben, betrachten Sie dieses Schreiben bitte als "
        "gegenstandslos.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["mahnnummer"],
    ),
    # Spenden (0.7.3, E-5): nur maschinell erstellte Bestätigungen gehen per E-Mail; das PDF hängt an.
    (
        "zuwendungsbestaetigung_versand",
        "Zuwendungsbestätigung per E-Mail (an Spender und Mitglieder)",
        "extern",
        "{{verein}}: {{dokument}} {{bestaetigungsnummer}}",
        "Guten Tag {{name}},\n\n"
        "herzlichen Dank für Ihre Unterstützung. Anbei erhalten Sie unsere {{dokument}} {{bestaetigungsnummer}} "
        "über {{summe}} als PDF. Bitte bewahren Sie sie für Ihre Steuererklärung auf.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["bestaetigungsnummer"],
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
    # Beitragsänderung (0.6.2, V-P-03, W-9)
    (
        "portal_aenderung_link",
        "Link zur Beitragsänderung (an das Mitglied)",
        "extern",
        "{{verein}}: Ihr Link zur Beitragsänderung",
        "Guten Tag {{name}},\n\n"
        "über das Mitgliederportal wurde für Ihre Mitgliedsnummer {{mitgliedsnummer}} ein Link zur Beitragsänderung "
        "angefordert. Über diesen Link können Sie den Antrag stellen (gültig 30 Minuten, nur einmal nutzbar):\n"
        "{{portallink}}\n\n"
        "Wenn Sie den Link nicht angefordert haben, können Sie diese Nachricht ignorieren; es ändert sich nichts.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["portallink"],
    ),
    (
        "portal_aenderung_eingang",
        "Antrag auf Beitragsänderung eingegangen (an das Mitglied)",
        "extern",
        "{{verein}}: Ihr Antrag auf Beitragsänderung {{referenz}} ist eingegangen",
        "Guten Tag {{name}},\n\n"
        "vielen Dank, Ihr Antrag auf Beitragsänderung ist bei uns eingegangen. Ihre Referenz lautet {{referenz}}. Wir "
        "prüfen den Antrag und melden uns bei Ihnen.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["referenz"],
    ),
    (
        "portal_aenderung_rueckfrage",
        "Rückfrage zur Beitragsänderung (an das Mitglied)",
        "extern",
        "{{verein}}: Rückfrage zu Ihrem Antrag {{referenz}}",
        "Guten Tag {{name}},\n\n"
        "zu Ihrem Antrag auf Beitragsänderung {{referenz}} haben wir eine Rückfrage:\n\n{{nachricht}}\n\n"
        "Bitte antworten Sie über diesen Link (gültig 14 Tage):\n{{portallink}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["nachricht", "portallink"],
    ),
    (
        "portal_aenderung_genehmigt",
        "Beitragsänderung genehmigt (an das Mitglied)",
        "extern",
        "{{verein}}: Ihre Beitragsänderung {{referenz}} wurde genehmigt",
        "Guten Tag {{name}},\n\n"
        "Ihr Antrag auf Beitragsänderung {{referenz}} wurde genehmigt.\n\n"
        "Beitrag: {{beitrag}}\nGültig ab: {{wirksam}}\n\n"
        "Bereits ausgestellte Rechnungen bleiben unverändert.\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["beitrag", "wirksam"],
    ),
    (
        "portal_aenderung_ablehnung",
        "Beitragsänderung abgelehnt (an das Mitglied)",
        "extern",
        "{{verein}}: Ihr Antrag auf Beitragsänderung {{referenz}}",
        "Guten Tag {{name}},\n\n"
        "Ihr Antrag auf Beitragsänderung {{referenz}} wurde leider nicht genehmigt. Ihr bisheriger Beitrag bleibt "
        "bestehen.\n\n{{nachricht}}\n\n"
        "Mit freundlichen Grüßen\n{{verein}}\n",
        ["referenz"],
    ),
    (
        "portal_aenderung_intern",
        "Neuer Antrag auf Beitragsänderung (an das Sammelpostfach des Vereins)",
        "intern",
        "{{verein}}: Neuer Antrag auf Beitragsänderung {{referenz}}",
        "Im Mitgliederportal ist ein neuer Antrag auf Beitragsänderung eingegangen (Referenz {{referenz}}).\n\n"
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
