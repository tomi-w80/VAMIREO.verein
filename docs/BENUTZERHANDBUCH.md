# Benutzerhandbuch – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.1.0 (Phase 0.1 – Grundausstattung) |
| Stand | 21.12.2026 |
| Zielgruppe | Vorstand, Mitgliederverwaltung, Schatzmeisterei und weitere berechtigte Personen des Vereins |
| Umfang | Anmeldung, Aufbau der Oberfläche, Benutzereinstellungen, Benachrichtigungen, Software-Info und Handbuch, Installation als App |

> **Stand 0.1.0:** Diese Version enthält die Grundausstattung. Mitglieder, Beiträge, Finanzen und Auswertungen
> folgen in den nächsten Versionen und erscheinen erst dann in der Navigation. Die Anwendung ist **nicht
> produktionsbereit**.

Einrichtung und Verwaltung (Benutzer, Rollen, Vereinsstammdaten, AD, E-Mail) beschreibt das Administrationshandbuch.
Beide Handbücher finden Sie in der Anwendung unter **sys → Info → Handbuch**; sie werden mit jeder Version fortgeschrieben.

## 1. Anmeldung und Startseite

- Die Oberfläche ist unter `https://<Adresse>/app/` erreichbar. Auf der Anmeldeseite wählen Sie **AD-Konto** (Ihr Windows-/Active-Directory-Konto) oder **Lokales Konto** (für ausdrücklich eingerichtete Konten, z. B. die Administration oder Vereinsmitglieder ohne AD-Konto).
- **Windows-Anmeldung (wenn eingerichtet):** Auf PCs der Domäne und auf dem Terminalserver werden Sie ohne Passworteingabe angemeldet – sofort beim Öffnen der Seite oder über **„Mit Windows-Anmeldung anmelden“**. Auf anderen Geräten melden Sie sich mit Benutzername und Passwort an. Nach dem Abmelden bleiben Sie im selben Browserfenster abgemeldet, bis Sie die Schaltfläche wieder nutzen.
- **Administrationskonten** sind immer lokale Konten und melden sich immer mit Zwei-Faktor-Anmeldung an.
- Was Sie sehen, hängt von Ihren Rollen ab. Ein neues Konto hat zunächst keine Rechte; die Rollen vergibt die Administration.
- Die **Übersicht** zeigt Ihre Rollen und – wenn Sie Verwaltungsrechte haben – Verknüpfungen zu den Verwaltungsseiten. Wer ausschließlich Verwaltungsrechte hat, landet direkt im Bereich sys.
- Nach 30 Minuten ohne Aktivität werden Sie automatisch abgemeldet (Standardwert).

### 1.1 Aufbau der Oberfläche

**Kopfzeile**

- links das Logo des Vereins (führt zur Übersicht) und der Vereinsname,
- **Glocke:** Benachrichtigungen; eine Zahl zeigt ungelesene Einträge (siehe 2),
- **Zahnrad:** Benutzereinstellungen (siehe 1.2),
- **Profilbild:** Menü mit Name und Anmeldeart, Benutzereinstellungen, Info und Handbuch, „Als App installieren“ und **Abmelden**.

Menüs der Kopfzeile schließen mit der Escape-Taste oder einem Klick daneben.

**Seitennavigation (links, violett)**

- Oben der Umschalter: **verein** ist die Vereinsarbeit, **sys** die Verwaltung. In sys sehen alle die Gruppe **Info**; Verwaltungsseiten nur mit dem jeweiligen Recht. Den Reiter sys sehen Sie nur, wenn Sie mindestens eine Verwaltungsseite öffnen dürfen; Info und Handbuch erreichen Sie immer auch über das Profilmenü.
- Darunter die Menüpunkte in aufklappbaren Gruppen; der aktuelle Eintrag ist hervorgehoben.
- **Unten** stehen Links zu anderen VAMIREO-Anwendungen (z. B. VAMIREO.doku), sofern die Administration sie eingetragen hat. Sie öffnen sich in einem neuen Tab; dort melden Sie sich gegebenenfalls gesondert an.
- Die Navigation lässt sich auf eine Symbolleiste einklappen. Auf dem Smartphone öffnet sie sich über die Schaltfläche **„Navigation“** links in der Kopfzeile.
- Alles ist mit der Tastatur bedienbar (Tab, Eingabetaste, Escape).

### 1.2 Benutzereinstellungen

Über das Zahnrad oder das Profilmenü:

- **Profil:** Name, Benutzername, E-Mail-Adresse, Kontoart. Bei AD-Konten kommen Name und E-Mail aus dem Verzeichnisdienst.
- **Profilbild:** freiwillig, PNG, JPEG oder WebP bis 1 MB; für andere angemeldete Personen sichtbar. Ohne Bild erscheinen Ihre Initialen. „Bild entfernen“ löscht es.
- **Darstellung:** hell, dunkel oder wie das Gerät. Die Einstellung gilt für diesen Browser.
- **Passwort ändern** (nur lokale Konten) und **Zwei-Faktor-Anmeldung** einrichten (für lokale Konten ohne Verwaltungsrechte freiwillig, mit Verwaltungsrechten Pflicht).

## 2. Benachrichtigungen

- Die **Glocke** zeigt die neuesten Benachrichtigungen mit Sprung zum Vorgang. **„Alle als gelesen markieren“** setzt den Zähler zurück; **„Alle Benachrichtigungen“** öffnet die vollständige Liste.
- Auf der Seite **Benachrichtigungen** markieren Sie einzelne Einträge als gelesen. Gelesene Einträge werden nach einer von der Administration eingestellten Frist gelöscht (Standard 90 Tage).
- Benachrichtigungen enthalten so wenige personenbezogene Angaben wie möglich; Einzelheiten sehen Sie im verlinkten Vorgang, wenn Sie dazu berechtigt sind.
- In 0.1.0 entstehen Benachrichtigungen nur für die Administration (z. B. „E-Mail-Versand fehlgeschlagen“). Fachliche Benachrichtigungen (z. B. neuer Mitgliedsantrag) folgen mit den jeweiligen Funktionen.

## 3. Software-Info und Handbuch

Unter **sys → Info** oder im Profilmenü unter **„Info und Handbuch“**:

- **Software-Info:** installierte Version, aktueller Entwicklungsstand und die Änderungen jeder Version (neueste oben, aufklappbar).
- **Handbuch:** dieses Benutzerhandbuch und – mit Verwaltungsrechten – das Administrationshandbuch, jeweils mit Inhaltsverzeichnis.
  - **Suchen:** Das Feld „Im Handbuch suchen“ durchsucht beide Handbücher. Mehrere Wörter müssen im selben Abschnitt vorkommen. Ein Klick auf einen Treffer springt zum Abschnitt.
  - **Drucken:** öffnet den Druckdialog; gedruckt wird nur der Text mit Versionsnummer. Über „Als PDF speichern“ entsteht eine PDF-Datei.
- **Update-Mitteilung per E-Mail:** Nach jedem Update erhalten Sie einmal eine E-Mail „VAMIREO.verein ‹Version›: Neuerungen“ mit denselben Änderungen – sofern für Ihr Konto eine E-Mail-Adresse hinterlegt ist und die Administration die Mitteilungen nicht abgeschaltet hat.

## 4. Als App installieren

VAMIREO.verein lässt sich wie eine App auf Computer, Smartphone oder Tablet installieren. Sie startet dann in einem eigenen Fenster mit eigenem Symbol; Inhalt, Rechte und Anmeldung sind dieselben wie im Browser.

| Gerät | So geht es |
|---|---|
| Windows, macOS (Edge, Chrome) | Profilmenü → **„Als App installieren“** oder im Browsermenü „Apps“ → „Diese Website als App installieren“. |
| Android (Chrome) | Profilmenü → **„Als App installieren“** oder Browsermenü (⋮) → „App installieren“. |
| iPhone und iPad (Safari) | Teilen-Symbol → **„Zum Home-Bildschirm“**. |

**Gut zu wissen:**

- Die App braucht eine Verbindung zum Server. Ohne Verbindung erscheint die Seite „Keine Verbindung“. Mitglieder- und Finanzdaten werden aus Datenschutzgründen nie auf dem Gerät gespeichert.
- Nach einem Update erscheint der Hinweis **„Version … ist verfügbar“**; neu laden übernimmt die neue Version.
- Die Installation wurde für 0.1.0 noch nicht auf allen Geräten geprüft (siehe Testreport).

## 5. Hinweise zum Datenschutz

- Zugriff haben nur Personen mit der passenden Rolle; jede Anfrage wird auf dem Server geprüft.
- Geben Sie Bank-PIN, TAN und Passwörter niemals weiter – auch nicht an die Administration, per E-Mail oder in Notizfeldern. VAMIREO.verein fragt die TAN nur während eines laufenden Bankabrufs ab (ab Phase 0.4) und speichert sie nie.
- Exporte und Ausdrucke mit Mitgliederdaten nur so lange aufbewahren wie nötig.
