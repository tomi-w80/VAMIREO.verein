# Entwicklungsplan – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Dokumentstatus | fortgeschrieben mit jeder Phase |
| Stand | 21.12.2026 |
| Aktueller Projektstatus | **Phase 0.9 – Testmigration und Abschluss bis 1.0: Version 0.9.4 umgesetzt** (Phase 0.5: 0.5.0: Klassifikation und Buchungen mit Teilpositionen; 0.5.1: Vorbelegung aus Rechnungen, Festschreiben mit Belegnummer je Konto und Geschäftsjahr, Korrektur mit Verlauf, Periodenabschluss mit Sperre und begründetem Wiederöffnen; Festlegungen L-1 bis L-9 bestätigt, OE-25; 0.5.2: Belege mit Virenprüfung und verschlüsselter Ablage, Belegeingang, Kontoauszug als PDF, Belegstatus; Festlegungen M-1 bis M-9 bestätigt, OE-26). Löschkonzept entschieden (OE-15). 0.5.3: Auswertungen bis zur Teilposition, Jahresübersicht, fehlende Belege, interne Umsatzübersicht („kein Bank-Original“), Kassenbericht und Export für die Kassenprüfung als PDF und CSV; neues Recht `accounting.export`, Rolle „Kassenprüfung“; Festlegungen N-1 bis N-8 bestätigt (OE-27). 0.5.4: Förderprojekte mit Förderangaben, förderfähigen Kosten als Prüfhilfe, Übersicht mit fehlenden Nachweisen und Nachweispaket (ZIP mit Originalen und Manifest, SHA-256), geschwärzte Kopien und Projektunterlagen; Festlegungen O-1 bis O-10 bestätigt (OE-28). 0.5.5: Löschliste nach dem Löschkonzept für Personen und Bankdaten mit Vier-Augen-Freigabe und Zurückstellen, Anonymisierung, Auskunft nach Art. 15 DSGVO als PDF; neue Rechte `privacy.deletions` und `privacy.disclosure` ohne Standardrolle; Festlegungen Q-1 bis Q-10 bestätigt (OE-29). 0.5.6 (Löschung von Belegen und Rechnungen nach 8 Jahren, frühestens fällig 2035) zurückgestellt. Phase 0.6 (Mitgliederportal) vorbereitet: Konzept und Entscheidungsvorlage, W-1 bis W-16 entschieden (OE-07); Portal-Detaildefinition am 27.12.2026 freigegeben (V-P-04). **Phase 0.6 – Mitgliederportal: Version 0.6.0 umgesetzt** (Grundgerüst unter `/portal/`: Schalter, voreingestellt aus; Rechtstexte in Fassungen; Impressum aus sys → Organisation; Voraussetzungen zum Einschalten; Missbrauchsschutz und E-Mail-Bestätigung als getestete Bausteine; neue Sys-Rechte `system.portal.read` und `system.portal.manage`; Festlegungen T-1 bis T-8 bestätigt, OE-30). **Version 0.6.1 umgesetzt:** Aufnahmeantrag im Portal mit Bestätigung per E-Mail-Link, Nachweis-Upload und gesetzlicher Vertretung; Pooleinträge „Im Portal anbieten“; Bearbeitung unter Mitglieder → Aufnahmeanträge mit Rückfrage, Annahme (Mitglied, Beitrag, Bankverbindung ohne Mandat) und Ablehnung; neues Recht `portal.applications` (Rolle „Mitgliederverwaltung“ bei Neuinstallation); Festlegungen U-1 bis U-12 bestätigt (OE-31). **Version 0.6.2 umgesetzt:** Beitragsänderung im Portal mit Einmallink an die hinterlegte E-Mail-Adresse, frühestens zum nächsten Abrechnungszeitraum; Bearbeitung unter Mitglieder → Beitragsänderungen mit Genehmigung als „Ändern ab“; abgelehnte und zurückgezogene Anträge nach 6 Monaten in der Löschliste; Festlegungen V-1 bis V-12 bestätigt (OE-32). **Version 0.6.3 umgesetzt:** Abnahmetest AT-12 bestanden, Sicherheitsprüfung in der Testumgebung ohne Fehler (Proxy-Grenze, ZAP-Basisscan, aktiver Scan der öffentlichen Schnittstelle), Steuerzeichen in Portal-Eingaben abgelehnt, einheitliche Sicherheits-Header, Anzeige der erkannten Besucheradresse, Betriebsanleitung mit Checkliste zum Einschalten; Festlegungen X-1 bis X-7 bestätigt (OE-33); zweiter Faktor je Konto einstellbar (OE-34). **Version 0.6.4 umgesetzt:** Die Administration kann den zweiten Faktor je Konto verlangen; Festlegungen Y-1 bis Y-7 bestätigt (OE-35). **Phase 0.7 vorbereitet** (`KONZEPT_PHASE_0.7.md`, Prioritäten entschieden, OE-11): 0.7.0 Auswertungen, 0.7.1 Mahnwesen, danach Übersicht, Spenden, Serienbriefe, Gruppen/Familien, Budgets; weitere WISO-Formate entfallen. **Phase 0.7 – Version 0.7.0 umgesetzt:** Mitgliederstatistik, Beitrags-Soll/Ist, Vorjahresvergleich, Excel-Export (XLSX) für alle Auswertungen, Vereinslogo im PDF-Kopf; Festlegungen AA-1 bis AA-8 bestätigt (OE-36). **Version 0.7.1 umgesetzt:** Mahnwesen mit Zahlungserinnerung, 1. und 2. Mahnung, Vorschlagsliste, Freigabe, Nummernkreis MA, Versand per E-Mail oder Druckliste, Stundung je Rechnung (C-1 bis C-8); Festlegungen DD-1 bis DD-8 bestätigt (OE-37). **Version 0.7.2 umgesetzt:** Übersicht mit Kennzahlen je Recht und Sprung in die gefilterte Liste (V-UI-03), Filter „Austritt ab/bis“ in der Mitgliederliste; Festlegungen DB-1 bis DB-8 bestätigt (OE-38). **Version 0.7.3 umgesetzt:** Spenden und Zuwendungsbestätigungen (V-S-01) – Zuwendungen aus bezahlten Spendenrechnungen und Spenden von Hand, Einzel- und Sammelbestätigung nach amtlichem Muster, Nummernkreis ZB, Freigabe nur mit gültigem Bescheid, Versand mit Unterschrift über die Druckliste oder maschinell per E-Mail; neue Rechte `donations.manage` und `donations.confirm` (Entscheidungen E-1 bis E-8; Festlegungen FF-1 bis FF-10 bestätigt, OE-39; Prüfung des Wortlauts durch die Steuerberatung vor dem Produktivbetrieb). **Version 0.7.4 umgesetzt:** Rundschreiben und Listen (V-M-05) – Adress-, Geburtstags- und Unterschriftenliste, Etiketten; Vereinsmitteilungen und Newsletter mit Einwilligung, Versand per E-Mail, sonst Serienbrief; Verteiler; Weg und Einwilligung am Kontakt; neues Recht `members.communicate` (Entscheidungen G-1 bis G-8; Festlegungen HH-1 bis HH-10 bestätigt, OE-40; Abmeldelink für Newsletter über das Portal vorgemerkt). **Version 0.7.5 umgesetzt:** Gruppen und Abteilungen mit Über-Gruppe, Haushalte mit Rollen und einem Brief je Haushalt, gesetzliche Vertretung mit Zustimmungsdatum und Hinweis für Minderjährige, Ehrungen, anrechenbares Eintrittsdatum und Jubiläumsliste (V-M-04, Entscheidungen I-1 bis I-8; Festlegungen JJ-1 bis JJ-10 bestätigt, OE-41); keine neuen Rechte. **0.7.6 umgesetzt:** Budgets je Geschäftsjahr mit Plan-Ist, Warnschwelle, Hinweis beim Zuordnen und Kachel; Kontonummern und Export für die Steuerberatung (CSV/Excel, kein DATEV) (V-A-03, Entscheidungen BU-1 bis BU-8; Festlegungen KK-1 bis KK-8 zur Bestätigung, OE-42); keine neuen Rechte. Phase 0.7 ist damit inhaltlich umgesetzt. Festlegungen KK-1 bis KK-8 vom Verein bestätigt. **Phase 0.9 vorbereitet** (`KONZEPT_PHASE_0.9.md`, Zuschnitt Q-A bis Q-H am 29.12.2026 entschieden, OE-43). **0.9.0 umgesetzt:** Finanzen → Datenübernahme mit eigenem Stichtag, Abstimmungsprotokoll (Werte der Anwendung neben den WISO-Werten, Begründungspflicht, Vorlage, zwei Bestätigungen, unveränderliches PDF) und Ablauf des Umstiegs in `MIGRATION.md` §4 (V-I-06, Entscheidungen M-1 bis M-8, OE-44); neues Recht `migration.reconcile` (bei Neuinstallation in „Finanzen“); Restore-Test AT-14 in der CI. 0.9.1: FinTS-Abruf nur lesend (Saldo, Umsätze CAMT/MT940 ohne Vormerkposten, TAN, photoTAN, App-Freigabe), sys → Bankanbindung mit Positivliste, Produkt-ID und Banken, Kontostand laut Bank mit Abweichung; nur gegen nachgebildete Bank getestet, mit keiner echten Bank abgenommen (FT-1 bis FT-8, OE-45). Mitgliederbereich im Portal als Konzept für 1.1 vorgemerkt (OE-48). **0.9.2 umgesetzt:** Benachrichtigungen per E-Mail je Art (Voreinstellung aus) mit drei neuen Hinweisen (Mahnvorschläge, fällige Löschliste, Entwurf zur Freigabe), Mitgliederliste als PDF, „?“-Verweise ins Handbuch auf jeder Seite (NB-1 bis NB-4, OE-49). **0.9.3 umgesetzt:** Buchhaltungsunterlagen in der Löschliste je Kalenderjahr nach 8 bzw. 10 Jahren mit Vier-Augen-Freigabe, Förderprojekte mit „Aufbewahren bis“ ausgenommen, Jahresabschlüsse dauerhaft (LB-1 bis LB-4, OE-50; Festlegungen RR-1 bis RR-6 bestätigt, OE-51). **0.9.4 umgesetzt:** Übungsinstallation mit Übungsmodus und erfundenen Daten, Kurzanleitungen je Rolle mit Bildschirmfotos, Abnahmeprotokoll `ABNAHME_1.0.md` und Gerätetest-Checkliste `GERAETETEST.md`, Anforderungsmatrix bereinigt (AB-1 bis AB-4, OE-52; Festlegungen ÜB-1 bis ÜB-6 zur Bestätigung, OE-53). Nächster Schritt: Entscheidung des Vereins zu den Lücken L1 bis L9 (`ABNAHME_1.0.md` §3.2), danach ggf. 0.9.5; beim Verein: Testmigration und Abnahme AT-15 mit eigenen Daten, Klärung OE-04 und Produktregistrierung, danach Echttest AT-05 je Bank nur mit Freigabe; Freigabe und Einschalten des Portals durch den Verein. Das Portal ist nicht veröffentlicht. Phase 0.4 bis auf den echten Bankabruf (FinTS, OE-04) abgeschlossen. Die Anwendung ist **nicht produktionsbereit**. |

