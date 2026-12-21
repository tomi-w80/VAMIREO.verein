# Offene Entscheidungen – VAMIREO.verein

Entscheidungen des Auftraggebers, offen und getroffen. Kennungen `OE-…` bleiben dauerhaft. Bitte keine
Bank-PIN, TAN, Passwörter oder echte Mitgliederdaten in Antworten oder Tickets aufnehmen.

| Nr. | Frage | Benötigt für | Vorschlag | Stand |
|---|---|---|---|---|
| OE-01 | Übernahme der Grundausstattung aus VAMIREO.recruiting 0.5.6 statt Neuentwicklung (ADR 0002) | 0.1 | Übernahme, auf einen Verein je Installation vereinfacht | **umgesetzt**, Bestätigung erbeten |
| OE-02 | Navigationsfarbe „dunkles Violett“ `#3a1d5c` (dunkler Modus `#2e1749`), Kontraste in `ARCHITEKTUR.md` §6 | 0.1 | freigeben | **entschieden 21.12.2026:** freigegeben (V-UI-01) |
| OE-03 | Bankanbindung nach ADR 0001: FinTS über python-fints hinter einer Adapter-Schnittstelle, HBCI4Java als Rückfall, kein Hibiscus Server; ausgehende Verbindungen nur zu den bestätigten Banken | 0.4 | freigeben | **entschieden 21.12.2026:** ADR 0001 freigegeben (V-G-04, V-F-03). Verbindungen zu Banken weiterhin erst nach Klärung von OE-04; Echtbanktests nur mit gesonderter Freigabe (V-F-08) |
| OE-04 | Je Bank (Harzer Volksbank eG, Harzsparkasse): Bankleitzahl/BIC (die angenommene BLZ 81093274 gehört laut Bankenliste zur Volksbank Magdeburg eG), FinTS-Adresse, Freischaltung, TAN-Verfahren, Umsatzformat, Lastschrift über FinTS oder nur Datei, Produktregistrierung – Einzelheiten ADR 0001 „Offene Punkte“ | 0.4 (Klärung jetzt beginnen) | zunächst nur lesender Abruf und Lastschrift als Datei | **offen** |
| OE-05 | Anonymisierte bzw. künstliche WISO-Exporte aller benötigten Formate und Bedeutung von ART, AKTIVVON, AKTIVBIS; Kodierung, Datumsformat, Zeilenenden des echten Exports – Liste in `MIGRATION.md` | 0.2 | Beispieldateien mit erfundenen Werten in der Originalstruktur | **offen** – Import und Rückexport sind in 0.2.0 nach der Feldliste des Pflichtenhefts (V-I-02) mit einer künstlichen Datei umgesetzt und getestet. Der Abgleich mit der echten Exportstruktur steht aus; ART wird je Import zugeordnet, AKTIVVON/AKTIVBIS werden gespeichert, aber nicht ausgewertet |
| OE-06 | Beiträge: Tarife, Zahlungsintervalle, Fälligkeiten, unterjährige Ein-/Austritte (voller Zeitraum, zeitanteilig, nächste Periode), individuelle und Familienbeiträge, automatische Freigabe und Versand | 0.3 | Freigabe vor Festschreibung als Standard | **offen** |
| OE-07 | Mitgliederportal: Felder, Satzungsgrundlage, Online-Mandat, Identifizierung, Freigaberollen, Fristen, Domain, Datenschutzhinweise | 0.6 | eigene Subdomain, Freigabemeilenstein vor Umsetzung | **offen** |
| OE-08 | Mitgliedsnummernkreis (Format, Startwert, Übernahme der WISO-Nummern) | 0.2 | WISO-Nummern unverändert übernehmen, neue Nummern fortlaufend danach | **offen** – in 0.2.0 einstellbar umgesetzt (sys → Vereinseinstellungen): Standard manuelle Vergabe, automatische Vergabe mit Präfix, Startwert und Stellenzahl zuschaltbar; Nummern werden nie wiederverwendet |
| OE-09 | Steuerliche Einordnung der Beiträge und Erlöse, Dokumenttypen, Rechnungsnummernkreise, E-Rechnung, Zuwendungsbestätigungen, Aufbewahrung, Abschluss – mit Steuerberatung | 0.3 | Klärung vor 0.3 | **offen** |
| OE-10 | Klassifikation: Kategorienbaum, Kosten-/Erlösarten, Verwendungen, Förderprojekte, Vereinssphären, Kontenmapping | 0.5 | Vorschlagsliste wird mit 0.5 vorgelegt | **offen** |
| OE-11 | Prioritäten der SOLL-Funktionen, Berichtslayout | 0.7 | – | **offen** |
| OE-12 | Getrennte Rechte „Sehen“ und „Ändern“ je Sys-Seite (TA-S02); in der Vorlage nur ein Recht je Seite | 0.3 | einführen und als Verbesserung für die Vorlage vorschlagen | **offen** – in 0.2.0 nicht umgesetzt, weil die Entscheidung aussteht; bis dahin ein Recht je Sys-Seite |
| OE-13 | Versionshistorie: auf der Seite Software-Info (wie in der Vorlage) oder eigener Info-Punkt „Changelog“ (TA-C01) | 0.3 | eigener Punkt, gleiche Quelle `CHANGELOG.md` | **offen** |
| OE-14 | Gemeinsame Anmeldung (OpenID Connect, TA-SSO01–SSO10): Zeitpunkt, abhängig vom VAMIREO-Anmeldedienst | nach Verfügbarkeit | bis dahin LDAP und Windows-Anmeldung | **offen** |
| OE-15 | Rechtssicherer Aufbewahrungs- und Löschprozess (Mitglieder, Belege, Bankdaten) mit Datenschutz und Steuerberatung | 0.5 | Entwurf in `DATENSCHUTZ.md` | **offen** |
| OE-16 | Standardport der Testinstallation 8490 (recruiting nutzt 8480) | 0.1 | 8490 | **umgesetzt**, Bestätigung erbeten |
| OE-17 | Aufbewahrung hochgeladener WISO-Originaldateien nach der Übernahme | 0.2 | löschen, sobald der Import abgestimmt ist, spätestens nach 90 Tagen | **offen** – in 0.2.0 bleibt die Datei geschützt in der Datenbank, bis sie auf der Importseite gelöscht wird; automatische Löschung folgt nach Entscheidung |
| OE-18 | Datensicherung: Zeitplan, Aufbewahrungsdauer, Ablageort der Kopien, Verwahrung des Sicherungsschlüssels | Betrieb | täglich, 30 Tage, Kopie auf getrenntem System, Schlüssel im Tresor des Vereins | **offen** – Skripte in 0.2.0 vorhanden (`INSTALLATION.md` §5.1) |
