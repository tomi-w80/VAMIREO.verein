# Konzept Version 1.1 – Mitgliederbereich im Portal (vorgemerkt)

Stand 01.01.2027. **Vorgemerkt, nicht freigegeben.** Der Verein hat am 01.01.2027 entschieden, die Idee einer
„Mitglieder-App“ als Konzept für die Zeit nach 1.0 vorzumerken (OE-48). Vor 1.0 wird dafür nichts gebaut, damit die
Abnahme nicht verschoben wird. Grundlage: Pflichtenheft 0.1 §11 (V-P-01 bis V-P-05), V-UI-01 (PWA), V-X-01;
VAMIREO-Systemvorgabe 1.3 vom 11.12.2026, insbesondere TA-G02 (keine externen Laufzeitdienste), TA-BN04 (kein Web
Push). Vor Beginn der Umsetzung wird geprüft, ob eine neuere Fassung der Systemvorgabe vorliegt.

## 1. Anlass

Der Verein hat Lösungen anderer Anbieter angesehen, die eine App für Mitglieder mitbringen (z. B. Campai: Chat und
Gruppenräume, digitaler Mitgliedsausweis, Mitgliederportal, Online-Formulare – Angaben laut öffentlichen
Produktbeschreibungen, nicht selbst geprüft). VAMIREO.verein hat bisher nur das öffentliche Portal mit Aufnahmeantrag und
Antrag auf Beitragsänderung (0.6). Der Self-Service nach **V-P-05 (KANN)** ist in der Anforderungsmatrix „nach 1.0“
eingeplant und offen.

## 2. Vorschlag

Ein **Mitgliederbereich im vorhandenen Portal** (`/portal/`), als Web-Anwendung, die sich auf dem Handy wie eine App auf
den Startbildschirm legen lässt (PWA). **Keine App in App Store oder Google Play**, keine Push-Nachrichten über Google
oder Apple.

Mögliche Inhalte (Auswahl durch den Verein, siehe §4):

| Baustein | Inhalt | Bezug |
|---|---|---|
| Anmeldung | per Einmal-Link an die hinterlegte E-Mail-Adresse (wie V-P-03, W-9), Sitzung mit begrenzter Dauer; optional dauerhaftes Portal-Konto mit Passwort und zweitem Faktor | V-P-03 |
| Meine Daten | Stammdaten ansehen; Änderung von Anschrift, Telefon, E-Mail und Bankverbindung **als Antrag**, den die Mitgliederverwaltung prüft und übernimmt | V-P-05 |
| Meine Beiträge | aktuelle Beiträge, eigene Rechnungen und Mahnungen als PDF, offene Beträge mit GiroCode | V-P-05 |
| Bescheinigungen | Mitgliedsbescheinigung als PDF; eigene Zuwendungsbestätigungen | V-P-05 |
| Austritt | Austrittsantrag mit gewünschtem Datum nach Satzung, Eingangsbestätigung per E-Mail | V-P-05 |
| Dokumente | vom Verein freigegebene Unterlagen (Satzung, Beitragsordnung, Protokolle), je Gruppe einschränkbar | V-P-05 |
| Mitgliedsausweis | digitaler Ausweis mit Name, Mitgliedsnummer, gültig bis, QR-Code zur Prüfung über eine Prüfseite des Portals | neu |
| Nachrichten | Rundschreiben des Vereins auch im Mitgliederbereich nachlesen (kein Chat) | V-M-05 |

**Bewusst nicht vorgesehen:**

- **Chat und Gruppenräume:** eigenes großes Vorhaben mit Moderation, Löschfristen und Datenschutzfragen; nicht Teil des
  Pflichtenhefts.
- **Push-Nachrichten aufs Gerät:** liefen über die Server von Google, Apple oder Mozilla; durch TA-BN04 ausgeschlossen.
  Benachrichtigung weiter per E-Mail.
- **Eigene App in den Stores:** bräuchte Entwicklerkonten, Freigaben durch Apple und Google und eine eigene
  Update-Pflege; die PWA erreicht fast dasselbe ohne externe Abhängigkeit.

## 3. Rahmen

- Der Mitgliederbereich bleibt hinter der Portalgrenze (eigene Schnittstelle, eigene Rechte); die interne Anwendung und
  sys bleiben unberührt (V-P-01).
- Mitglieder sehen nur ihre eigenen Daten; keine Auskunft über andere Mitglieder; Haushalt und gesetzliche Vertretung
  (0.7.5) nur, wenn der Verein das freigibt.
- Jede Änderung bleibt ein Antrag mit Prüfung durch die Mitgliederverwaltung (V-P-05), alles im Audit-Protokoll.
- Bankverbindungen werden nur maskiert angezeigt; neue IBAN verschlüsselt wie bei Aufnahmeanträgen.
- Einschalten nur durch den Verein, getrennt vom übrigen Portal; Sicherheitsprüfung wie AT-12 vor der Freigabe.

## 4. Entscheidungsfragen (vor Beginn zu klären, offen)

| Nr. | Frage |
|---|---|
| MB-1 | Welche Bausteine aus §2 sollen in 1.1, welche später kommen? |
| MB-2 | Anmeldung: nur Einmal-Link per E-Mail oder zusätzlich dauerhaftes Konto mit Passwort und zweitem Faktor? |
| MB-3 | Wer darf den Mitgliederbereich nutzen: alle Mitglieder mit E-Mail-Adresse, nur volljährige, gesetzliche Vertretung für Minderjährige? |
| MB-4 | Welche Änderungen dürfen Mitglieder beantragen (Anschrift, Kontakt, Bankverbindung, Beitrag, Austritt)? |
| MB-5 | Mitgliedsausweis: gewünscht? Wenn ja, welche Angaben und wer darf die Prüfseite nutzen? |
| MB-6 | Dokumente: welche Unterlagen, für wen sichtbar, wer stellt sie ein? |
| MB-7 | Rechte in der internen Anwendung: wer bearbeitet Änderungsanträge und Austritte (bestehendes Recht `portal.applications` oder neues)? |
| MB-8 | Ablauf der Freigabe: Testbetrieb mit ausgewählten Mitgliedern vor dem Einschalten für alle? |