## 1. Vorgehen

- Phasen nach Pflichtenheft §14. Jede Phase endet mit:
  1. Ausführung aller automatisierten Tests (Backend, Oberfläche, Browser-Tests mit axe),
  2. Aktualisierung von `TESTREPORT.md` und `ANFORDERUNGSMATRIX.md`,
  3. Eintrag in `CHANGELOG.md`, Handbücher im selben Commit,
  4. Bericht an den Auftraggeber: Zusammenfassung, geänderte Dateien, Testergebnisse, offene Entscheidungen, nächste Schritte.
- Arbeit auf einem Arbeitszweig; Übernahme nach `main` per Pull Request mit grüner CI, Tag `vX.Y.Z` (TA-V03, TA-V04).
- Funktionen erscheinen erst in Navigation und Rechtekatalog, wenn sie vollständig mit Tests umgesetzt sind (V-G-03, TA-G09).
- Nur fiktive Testdaten. AD, E-Mail und Bank werden in automatisierten Tests nur simuliert und so gekennzeichnet.
- **Bank-Spike früh** (Pflichtenheft §14): Die Bankanbindung wird in Phase 0.4 umgesetzt; die Entscheidung (ADR 0001) und die Klärung mit den Banken (OE-04) laufen bereits ab Phase 0.1 parallel, damit die Produktregistrierung nicht zum Engpass wird.

