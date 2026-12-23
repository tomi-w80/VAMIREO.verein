# Entscheidungsvorlage Phase 0.4 – Bank und SEPA

Stand 23.12.2026 (F-1 bis F-8 beantwortet). Diese Fragen werden erst für die Schritte **0.4.2 bis 0.4.4** gebraucht; 0.4.0 und 0.4.1 kommen
ohne sie aus. Zu jeder Frage steht ein Vorschlag. Es genügt, die Nummer und „Vorschlag“ oder Ihre Abweichung zu
nennen. Die Festlegungen der Entwicklung für 0.4.0 stehen als K-1 bis K-8 in `KONZEPT_PHASE_0.4.md` §4.
**Umsetzung:** F-1 bis F-6 und F-8 sind in 0.4.2 so umgesetzt (`KONZEPT_PHASE_0.4.md` §6, Festlegungen K-15 bis K-22
zur Bestätigung). F-7 gilt ab 0.4.2 für die Einzelgutschriften der Lastschrift und wird mit 0.4.3 für alle
Zuordnungsvorschläge umgesetzt.

| Nr. | Frage | Vorschlag | Gebraucht für | Status |
|---|---|---|---|---|
| F-1 | Aufbau der **Mandatsreferenz** | Mitgliedsnummer mit Zusatz, z. B. `10.081-01` (laufende Nummer je Mitglied); bestehende Referenzen aus WISO werden unverändert übernommen | 0.4.2 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, Mitgliedsnummer mit laufender Nummer (`10.081-01`) |
| F-2 | Wie werden bestehende **Mandate aus WISO** übernommen (Referenz, Datum der Unterschrift)? | Import aus dem WISO-Export E-04 (Testverein mit erfundenen Werten zur Entwicklung), sonst Erfassung von Hand | 0.4.2 | **entschieden** (23.12.2026, Verein): **Erfassung von Hand** in der Mitgliedsmaske; kein Import aus WISO, Export E-04 dafür nicht mehr nötig |
| F-3 | Frist der **Vorabinformation** (Pre-Notification) | Die Beitragsrechnung gilt als Vorabinformation; Frist 5 Tage vor Fälligkeit (statt der gesetzlichen Grundregel von 14 Tagen, Vereinbarung in der Satzung bzw. im Mandatstext nötig) | 0.4.2 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, **5 Tage**; die verkürzte Frist muss im Mandatstext bzw. in der Satzung vereinbart sein (Hinweis im Handbuch) |
| F-4 | **Einzugstermin** | Fälligkeitsdatum der Rechnung, frühestens Vorabinformation + Frist; Stapel je Einzugstermin | 0.4.2 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, Einzug am Fälligkeitsdatum, frühestens nach Ablauf der Frist; ein Stapel je Einzugstermin |
| F-5 | **Vier-Augen-Prinzip** für Lastschriftstapel | Immer: wer den Stapel erstellt, gibt ihn nicht frei (ROLLEN_RECHTE Grundsatz 7) | 0.4.2 | **entschieden** (23.12.2026, Verein): **einschaltbar, zunächst aus** (wie B-11); Umsetzungsvorschlag: Schalter in den Abrechnungseinstellungen mit dem Recht `billing.settings` |
| F-6 | Welches **pain.008-Format** nimmt die Banksoftware an? | pain.008.001.08 (aktueller DK-Standard); Ihre Banksoftware bzw. Bank bitte bestätigen | 0.4.2 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, pain.008.001.08 |
| F-7 | Sollen eindeutige **Zuordnungsvorschläge** automatisch übernommen werden? | Nein, nur als Vorschlag mit einem Klick; automatisch erst nach Ihrer Freigabe einer Regel | 0.4.3 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, nur Vorschlag mit einem Klick; Automatik erst nach Freigabe einer Regel |
| F-8 | Rücklastschrift: **Gebühren** dem Mitglied berechnen? | Nein, nur Forderung wieder öffnen; Gebühren später als eigene Rechnung über einen Erlös, wenn gewünscht | 0.4.2 | **entschieden** (23.12.2026, Verein): wie vorgeschlagen, keine Gebühren; Rücklastschrift öffnet nur die Forderung wieder |

Unverändert offen für den echten Bankabruf (0.4.4): **OE-04** – Bankleitzahl der Harzer Volksbank (die angenommene
BLZ 81093274 gehört laut Bankenliste zur Volksbank Magdeburg), FinTS-Adressen, TAN-Verfahren, Produktregistrierung
bei der Deutschen Kreditwirtschaft, sowie Ihre Freigabe für Tests mit echten Konten (V-F-08).
