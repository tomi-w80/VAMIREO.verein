# Entscheidungsvorlage Phase 0.7 – Prioritäten der SOLL-Funktionen (OE-11)

Stand 28.12.2026 (Z-1 bis Z-4 am 28.12.2026 beantwortet; alle Fragen entschieden). Zu jeder Frage steht ein Vorschlag. Die Pakete A bis H beschreibt `KONZEPT_PHASE_0.7.md` §2.
Detailfragen zu einem Paket folgen, bevor es gebaut wird.

| Nr. | Frage | Vorschlag | Gebraucht für | Status |
|---|---|---|---|---|
| Z-1 | **Erstes SOLL-Paket:** Was soll nach den Auswertungen (A, MUSS) zuerst kommen? | C Zahlungserinnerung und Mahnung – entlastet die Kasse sofort und baut auf offenen Posten, Versand und Briefpapier auf | 0.7.1 | **entschieden** (28.12.2026, Verein): wie vorgeschlagen, Mahnwesen als 0.7.1 |
| Z-2 | **Weitere Pakete:** Welche der Pakete B bis G werden in 0.7 gebraucht? | B Übersicht, D Spenden und Zuwendungsbestätigungen (S-7), E Serienbriefe und Rundmails; F und G nach Bedarf später | 0.7.2 ff. | **entschieden** (28.12.2026, Verein): **alle Pakete B bis G** werden in 0.7 gebraucht (Übersicht, Serienbriefe und Rundmails, Spenden und Zuwendungsbestätigungen, Gruppen/Familien/Ehrungen, Budgets und Export für die Steuerberatung) |
| Z-3 | **Weitere WISO-Formate (H):** Gibt es Beispielexporte für Beitragssätze (E-05) und Konten/Umsätze (E-07)? | Lieferung aus einem Testverein mit erfundenen Werten; sonst entfällt H, Beiträge werden über die Mitgliederliste (CSV) oder von Hand zugeordnet, Kontostände von Hand erfasst | 0.7.x | **entschieden** (28.12.2026, Verein): wie vorgeschlagen, **nicht nötig**: Paket H entfällt; Beiträge über die Mitgliederliste (CSV) oder von Hand, Kontostartbestände von Hand, Umsätze per Kontoauszug-Import. Freigegebene Abweichung von V-I-05 |
| Z-4 | **Berichtslayout (OE-11):** Wie sollen PDF-Auswertungen aussehen? | Schlicht mit Vereinsname, Logo und Erstellungszeitpunkt in der Kopfzeile (wie die Auswertungen aus 0.5.3); das Briefpapier nur für Schreiben an Mitglieder (Rechnungen, Mahnungen, Serienbriefe, Bestätigungen) | 0.7.0 | **entschieden** (28.12.2026, Verein): wie vorgeschlagen, schlicht mit Vereinsname, Logo und Erstellungszeitpunkt; Briefpapier nur für Schreiben an Mitglieder |