## 2. Phasen

```mermaid
flowchart LR
  P1[0.1<br/>Grundausstattung<br/>Planung] --> P2[0.2<br/>Mitglieder<br/>WISO-Import]
  P2 --> P3[0.3<br/>Beiträge<br/>Rechnungen]
  P3 --> P4[0.4<br/>Banken, SEPA<br/>offene Posten]
  P4 --> P5[0.5<br/>Buchungen, Belege<br/>Auswertungen]
  P5 --> P6[0.6<br/>Portal]
  P6 --> P7[0.7<br/>weitere Formate<br/>SOLL-Funktionen]
  P7 --> P9[0.9<br/>Testmigration<br/>Parallelbetrieb]
  P9 --> R[1.0<br/>Freigabe]
```

| Version | Inhalt | Voraussetzungen (Entscheidungen) | Gate |
|---|---|---|---|
| **0.1.x** | Grundausstattung, Vereinsstammdaten, ADR Banking, Datenmodell, Rollen, WISO-Formatmodul, Planungsunterlagen, Exportanforderung an den Auftraggeber | – | **erreicht mit 0.1.0** (Navigationsfarbe und ADR 0001 freigegeben am 21.12.2026) |
| **0.2.x** | Mitglieder und Kontakte, Ansprechpartner, Zusatzfelder (INDIVIDUELL1–20), Statusgeschichte, Mitgliederliste, Importassistent „WISO – Mitgliederstammdaten“ mit Vorschau, Mapping, Probelauf, Dublettenprüfung (Quelle + DBINDEX), Rückexport; fachliche Rechte Mitglieder; getrennte Sys-Rechte Sehen/Ändern; Skripte Installation/Update/Backup/Restore | OE-05 (Exportbeispiele, Semantik ART/AKTIVVON/AKTIVBIS), OE-08 (Nummernkreis), OE-12 | **0.2.0 umgesetzt** außer getrennten Sys-Rechten (OE-12), PDF-Liste, Gruppen/Funktionen, Anonymisierung; AT-01 mit künstlicher Datei bestanden, mit echter Struktur offen (OE-05) |
| **0.3.x** | Beitragstarife mit Versionen, Zuordnungen, Textbausteine, Abrechnungslauf mit Vorschau und Freigabe, Rechnungen (PDF), XRechnung/ZUGFeRD, Versand über Outbox. Zuschnitt: 0.3.0 Tarife/Zuordnungen/Textbausteine, 0.3.1 Abrechnungslauf, 0.3.2 Geschäftsjahr und anteilige Berechnung, 0.3.3 Festschreibung/PDF/Storno/Versand, 0.3.4 E-Rechnung (`KONZEPT_PHASE_0.3.md`) | OE-06, OE-09, OE-13 – Fragen B-1 bis B-15, S-1 bis S-7, C-1 bis C-3 in `ENTSCHEIDUNGSVORLAGE_0.3.md`; ADR 0003 | AT-02, AT-03, AT-04 |
| **0.4.x** | Vereinskonten, Kasse, Dateiimport CAMT/MT940/CSV, Bankadapter (Simulation, danach FinTS), TAN-Workflow, SEPA-Mandate, Lastschriftstapel pain.008, offene Posten, Zahlungsausgleich | OE-04 (Bankdaten, Produktregistrierung); ADR 0001 freigegeben | AT-05 (Simulation), AT-06 |
| **0.5.x** | Klassifikation (Kategorie → Kosten-/Erlösart → Verwendung), Buchungssplits, Belege mit Virenprüfung, Kontoauszüge, interne Umsatzübersicht, Förderprojekte und Nachweispakete, Auswertungen, Dashboard, Periodenabschluss | OE-10 (Kategorienbaum, Projekte) | AT-07 bis AT-11 |
| **0.6.x** | Mitgliederportal (Antrag, Beitragsänderung) nach Fachfreigabe; Sicherheitsabnahme | OE-07 (Portaldefinition), Freigabemeilenstein V-P-04 | AT-12 |
| **0.7.x** | Auswertungen (Mitgliederstatistik, Soll/Ist, XLSX), Mahnwesen, Übersicht, Spenden und Zuwendungsbestätigungen, Serienbriefe und Rundmails, Gruppen/Familien/Ehrungen, Budgets und Steuerberatungsexport (`KONZEPT_PHASE_0.7.md`) | OE-11 entschieden 28.12.2026 | – |
| **0.9.x** | Testmigration zum Stichtag, Parallelbetrieb, echte Banktests mit Freigabe, Restore-Test, ZAP-Scan, Gerätetests, Schulung. Zuschnitt (`KONZEPT_PHASE_0.9.md`): 0.9.0 Datenübernahme mit Abstimmungsprotokoll und Restore-Test AT-14, 0.9.1 FinTS nur lesend, 0.9.2 E-Mail-Benachrichtigungen je Art, Mitgliederliste als PDF, Hilfe-Verweise, 0.9.3 Löschliste für Belege und Rechnungen, 0.9.4 Kurzanleitungen, Übungsdaten, Gerätetest-Checkliste, Abnahmeunterlagen | OE-43 (entschieden 29.12.2026); OE-04 und Produktregistrierung (für 0.9.1); Freigabe Echtbanktest | AT-05 (real), AT-14, AT-15 |
| **1.0.0** | Freigabe nach vollständiger MUSS-Matrix und Abnahme | Abnahme durch den Auftraggeber | Definition of Done (§14) |
| **1.1.x** (vorgemerkt) | Mitgliederbereich im Portal als PWA (Self-Service V-P-05: eigene Daten, Beiträge und Rechnungen, Bescheinigungen, Austrittsantrag, Dokumente, ggf. digitaler Mitgliedsausweis); keine Store-App, kein Chat, keine Push-Nachrichten (`KONZEPT_VERSION_1.1.md`) | OE-48, Entscheidungen MB-1 bis MB-8 | Sicherheitsprüfung wie AT-12 |

