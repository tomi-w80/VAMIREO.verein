# Gerätetest VAMIREO.verein (TA-W04, Entscheidung Q-H)

Diese Checkliste prüft Bedienung, App-Installation und Druck auf den Geräten des Vereins. Sie wird vom Verein
ausgefüllt, am besten in der **Übungsinstallation** (Administrationshandbuch §14c) mit erfundenen Daten; so entstehen
keine echten E-Mails, Lastschriften oder Bankabrufe. Bildschirmfotos aus diesem Test bitte nur aus der Übung und nie
mit echten Mitglieder- oder Bankdaten (V-X-04).

Die automatischen Tests (Browser-Tests mit Chromium, nachgebildete Bildschirmgrößen) ersetzen diese Prüfung nicht: Sie
laufen nicht auf echten Geräten, nicht in Safari und nicht mit echten Druckern.

| Angabe | Eintrag |
|---|---|
| Version (Software-Info) | |
| Installation (Übung / Test / echt) | |
| Geprüft von | |
| Zeitraum | |

**Ergebnis je Zeile:** ✓ = in Ordnung, ✗ = Fehler (Nummer in der Fehlerliste unten), – = nicht geprüft (Grund).

## 1. Geräte und Browser

Bitte die Geräte eintragen, die im Verein tatsächlich genutzt werden. Mindestens je ein Gerät der ersten fünf Zeilen
ist für die Abnahme nötig (TA-W04).

| Nr. | Gerät | Betriebssystem und Version | Browser und Version | geprüft |
|---|---|---|---|---|
| G1 | PC oder Notebook | Windows | Edge | |
| G2 | PC oder Notebook | Windows | Chrome oder Firefox | |
| G3 | Smartphone | Android | Chrome | |
| G4 | Smartphone | iOS (iPhone) | Safari | |
| G5 | Tablet | iPadOS oder Android | Safari bzw. Chrome | |
| G6 | Terminalserver (wenn genutzt) | Windows Server | Edge | |
| G7 | Mac (wenn genutzt) | macOS | Safari oder Chrome | |

## 2. Anmeldung und Bedienung

| Nr. | Prüfschritt | Erwartung | G1 | G2 | G3 | G4 | G5 | G6 | G7 |
|---|---|---|---|---|---|---|---|---|---|
| B1 | `/app/` öffnen, mit lokalem Konto anmelden | Anmeldung klappt, Übersicht erscheint | | | | | | | |
| B2 | Anmeldung mit AD-Konto | Anmeldung klappt | | | | | | | |
| B3 | Windows-Anmeldung (nur PC in der Domäne, G1, G2, G6) | ohne Passworteingabe angemeldet | | | | | | | |
| B4 | Konto mit zweitem Faktor anmelden (Authenticator-App) | Code wird angenommen | | | | | | | |
| B5 | Navigation: Menü öffnen, zwischen verein und sys wechseln | auf kleinen Bildschirmen klappt das Menü ein und auf | | | | | | | |
| B6 | Mitgliederliste: suchen, filtern, Mitglied öffnen | Liste lesbar, waagerechtes Scrollen bei breiten Tabellen | | | | | | | |
| B7 | Mitglied bearbeiten und speichern | Tastatur verdeckt keine Eingabefelder; Speichern klappt | | | | | | | |
| B8 | Datei hochladen (Beleg als Foto oder PDF) | Kamera bzw. Dateiauswahl öffnet sich, Upload klappt | | | | | | | |
| B9 | PDF herunterladen (Rechnung, Mitgliederliste) | PDF öffnet sich bzw. wird gespeichert | | | | | | | |
| B10 | Excel-Datei herunterladen (Auswertung) | Datei öffnet sich in Excel oder LibreOffice | | | | | | | |
| B11 | Handbuch öffnen, „?“ an einer Seite | passender Abschnitt öffnet sich in neuem Tab, Bilder sichtbar | | | | | | | |
| B12 | 30 Minuten nichts tun (Standardwert) | automatisch abgemeldet, Anmeldeseite erscheint | | | | | | | |
| B13 | Abmelden | Anmeldeseite erscheint; „Zurück“ zeigt keine Daten | | | | | | | |
| B14 | Bildschirm drehen (Tablet, Smartphone) | Inhalt passt sich an | | | | | | | |
| B15 | Schrift im Browser auf 200 % vergrößern | Inhalt bleibt bedienbar | | | | | | | |

