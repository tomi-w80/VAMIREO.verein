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