## 3. Phase 0.1 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Systemvorgabe lesen | Fassung 1.3 (11.12.2026) gelesen, in `CLAUDE.md` referenziert |
| Stand des Zielprojekts prüfen | Repository enthielt nur Lizenz; Grundausstattung aus VAMIREO.recruiting 0.5.6 übernommen (ADR 0002) |
| Pflichtenheft ablegen | `docs/PFLICHTENHEFT_VAMIREO.verein.md` (Fassung 0.1, unverändert) |
| Vereinsstammdaten | sys → Organisation mit Register, Vertretung, Steuer, Freistellung, Gläubiger-ID, Geschäftsjahr |
| Navigationsfarbe | dunkles Violett mit Kontrasttest; freigegeben 21.12.2026 (OE-02) |
| Bank-Spike | ADR 0001: Vergleich hbci4java / Hibiscus Server / python-fints inkl. Lizenzen; python-fints hinter Adapter, hbci4java als Rückfall; freigegeben 21.12.2026 (OE-03) |
| WISO-Format | `app/domain/wiso_csv.py` mit 21 Tests auf fiktiven Daten |
| Planungsunterlagen | Datenmodell, Rollenmatrix, Anforderungsmatrix, offene Entscheidungen, Migrationsplan |
| Blocker | siehe `OFFENE_ENTSCHEIDUNGEN.md`: OE-05 (WISO-Exporte) blockiert den Abschluss von 0.2; OE-04 blockiert den echten Bankabruf in 0.4 |