## 3. Als App installieren (PWA)

Ablauf siehe Benutzerhandbuch Abschnitt 4.

| Nr. | Prüfschritt | Erwartung | G1 | G2 | G3 | G4 | G5 | G6 | G7 |
|---|---|---|---|---|---|---|---|---|---|
| A1 | Als App installieren | Symbol mit Vereinslogo auf Startbildschirm bzw. im Startmenü | | | | | | | |
| A2 | App starten | eigenes Fenster ohne Adresszeile, Navigationsfarbe des Vereins | | | | | | | |
| A3 | In der App anmelden (auch mit zweitem Faktor) | wie im Browser (TA-W05) | | | | | | | |
| A4 | Verbindung trennen (Flugmodus), App öffnen | Seite „Keine Verbindung“, keine Mitgliederdaten sichtbar | | | | | | | |
| A5 | Nach einem Update App öffnen | Hinweis „Version … ist verfügbar“, neu laden übernimmt sie | | | | | | | |
| A6 | App deinstallieren | Symbol verschwindet; Browser-Anmeldung unberührt | | | | | | | |

## 4. Drucken

Mit dem Drucker des Vereins, aus einem PC-Browser (G1 oder G2). Bitte Druckdialog auf **Tatsächliche Größe / 100 %**
stellen, nicht „An Seite anpassen“.

| Nr. | Dokument | Erwartung | Drucker | Ergebnis |
|---|---|---|---|---|
| D1 | Rechnung auf Briefpapier (Beiträge → Rechnungen → PDF) | Anschrift sitzt im Fenster eines DIN-lang-Umschlags (DIN 5008), Briefpapier vollständig, GiroCode mit Banking-App lesbar | | |
| D2 | Sammel-PDF der Druckliste | jedes Dokument beginnt auf neuer Seite | | |
| D3 | Mahnschreiben | wie D1 | | |
| D4 | Zuwendungsbestätigung | Unterschriftszeile vorhanden, Text vollständig auf der Seite | | |
| D5 | Serienbrief aus Rundschreiben (Duplex) | jeder Brief beginnt auf neuem Blatt | | |
| D6 | Etiketten 3 × 8 (70 × 37 mm) auf Etikettenbogen | Anschriften sitzen innerhalb der Etiketten, auch bei übersprungenen Etiketten | | |
| D7 | Etiketten 3 × 8 (70 × 36 mm), wenn solche Bögen genutzt werden | wie D6 | | |
| D8 | Mitgliederliste als PDF (Querformat) | alle gewählten Spalten lesbar, Seitenzahlen | | |
| D9 | Kassenbericht | Unterschriftszeilen auf der letzten Seite | | |
| D10 | Unterschriftenliste für die Mitgliederversammlung | Felder groß genug zum Unterschreiben | | |
| D11 | Handbuch drucken (Info → Handbuch → Drucken) | Text mit Versionsnummer, Bilder nicht abgeschnitten | | |

## 5. Fehlerliste

| Nr. | Prüfschritt und Gerät | Beschreibung (ohne echte Daten) | Schwere (blockiert / stört / kosmetisch) | behoben in Version |
|---|---|---|---|---|
| F1 | | | | |
| F2 | | | | |
| F3 | | | | |

## 6. Bestätigung

Der Gerätetest gilt als bestanden, wenn alle Pflichtgeräte (G1 bis G5) in den Abschnitten 2 und 3 ohne blockierenden
Fehler geprüft sind und die Druckprüfungen D1, D2 und D6 bestanden sind. Nicht geprüfte Zeilen bleiben mit Grund
stehen; sie gelten nicht als bestanden.

| | Name | Datum | Unterschrift |
|---|---|---|---|
| Geprüft | | | |
| Bestätigt (Vorstand) | | | |