## 4. Phase 0.2 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Datenmodell | Migration `20261221_0002`: Kontakte, Ansprechpartner, Nummernhistorie, Statusgeschichte, Zusatzfelddefinitionen, externe Identitäten, Importläufe und -zeilen (`DATENMODELL.md` §3) |
| Rechte | `members.read/write/archive/export/import`, Rolle „Mitgliederverwaltung“, Systemrecht `system.association.manage`; Vergabe der Mitgliederrechte nur mit Begründung |
| Oberfläche | verein → Mitglieder (Liste, Maske mit fünf Reitern, Export), WISO-Import; sys → Vereinseinstellungen (Nummernkreis, Zusatzfelder) |
| WISO | Import mit Probelauf, ART-Zuordnung, drei Modi für vorhandene Einträge, Hinweise statt automatischer Zusammenführung, Übernahme ganz oder gar nicht, Bericht; Rückexport mit Formelschutz oder verlustfrei (byte-gleich zur künstlichen Testdatei) |
| Betrieb | `scripts/install.sh`, `update.sh`, `backup.sh` (GnuPG AES-256), `restore.sh`, `uninstall.sh`; Sicherung und Wiederherstellung in der CI geprüft |
| Nicht umgesetzt | getrennte Sys-Rechte (OE-12, inzwischen umgesetzt in 0.3.4), PDF-Liste, Gruppen und Funktionen, Beitragsart-/Zahlweisefilter in der Mitgliederliste (offen, nach 0.3.0), Anonymisierung (Löschkonzept OE-15), Changelog als eigener Info-Punkt (OE-13) |
| Blocker | OE-05 für den Abgleich mit echten Exporten; OE-06 und OE-09 für Phase 0.3 |

## 4a. Phase 0.3.0 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegung des Vereins vom 21.12.2026: Pool mit Betrag je Eintrag, zzgl. Betrag je Person, Intervall, „Nächste Rechnung“ (Entscheidungsvorlage 0.3, B-1 bis B-9) |
| Datenmodell | Migration `20261221_0003`: Pool, Betragsversionen, Zahlungsarten, Textbausteine, Zuordnungen mit Exclusion-Constraint (`DATENMODELL.md` §3a) |
| Rechte | `contributions.read/write`, Standardrolle „Beitragsverwaltung“ (mit `members.read`); Vergabe nur mit Begründung |
| Oberfläche | verein → Beiträge → Beiträge und Spenden (Pool, Zahlungsarten, Textbausteine mit Vorschau); Reiter „Beiträge & Spenden“ in der Mitgliedsmaske mit Vorschau der nächsten Rechnung |
| Nicht umgesetzt | Erzeugung von Rechnungen (0.3.1), Snapshot im Dokument (0.3.3), Filter nach Beitrag in der Mitgliederliste |
| Offen beim Verein | B-12 (inzwischen entschieden, siehe 4b), B-4/B-5 bestätigen, B-10, B-11, B-13–B-15, Teil S (Steuerberatung), C-1–C-3 |

## 4b. Phase 0.3.1 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegungen des Vereins vom 21.12.2026: B-12 – die nächste Rechnung entsteht automatisch als Entwurf mit Freigabe; B-10 – keine Rechnung über 0,00 € |
| Datenmodell | Migration `20261221_0004`: Tabelle `invoices` mit partiellem Unique-Index je Zuordnung und Zeitraumbeginn (`DATENMODELL.md` §3b) |
| Ablauf | täglicher Lauf (Celery beat, 05:23 Uhr) und „Fällige jetzt erzeugen“ mit Zeilensperre `SKIP LOCKED`; beitragsfreie Zeiträume ohne Rechnung (B-10); Fälle zur Prüfung statt stiller Annahmen (B-15) |
| Rechte | `billing.prepare`, `billing.approve`, Standardrolle „Abrechnung“; Vergabe nur mit Begründung |
| Oberfläche | verein → Beiträge → Rechnungsentwürfe (Stand, Fälle zur Prüfung, Liste mit Freigabe einzeln und gesammelt, Neu berechnen, Verwerfen); Rechnungen im Reiter „Beiträge & Spenden“ |
| Nicht umgesetzt | Festschreibung mit Nummer, PDF, Storno, Versand (0.3.3); E-Rechnung (0.3.4); eingebaute Vier-Augen-Sperre (B-11) |
| Offen beim Verein | B-4/B-5 (inzwischen entschieden, siehe 4c), B-11, B-13–B-15, Teil S (Steuerberatung), C-1–C-3 |

## 4c. Phase 0.3.2 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegungen des Vereins vom 21.12.2026: B-4 – Option „Geschäftsjahr“, unterjähriger Eintritt anteilig, Regel je Satzung in den Stammdaten definierbar; B-5 – keine Erstattung beim Austritt |
| Datenmodell | Migration `20261221_0005`: Abrechnungsgrundlage und Regel je Pooleintrag, angewandter Anteil je Rechnung (`DATENMODELL.md`) |
| Berechnung | reine Funktionen in `app/domain/contributions.py` (Raster ab Geschäftsjahresbeginn, sechs Regeln, „beitragsfrei in den letzten N Monaten“, zzgl. Betrag wahlweise anteilig, kaufmännische Rundung) mit Tabellentests |
| Oberfläche | Dialog des Pooleintrags „Abrechnungszeitraum (laut Satzung)“; Anteil in Pool-Tabelle, Vorschau der nächsten Rechnung, Rechnungsentwürfen und Mitgliedsmaske |
| Zuschnitt | Festschreibung mit Nummer, PDF, Storno, Versand wird 0.3.3, E-Rechnung 0.3.4 |
| Korrektur | „Ändern ab“ rechnet keinen Zeitraum doppelt ab: neue Zuordnung erst nach dem letzten von der bisherigen abgedeckten Tag, Prüfung auch beim Korrigieren (`KONZEPT_PHASE_0.3.md` §3b) |
| Vier-Augen (B-11) | Einstellung „Vier-Augen-Prinzip bei der Freigabe“ (zunächst aus) mit eigenem Recht `billing.settings`; Sperre für alle, die den Entwurf vorbereitet oder die Zuordnung zuletzt geändert haben; Migration `20261221_0006` (`invoices.recalculated_by`) |
| Abrechnungsbeginn (B-15) | Stichtag in den Abrechnungseinstellungen; früher beginnende Zeiträume ohne Rechnung übersprungen und gezählt, nicht zur Grenze von 12 Zeiträumen gerechnet |
| Teil C (21.12.2026) | C-1: Versionshistorie bleibt auf Software-Info (freigegebene Abweichung TA-C01); C-2: Beispielexporte E-04–E-07 folgen später; C-3: ADR 0003 angenommen |
| Offen beim Verein | Teil S (Steuerberatung); B-13/B-14 entschieden, Umsetzung 0.3.3; Lieferung E-04–E-07 |

## 4d. Phase 0.3.3 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegungen des Vereins vom 21.12.2026: S-1 zwei Dokumenttypen (Beitragsrechnung, Rechnung) plus Storno; S-2 Erlöse hinterlegt der Verein selbst (0.3.5); S-3 keine Vorgaben für Nummernkreise; S-4 Briefkopf und Fuß vom Briefpapier als PDF; B-14 Überweisung mit GiroCode |
| Datenmodell | Migration `20261221_0007` (Festschreibung, Nummernzähler, Storno, Schutz-Trigger) und `20261221_0008` (Briefpapier, archivierte PDFs, Satzspiegel des Stornos, Schutz-Trigger) |
| Festschreibung | lückenlose Nummer je Dokumenttyp und Jahr unter Zeilensperre, Momentaufnahme von Empfänger, Verein, Texten, Briefpapier und Rändern; unveränderlich auch gegen direkte Datenbankänderungen |
| Dokumente | PDF lokal mit WeasyPrint, Briefpapier mit pypdf darübergelegt, GiroCode mit segno (ADR 0003); kein Nachladen externer Inhalte; beim ersten Abruf unveränderlich archiviert |
| Briefpapier | sys → Organisation: Prüfung von Format, Seiten, Verschlüsselung und aktiven Inhalten, Virenprüfung, Ränder nach DIN 5008 einstellbar, Vorschau mit erfundenen Angaben |
| Zuschnitt | Versand 0.3.4, Erlöse und Rechnungen 0.3.5, Rückexport 0.3.6, Funktionen/Bankverbindungen/Import Mitgliederliste 0.3.7, E-Rechnung 0.3.8 |
| Offen beim Verein | S-5 bis S-7, Lieferung E-04–E-07, OE-12, OE-17, OE-18, Abnahme AT-01 |

## 4e. Phase 0.3.4 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegung B-13 vom 21.12.2026: E-Mail mit PDF, ohne E-Mail-Adresse Druckliste mit Sammel-PDF |
| Datenmodell | Migration `20261222_0009`: `invoice_deliveries` (Versand je Dokument, nie löschbar) und `email_attachments` (Anhänge der Outbox, unveränderlich) |
| Versand | einzeln oder gesammelt mit Vorschau; Vorbereitung im Hintergrund (PDF aus dem Archiv, E-Mail über die Outbox der Grundausstattung mit Anhang); höchstens ein Erstversand je Dokument, „Erneut versenden“ bewusst; SMTP nicht eingerichtet → E-Mail-Weg abgelehnt, Postweg bleibt |
| Druckliste | eigene Seite mit Anschrift und Grund, Sammel-PDF (auch Auswahl und Nachdruck), „als versendet markieren“, „Herausnehmen“ |
| Storno | wird versendet, wenn die Rechnung hinausging; nimmt offene Versände der Rechnung zurück |
| Recht | `invoices.send` (Standardrolle „Abrechnung“ bei Neuinstallation) |
| Nachträge 22.12.2026 | Entscheidungen OE-12 (getrennte Sys-Rechte), OE-17 (WISO-Dateien nach 90 Tagen löschen), OE-18 (Sicherung täglich, 30 Tage) umgesetzt; S-5 bis S-7 entschieden |
| Offen beim Verein | Lieferung E-04–E-07, Abnahme AT-01; Test mit dem echten Mailserver des Vereins |

## 4f. Phase 0.3.5 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | Festlegungen S-1 (Dokumenttyp „Rechnung“) und S-2 (Erlöse hinterlegt der Verein selbst, keine Umsatzsteuerautomatik) |
| Datenmodell | Migration `20261222_0010`: `revenue_items`, `invoice_lines` (Positionen mit Steuerkopie, nach Festschreibung gesperrt), an `invoices` Steuerbetrag, Steuerausweis und Texte; Check `document_kind` trennt Beitragsrechnung und Rechnung über Erlöse |
| Berechnung | EN 16931: Position gerundet, Steuer je Satz einmal gerundet; Nettopreise (R-1) |
| Oberfläche | verein → Beiträge → Erlöse; „Neue Rechnung“ mit Empfängersuche, Positionen und Vorschau; „Bearbeiten“ für Entwürfe; Filter nach Dokumenttyp; Positionen und Steuer in Liste und Mitgliedsmaske |
| Festschreiben, PDF, Storno | Pflicht: Steuernummer/USt-IdNr. des Vereins und Anschrift des Empfängers; PDF mit Steuerausweis, Leistungsdatum und Befreiungshinweisen; Storno mit Korrekturentwurf |
| Recht | `revenues.write` (Standardrolle „Abrechnung“ bei Neuinstallation) |
| Offen beim Verein | Lieferung E-04–E-07; R-1 bis R-6 am 22.12.2026 bestätigt |

## 4g. Phase 0.3.8 – Ergebnis

| Aufgabe | Ergebnis |
|---|---|
| Fachliche Grundlage | S-5 (E-Rechnung nur für Rechnungen über Erlöse an Unternehmen), ADR 0003 (angenommen, Ergebnis nachgetragen) |
| Erzeugung | CII mit drafthorse 2025.2.0 für XRechnung 3.0 und ZUGFeRD EN 16931; ZUGFeRD-XML im Rechnungs- und Storno-PDF |
| Prüfung | KoSIT-Prüfwerkzeug 1.6.3 mit Konfiguration XRechnung 3.0.2 als Container `einvoice-validator` (intern, schreibgeschützt, ohne Weboberfläche); Festschreiben nur bei gültiger E-Rechnung |
| Datenmodell | Migration `20261222_0012`: Vorgabe am Kontakt, Felder an der Rechnung, `einvoice_documents` unveränderlich |
| Oberfläche | Abschnitt E-Rechnung in Mitgliedsmaske und Rechnungsdialog, Downloads XML und Prüfbericht |
| Nicht umgesetzt | bescheinigtes PDF/A-3 (OE-21), Eingang von E-Rechnungen (Phase 0.5) |
| Offen beim Verein | OE-21, Lieferung E-04–E-07, OE-04 für Phase 0.4 |

## 5. Risiken

| Risiko | Auswirkung | Gegenmaßnahme |
|---|---|---|
| FinTS-Produktregistrierung dauert | Bankabruf verzögert | Antrag früh stellen (OE-04); Dateiimport (V-F-05) als unabhängige Alternative in 0.4 |
| Bank unterstützt gewünschtes TAN-Verfahren nicht für FinTS | Abruf nur mit manueller TAN | Verfahren je Konto prüfen; Dateiimport |
| WISO-Export enthält nicht alle Daten (IBAN, Beiträge) | Lücken in der Übernahme | weitere Exporte anfordern (`MIGRATION.md`), Altarchiv |
| Semantik von ART/AKTIVVON/AKTIVBIS unklar | falscher Mitgliederstatus | Werte unverändert speichern, Status erst nach Bestätigung ableiten (V-I-02) |
| Steuerliche Einordnung durch den Verein | falscher Steuerausweis | Steuerbehandlung je Erlös legt der Verein fest (S-2, ohne Steuerberatung); keine Automatik, Pflichthinweis bei Befreiung (OE-09) |
