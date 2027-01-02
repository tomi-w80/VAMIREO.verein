# Benutzerhandbuch – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.4.0 (Phase 0.4.0 – Konten, Kassenbuch, offene Posten) |
| Stand | 22.12.2026 |
| Zielgruppe | Vorstand, Mitgliederverwaltung, Schatzmeisterei und weitere berechtigte Personen des Vereins |
| Umfang | Anmeldung, Aufbau der Oberfläche, Benutzereinstellungen, Benachrichtigungen, Software-Info und Handbuch, Installation als App, Mitglieder und Kontakte mit Funktionen und Bankverbindungen, Import (WISO und Mitgliederliste) und WISO-Export, Beiträge und Spenden, Rechnungen, Versand und Druckliste, Erlöse und Rechnungen über Erlöse, E-Rechnung, Finanzen (Konten, Kassenbuch, offene Posten, Kontoauszug-Import, SEPA-Lastschrift) |

> **Stand 0.4.2:** Diese Version enthält die Grundausstattung, die Mitgliederverwaltung mit **Funktionen** und
> **Bankverbindungen**, den Import aus WISO und aus einer **Mitgliederliste (CSV)**,
> Beiträge und Spenden (Pool, Zahlungsarten, Textbausteine, Zuordnung zu Mitgliedern), die automatisch erzeugten
> **Rechnungsentwürfe** mit Freigabe, Festschreibung, PDF, Storno und Versand sowie die **Erlöse** mit
> **Rechnungen über Erlöse** (Abschnitt 8.7) mit **E-Rechnung** (Abschnitt 8.8) sowie **Finanzen** mit Konten, Kassenbuch,
> offenen Posten, **Kontoauszug-Import** und **SEPA-Lastschrift** (Abschnitt 9, Mandate in Abschnitt 6.7). Abruf bei der Bank und Auswertungen folgen später und erscheinen erst dann in der Navigation. Die Anwendung ist **nicht produktionsbereit**.

Einrichtung und Verwaltung (Benutzer, Rollen, Vereinsstammdaten, AD, E-Mail) beschreibt das Administrationshandbuch.
Beide Handbücher finden Sie in der Anwendung unter **sys → Info → Handbuch**; sie werden mit jeder Version fortgeschrieben.

## 1. Anmeldung und Startseite

- Die Oberfläche ist unter `https://<Adresse>/app/` erreichbar. Auf der Anmeldeseite wählen Sie **AD-Konto** (Ihr Windows-/Active-Directory-Konto) oder **Lokales Konto** (für ausdrücklich eingerichtete Konten, z. B. die Administration oder Vereinsmitglieder ohne AD-Konto).
- **Windows-Anmeldung (wenn eingerichtet):** Auf PCs der Domäne und auf dem Terminalserver werden Sie ohne Passworteingabe angemeldet – sofort beim Öffnen der Seite oder über **„Mit Windows-Anmeldung anmelden“**. Auf anderen Geräten melden Sie sich mit Benutzername und Passwort an. Nach dem Abmelden bleiben Sie im selben Browserfenster abgemeldet, bis Sie die Schaltfläche wieder nutzen.
- **Administrationskonten** sind immer lokale Konten und melden sich immer mit Zwei-Faktor-Anmeldung an.
- Was Sie sehen, hängt von Ihren Rollen ab. Ein neues Konto hat zunächst keine Rechte; die Rollen vergibt die Administration.
- Die **Übersicht** zeigt Ihre Rollen und – wenn Sie Verwaltungsrechte haben – Verknüpfungen zu den Verwaltungsseiten. Wer ausschließlich Verwaltungsrechte hat, landet direkt im Bereich sys.
- **Kennzahlen (ab 0.7.2):** Oben auf der Übersicht stehen Kacheln, je nach Ihren Rechten:

  | Kachel | Inhalt | Klick führt zu | Recht |
  |---|---|---|---|
  | Aktive Mitglieder | Mitglieder mit Status „aktiv“ heute | Mitgliederliste, Status aktiv | `members.read` |
  | Anstehende Ein- und Austritte | Eintritte ab morgen, Austritte ab heute, jeweils bis heute + 30 Tage | Mitgliederliste mit Eintritt bzw. Austritt ab/bis | `members.read` |
  | Offene Forderungen | offene und überfällige festgeschriebene Rechnungen mit Summe; Zahlungseingänge ohne Rechnung | Offene Posten (Reiter Offen bzw. Überfällig); Zuordnung | `receivables.read` oder `receivables.manage` (Zuordnung nur mit `receivables.manage`) |
  | Geplante Lastschriften | Stapel mit offenen Einzügen nach Stand und Summe, nächster Einzugstermin | Lastschriften | `finance.read` |
  | Kontostände | Stand je aktivem Konto, letzte Buchung, bei Bankkonten letzte Übernahme von Umsätzen; Hinweis, wenn die Bankumsätze älter als 7 Tage sind | das jeweilige Konto | `finance.read` |
  | Einnahmen und Ausgaben | Summen und Ergebnis im laufenden Geschäftsjahr, ohne Umbuchungen und Stornos | Auswertungen | ein Recht der Buchhaltung |
  | Buchhaltung | Umsätze ohne Zuordnung, teilweise zugeordnet, fehlende Belege | Buchungen mit Status- bzw. Belegfilter | ein Recht der Buchhaltung |
  | Offene Anträge | Aufnahmeanträge und Beitragsänderungen (eingegangen, in Prüfung, Rückfrage) | Aufnahmeanträge bzw. Beitragsänderungen | `portal.applications` |

  Gelb hinterlegte Kennzahlen zeigen Handlungsbedarf. Die Zahlen werden bei jedem Aufruf neu berechnet.
- Nach 30 Minuten ohne Aktivität werden Sie automatisch abgemeldet (Standardwert).

### 1.1 Aufbau der Oberfläche

**Kopfzeile**

- links das Logo des Vereins (führt zur Übersicht) und der Vereinsname,
- **Glocke:** Benachrichtigungen; eine Zahl zeigt ungelesene Einträge (siehe 2),
- **Zahnrad:** Benutzereinstellungen (siehe 1.2),
- **Profilbild:** Menü mit Name und Anmeldeart, Benutzereinstellungen, Info und Handbuch, „Als App installieren“ und **Abmelden**.

Menüs der Kopfzeile schließen mit der Escape-Taste oder einem Klick daneben.

**Hilfe zur Seite (ab 0.9.2):** Das **„?“** neben dem Seitentitel öffnet den passenden Abschnitt dieses Handbuchs (auf
Seiten unter sys: des Administrationshandbuchs) in einem neuen Tab. Ihre Arbeit auf der Seite bleibt dabei erhalten.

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
- **Benachrichtigungen per E-Mail (ab 0.9.2):** je Benachrichtigungsart ein Kästchen „auch per E-Mail“; zu Beginn ist
  keines gewählt. Angeboten werden die Arten, die Sie mit Ihren Rechten erhalten können (siehe 2). Die E-Mail geht an
  die Adresse Ihres Benutzerkontos; ohne Adresse erscheinen Hinweise nur in der Glocke.
- **Passwort ändern** (nur lokale Konten) und **Zwei-Faktor-Anmeldung** einrichten (freiwillig; Pflicht mit Verwaltungsrechten oder wenn die Administration sie für Ihr Konto verlangt – dann fordert die Anwendung bei der Anmeldung zur Einrichtung auf, und unter Mein Konto lässt sie sich nicht abschalten).

## 2. Benachrichtigungen

- Die **Glocke** zeigt die neuesten Benachrichtigungen mit Sprung zum Vorgang. **„Alle als gelesen markieren“** setzt den Zähler zurück; **„Alle Benachrichtigungen“** öffnet die vollständige Liste.
- Auf der Seite **Benachrichtigungen** markieren Sie einzelne Einträge als gelesen. Gelesene Einträge werden nach einer von der Administration eingestellten Frist gelöscht (Standard 90 Tage).
- Benachrichtigungen enthalten so wenige personenbezogene Angaben wie möglich; Einzelheiten sehen Sie im verlinkten Vorgang, wenn Sie dazu berechtigt sind.
- **Arten** (ab 0.9.2 alle auch per E-Mail wählbar, siehe 1.2):

  | Art | erhält, wer … | wann |
  |---|---|---|
  | Neue Rechnungsentwürfe | Rechnungen vorbereiten oder freigeben darf | nach dem täglichen Lauf, wenn Entwürfe entstanden sind |
  | Entwurf wartet auf Ihre Freigabe | Rechnungen und Mahnungen freigeben darf | nur bei eingeschaltetem Vier-Augen-Prinzip, wenn eine andere Person einen Rechnungs- oder Mahnungsentwurf angelegt hat |
  | Mahnvorschläge liegen vor | Mahnungen vorbereiten darf | höchstens einmal täglich (morgens), solange Vorschläge vorliegen |
  | Anträge aus dem Mitgliederportal | Portal-Anträge bearbeiten darf | bei jedem neuen Antrag und jeder Antwort auf eine Rückfrage |
  | Datenübernahme: Abstimmungsprotokolle | Protokolle bearbeiten darf | bei Vorlage und Bestätigung eines Protokolls |
  | Löschliste: fällige Einträge | die Löschliste bearbeiten darf | höchstens einmal im Monat, solange Einträge fällig sind |
  | E-Mail-Versand fehlgeschlagen | den E-Mail-Versand verwalten darf (sys) | wenn eine E-Mail nach mehreren Versuchen nicht versendet werden konnte |

- **E-Mail zu einem Hinweis:** Betreff „‹Verein›: Neuer Hinweis: ‹Art›“, darin nur der Hinweistext und ein Link zur
  Seite – keine Namen von Mitgliedern, keine Beträge, keine Bankdaten. Die Vorlage „Benachrichtigung per E-Mail
  (intern)“ ist unter sys → E-Mail-Vorlagen änderbar. Schlägt eine solche E-Mail fehl, erscheint der Hinweis darüber nur
  in der Glocke.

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
- Testimporte nur mit erfundenen Daten. Echte WISO-Exporte gehören nur in die eigene Installation des Vereins, nicht in E-Mails, Tickets oder andere Dienste.

## 6. Mitglieder und Kontakte

**verein → Mitglieder → Mitglieder und Kontakte** (Recht `members.read`). Die Rolle **Mitgliederverwaltung** enthält alle Mitgliederrechte; Ändern, Archivieren, Exportieren und Importieren sind einzeln vergebbar (siehe Administrationshandbuch §3).

VAMIREO.verein führt **Mitglieder** und **Kontakte ohne Mitgliedschaft** (z. B. Spender, Lieferanten, Partnervereine) in einem gemeinsamen Bestand. Jeder Eintrag ist eine **Person** oder eine **Organisation**.

### 6.1 Liste

- Oben wählen Sie **Mitglieder**, **Kontakte** oder **Alle**.
- **Suche** findet Name, Vorname, „Vorname Nachname“, Nummer, Debitorennummer, Ort, Ortsteil und E-Mail-Adresse; Groß- und Kleinschreibung spielen keine Rolle.
- **Filter:** Status (mehrfach wählbar; ohne Auswahl „Alle außer archiviert“), **Fehlende Angaben** (E-Mail-Adresse, Anschrift, Geburtsdatum, Eintrittsdatum, Nummer), **Geburtstag im Monat**, **Eintritt ab/bis**, **Austritt ab/bis** (ab 0.7.2), **Funktion (heute)** (Einträge mit dieser Funktion am heutigen Tag, siehe 6.5). Die Filter stehen in der Adresszeile; ein Lesezeichen merkt sich also die Auswahl.
- Ein Klick auf eine Spaltenüberschrift sortiert, ein zweiter Klick kehrt die Reihenfolge um. Je Seite erscheinen 50 Einträge.
- **Spalten** legt fest, welche Spalten Liste und CSV-Export zeigen (gespeichert in diesem Browser).
- Über die Kästchen links wählen Sie einzelne Einträge oder alle Einträge der Seite aus.

**Status** wird aus den Daten abgeleitet und nicht von Hand gesetzt:

| Status | Bedeutung |
|---|---|
| aktiv | Eintrittsdatum erreicht, kein Austritt oder Austritt noch nicht vorbei |
| zukünftig | Eintrittsdatum liegt in der Zukunft |
| ausgetreten | Austrittsdatum liegt in der Vergangenheit (das Austrittsdatum ist der letzte Tag der Mitgliedschaft) |
| ohne Eintrittsdatum | Mitglied ohne Eintrittsdatum, z. B. nach einem Import – bitte nachtragen |
| archiviert | aus dem laufenden Bestand genommen (siehe 6.3) |
| Kontakt (kein Mitglied) | Kontakt ohne Mitgliedschaft |

Die WISO-Felder **Aktiv von/Aktiv bis** (AKTIVVON/AKTIVBIS) werden als Datum geführt, fließen aber nicht in den Status ein. Für eigene Auswertungen gibt es zwei Filter: **Aktiv von/bis (WISO)** – angegeben oder nicht angegeben – und **Aktiv laut „Aktiv von/bis“ am** (Stichtag: „Aktiv von“ leer oder bis zum Stichtag, „Aktiv bis“ leer oder ab dem Stichtag; mindestens eines der beiden Felder muss angegeben sein). Beide Felder sind außerdem als Spalten für den CSV-Export wählbar.

Sortieren nach **Nummer** ordnet Nummern wie `9.950` vor `10.081`; Nummern in anderer Schreibweise folgen danach.

### 6.2 Mitgliedsmaske

Ein Klick auf den Namen öffnet die Maske, **Neu anlegen** eine leere Maske (Recht `members.write`). Die Reiter:

- **Stammdaten:** Art (Person/Organisation), Anrede, Titel, Name, Zusatz, Anschrift mit **Ortsteil** (z. B. „OT Probedorf“; erscheint auf Rechnungen hinter dem Ort), Telefon, E-Mail, Webseite, Geburtsdatum, **Familienstatus**, Debitorennummer, Notizen. Die Postleitzahl bleibt Text (führende Null). Der Familienstatus wird wie in WISO als Schlüssel gespeichert: 0 keine Angabe, 1 ledig, 2 verheiratet, 3 geschieden, 4 verwitwet. Ein importierter Wert ohne bekannte Bedeutung erscheint als „Unbekannter Wert“ und bleibt erhalten, bis Sie einen anderen wählen.
- **Mitgliedschaft:** Mitglied ja/nein, **Nummer**, Eintritt, Austritt, Aktiv von/bis („Aktiv bis“ darf nicht vor „Aktiv von“ liegen). Bei Einträgen aus WISO steht der Originalwert von ART dabei.
- **Ansprechpartner:** beliebig viele, höchstens einer ist der **primäre Ansprechpartner**.
- **Zusatzfelder:** die vom Verein eingerichteten Felder (bis zu 20, beim WISO-Export als INDIVIDUELL1–20) mit Typprüfung (Text, Datum, Zahl, Auswahl, Ja/Nein); Pflichtfelder sind gekennzeichnet. Der WISO-Import füllt sie nicht.
- **Beiträge & Spenden:** nur mit dem Recht `contributions.read`; siehe Abschnitt 8.4.
- **Funktionen:** die Funktionen im Verein mit Zeitraum, siehe 6.5.
- **Gruppen**, **Familie & Vertretung** und **Ehrungen** (ab 0.7.5): siehe 6.12 bis 6.14.
- **Bankverbindung:** nur mit dem Recht `members.bank.read`, siehe 6.6.
- **Historie:** jede Änderung an Mitgliedschaft, Nummer und Status mit Zeitpunkt, Person, vorher, nachher und Begründung.

**Nummern** sind eindeutig und werden **nie wieder vergeben**, auch nicht nach dem Archivieren. Sie behalten die Schreibweise aus WISO mit Tausenderpunkt (z. B. `10.081`). Ist die automatische Vergabe eingeschaltet, setzt das Kästchen **„Nummer automatisch aus dem Nummernkreis vergeben“** die nächste Nummer oberhalb der höchsten vergebenen.

Haben zwei Personen denselben Eintrag gleichzeitig bearbeitet, wird das zweite Speichern abgelehnt („geändert worden“); bitte die Seite neu laden und die Änderung wiederholen.

### 6.3 Archivieren statt Löschen

Einträge werden nicht gelöscht, sondern **archiviert** (Recht `members.archive`, Begründung erforderlich). Archivierte Einträge sind schreibgeschützt, erscheinen nur mit dem Statusfilter „archiviert“ und lassen sich mit **Wiederherstellen** zurückholen. Nach Ablauf der Aufbewahrungsfristen werden Einträge über die **Löschliste** anonymisiert (Abschnitt 6.8); anonymisierte Einträge lassen sich nicht wiederherstellen.

### 6.4 Export

Recht `members.export`; jeder Export wird im Audit-Protokoll vermerkt (ohne Inhalte).

- **Liste als PDF** bzw. **Auswahl als PDF (ab 0.9.2):** die eingestellten Spalten in derselben Reihenfolge, A4 quer,
  mit Filter und Sortierung wie auf dem Bildschirm. Im Kopf stehen Logo, Titel, die Filter in Worten, Sortierung, Stand
  und Anzahl; unten Seitenzahlen. Höchstens 5.000 Einträge – bei mehr bitte den Filter eingrenzen.
- **Liste als CSV** bzw. **Auswahl als CSV:** die gewählten Spalten, UTF-8, Semikolon getrennt, für Excel und LibreOffice. Zellen, die mit `=`, `+`, `-` oder `@` beginnen, erhalten ein vorangestelltes Hochkomma, damit ein Tabellenprogramm sie nicht als Formel ausführt.
- **WISO-Export:** Datei im Spaltenaufbau des WISO-Mitgliederexports, wahlweise für die gefilterte Liste oder die Auswahl, mit Zeichenkodierung und Datumsformat nach Wahl. Werte, die seit dem Import nicht geändert wurden, werden genau so ausgegeben, wie sie importiert wurden.
  - **Mit Formelschutz:** zum Weiterbearbeiten in Tabellenprogrammen.
  - **Rohdaten, verlustfrei:** ohne Formelschutz zum Einlesen in WISO; nur mit dem zusätzlichen Recht `members.import`. Voreinstellung Windows-1252; Reihenfolge und Schreibweise der Anführungszeichen wie in der importierten Datei. Diese Datei nicht in einem Tabellenprogramm öffnen.

### 6.5 Funktionen im Verein (ab 0.3.7)

Funktionen wie **Vorstand**, **Ehrenmitglied**, **Kassenprüfer** oder **Mitglied** legt der Verein selbst an:
**verein → Mitglieder → Funktionen** (Recht `members.functions`). Jede Funktion hat eine Bezeichnung, eine
Reihenfolge und kann deaktiviert werden; eine Funktion, die noch einem Mitglied zugeordnet ist, lässt sich nicht
löschen, nur deaktivieren.

Im Reiter **Funktionen** eines Mitglieds ordnen Sie beliebig viele Funktionen zu, jeweils mit **von** und **bis**
(beides freiwillig). Abgelaufene und künftige Funktionen bleiben als Verlauf sichtbar und sind als „nicht aktuell“ gekennzeichnet; so
lässt sich z. B. „Vorstand 2022–2026, seit 2010 Ehrenmitglied“ abbilden. Jede Änderung steht in der Historie. Der
Filter **Funktion (heute)** der Liste zeigt alle, die die Funktion am heutigen Tag innehaben.

### 6.6 Bankverbindung (ab 0.3.7)

Im Reiter **Bankverbindung** stehen IBAN, BIC, Kontoinhaber, Bank und Gültigkeit. Die **IBAN wird geprüft**
(Länge je Land und Prüfziffer) und **nur verschlüsselt gespeichert**; Liste und Maske zeigen sie gekürzt, z. B.
`DE89 … 3000`.

- **Ansehen** (gekürzt) mit dem Recht `members.bank.read`. **IBAN anzeigen** zeigt die vollständige IBAN; jeder
  Abruf steht im Audit-Protokoll.
- **Anlegen, ändern, löschen** mit dem Recht `members.bank.write`. Beim Ändern bleibt die IBAN unverändert, wenn Sie
  das Feld leer lassen.
- Eine Bankverbindung, zu der ein SEPA-Mandat erfasst ist, lässt sich **nicht löschen**; beenden Sie sie mit
  „Gültig bis“. Wechselt die IBAN bei einem schon genutzten Mandat, meldet die nächste Lastschrift den Wechsel an die
  Bank (§6.7).

### 6.7 SEPA-Lastschriftmandate (ab 0.4.2)

Im Reiter **Bankverbindung** steht unter den Bankverbindungen der Abschnitt **SEPA-Lastschriftmandate**. Das
unterschriebene Mandat bewahrt der Verein auf; in der Anwendung wird es **von Hand erfasst** (Entscheidung F-2).
Erfassen, bearbeiten, widerrufen und löschen darf, wer `members.bank.write` hat. Vorher muss die
**Gläubiger-Identifikationsnummer** des Vereins unter sys → Organisation eingetragen sein.

1. **„Mandat erfassen“** (es muss eine Bankverbindung vorhanden sein).
2. **Bankverbindung** wählen, **Datum der Unterschrift** eintragen, **Art** wählen: *wiederkehrend* (Beiträge) oder
   *einmalig*.
3. **Mandatsreferenz:** leer lassen, dann vergibt die Anwendung `Mitgliedsnummer-laufende Nummer`, z. B. `10.081-01`
   und beim zweiten Mandat `10.081-02` (Entscheidung F-1). Eine bestehende Referenz, z. B. aus WISO, tragen Sie von
   Hand ein: höchstens 35 Zeichen aus Buchstaben, Ziffern und `+ ? / - : ( ) . , '`, ohne Leerzeichen; jede Referenz
   gibt es nur einmal.
4. Optional **Nachweis** (z. B. Ablageort des Originals) und **Notiz**.

**Status:** *gültig*; *widerrufen* (mit Datum und Grund); *verfallen* – 36 Monate ohne Einzug, dann ist ein neues
Mandat nötig; *verbraucht* – ein einmaliges Mandat nach dem Einzug. Die Liste zeigt die letzte Nutzung und bis wann
das Mandat gültig ist.

- Nach dem ersten Einzug sind **Referenz, Art und Datum der Unterschrift fest**. Die Bankverbindung lässt sich noch
  wechseln; der nächste Einzug meldet den Wechsel an die Bank („Kontowechsel wird beim nächsten Einzug gemeldet“).
- **„Widerrufen“** ist endgültig. **„Löschen“** gibt es nur für nie genutzte Mandate (Erfassungsfehler).
- Jede Änderung steht im Audit-Protokoll, die IBAN dort nur gekürzt.

### 6.8 Löschliste und Auskunft (ab 0.5.5)

Die Anwendung löscht nichts selbst. Unter **Mitglieder → Löschliste** (Recht `privacy.deletions`) stehen die Fälle,
deren Frist nach dem Löschkonzept des Vereins abgelaufen ist:

- **Personen:** ausgetretene Mitglieder und Kontakte ohne Mitgliedschaft 3 Jahre nach Ende des Jahres von Austritt
  bzw. letzter Rechnung oder Zahlung (bei Kontakten ohne Vorgang: der Anlage). Beispiel: Austritt 31.03.2021 → fällig
  seit 01.01.2025. Maßgeblich ist das späteste dieser Jahre (Spalte „Grundlage“).
- **Bankverbindungen:** 14 Monate nach dem letzten Einzug bzw. dem Ende der Nutzung (Gültig bis, Austritt, Mandat
  widerrufen oder verfallen).
- **Anträge aus dem Mitgliederportal (ab 0.6.2):** abgelehnte und zurückgezogene Aufnahmeanträge und Anträge auf
  Beitragsänderung 6 Monate nach der Entscheidung (Abschnitt 11.6).
- **Buchhaltungsunterlagen (ab 0.9.3):** ein Eintrag je Kalenderjahr, z. B. „Buchhaltungsunterlagen 2027“, mit der Anzahl
  je Art. Rechnungen, Kontoumsätze, Kontoauszug-Importe, Belege, Lastschriftstapel und Mahnschreiben werden 8 Jahre nach
  Ende des Jahres fällig (für 2027 am 01.01.2036), Zuwendungen und Zuwendungsbestätigungen erst nach 10 Jahren (für 2027
  am 01.01.2038); derselbe Jahreseintrag erscheint dann ein zweites Mal. Unterlagen von Förderprojekten, deren
  „Aufbewahren bis“ noch nicht erreicht ist, bleiben außen vor und werden später im Eintrag ihres Jahres fällig.
  Gesperrt ist ein Jahr, solange es dort noch Rechnungsentwürfe, Rechnungen mit offenem Betrag, nicht festgeschriebene
  Buchungen, nicht abgeschlossene Lastschriftstapel, Mahnentwürfe oder (beim 10-Jahres-Teil) Entwürfe von
  Zuwendungsbestätigungen gibt.

So gehen Sie vor:

1. **Vorschlagen:** Eine Person prüft den Fall und klickt „Vorschlagen“, optional mit einem Hinweis. Fälle mit
   **Sperre** (z. B. offene Posten, Rechnungsentwurf, laufende Lastschrift, zahlt für ein anderes Mitglied) lassen sich
   erst vorschlagen, wenn der Grund erledigt ist.
2. **Freigeben:** Eine **zweite Person** mit demselben Recht öffnet „Offene Vorschläge“ und klickt „Freigeben“ →
   „Endgültig löschen“. Den eigenen Vorschlag kann man nicht freigeben.
3. **Zurückstellen:** Soll ein Fall (noch) nicht gelöscht werden, z. B. wegen eines laufenden Verfahrens, „Zurückstellen“
   mit Grund und Datum (höchstens 5 Jahre). Er erscheint ab diesem Datum wieder.

Bei einer **Person** werden Name (wird „Anonymisiert“), Anschrift, Geburtsdatum, Telefon, E-Mail, Notizen,
Zusatzfelder, Ansprechpartner und alle Bankdaten entfernt; der Eintrag wird archiviert. Nummer, Mitgliedszeitraum und
Funktionen bleiben ohne Personenbezug. Bei einer **Bankverbindung** werden IBAN, BIC, Kontoinhaber und Bank gelöscht
und ihre Mandate widerrufen; die Mandatsreferenz bleibt. Festgeschriebene Rechnungen und Umsätze behalten ihre eigene
Kopie bis zum Ende ihrer 8-jährigen Aufbewahrung. Der **Verlauf** zeigt, wer vorgeschlagen und freigegeben hat.

Bei **Buchhaltungsunterlagen** (ab 0.9.3) werden die Dateien (Rechnungs-PDF, E-Rechnung, Belegdateien, Kontoauszug-
Originale, Lastschriftdateien, PDFs von Mahnungen und Zuwendungsbestätigungen) und der Personenbezug gelöscht: Namen,
Anschriften, IBAN, Verwendungszwecke, Buchungstexte, Bemerkungen und die zugehörigen E-Mails; Begründungen lauten danach
„Bereinigt nach dem Löschkonzept“. Die **Verknüpfung zum Kontakt wird entfernt**: Die Unterlagen erscheinen nicht mehr
am Kontakt und lassen sich nicht mehr öffnen. Beträge, Daten, Nummern, Beitragsarten und Klassifikation bleiben und
zählen weiter in allen Auswertungen. Jahresabschlüsse werden nie gelöscht (sie enthalten keine Personendaten).

**Auskunft (PDF):** In der Mitgliedsmaske erzeugt „Auskunft (PDF)“ (Recht `privacy.disclosure`) eine Auskunft nach
Art. 15 DSGVO mit allen gespeicherten Angaben der Person, Bankverbindungen nur gekürzt. Das PDF wird nicht gespeichert;
jeder Abruf steht im Audit-Protokoll. Geben Sie es nur an die betroffene Person heraus.

### 6.9 Mitgliederstatistik (ab 0.7.0)

Unter Mitglieder → **Statistik** wählen Sie einen Zeitraum; **Stichtag** ist das Ende des Zeitraums. Die Seite zeigt:

- **Übersicht:** aktive Mitglieder am Stichtag, Eintritte und Austritte im Zeitraum. Aktiv ist, wer am Stichtag
  eingetreten und noch nicht ausgetreten ist; das Austrittsdatum ist der letzte Tag der Mitgliedschaft. Archivierte
  Kontakte zählen nicht mit. Mitglieder ohne Eintrittsdatum und mit Eintritt nach dem Stichtag werden darunter genannt.
- **Aufteilungen** des Bestands nach Personenart, Beitrag (am Stichtag gültige Zuordnungen, ohne Spenden), Funktion und
  Altersgruppe (Alter am Stichtag). Wer mehrere Beiträge oder Funktionen hat, zählt bei jeder mit.
- **Verlauf je Monat:** Bestand am Monatsende, Eintritte und Austritte.

Mit **„Mit dem Vorjahr vergleichen“** erscheinen die Werte desselben Zeitraums ein Jahr früher und die Veränderung.
Die Statistik lässt sich als **PDF**, **CSV** und **Excel** herunterladen; dafür ist das Recht „Mitglieder- und
Kontaktlisten exportieren“ (`members.export`) nötig, zum Ansehen genügt `members.read`.

### 6.10 Listen: Adressen, Geburtstage, Etiketten, Unterschriften (ab 0.7.4)

In der Mitgliederliste öffnet **„Listen“** (Recht `members.export`) einen Dialog. Die Liste entsteht aus dem aktuellen
Filter der Mitgliederliste bzw. aus den ausgewählten Einträgen; anonymisierte Kontakte erscheinen nie.

- **Adressliste** (PDF, CSV, Excel): Nummer, Name, Anschrift, auf Wunsch Telefon und E-Mail; sortiert nach Name, PLZ,
  Ortsteil oder Nummer.
- **Geburtstagsliste** (PDF, CSV, Excel) für einen Zeitraum (vorbelegt: nächster Monat, höchstens 366 Tage) mit
  Geburtstag, Wochentag und Alter. Runde Geburtstage (alle 10 Jahre, ab 75 alle 5 Jahre) sind markiert. Wer am 29.02.
  geboren ist, erscheint in Nicht-Schaltjahren am 28.02. Mit **„ohne Geburtsjahr“** entfallen Alter und Markierung.
- **Unterschriftenliste** (PDF, CSV, Excel) für die Mitgliederversammlung mit Feld für die Unterschrift; Titel und
  Untertitel sind frei wählbar.
- **Adressetiketten** (PDF) auf DIN-A4-Bögen mit 3 × 8 Etiketten (70 × 37 mm oder 70 × 36 mm). Bereits benutzte
  Etiketten eines angebrochenen Bogens lassen sich überspringen. Kontakte ohne vollständige Anschrift entfallen.

Eine Liste umfasst höchstens 5.000 Einträge. Jeder Download steht im Audit-Protokoll.

### 6.11 Rundschreiben und Verteiler (ab 0.7.4)

Unter Mitglieder → **Rundschreiben** (Recht `members.communicate`) schreiben Sie Vereinsmitteilungen und Newsletter.

**Art des Rundschreibens:**

- **Vereinsmitteilung** (z. B. Einladung zur Mitgliederversammlung): geht nur an Mitglieder, die nicht ausgetreten
  sind. Kontakte ohne Mitgliedschaft in der Auswahl werden übersprungen.
- **Newsletter/Werbung:** geht nur an Kontakte mit eingetragener, nicht widerrufener **Einwilligung** – auch an
  Mitglieder. Unter jeder Newsletter-E-Mail steht ein Hinweis, wie die Einwilligung widerrufen wird.

**Weg je Empfänger:** per E-Mail an eine gültige Adresse, sonst per **Brief** an die vollständige Anschrift. Wer am
Kontakt „immer per Brief“ eingestellt hat, erhält einen Brief; wer widersprochen hat („keine Rundschreiben“), erhält
nichts. Archivierte Kontakte und Kontakte ohne Adresse und Anschrift werden übersprungen; die Vorschau nennt den Grund.

**Ablauf:**

1. **Neues Rundschreiben** anlegen: auf der Seite Rundschreiben (alle Mitglieder), in der Mitgliederliste über
   **„Rundschreiben“** (übernimmt den aktuellen Filter) oder bei einem **Verteiler**.
2. Art, Anrede (förmlich „Sehr geehrte Frau …“ oder persönlich „Liebe Frau …“), **Betreff** und **Text** eingeben.
   Platzhalter: `{briefanrede}`, `{vorname}`, `{nachname}`, `{mitgliedsnummer}`, `{eintritt}`, `{vereinsname}`,
   `{beitrag}` und `{beitragsbetrag}` (heute gültige Beiträge, ohne Spenden). Unbekannte Platzhalter verhindern den
   Versand. Bankdaten stehen nie in Rundschreiben.
3. **Empfänger:** Filter der Mitgliederliste oder ein Verteiler. Einzelne Kontakte lassen sich über die Suche
   hinzufügen und in der Empfängerliste entfernen.
4. **Anhänge:** bis zu 5 PDF-Dateien, zusammen höchstens 10 MB; jede Datei wird auf Viren geprüft.
5. **Speichern**, dann die **Vorschau** prüfen: Anzahl per E-Mail und per Brief, nicht erreichte Kontakte mit Grund,
   Text für den ersten Empfänger. **Testmail an mich** schickt das Rundschreiben an die E-Mail-Adresse Ihres
   Benutzerkontos.
6. **Versenden …**: Sie bestätigen die Empfängerzahl. Hat sich die Auswahl seit der Vorschau geändert, wird der
   Versand abgelehnt. Das Rundschreiben erhält eine Nummer (`RS-Jahr-0001`), die E-Mails gehen in den Versand, die
   Empfängerliste wird festgehalten.
7. Für Briefempfänger: **Serienbrief (PDF) herunterladen** – je Empfänger ein Brief auf dem Briefpapier mit den
   Anhängen dahinter, jeder Brief beginnt auf einem neuen Blatt (Duplexdruck). Danach **„Briefe gedruckt“**.

Ein Entwurf lässt sich mit Grund **verwerfen**; ein versendetes Rundschreiben lässt sich nicht zurücknehmen. Die Seite
eines versendeten Rundschreibens zeigt je Empfänger den Weg und den Stand (versendet, fehlgeschlagen, Brief zu drucken
bzw. gedruckt).

**Verteiler:** In der Mitgliederliste speichert **„Als Verteiler speichern“** den aktuellen Filter unter einem Namen
(z. B. „Vorstand“ über die Funktion). Ein Verteiler wird bei jedem Rundschreiben neu ausgewertet. Auf der Seite
Rundschreiben lassen sich Verteiler umbenennen und löschen; versendete Rundschreiben behalten den Namen.

**Am Kontakt** zeigt der Reiter **Kommunikation** den Weg für Rundschreiben („E-Mail, sonst Brief“, „immer per
Brief“, „keine Rundschreiben“) und die **Einwilligung in Newsletter** mit Datum, Herkunft (z. B. „Anmeldebogen“) und
Widerruf. Ändern mit `members.write`; jede Änderung steht in der Historie. Darunter stehen die erhaltenen
Rundschreiben; jedes versendete Rundschreiben erscheint auch in der Historie des Kontakts.

**Aufbewahrung:** Drei Jahre nach Ende des Versandjahres erscheint ein Rundschreiben in der **Löschliste**. Nach der
Freigabe werden Text, Anhänge, Empfängerliste, E-Mails und die Einträge in der Historie gelöscht; Nummer, Betreff,
Versanddatum und Anzahlen bleiben. Beim Anonymisieren eines Kontakts werden seine Empfängerangaben und seine
Einwilligung geleert. Die Auskunft nach Art. 15 DSGVO nennt Weg, Einwilligung und erhaltene Rundschreiben.

**Ein Brief je Haushalt** (ab 0.7.5): Mit dem Kästchen im Entwurf bekommt in jedem Haushalt (6.13) nur eine Person
einen Brief: zuerst ein Elternteil, dann Partner/in, sonstige, zuletzt Kinder. Die übrigen erscheinen in der Vorschau
als übersprungen mit dem Hinweis, wer den Brief erhält. E-Mails gehen weiter an jede Person.

### 6.12 Gruppen und Abteilungen (ab 0.7.5)

Unter Mitglieder → **Gruppen** pflegt der Verein Abteilungen, Gruppen, Mannschaften oder Kurse (Recht
`members.functions`, wie bei den Funktionen). Je Gruppe: Bezeichnung (eindeutig), **Art** (frei, z. B. „Abteilung“),
optional eine **übergeordnete Gruppe** (z. B. Abteilung Sport › Schwimmen, höchstens 5 Ebenen), Leitung als Hinweis,
Reihenfolge und aktiv/deaktiviert. Gruppen mit Zuordnungen oder Untergruppen lassen sich nicht löschen, nur
deaktivieren. Die Zahl „heute zugehörig“ führt zur gefilterten Mitgliederliste.

Im Reiter **Gruppen** der Mitgliedsmaske ordnen Sie Gruppen mit Zeitraum zu (Recht `members.write`); mehrere Gruppen
sind möglich, jede Änderung steht in der Historie. Der Filter **„Gruppe (heute, mit Untergruppen)“** der
Mitgliederliste – und damit Verteiler, Rundschreiben und Listen – findet alle, die heute der Gruppe oder einer ihrer
Untergruppen angehören.

### 6.13 Haushalte und gesetzliche Vertretung (ab 0.7.5)

Im Reiter **Familie & Vertretung**:

- **Haushalt:** fasst Personen ausdrücklich zusammen, z. B. eine Familie; er wird nie aus Nachnamen oder Anschrift
  abgeleitet. **Neuen Haushalt anlegen** (Bezeichnung, z. B. „Familie Beispiel“, und Ihre Rolle) oder **Bestehendem
  Haushalt zuordnen** (Suche nach Bezeichnung oder Person). Rollen: Elternteil, Partner/in, Kind, sonstige. Ein
  Kontakt gehört höchstens einem Haushalt an, ein Haushalt umfasst höchstens 30 Personen; verlässt die letzte Person
  den Haushalt, wird er aufgelöst. **Beiträge bleiben je Person** – Familienbeiträge rechnen Sie wie bisher über einen
  Familien-Pooleintrag und einen abweichenden Zahler ab (I-3). Filter **„Haushalt“** in der Mitgliederliste, Liste
  **„Haushalte“** unter „Listen“.
- **Gesetzliche Vertretung:** bis zu zwei Vertretungen je Person, entweder ein **vorhandener Kontakt** (dessen
  Anschrift und Erreichbarkeit gelten) oder **frei erfasst** (Name Pflicht, Anschrift, E-Mail, Telefon), mit
  Beziehung (z. B. Mutter, Vormund). Dazu **„Zustimmung zur Mitgliedschaft erteilt am“**. Ist eine Person unter 18
  Jahren (nach Berliner Datum) ohne Vertretung eingetragen, zeigt die Mitgliedsmaske oben einen Hinweis; der Filter
  **„Minderjährig ohne gesetzliche Vertretung“** findet alle. Bei einem verknüpften Kontakt steht in dessen Maske
  „Gesetzliche Vertretung für …“. Wird ein Aufnahmeantrag aus dem Mitgliederportal angenommen, wird die Vertretung aus
  dem Antrag übernommen; als Zustimmung gilt der Tag, an dem sie den Antrag bestätigt hat.

Jede Änderung steht in der Historie. Beim Anonymisieren (6.8) entfallen die eigenen Vertretungen, das
Zustimmungsdatum und die Haushaltszugehörigkeit; Gruppen und Ehrungen bleiben wie die Funktionen.

### 6.14 Ehrungen und Jubiläen (ab 0.7.5)

Unter Mitglieder → **Ehrungen** pflegt der Verein die **Ehrungsarten** (Recht `members.functions`), z. B. Ehrennadel
Silber, Urkunde, Ehrenmitgliedschaft, optional mit **„ab Jahren Mitgliedschaft“**. Verliehene Arten lassen sich nicht
löschen, nur deaktivieren. Darunter stehen die **Jubiläumsjahre** (Voreinstellung 10, 25, 40, 50, 60).

Im Reiter **Ehrungen** der Mitgliedsmaske tragen Sie Ehrungen mit Datum der Verleihung und Bemerkung ein (Recht
`members.write`; mehrere möglich, kein Datum in der Zukunft, Verlauf in der Historie). Dort steht auch das
**anrechenbare Eintrittsdatum** (optional): Bei Wiedereintritt nach einer Unterbrechung zählt für Jubiläen dieses
Datum statt des Eintrittsdatums.

Unter „Listen“ in der Mitgliederliste:

- **Jubiläumsliste** (PDF, CSV, Excel) für einen Zeitraum (vorbelegt: dieses Jahr, höchstens 366 Tage): alle
  Mitglieder, deren Mitgliedschaft im Zeitraum eine der Jubiläumsdauern erreicht, mit Datum, Jahren, verliehenen
  Ehrungen und **möglicher Ehrung** (aktive Ehrungsarten, deren „ab Jahren“ erreicht ist und die die Person noch nicht
  hat). Wer vor dem Jubiläumstag ausgetreten ist, erscheint nicht.
- **Ehrungen** (PDF, CSV, Excel): verliehene Ehrungen, wahlweise einer Art und eines Zeitraums.

Der Filter **„Ehrung erhalten“** der Mitgliederliste findet alle mit einer bestimmten Ehrung.

## 7. Import

**verein → Mitglieder → Import** (Recht `members.import`). Unter **Importformat** wählen Sie:

- **WISO MeinVerein Desktop – Mitgliederstammdaten:** der Mitgliederexport aus WISO Mein Verein (CSV mit den
  WISO-Spaltennamen), beschrieben in diesem Abschnitt;
- **Mitgliederliste (CSV mit Kopfzeile):** eine einfache Liste mit 16 Spalten, siehe 7.1.

Beide Importe ändern nichts, bevor Sie ausdrücklich übernehmen.

1. **Datei hochladen:** CSV-Datei (höchstens 20 MB), **Zeichenkodierung** und **Datumsformat** wählen. WISO MeinVerein exportiert in **Windows-1252** (Voreinstellung). Beginnt die Datei mit einer UTF-8-Kennung (BOM), wird sie unabhängig von der Auswahl als UTF-8 gelesen. Die WISO-Schreibweise, in der Anführungszeichen innerhalb eines Werts nicht verdoppelt sind, wird erkannt und im Probelauf als Hinweis genannt.
2. **Probelauf:** Die Seite zeigt Dateiname, Prüfsumme, Zeilenzahl und Hinweise zur Datei, darunter die Zählung **neu anlegen, aktualisieren, unverändert, übersprungen, zu prüfen, fehlerhaft**. Ein Klick auf eine Zahl zeigt die betroffenen Zeilen mit Meldungen und den geplanten Änderungen (vorher/nachher).
3. **ART zuordnen:** Jeder in der Datei vorkommende Wert von ART wird einmal einer Bedeutung zugeordnet (Mitglied oder Kontakt, Person oder Organisation). Vorbelegt ist die Festlegung des Vereins: **1 = natürliche Person, 0 = juristische Person, beide Mitglied**. Andere Werte bleiben „zu prüfen“, bis Sie sie zuordnen. Eine geänderte Zuordnung wird für den nächsten Import vorgeschlagen.
4. **Vorhandene Einträge:** Ein Eintrag gilt als vorhanden, wenn er denselben WISO-DBINDEX hat. Für Abweichungen wählen Sie: **zur Prüfung vormerken** (Standard, nichts wird geändert), **überspringen** oder **mit Werten der Datei aktualisieren**. Nur wenn Sie es ausdrücklich ankreuzen, werden Zeilen ohne DBINDEX-Treffer über eine **gleiche Nummer** zugeordnet. Gleiche E-Mail-Adresse oder gleicher Name mit Geburtsdatum erscheinen nur als **Hinweis** und werden nie automatisch zusammengeführt.
5. **Probelauf aktualisieren**, Ergebnis prüfen, dann **„… Einträge übernehmen“**. Die Übernahme geschieht ganz oder gar nicht. Hat sich der Bestand seit dem Probelauf geändert, wird sie abgelehnt und der Probelauf neu berechnet.
6. **Ergebnisbericht (CSV)** bzw. **Fehlerbericht (CSV)** enthalten jede Zeile bzw. nur die problematischen Zeilen mit Meldungen.

**Gut zu wissen:**

- Fehlerhafte Zeilen (z. B. Austritt vor Eintritt, zu lange Werte, doppelte Nummer oder doppelter DBINDEX in der Datei, nicht lesbare Zeichen) werden nicht übernommen; alle anderen schon.
- Originalwerte bleiben erhalten: Unveränderte Felder gehen beim WISO-Export Zeichen für Zeichen so hinaus, wie sie kamen. Es gibt keine stillen Umwandlungen. Der Export „Rohdaten, verlustfrei“ übernimmt auch Reihenfolge, Schreibweise der Anführungszeichen, Zeilenende und Dateiende der importierten Datei; ohne Änderungen in der Anwendung entsteht eine Datei, die dem Original Byte für Byte gleicht.
- **Abnahme des Imports** auf dem eigenen System: Prüfliste `docs/ABNAHME_AT-01.md`.
- Ein erneuter Import derselben Datei erzeugt keine Dubletten, sondern meldet die Einträge als „unverändert“.
- **Verwerfen** löscht Probelauf und hochgeladene Datei. Nach der Übernahme bleibt die Originaldatei geschützt gespeichert, bis Sie sie mit **Originaldatei löschen** entfernen; der Bericht bleibt erhalten.
- **Automatische Löschung** (Entscheidung OE-17): Die Originaldatei wird **90 Tage nach dem Hochladen** automatisch gelöscht; die Importseite nennt das Datum. Ein bis dahin nicht übernommener Import wird dabei verworfen, weil sich die Vorschau ohne Datei nicht mehr übernehmen lässt – laden Sie die Datei in diesem Fall neu hoch. Bericht und übernommene Daten bleiben erhalten.
- Fehlt im Import eine Nummer und ist die automatische Vergabe eingeschaltet, vergibt der Import die nächste Nummer und weist im Probelauf darauf hin.
- Die WISO-Zusatzfelder **INDIVIDUELL1–20 werden nicht übernommen** (Festlegung des Vereins; benötigte Felder legt der Verein in der Anwendung an). Enthält die Datei dort Werte, nennt der Probelauf sie als Hinweis. Die Werte bleiben in der Importquelle erhalten und gehen beim Rohdatenexport wieder hinaus, solange in der Anwendung für dieses Feld kein eigener Wert gepflegt ist.
- Ein unbekannter **Familienstatus** oder ein **AKTIVBIS vor AKTIVVON** wird als Warnung gemeldet und unverändert übernommen.

### 7.1 Mitgliederliste (CSV, ab 0.3.7)

Erwartet wird eine CSV-Datei mit **Semikolon** und einer **Kopfzeile** mit diesen Spalten (Reihenfolge beliebig,
Groß- und Kleinschreibung egal; nur **Name** ist Pflicht):

`Mitgliedsnummer;Anrede;Name;Vorname;Straße;PLZ;Ort;Ortsteil;Telefon;E-Mail;Geb.Datum;Kategorie;Beginn der Mitgliedschaft;Ende der Mitgliedschaft;IBAN;Spende`

| Spalte | Wird zu | Regeln |
|---|---|---|
| Mitgliedsnummer | Nummer des Mitglieds | Schreibweise bleibt erhalten; leer: automatische Vergabe, wenn eingeschaltet |
| Anrede | Anrede | „Firma“, „Verein“ oder „Organisation“ legen eine **Organisation** an, alles andere eine Person |
| Name, Vorname, Straße, PLZ, Ort, **Ortsteil**, Telefon, E-Mail | Stammdaten | PLZ bleibt Text (führende Null) |
| Geb.Datum, Beginn/Ende der Mitgliedschaft | Geburtsdatum, Eintritt, Austritt | `TT.MM.JJJJ` (auch `T.M.JJJJ`); Ende nicht vor Beginn |
| **Kategorie** | **Funktionen** (6.5) | mehrere durch Komma getrennt, z. B. „Vorstand, Mitglied“ |
| **IBAN** | **Bankverbindung** (6.6) | wird geprüft und verschlüsselt gespeichert; eine ungültige IBAN ist eine Warnung, die übrigen Angaben werden übernommen, die Bankverbindung nicht |
| **Spende** | **zzgl. Betrag** der Beitragszuordnung | z. B. `12,50`; nicht negativ |

Alle Zeilen werden als **Mitglieder** angelegt. Excel „CSV UTF-8“ wird automatisch erkannt (Voreinstellung UTF-8);
für „CSV (Trennzeichen-getrennt)“ wählen Sie Windows-1252. Unbekannte Spalten werden als Hinweis genannt und nicht
übernommen.

**Einstellungen im Probelauf:**

1. **Kategorie → Funktion:** Jeder vorkommende Wert wird einer vorhandenen Funktion zugeordnet, als **neue Funktion
   angelegt** oder **nicht übernommen**. Vorbelegt ist eine Funktion gleichen Namens, sonst „neu anlegen“. Die
   Funktionen erhalten beim Import kein Von-/Bis-Datum; vorhandene Funktionen eines Mitglieds bleiben unberührt.
2. **Eintrag aus dem Pool (Tarif)** und **Datum der ersten Rechnung:** Neue Mitglieder **ohne** bestehende
   Beitragszuordnung erhalten diesen Tarif; die Spalte „Spende“ wird ihr zzgl. Betrag. Die Zuordnung beginnt mit dem
   Eintritt (ohne Eintrittsdatum mit dem gewählten Datum, sonst heute); die erste Rechnung kommt zum gewählten
   Datum, frühestens zum Beginn der Zuordnung (leer: zum Beginn). Ein Abrechnungsbeginn (Stichtag, §8.5) gilt
   zusätzlich. Wer schon
   ausgetreten ist, erhält keine Zuordnung. Abweichende Tarife (z. B. ermäßigt) ändern Sie danach in der
   Mitgliedsmaske. **Ohne Auswahl entsteht keine Zuordnung;** stehen Spenden in der Datei, weist der Probelauf
   darauf hin. Bestehende Zuordnungen ändert der Import nie; weicht die Spende ab, erscheint eine Warnung.
3. **Vorhandene Einträge:** Vorhanden ist ein Eintrag, den ein früherer Import dieser Liste mit derselben
   Mitgliedsnummer angelegt hat. Gehört die Nummer einem anderen Eintrag (z. B. aus dem WISO-Import), bleibt die
   Zeile „zu prüfen“, bis Sie die **Zuordnung über die Mitgliedsnummer** ausdrücklich ankreuzen. Für Abweichungen
   gelten dieselben Modi wie beim WISO-Import.

**Rechte:** Für die Übernahme braucht es neben `members.import` auch die Rechte für das, was der Import anlegt:
`members.functions` für neue Funktionen, `members.bank.write` für IBAN, `contributions.write` für
Beitragszuordnungen. Fehlt eines, nennt die Seite es, und die Übernahme ist gesperrt.

**Datenschutz:** Die hochgeladene Datei wird verschlüsselt gespeichert und wie beim WISO-Import nach 90 Tagen
gelöscht. Probelauf, Bericht und Audit-Protokoll zeigen die IBAN nur gekürzt. Für Tests nur erfundene Dateien
verwenden.

## 8. Beiträge und Spenden

**verein → Beiträge → Beiträge und Spenden** (Recht `contributions.read` zum Ansehen, `contributions.write` zum Ändern). Die Seite hat drei Reiter. Zugeordnet werden Beiträge in der Mitgliedsmaske (Abschnitt 8.4).

> Am Datum „Nächste Rechnung“ entsteht die Rechnung automatisch als **Entwurf** (Abschnitt 8.5). Nach der Freigabe wird sie festgeschrieben und auf Ihren Anstoß versendet (Abschnitte 8.5 und 8.6).

### 8.1 Pool: Beiträge und Spenden

Der Pool enthält frei benannte Einträge, z. B. „Normaltarif“, „Ermäßigt“, „Familie“ oder „Spende“. Jeder Eintrag hat:

- **Bezeichnung** und **Art** (Beitrag oder Spende) sowie eine Beschreibung, z. B. für wen er gilt.
- **Betrag** ab einem Datum. Bei Spenden ohne festen Betrag tragen Sie 0,00 € ein; der Betrag der Person kommt bei der Zuordnung als „zzgl. Betrag“ hinzu.
- **Intervall** als Vorgabe für neue Zuordnungen: monatlich, vierteljährlich, halbjährlich, jährlich oder einmalig.
- **Ausschlussgruppe** (optional): Einträge mit derselben Gruppe, z. B. „Grundbeitrag“ für Normaltarif und Ermäßigt, schließen sich bei einer Person zeitlich aus. Eine Überschneidung ist nur mit Begründung möglich.
- **Zahlungsart** und **Textbaustein** als Vorgabe (leer: der jeweilige Standard).
- **Abrechnungszeitraum (laut Satzung):** siehe unten.

**Abrechnung individuell oder nach Geschäftsjahr** (Festlegung B-4): Weil jede Satzung den Eintritt im laufenden Jahr anders regelt, stellen Sie das je Pooleintrag ein.

- **individuell ab „Nächste Rechnung“** (Voreinstellung): Jeder Zeitraum beginnt am Datum „Nächste Rechnung“ und dauert ein Intervall, z. B. 15.08.2027–14.08.2028. Es wird immer der volle Betrag berechnet.
- **nach Geschäftsjahr:** Die Zeiträume folgen dem Geschäftsjahr, dessen Beginnmonat die Administration unter sys → Organisation pflegt (Kalenderjahr = Januar). Je nach Intervall beginnt ein Zeitraum zu Beginn des Geschäftsjahres, Halbjahres, Quartals oder Monats. Beginnt die Zuordnung unterjährig, z. B. beim Eintritt am 15.08., reicht die erste Rechnung bis zum Ende des Geschäftsjahres bzw. Rasterzeitraums, danach folgen volle Zeiträume.
  - **Unterjähriger Beginn (z. B. Eintritt):** wie der Anteil berechnet wird. Beispiel Eintritt 15.08., jährlich, Geschäftsjahr = Kalenderjahr, Betrag 36,00 €:

    | Regel | Anteil | Betrag |
    |---|---|---|
    | keine – voller Betrag des Zeitraums | 12/12 | 36,00 € |
    | monatsweise – der angefangene Monat zählt voll | 5/12 (August–Dezember) | 15,00 € |
    | monatsweise – ab dem Folgemonat | 4/12 (September–Dezember); Beginn am 1. zählt den Monat | 12,00 € |
    | je angefangenes Quartal | 6/12 | 18,00 € |
    | je angefangenes Halbjahr | 6/12 | 18,00 € |
    | taggenau | 139/365 Tage | 13,71 € |

  - **Beitragsfrei bei Beginn in den letzten Monaten des Geschäftsjahres:** z. B. „in den letzten 3 Monaten“ für eine Satzungsregel wie „Bei Eintritt ab 1. Oktober ist das laufende Jahr beitragsfrei“. Für diesen ersten Zeitraum entsteht keine Rechnung.
  - **Persönlichen zzgl. Betrag ebenfalls anteilig berechnen** (Voreinstellung ja).
  - Gerundet wird kaufmännisch auf den Cent. Einmalige Beträge werden nicht anteilig berechnet.
- Beim **Austritt** gibt es keine Erstattung (Festlegung B-5): Bereits abgerechnete Zeiträume bleiben unverändert.
- Eine Umstellung wirkt ab der nächsten Rechnung der Zuordnungen; bereits erzeugte Entwürfe ändern sich erst mit **Neu berechnen** (Abschnitt 8.5). Liegt die nächste Rechnung nach einer Umstellung nicht am Beginn eines Geschäftsjahres bzw. Rasterzeitraums, wird dieser erste Zeitraum anteilig berechnet.

Beispiele:

| Verein | Einrichtung im Pool | Zuordnung |
|---|---|---|
| Normaltarif 40 €, ermäßigt 20 € für Rentner, Arbeitslose, Schüler und Studenten | „Normaltarif“ 40,00 € und „Ermäßigt“ 20,00 €, beide jährlich, Gruppe „Grundbeitrag“ | je Person einer der beiden Einträge |
| 30 €, für Geringverdiener 15 € | „Jahresbeitrag“ 30,00 € und „Ermäßigt“ 15,00 €, Gruppe „Grundbeitrag“ | wie oben |
| Grundbetrag 18 €, jede Person gibt individuell etwas dazu | „Grundbetrag“ 18,00 € | je Person „zzgl. Betrag“, z. B. 7,50 € → 25,50 € |

**Betrag ändern:** Über **Betrag ändern** legen Sie einen neuen Betrag **ab einem Datum** an (frühestens heute). Rechnungen mit einem Rechnungsdatum davor behalten den alten Betrag; es gibt keine rückwirkende Änderung. Künftige Beträge lassen sich wieder löschen, bereits gültige nicht. Unter **Betragsversionen** steht der vollständige Verlauf.

Einträge, die Personen zugeordnet sind, lassen sich nicht löschen, nur **deaktivieren**. Deaktivierte Einträge lassen sich nicht neu zuordnen; bestehende Zuordnungen bleiben.

### 8.2 Zahlungsarten

Eine Zahlungsart hat eine Bezeichnung, eine Zahlungsweise (Überweisung, Barzahlung oder **SEPA-Lastschrift**, ab 0.4.2) und ein **Zahlungsziel in Tagen**. Die Fälligkeit ist das Rechnungsdatum plus Zahlungsziel. Vorbelegt ist „Überweisung 30 Tage“. Genau eine Zahlungsart ist **Standard**. Für Lastschriften legen Sie eine eigene Zahlungsart an, z. B. „Lastschrift 14 Tage“, und wählen sie im Pooleintrag oder in der Beitragszuordnung. Bei der Lastschrift ist die Fälligkeit zugleich der **Einzugstag**: mindestens Rechnungsdatum plus Frist der Vorabinformation (Abrechnungseinstellungen, Voreinstellung 5 Tage), verschoben auf den nächsten Bankarbeitstag. Festschreiben geht nur mit einem am Fälligkeitstag gültigen Mandat (§6.7) und mit IBAN und Gläubiger-ID des Vereins (sys → Organisation). Das PDF zeigt dann statt Überweisungskasten und GiroCode den Kasten „Zahlung per SEPA-Lastschrift“ mit Betrag, Einzugstag, gekürzter IBAN, Mandatsreferenz und Gläubiger-ID; damit ist die Rechnung die **Vorabinformation** (Pre-Notification, Entscheidung F-3). In Textbausteinen stehen dafür die Platzhalter `{mandatsreferenz}`, `{glaeubiger_id}` und `{einzugsdatum}` zur Verfügung.

### 8.3 Textbausteine

Ein Textbaustein enthält die Texte einer Beitragsrechnung: Titel, Positionsbezeichnung, Einleitung, Zahlungshinweis und Schluss. Vorbelegt ist der Baustein „Standard“. In den Texten stehen **Platzhalter** in geschweiften Klammern, z. B. `{name}`, `{tarif}`, `{zeitraum_von}`, `{betrag}`, `{faelligkeit}`. Die vollständige Liste zeigt der Bearbeitungsdialog unter **Verfügbare Platzhalter**.

- Nur diese Namen sind erlaubt. Ein unbekannter Name oder eine einzelne Klammer verhindert das Speichern.
- `{vereins_iban}` setzt die IBAN aus sys → Organisation ein (ab 0.3.3). `{mandatsreferenz}` hat erst ab Phase 0.4 einen Wert; ein Textbaustein damit wird mit einem Hinweis gespeichert, eine Rechnung damit lässt sich aber noch nicht festschreiben.
- **Vorschau** zeigt den Text mit erfundenen Beispielwerten, ohne zu speichern.

### 8.4 Beiträge eines Mitglieds

In der Mitgliedsmaske zeigt der Reiter **Beiträge & Spenden** alle laufenden und künftigen Zuordnungen, auf Wunsch auch die beendeten. Zu jeder Zuordnung steht die **nächste Rechnung**: Datum, Betrag (Betrag des Pooleintrags an diesem Datum zuzüglich des persönlichen Betrags), Abrechnungszeitraum und Fälligkeit; bei anteiliger Berechnung nach Geschäftsjahr mit dem Anteil, z. B. „anteilig 5 von 12 Monaten“.

**Beitrag oder Spende zuordnen** (Recht `contributions.write`):

- **Beitrag/Spende aus dem Pool** und **zzgl. Betrag** (persönlicher Betrag, Voreinstellung 0,00 €).
- **Intervall:** leer = Vorgabe des Pooleintrags.
- **Beginn**, **Ende** (optional) und **Nächste Rechnung**. Der Abrechnungszeitraum beginnt am Datum der nächsten Rechnung und dauert ein Intervall, z. B. 01.01.2027–31.12.2027 bei jährlich. Nach jeder Rechnung rückt das Datum um ein Intervall weiter. Bei Pooleinträgen „nach Geschäftsjahr“ endet der Zeitraum am Ende des Geschäftsjahres bzw. Rasterzeitraums (Abschnitt 8.1). Leer = am Beginn. Für den 31. eines Monats gilt in kürzeren Monaten der letzte Tag des Monats.
- **Zahlung durch:** leer = das Mitglied selbst; sonst einen anderen Kontakt suchen, z. B. ein Elternteil.
- **Zahlungsart** und **Textbaustein:** leer = Vorgabe des Pooleintrags bzw. Standard.
- Derselbe Pooleintrag kann einer Person nicht zweimal im selben Zeitraum zugeordnet werden. Bei Einträgen derselben Ausschlussgruppe erscheint das Feld **Begründung für die Überschneidung**.

Weitere Aktionen:

- **Ändern ab …:** z. B. Wechsel von Normaltarif zu Ermäßigt oder ein anderer persönlicher Betrag ab einem Datum. Die bisherige Zuordnung endet am Vortag und bleibt als früherer Stand sichtbar; die neue beginnt am Datum. Ein vor dem Datum begonnener Zeitraum wird von der bisherigen Zuordnung ganz abgerechnet (keine Erstattung), auch wenn seine Rechnung noch aussteht. Die neue Zuordnung rechnet deshalb erst danach ab: Bleibt „Nächste Rechnung“ leer, setzt die Anwendung das passende Datum ein (Beispiel: jährlich ab 01.01., Wechsel ab 01.07. → erste Rechnung der neuen Zuordnung am 01.01. des Folgejahres). Ein früheres Datum wird abgewiesen, damit kein Zeitraum doppelt abgerechnet wird. Dasselbe gilt beim **Korrigieren** der bisherigen oder der neuen Zuordnung.
- **Beenden:** letzter Tag der Zuordnung, z. B. beim Austritt. Liegt die nächste Rechnung danach, entfällt sie. Bereits abgerechnete Zeiträume bleiben; das Ende darf deshalb nicht vor dem Beginn eines schon abgerechneten Zeitraums liegen (vorher die Rechnung verwerfen).
- **Korrigieren:** Erfassungsfehler berichtigen, ohne einen früheren Stand anzulegen. Bestehen schon Rechnungen, bleiben Pooleintrag und Intervall fest und der Beginn darf nicht nach dem ersten abgerechneten Zeitraum liegen; für solche Änderungen **Ändern ab …** verwenden. Ein geänderter zzgl. Betrag wirkt auf künftige Rechnungen; einen offenen Entwurf übernimmt **Neu berechnen** (Abschnitt 8.5).
- **Löschen:** nur für irrtümlich angelegte Zuordnungen ohne Rechnungen (auch verworfene zählen). Eine Zuordnung mit Nachfolger bleibt erhalten.

Wer Rechnungen sehen darf (Abschnitt 8.5), findet darunter die **Rechnungen** des Mitglieds, auch solche, die es als Zahler für andere erhält, mit denselben Aktionen wie auf der Seite Rechnungsentwürfe.

Archivierte Kontakte erhalten keine neuen Zuordnungen. Alle Aktionen stehen im Audit-Protokoll.

### 8.5 Rechnungen

**verein → Beiträge → Rechnungen** (Recht `billing.prepare` zum Erzeugen, Neu berechnen und Verwerfen, `billing.approve` zum Freigeben und Festschreiben, `invoices.cancel` zum Stornieren, `invoices.send` zum Versenden; ansehen darf, wer eines davon hat). Festlegung des Vereins: Die nächste Rechnung erzeugt sich selbst, und zwar als **Entwurf zur Freigabe** (B-12).

**So entstehen Entwürfe:** Jeden Morgen (gegen 05:23 Uhr) prüft die Anwendung alle Zuordnungen. Ist das Datum „Nächste Rechnung“ erreicht, entsteht für den Zeitraum ein Entwurf über den Betrag des Pooleintrags an diesem Datum zuzüglich des persönlichen Betrags (nach Geschäftsjahr bei unterjährigem Beginn anteilig, Abschnitt 8.1), an den Zahler bzw. das Mitglied, mit Fälligkeit nach der Zahlungsart. Danach rückt „Nächste Rechnung“ um ein Intervall weiter; bei „einmalig“ und nach dem Ende der Zuordnung entfällt sie. Sind mehrere Zeiträume fällig (z. B. nach einer Korrektur), entsteht je Zeitraum ein Entwurf. Wer Rechnungsentwürfe sehen darf, erhält eine Benachrichtigung. **Fällige jetzt erzeugen** startet denselben Lauf sofort.

**Beitragsfrei (z. B. Ehrenmitglieder):** Beträgt die Summe 0,00 €, entsteht **keine Rechnung** (Festlegung B-10); „Nächste Rechnung“ rückt trotzdem weiter. Die Übersicht zeigt diese Zeiträume unter „Heute fällig“ gesondert. Mit einem persönlichen zzgl. Betrag entsteht eine Rechnung über diesen Betrag. Jeder Zeitraum wird je Zuordnung nur einmal abgerechnet, auch wenn beide Läufe gleichzeitig arbeiten.

**Stand:** Anzahl und Summe der Entwürfe und der freigegebenen Rechnungen, was heute fällig, aber noch nicht erzeugt ist, und die **Fälle zur Prüfung**. Für diese Fälle entsteht kein Entwurf, und „Nächste Rechnung“ bleibt stehen, bis Sie den Fall geklärt haben:

| Fall | Bedeutung | Abhilfe |
|---|---|---|
| Kein Betrag am Rechnungsdatum | Der Pooleintrag hat an diesem Datum noch keinen Betrag | Betrag ab einem früheren Datum anlegen oder „Nächste Rechnung“ korrigieren |
| Zu viele offene Zeiträume | Mehr als 12 Zeiträume ab dem Abrechnungsbeginn wären nachzuholen, z. B. nach einem Import mit altem Datum | Abrechnungsbeginn setzen (unten) oder „Nächste Rechnung“ der Zuordnung prüfen und korrigieren |
| Kontakt bzw. Zahler archiviert | Das Mitglied oder der abweichende Zahler ist archiviert | Zuordnung beenden oder Zahler ändern |

**Rechnungen:** Die Liste zeigt nach Status gefiltert (Entwürfe, Freigegeben, Festgeschrieben, Storniert, Verworfen, Zu versenden, Alle) Mitglied und abweichenden Zahler, Beitrag und Zeitraum, Rechnungsnummer bzw. geplantes Rechnungsdatum und Fälligkeit, Betrag (bei zzgl. Betrag mit Aufteilung, bei anteiliger Berechnung mit dem Anteil) und Herkunft (automatisch oder von Hand angestoßen). Suche nach Name, Mitgliedsnummer oder Rechnungsnummer.

- **Freigeben:** einzeln oder mehrere ausgewählte Entwürfe auf einmal. Wurde ein ausgewählter Entwurf zwischenzeitlich geändert, wird er übersprungen und gemeldet.
- **Freigabe zurücknehmen:** setzt eine freigegebene Rechnung wieder auf Entwurf (nur vor der Festschreibung).
- **Neu berechnen:** übernimmt in einen Entwurf den aktuellen Stand von Zuordnung und Pool (z. B. nach Korrektur des zzgl. Betrags oder des Zahlers). Freigegebene Rechnungen werden nicht neu berechnet.
- **Verwerfen** mit Grund. Mit **Zeitraum erneut abrechnen** wird „Nächste Rechnung“ auf diesen Zeitraum zurückgesetzt; nach der Korrektur der Zuordnung entsteht der Entwurf beim nächsten Lauf neu. Das geht nur bei der jeweils letzten Rechnung einer Zuordnung. Ohne dieses Häkchen bleibt der Zeitraum unberechnet. Verworfene Rechnungen bleiben mit Grund sichtbar. Festgeschriebene Rechnungen lassen sich nicht verwerfen, nur stornieren.
- **Festschreiben** (ab 0.3.3, Festlegungen S-1 und S-3): einzeln oder mehrere ausgewählte freigegebene Rechnungen auf einmal, jeweils nach einer Bestätigung. Die Rechnung erhält ihre **Rechnungsnummer** aus dem Nummernkreis ihres Dokumenttyps, z. B. `BR-2027-00001` für eine Beitragsrechnung; die Nummern sind je Jahr fortlaufend und **lückenlos**. Rechnungsdatum ist der Tag der Festschreibung; die Fälligkeit ist das geplante Datum, frühestens aber Rechnungsdatum plus Zahlungsziel. Gleichzeitig hält die Rechnung Empfänger und Anschrift, die Angaben und die Bankverbindung des Vereins sowie die Texte mit eingesetzten Platzhaltern fest; spätere Änderungen an Mitglied, Verein oder Textbaustein ändern sie nicht mehr. Der **Verwendungszweck** für die Überweisung lautet „Rechnungsnummer, Mitgliedsnummer“ (B-14). Danach ist die Rechnung **unveränderlich** – auch für die Datenbank selbst. Festschreiben geht nur, wenn die Anschrift des Vereins und bei Überweisung die IBAN in sys → Organisation eingetragen sind, eine Zahlungsart hinterlegt ist und der Textbaustein keine Platzhalter ohne Wert enthält; sonst nennt die Meldung den Grund, und es wird keine Nummer verbraucht. Bei der gesammelten Festschreibung meldet die Anwendung, welche Rechnungen warum nicht festgeschrieben wurden. Versendet wird erst mit „Versenden“ (Abschnitt 8.6); das Festschreiben allein verschickt nichts.
- **PDF** (ab 0.3.3, Festlegungen S-4 und B-14): Neben der Rechnungsnummer festgeschriebener und stornierter Rechnungen lädt der Link **PDF** die Rechnung herunter, auch im Reiter „Beiträge & Spenden“ der Mitgliedsmaske. Das PDF steht auf dem **Briefpapier des Vereins** (sys → Organisation) und enthält Anschrift, Rechnungsnummer, Rechnungsdatum, Mitgliedsnummer, Zeitraum und Fälligkeit, die Texte des Textbausteins, die Positionen (Beitrag, ggf. mit Anteil, und zzgl. persönlicher Beitrag) mit Gesamtbetrag. Bei Zahlungsart **Überweisung** kommt ein Kasten mit Bankverbindung, Betrag und Verwendungszweck hinzu und ein **GiroCode**: Mitglieder scannen ihn mit der Banking-App und erhalten die Überweisung fertig ausgefüllt. Bei Barzahlung entfallen Kasten und GiroCode. Das PDF entsteht beim ersten Abruf aus dem bei der Festschreibung festgehaltenen Stand – mit dem damals gültigen Briefpapier und den damaligen Rändern – und wird danach **unverändert aufbewahrt**: Jeder weitere Abruf liefert genau dieselbe Datei. Steuerliche Hinweise setzt die Anwendung nicht von sich aus; sie gehören, wenn gewünscht, in den Textbaustein.
- **Stornieren** (Recht `invoices.cancel`): nur für festgeschriebene Rechnungen, mit Grund. Das **Storno** erhält eine eigene Nummer aus dem Storno-Nummernkreis (z. B. `ST-2027-00001`) und verweist auf die Rechnung; die Rechnung bleibt unverändert erhalten und wird als „storniert“ geführt. Mit **Zeitraum erneut abrechnen** wird „Nächste Rechnung“ wie beim Verwerfen auf den Zeitraum zurückgesetzt (nur bei der jeweils letzten Rechnung einer Zuordnung); beim nächsten Lauf entsteht ein neuer Entwurf mit neuer Nummer nach der Festschreibung. Das Storno gibt es ebenfalls als **PDF** (Link hinter dem Stornohinweis): Es nennt die stornierte Rechnung mit Nummer und Datum, den Grund und den Betrag mit negativem Vorzeichen.

**Abrechnungsbeginn (Stichtag)** (Entscheidung B-15): Unter verein → Beiträge → **Abrechnungseinstellungen** legt, wer das Recht „Abrechnungseinstellungen ändern“ hat, fest, ab wann VAMIREO abrechnet. Zeiträume, die vor diesem Tag beginnen, gehören zum Altbestand aus WISO: Für sie entsteht **keine Rechnung**, „Nächste Rechnung“ rückt über sie hinweg, und offene Posten werden in WISO zu Ende geführt. Ein vor dem Stichtag begonnenes Geschäftsjahr gehört ganz zu WISO (Beispiel: Stichtag 01.07.2026, jährlich ab 01.01. → erste Rechnung in VAMIREO für 2027). Die Übersicht und die Meldung nach „Fällige jetzt erzeugen“ nennen die Zahl der so übersprungenen Zeiträume; sie zählen nicht zur Grenze von 12 Zeiträumen. Bitte den Stichtag **vor dem ersten echten Lauf** setzen: Einmal übersprungene Zeiträume werden nach einer späteren Änderung nicht nachgeholt. Leer gelassen gilt kein Stichtag.

**Vier-Augen-Prinzip** (Entscheidung B-11): Unter verein → Beiträge → **Abrechnungseinstellungen** lässt sich einschalten, dass niemand einen Entwurf freigibt, den er selbst vorbereitet hat. Die Einstellung ist zunächst aus; ändern darf sie nur, wer das Recht „Abrechnungseinstellungen ändern“ hat (z. B. der Vorstand), nicht die Administration. Als vorbereitet gilt ein Entwurf für die Person, die die Erzeugung von Hand gestartet, den Entwurf neu berechnet oder die zugrunde liegende Beitragszuordnung zuletzt geändert hat. Entwürfe aus dem täglichen automatischen Lauf, die niemand bearbeitet hat, darf jede Person mit Freigaberecht freigeben. Bei solchen Entwürfen steht statt „Freigeben“ der Hinweis **„Freigabe durch andere Person“**, und sie lassen sich nicht auswählen. Gibt eine gesammelte Freigabe gesperrte Entwürfe nicht frei, nennt die Meldung ihre Zahl. Ist die Einstellung eingeschaltet, weist die Liste der Rechnungen darauf hin. Bitte erst einschalten, wenn mindestens zwei Personen freigeben dürfen. Alternativ oder zusätzlich kann die Administration Vorbereiten und Freigeben auf zwei Rollen verteilen.

### 8.6 Versand und Druckliste

**verein → Beiträge → Rechnungen** und **verein → Beiträge → Druckliste** (Recht `invoices.send`). Festlegung des Vereins B-13: Rechnungen gehen **per E-Mail mit dem PDF als Anhang** hinaus; wer keine gültige E-Mail-Adresse hat, kommt auf die **Druckliste** für den Postversand. Versendet wird nur, was festgeschrieben ist, und nur, wenn Sie es anstoßen – automatisch verschickt die Anwendung nichts.

**Alle noch nicht versendeten versenden:** Der Kasten „Versand“ über der Liste nennt, wie viele Rechnungen und Stornos noch zu versenden sind und wie viele davon per E-Mail bzw. über die Druckliste gingen. Nach der Bestätigung bereitet die Anwendung PDFs und E-Mails im Hintergrund vor; der Kasten zeigt, wie viele noch vorbereitet werden. Der Filter **Zu versenden** zeigt genau diese Dokumente.

**Einzeln versenden:** An jeder festgeschriebenen Rechnung steht **Versenden**. Im Dialog wählen Sie „Per E-Mail mit PDF, ohne gültige E-Mail-Adresse auf die Druckliste“ oder „Per Post (auf die Druckliste)“, z. B. wenn ein Mitglied Post wünscht. Die E-Mail-Adresse kommt aus den **aktuellen** Kontaktdaten des Empfängers (bei abweichendem Zahler die des Zahlers); die Anschrift im PDF bleibt die der Festschreibung. Ist der E-Mail-Versand in sys noch nicht eingerichtet, steht nur der Postweg zur Verfügung.

**Versandstand** in der Spalte Status und im Reiter „Beiträge & Spenden“ der Mitgliedsmaske:

| Anzeige | Bedeutung |
|---|---|
| Rechnung noch nicht versendet | festgeschrieben, aber noch nicht hinausgegangen |
| wird vorbereitet | PDF und E-Mail werden im Hintergrund erstellt |
| E-Mail in Warteschlange | die E-Mail liegt beim Mailserver an; Wiederholungen bei Störungen laufen automatisch |
| per E-Mail versendet | an den Mailserver übergeben |
| E-Mail fehlgeschlagen | alle Zustellversuche gescheitert; die Administration sieht den Grund im Versandprotokoll. Mit „Erneut versenden“ neu anstoßen, z. B. nach Korrektur der Adresse |
| auf der Druckliste | wartet auf Druck und Postversand; der Grund steht dabei (keine E-Mail-Adresse, E-Mail-Adresse ungültig, Post ausdrücklich gewählt) |
| per Post versendet | auf der Druckliste als versendet markiert |
| Vorbereitung fehlgeschlagen | z. B. PDF nicht erzeugbar; die Rechnung gilt wieder als noch zu versenden |

**Kein doppelter Versand:** Jede Rechnung geht nur einmal hinaus. Ist sie schon versendet, heißt die Schaltfläche **Erneut versenden** – das ist eine bewusste Handlung, z. B. wenn ein Mitglied die E-Mail nicht findet. Solange ein Versand vorbereitet wird oder auf der Druckliste steht, gibt es keinen weiteren. Als ungültig gilt eine Adresse ohne @, mit Leerzeichen innerhalb der Adresse oder mit mehreren Adressen in einem Feld; solche Werte werden nicht stillschweigend „repariert“, sondern kommen auf die Druckliste. Korrigieren Sie die Adresse in der Mitgliedsmaske und versenden Sie beim nächsten Mal per E-Mail.

**Storno:** Wird eine Rechnung storniert, bevor sie hinausging, nimmt die Anwendung den offenen Versand zurück (z. B. den Eintrag auf der Druckliste); ein Storno wird dann nicht versendet. Ging die Rechnung schon hinaus, steht am Storno **Storno versenden** – auf demselben Weg, mit dem Storno-PDF.

**Druckliste:** zeigt alle Einträge, die auf den Postversand warten, mit Dokument, Empfänger, Anschrift und Grund.

1. **Sammel-PDF aller Einträge** (oder mit Häkchen **der Auswahl**) herunterladen und drucken. Jedes Dokument beginnt auf einer neuen Seite; das Briefpapier ist enthalten, die Anschrift steht im Fensterbereich.
2. Kuvertieren und zur Post geben.
3. **Alle als versendet markieren** bzw. **Auswahl als versendet markieren**. Erst dann gilt die Rechnung als per Post versendet.

**Herausnehmen** entfernt einen Eintrag ohne Versand (z. B. wenn die Anschrift falsch ist); die Rechnung gilt dann wieder als noch zu versenden. Alles bleibt mit Zeit und Person nachvollziehbar.

**Text der E-Mail:** Die Administration pflegt ihn unter sys → E-Mail-Vorlagen („Rechnung per E-Mail“, „Storno per E-Mail“). Bei Überweisung enthält er Bankverbindung, Fälligkeit und Verwendungszweck und den Hinweis auf den GiroCode im PDF.

### 8.7 Erlöse und Rechnungen über Erlöse

Seit 0.3.5 (Festlegungen S-1 und S-2 vom 21.12.2026). Neben den Beitragsrechnungen stellt der Verein **Rechnungen über Erlöse**, z. B. für Vermietung, Kurse oder Sponsoring. Sie haben den Dokumenttyp „Rechnung“ und einen eigenen Nummernkreis (z. B. `RE-2027-00001`).

**Erlöse hinterlegen** (verein → Beiträge → **Erlöse**; ändern mit dem Recht `revenues.write`, ansehen auch mit `billing.prepare` oder `billing.approve`):

| Feld | Bedeutung |
|---|---|
| Bezeichnung | erscheint als Position auf der Rechnung; jede Bezeichnung nur einmal |
| Beschreibung | optional, zweite Zeile unter der Bezeichnung |
| Einzelpreis netto | Preis ohne Umsatzsteuer, höchstens zwei Nachkommastellen; die Liste zeigt zusätzlich den Bruttopreis |
| Mengeneinheit | optional, z. B. Stunde, Tag, Teilnahme |
| Umsatzsteuer | ohne Vorauswahl, bitte bewusst wählen: **Steuerpflichtig** mit Steuersatz in Prozent (z. B. 19 oder 7), **Steuerfrei – 0 %** (z. B. Verein ist Kleinunternehmer nach § 19 UStG oder die Leistung ist befreit) oder **Nicht steuerbar – 0 %** (z. B. kein Leistungsaustausch). Bei 0 % ist ein **Hinweis** Pflicht, der auf der Rechnung erscheint (z. B. „Gemäß § 19 UStG wird keine Umsatzsteuer berechnet.“ oder „Steuerfrei nach § 4 Nr. 22 UStG“); einen Steuerbetrag gibt es dann nicht. **Ist der Verein nicht umsatzsteuerpflichtig, wählen Sie bei allen Erlösen „Steuerfrei – 0 %“.** |
| Aktiv | nur aktive Erlöse lassen sich neuen Rechnungen hinzufügen |

Die steuerliche Behandlung legt **der Verein** fest; die Anwendung entscheidet nichts selbst und schlägt nichts vor. Im Zweifel bitte mit der Steuerberatung klären. Rechnungen übernehmen Preis und Steuerangaben als Kopie; spätere Änderungen am Erlös wirken nur auf neue Rechnungen und auf Entwürfe, die danach bearbeitet werden. Ein Erlös, der in einer Rechnung vorkommt, lässt sich nicht mehr löschen, nur deaktivieren.

**Rechnung anlegen** (verein → Beiträge → Rechnungen → **Neue Rechnung**; Recht `billing.prepare`):

1. **Empfänger** suchen (Name oder Mitgliedsnummer). Gefunden werden Mitglieder und Kontakte, auch Firmen ohne Mitgliedschaft; neue Kunden legen Sie vorher unter Mitglieder und Kontakte als Kontakt an.
2. **Leistungsdatum** angeben, bei einem Zeitraum zusätzlich das Ende.
3. **Zahlungsart** wählen (sonst gilt die Standard-Zahlungsart, Abschnitt 8.2).
4. **Positionen** hinzufügen: Erlös wählen, Menge (bis zu drei Nachkommastellen) und bei Bedarf Bezeichnung, Beschreibung und Einzelpreis netto für diese Rechnung ändern. Die steuerliche Behandlung kommt immer aus dem Erlös.
5. **Texte**: Betreff, Einleitung, Zahlungshinweis und Schluss mit den Platzhaltern aus Abschnitt 8.3. `{tarif}` und `{mandatsreferenz}` haben hier keinen Wert und werden abgelehnt.
6. **Als Entwurf speichern.**

Unter den Positionen zeigt der Dialog eine **Vorschau** von Summe netto, Umsatzsteuer je Steuersatz und Gesamtbetrag. Gerechnet wird wie folgt: Jede Position ist Menge × Einzelpreis, auf Cent gerundet; die Umsatzsteuer wird **je Steuersatz einmal** aus der Summe der Positionen berechnet und auf Cent gerundet. Maßgeblich ist die Berechnung beim Speichern.

**Danach gilt derselbe Weg wie bei Beitragsrechnungen** (Abschnitt 8.5): freigeben (mit Vier-Augen-Prinzip, wenn eingeschaltet; wer den Entwurf angelegt oder zuletzt bearbeitet hat, gibt ihn dann nicht selbst frei), festschreiben, versenden (Abschnitt 8.6), bei Bedarf stornieren. Unterschiede:

- Entwürfe ändern Sie mit **Bearbeiten** statt „Neu berechnen“. Beim Speichern wird das Rechnungsdatum auf heute gesetzt.
- **Festschreiben** verlangt zusätzlich die **Steuernummer oder USt-IdNr. des Vereins** (sys → Organisation) und eine vollständige **Anschrift des Empfängers** (Straße, PLZ, Ort); sonst nennt die Meldung den fehlenden Punkt, und es wird keine Nummer verbraucht.
- Die Liste zeigt die Positionen mit Steuer, das Leistungsdatum und beim Betrag „netto … + USt. …“. Mit dem Filter **Dokumenttyp** lassen sich nur Beitragsrechnungen oder nur Rechnungen über Erlöse anzeigen. Im Reiter „Beiträge & Spenden“ der Mitgliedsmaske erscheinen auch die Rechnungen über Erlöse an diesen Kontakt.
- Das **PDF** enthält Leistungsdatum bzw. Leistungszeitraum, Steuernummer bzw. USt-IdNr. des Vereins, eine Tabelle der Positionen mit Menge, Einzelpreis, Betrag und Steuersatz, darunter „Summe netto“, „zzgl. 19 % USt. auf …“ je Steuersatz und den Gesamtbetrag sowie die Hinweise zu steuerbefreiten oder nicht steuerbaren Positionen.
- **Verwerfen** geht ohne „Zeitraum erneut abrechnen“.
- **Stornieren** mit **Korrekturentwurf anlegen**: Nach dem Storno entsteht eine Kopie der Rechnung als neuer Entwurf, den Sie korrigieren und wieder freigeben. Das Storno-PDF führt Positionen und Umsatzsteuer mit negativem Vorzeichen.
- Eine **E-Rechnung** (XRechnung/ZUGFeRD) für Rechnungen an Unternehmen beschreibt Abschnitt 8.8.

### 8.8 E-Rechnung (ab 0.3.8)

Rechnungen über Erlöse an Unternehmen oder Behörden können zusätzlich als **E-Rechnung** nach der Norm EN 16931 entstehen (Festlegung S-5). **Beitragsrechnungen erhalten nie eine E-Rechnung.** Zwei Formate stehen zur Wahl:

| Format | Was der Empfänger erhält | Typisch für |
|---|---|---|
| **XRechnung** | das PDF zum Lesen und die E-Rechnung als eigene XML-Datei im Anhang | Behörden (mit Leitweg-ID) und Unternehmen, die XRechnung verlangen |
| **ZUGFeRD** | ein PDF, in dem die E-Rechnung als Datei `factur-x.xml` steckt | Unternehmen, die ein PDF mit Daten annehmen |

**SEPA-Lastschrift (ab 0.4.2):** Im Abschnitt „SEPA-Lastschrift“ der **Abrechnungseinstellungen** legen Sie die **Frist der Vorabinformation** fest (1 bis 30 Tage, Voreinstellung 5, Entscheidung F-3). **Die verkürzte Frist gilt nur, wenn sie im Mandatstext oder in der Satzung vereinbart ist; sonst gelten 14 Tage.** Bitte prüfen Sie das für Ihren Verein. Dort schalten Sie auch das **Vier-Augen-Prinzip bei Lastschriftstapeln** ein (zunächst aus, Entscheidung F-5): Dann gibt niemand einen Stapel frei, den er selbst vorbereitet hat (§9.5).

**Standardformat des Vereins (ab 0.3.9):** Unter verein → Beiträge → **Abrechnungseinstellungen**, Abschnitt „E-Rechnung“, legt, wer das Recht „Abrechnungseinstellungen ändern“ hat, das **Standardformat E-Rechnung** fest: ZUGFeRD (Voreinstellung), XRechnung oder keine E-Rechnung (Entscheidung OE-22). Es gilt für alle Kontakte, bei denen „Vorgabe des Vereins“ eingestellt ist. Eine Änderung wirkt auf neue Rechnungsentwürfe; bestehende Entwürfe und festgeschriebene Rechnungen bleiben, wie sie sind.

**Vorgabe am Kontakt:** In der Mitgliedsmaske (Reiter Stammdaten, Abschnitt „E-Rechnung“, Feld „Format“) legen Sie für einen Kontakt fest, ob und in welchem Format er E-Rechnungen erhält. **Neue Kontakte** haben „Vorgabe des Vereins“ vorausgewählt, erhalten also das Standardformat. Für Privatpersonen wählen Sie „Keine E-Rechnung“. **Bestehende und importierte Kontakte** behalten ihre bisherige Angabe, ohne Angabe also „Keine E-Rechnung“; sie werden nicht automatisch umgestellt. Außerdem legen Sie dort die **Käuferreferenz** (bei Behörden die **Leitweg-ID**) und auf Wunsch eine eigene **E-Mail-Adresse für E-Rechnungen** fest. Neue Rechnungen über Erlöse an diesen Kontakt übernehmen die Vorgabe (bei „Vorgabe des Vereins“ das Standardformat); im Dialog der Rechnung (Abschnitt „E-Rechnung“) lässt sie sich je Rechnung ändern oder abwählen.

**Beim Festschreiben** erzeugt die Anwendung die E-Rechnung aus denselben Werten wie das PDF und prüft sie mit dem **Prüfwerkzeug der KoSIT**, dem amtlichen Referenzwerkzeug für XRechnung. Das Werkzeug läuft auf Ihrem Server; die Rechnung verlässt dafür das System nicht.

- Ist die E-Rechnung **gültig**, wird die Rechnung festgeschrieben. E-Rechnung und **Prüfbericht** werden unveränderlich archiviert.
- Fehlen Angaben, wird **nicht** festgeschrieben, und es wird **keine Nummer verbraucht**. Die Meldung nennt alle fehlenden Angaben auf einmal, z. B. „Vereinsstammdaten: Telefonnummer fehlt (Pflicht in der XRechnung)“. Pflicht sind:
  - immer: Anschrift, Steuernummer oder USt-IdNr. und IBAN des Vereins (sys → Organisation), Anschrift des Empfängers, bei steuerfreien oder nicht steuerbaren Positionen der Hinweis aus dem Erlös;
  - zusätzlich bei XRechnung: E-Mail-Adresse und Telefonnummer des Vereins, E-Mail-Adresse des Empfängers und die Käuferreferenz.
- Lehnt das Prüfwerkzeug die E-Rechnung ab, nennt die Meldung die ersten Befunde mit ihrer Regelnummer, z. B. „[BR-DE-15] …“. Auch dann wird nicht festgeschrieben.
- Ist das Prüfwerkzeug **nicht erreichbar**, wird ebenfalls nicht festgeschrieben („bitte später erneut versuchen“). Rechnungen ohne E-Rechnung sind davon nicht betroffen.
- Positionen „nicht steuerbar“ lassen sich in einer E-Rechnung nicht mit anderen steuerlichen Behandlungen mischen (Regel BR-O-11 der Norm). Stellen Sie dafür getrennte Rechnungen.
- Das **Land** des Empfängers muss leer (gilt als Deutschland), „Deutschland“ oder ein zweistelliger Ländercode wie `AT` sein.

**Herunterladen:** In der Rechnungsliste stehen neben „PDF“ die Links **XRechnung** bzw. **ZUGFeRD** (die geprüfte XML-Datei) und **Prüfbericht**. Bei ZUGFeRD enthält zusätzlich das PDF die Datei.

**Versand** (Abschnitt 8.6): Die E-Mail geht an die E-Mail-Adresse für E-Rechnungen, sonst an die allgemeine Adresse. Bei XRechnung hängen PDF und XML-Datei an, bei ZUGFeRD das PDF mit eingebetteter Datei.

**Storno:** Zu einer Rechnung mit E-Rechnung entsteht beim Stornieren eine **Gutschrift** als E-Rechnung (Art 381 mit Bezug auf die ursprüngliche Nummer), ebenfalls geprüft und archiviert; Links wie oben hinter dem Storno. Lehnt das Prüfwerkzeug die Gutschrift ab oder ist es nicht erreichbar, wird nicht storniert.

**Grenzen:** Eingehende E-Rechnungen laden Sie als Beleg hoch (ab 0.5.2, Abschnitt 10.6); die Anwendung übernimmt Nummer, Aussteller, Datum und Betrag, zeigt die XML-Datei aber nicht lesbar an (nur Herunterladen). Das ZUGFeRD-PDF liegt auf Ihrem Briefpapier und wird **nicht als PDF/A-3 bescheinigt**; geprüft ist die eingebettete XML-Datei. Verlangt ein Empfänger ein geprüftes PDF/A-3, wählen Sie XRechnung (siehe OE-21).

### 8.9 Mahnungen (ab 0.7.1)

**verein → Beiträge → Mahnungen** (sichtbar mit `billing.prepare`, `billing.approve`, `invoices.send` oder `billing.settings`). Gemahnt werden **festgeschriebene, überfällige** Rechnungen in drei Stufen (Entscheidungen des Vereins C-1 bis C-8):

| Stufe | frühestens (Voreinstellung) |
|---|---|
| Zahlungserinnerung | 14 Tage nach Fälligkeit |
| 1. Mahnung | 14 Tage nach der Zahlungserinnerung und nach Ablauf ihrer Zahlungsfrist |
| 2. Mahnung | 14 Tage nach der 1. Mahnung und nach Ablauf ihrer Zahlungsfrist |

Jedes Schreiben setzt eine neue Zahlungsfrist (Voreinstellung 14 Tage). Nach der 2. Mahnung schlägt die Anwendung nichts mehr vor; wie es weitergeht, entscheidet der Verein. Hat ein Zahler mehrere überfällige Rechnungen, kommt **ein Schreiben** mit allen mahnfähigen Rechnungen; die Stufe richtet sich nach der am weitesten fortgeschrittenen Rechnung, der GiroCode gilt für die Gesamtsumme.

**Reiter Vorschläge** (wird bei jedem Aufruf neu berechnet):

1. Zahler mit Häkchen auswählen (oder alle) und **Entwürfe erstellen** (`billing.prepare`). Die Spalte Versand zeigt, ob das Schreiben per E-Mail oder über die Druckliste hinausgehen wird.
2. **Unter dem Mindestbetrag** stehen Zahler, deren offener Betrag unter der Grenze liegt (Voreinstellung 1 €); sie werden nicht gemahnt.
3. **Überfällig, aber nicht vorgeschlagen** nennt je Rechnung den Grund, z. B. „gestundet bis …“, „wird per Lastschrift eingezogen“, „liegt in einem offenen Lastschriftstapel“, „Zahlungseingang möglicherweise vorhanden (Zuordnungsvorschlag)“, „steht bereits in einem Entwurf“, „nächste Stufe ab …“ oder „alle Stufen ausgeschöpft“.

**Veraltete Kontoumsätze:** Ist der letzte Kontoauszug-Import oder Bankabruf älter als 7 Tage (oder gab es noch keinen, obwohl ein Bankkonto angelegt ist), erscheint eine Warnung. Importieren Sie zuerst die aktuellen Umsätze und ordnen Sie Zahlungen zu. Wollen Sie trotzdem mahnen, setzen Sie das Häkchen „Ich habe die Kontoumsätze geprüft …“; das wird am Schreiben vermerkt.

**Lastschrift:** Rechnungen mit Zahlungsart Lastschrift und gültigem Mandat werden nicht gemahnt. Nach einer **Rücklastschrift** sind sie mahnfähig; die Wartezeit läuft ab dem Tag der Rückbuchung.

**Reiter Entwürfe:** Mit **Öffnen** sehen Sie die Rechnungen, den offenen Betrag und eine **Vorschau (PDF)** ohne Nummer.

- **Freigeben** (`billing.approve`): Das Schreiben erhält eine Nummer (z. B. `MA-2027-00001`), Briefdatum ist der Tag der Freigabe, die Zahlungsfrist wird berechnet, Anschrift und Text werden übernommen und das PDF wird archiviert. Danach lässt es sich nicht mehr ändern. Ist das Vier-Augen-Prinzip eingeschaltet (Abrechnungseinstellungen), gibt eine zweite Person frei.
- Hat sich seit dem Entwurf etwas geändert (z. B. ist eine Zahlung eingegangen oder die Rechnung wurde gestundet), wird die Freigabe abgelehnt. **Verwerfen** Sie den Entwurf dann mit Grund und erstellen Sie aus den Vorschlägen einen neuen.

**Reiter Freigegeben:** **Versenden** (`invoices.send`) per E-Mail mit dem PDF als Anhang an die aktuelle E-Mail-Adresse des Zahlers, ohne gültige Adresse auf die Druckliste; **Per Post (Druckliste)** wählt ausdrücklich den Postweg. **Alle noch nicht versendeten versenden** erledigt das für alle auf einmal. Ein versendetes Schreiben geht nur mit **Erneut versenden** noch einmal hinaus.

**Reiter Druckliste:** wie bei Rechnungen (8.6) – Sammel-PDF herunterladen, drucken, kuvertieren, dann **als versendet markieren**; **Herausnehmen** entfernt einen Eintrag ohne Versand.

**Reiter Einstellungen** (ändern nur mit `billing.settings`, sonst nur Ansicht):

- Wartezeit je Stufe (0–365 Tage), neue Zahlungsfrist (1–90 Tage), Mindestbetrag je Zahler.
- **Mahngebühr** je Stufe, Voreinstellung 0 (keine). Ist ein Betrag eingetragen, muss ein **Erlös** gewählt sein (z. B. „Mahngebühr“, angelegt unter Beiträge → Erlöse mit dem passenden Steuersatz, bei nicht umsatzsteuerpflichtigen Vereinen 0 %). Bei der Freigabe entsteht dann ein **Rechnungsentwurf** über die Gebühr, den Sie unter Beiträge → Rechnungen freigeben und festschreiben.
- **Betreff und Text je Stufe** und die Grußformel mit Platzhaltern, z. B. `{anrede}`, `{name}`, `{mitgliedsnummer}`, `{summe}`, `{frist}`, `{stufe}`, `{vereinsname}`, `{gebuehr}`. Ein unbekannter Platzhalter wird schon beim Tippen angezeigt und beim Speichern abgelehnt. **Vorschau mit Beispielwerten** zeigt den Text mit erfundenen Angaben.

Die Liste der Rechnungen und Beträge setzt die Anwendung selbst unter den Text. Jede Freigabe, jeder Versand und jede Änderung der Einstellungen steht im Audit-Protokoll.

### 8.10 Zuwendungsbestätigungen (ab 0.7.3)

**verein → Beiträge → Zuwendungsbestätigungen** (sichtbar mit `donations.manage` oder `donations.confirm`; bei Neuinstallation in der Rolle „Finanzen“, bei einem Update vergibt die Administration die Rechte). Bestätigt werden **Geldzuwendungen** nach dem amtlichen Muster (Entscheidungen des Vereins E-1 bis E-8). Sach- und Aufwandsspenden sind nicht enthalten.

**Voraussetzung:** Unter sys → Organisation müssen Finanzamt, Steuernummer, Art und Datum des Bescheids (Freistellungsbescheid oder Feststellung nach § 60a AO), beim Freistellungsbescheid der Veranlagungszeitraum und die steuerbegünstigten Zwecke eingetragen sein. Fehlt etwas oder ist der Bescheid zu alt (Freistellungsbescheid 5 Jahre, Feststellung 3 Jahre), zeigt die Seite oben den Grund, und es lässt sich **keine Bestätigung freigeben**. Entwürfe sind trotzdem möglich.

**Was ist eine Zuwendung?**

- **Bezahlte Rechnungen über Spenden** aus dem Beitrags-Pool (Pooleinträge der Art „Spende“): Jede Zahlung, die einer festgeschriebenen Rechnung zugeordnet ist, ist eine Zuwendung. Zuwendender ist der Rechnungsempfänger, **Tag der Zuwendung der Buchungstag** der Zahlung. Eine „Zahlung ohne erfassten Umsatz“ zählt nicht.
- **Mitgliedsbeiträge** (einschließlich zzgl. Betrag) nur, wenn unter Einstellungen „Mitgliedsbeiträge sind steuerlich abziehbar“ eingeschaltet ist. Das ist bei Vereinen, die z. B. Sport, Kultur oder Freizeit fördern, nicht zulässig (§ 10b Abs. 1 Satz 8 EStG); im Zweifel mit der Steuerberatung klären.
- **Spende von Hand:** Reiter Zuwendungen → **Spende erfassen**. Zuerst den Zahlungseingang wählen (Bankumsatz oder Einnahme im Kassenbuch, Suche nach Verwendungszweck oder Name), dann den Zuwendenden (Kontakt, auch ohne Mitgliedschaft; vorher unter Mitglieder anlegen), Betrag und optional einen internen Zweck. Der Betrag darf den noch nicht zugeordneten Rest des Umsatzes nicht übersteigen; der Umsatz gilt danach in dieser Höhe als verwendet. Ohne erfassten Umsatz gibt es keine Spende. Eine noch nicht bestätigte Spende lässt sich mit Grund **stornieren**.

**Reiter Zuwendungen:** alle Zuwendungen eines Jahres mit Zustand (offen, im Entwurf, bestätigt mit Nummer) und Summe. **Einzelbestätigung** erstellt einen Entwurf für genau diese Zuwendung.

**Reiter Sammelbestätigungen:** für ein **abgeschlossenes Kalenderjahr** je Zuwendendem alle noch nicht bestätigten Zuwendungen, mit Anzahl und Summe. Zuwendende auswählen und **Entwürfe erstellen**. Wer keine vollständige Anschrift hat oder anonymisiert ist, kann nicht ausgewählt werden; der Grund steht in der Zeile. Für das laufende Jahr gibt es nur Einzelbestätigungen.

**Reiter Entwürfe:** **Öffnen** zeigt die Zuwendungen und eine **Vorschau (PDF)** mit dem Vermerk „ENTWURF“.

- **Freigeben** (`donations.confirm`): Die Bestätigung erhält eine Nummer (z. B. `ZB-2027-00001`), Ausstellungsdatum ist der Tag der Freigabe; Anschrift, Angaben des Vereins und das PDF werden archiviert und lassen sich danach nicht mehr ändern. Jede Zuwendung wird nur einmal bestätigt.
- Hat sich seit dem Entwurf etwas geändert (Zahlungszuordnung gelöst, Spende oder Umsatz storniert, Einstellung zu Beiträgen oder Unterschrift geändert), wird die Freigabe abgelehnt. **Verwerfen** Sie den Entwurf mit Grund und erstellen Sie ihn neu.

**Reiter Ausgestellt:** **Versenden** – mit Unterschrift (Voreinstellung) kommt die Bestätigung auf die **Druckliste**: ausdrucken, unterschreiben lassen, per Post versenden und als versendet markieren. Ist „maschinell erstellt, ohne Unterschrift“ eingestellt, geht sie per E-Mail mit PDF an die hinterlegte Adresse, ohne Adresse auf die Druckliste. **Stornieren** mit Grund: Das PDF bleibt archiviert und als storniert gekennzeichnet, die Zuwendungen sind wieder offen und können neu bestätigt werden; eine bereits versendete Bestätigung fordern Sie beim Zuwendenden zurück. Unter „Anzeigen: storniert“ finden Sie stornierte Bestätigungen.

**Sperren:** Solange eine Bestätigung gilt, lassen sich die bestätigte Zahlungszuordnung nicht lösen, die Spende nicht stornieren und der Umsatz nicht stornieren. Eine **Rücklastschrift** löst die Zuordnung trotzdem; die Bestätigung zeigt dann einen Hinweis und ist zu stornieren.

**Reiter Einstellungen** (ändern mit `donations.confirm`): Mitgliedsbeiträge abziehbar (aus), Unterschrift (mit Unterschrift / maschinell – nur mit Bestätigung, dass das Verfahren dem Finanzamt angezeigt ist), Name und Funktion der unterschreibenden Person, Ort für „Ort, Datum“ (leer = Ort des Vereins).

Der Wortlaut folgt dem amtlichen Muster; prüfen Sie ihn vor dem ersten Einsatz mit Ihrer Steuerberatung (OE-39). Jede Erfassung, Freigabe, jeder Versand, jedes Storno und jede Änderung der Einstellungen steht im Audit-Protokoll.

## 9. Finanzen (ab 0.4.0)

Der Bereich **verein → Finanzen** zeigt die Konten des Vereins und den Zahlungsstand der Rechnungen. Er ist nur mit der Rolle **„Finanzen“** sichtbar (oder einer eigenen Rolle mit den Rechten `finance.*` bzw. `receivables.*`); die Administration vergibt sie. **Es besteht keine Verbindung zu einer Bank.** Bankumsätze kommen über den Import von Kontoauszügen aus Ihrem Onlinebanking (ab 0.4.1, §9.4), Lastschriften ab 0.4.2.

### 9.1 Konten und Kassen

Unter **Finanzen → Konten und Kassen** legen Sie mit „Neues Konto“ die Konten des Vereins an:

- **Bankkonto:** Bezeichnung und IBAN (Pflicht, wird per Prüfziffer geprüft), optional BIC, Bank und Kontoinhaber. Jede IBAN gibt es nur einmal.
- **Kasse:** z. B. „Barkasse Vereinsheim“, ohne Bankverbindung.
- Bei beiden: **Anfangssaldo** und **Anfangsdatum**, also der Stand, mit dem die Anwendung beginnt (z. B. der Kontostand am 01.01.).

Die Liste zeigt den **Kontostand** aus Anfangssaldo und erfassten Buchungen. Bei Bankkonten stimmt er erst mit dem Stand bei der Bank überein, wenn alle Kontoauszüge seit dem Anfangsdatum importiert sind (§9.4). Ab 0.9.1 steht nach einem Umsatzabruf über FinTS (§9.7) darunter der **Kontostand laut Bank** mit Datum; weicht der Stand in VAMIREO.verein an diesem Tag davon ab, erscheint gelb „Abweichung“ mit dem Unterschied (z. B. weil Umsätze noch im Probelauf liegen oder ältere Auszüge fehlen). Dieselbe Angabe zeigt die Kachel „Kontostände“ der Übersicht. Ein Konto mit Buchungen lässt sich nicht mehr zwischen Bank und Kasse umstellen, und sein Anfangsdatum darf nicht nach der ersten Buchung liegen. Nicht mehr genutzte Konten deaktivieren Sie über „Bearbeiten“.

### 9.2 Kassenbuch

Ein Klick auf eine Kasse öffnet das **Kassenbuch** mit allen Buchungen, ältestes Datum zuerst, und dem laufenden Kontostand. Mit „Von“ und „Bis“ schränken Sie den Zeitraum ein; die Summenzeile zeigt Einnahmen und Ausgaben im Zeitraum.

- **Buchung erfassen:** Einnahme oder Ausgabe, Datum (nicht vor dem Anfangsdatum, nicht in der Zukunft), Betrag, Verwendungszweck und auf Wunsch „Von / an“.
- **Buchungen lassen sich nicht ändern oder löschen** (Festlegung K-2). Einen Fehler korrigieren Sie mit **„Stornieren“** und einem Grund: Es entsteht eine Gegenbuchung mit heutigem Datum, beide Buchungen bleiben sichtbar. Eine Buchung, die einer Rechnung zugeordnet ist, lösen Sie vorher unter „Offene Posten“.
- Buchungen von Hand gibt es **nur bei Kassen** (K-1). Bankumsätze erfasst niemand von Hand; sie kommen aus dem Kontoauszug (§9.4). Ein Klick auf ein Bankkonto zeigt dessen Buchungen und darunter die importierten Kontoauszüge.

### 9.3 Offene Posten

Unter **Finanzen → Offene Posten** stehen alle **festgeschriebenen** Rechnungen (Beitragsrechnungen und Rechnungen über Erlöse) mit Betrag, bezahltem bzw. ausgeglichenem Betrag, offenem Betrag und Status:

| Status | Bedeutung |
|---|---|
| offen | noch nichts bezahlt |
| teilweise bezahlt | ein Teil ist zugeordnet oder ausgeglichen |
| ausgeglichen | nichts mehr offen |
| …, überfällig | offen und das Fälligkeitsdatum ist überschritten; dazu „seit … Tagen“ |

Oben steht die **Altersstruktur** aller offenen Beträge: nicht fällig, 1–30, 31–60, 61–90 und über 90 Tage nach Fälligkeit (K-7). Die Reiter filtern nach Offen, Überfällig, Teilweise bezahlt, Ausgeglichen oder Alle; die Suche findet Rechnungsnummer, Name und Mitgliedsnummer. Den Zahlungsstand sehen Sie außerdem in der Rechnungsliste (Beiträge → Rechnungen) und im Reiter „Beiträge & Spenden“ der Mitgliedsmaske.

Mit **„Zahlungen“** öffnen Sie den Verlauf einer Rechnung. Wer das Recht „Zahlungen zuordnen“ hat, kann dort:

- **Zahlungseingang zuordnen:** einen Zahlungseingang mit noch freiem Betrag auswählen (Suche nach Verwendungszweck oder Name) und den Betrag bestätigen. Vorgeschlagen ist der kleinere Betrag aus freiem Rest und offenem Betrag. Teilzahlungen sind möglich; mehrere Zahlungen können eine Rechnung begleichen. **Eine Rechnung wird nie über ihren Betrag hinaus ausgeglichen**: Zahlt jemand mehr, bleibt der Rest am Umsatz und lässt sich einer anderen Rechnung zuordnen (K-6). Bis zum Kontoauszug-Import sind das die Einnahmen aus dem Kassenbuch.
- **Ohne Umsatz ausgleichen** (K-3, K-4), immer mit Datum und **Begründung**:
  - **Zahlung ohne erfassten Umsatz**, z. B. eine Überweisung, die vor dem ersten Kontoauszug-Import eingegangen ist; als Begründung z. B. den Kontoauszug nennen;
  - **Erlass**, z. B. nach einem Vorstandsbeschluss;
  - **Ausbuchung**, wenn die Forderung uneinbringlich ist.
- **Zuordnung lösen** und **Ausgleich zurücknehmen**, jeweils mit Grund. Nichts wird gelöscht; der Verlauf zeigt, wer was wann zurückgenommen hat.
- **Stunden** (ab 0.7.1, C-5): „Gestundet bis“ (frühestens heute, höchstens 3 Jahre voraus) und Grund eintragen. Bis einschließlich zu diesem Tag wird die Rechnung nicht gemahnt; danach gilt der Folgetag als neue Fälligkeit. **Stundung ändern** ersetzt die bisherige, **Stundung aufheben** beendet sie vorzeitig (mit Grund). Unter „Stundung und Mahnungen“ stehen alle Stundungen und die Mahnschreiben zur Rechnung; in der Liste erscheinen Mahnstufe und „gestundet bis …“ beim Status.

**Storno:** Eine Rechnung mit zugeordneten Zahlungen oder einem Ausgleich lässt sich erst stornieren, wenn diese gelöst bzw. zurückgenommen sind (K-5). Die Meldung beim Stornieren weist darauf hin.

Mahnungen bereiten Sie unter Beiträge → Mahnungen vor (8.9).

### 9.3a Beitrags-Soll/Ist (ab 0.7.0)

Finanzen → **Beitrags-Soll/Ist** vergleicht für einen Zeitraum, was an Beiträgen in Rechnung gestellt wurde, mit dem,
was eingegangen ist. Grundlage sind die **festgeschriebenen Beitragsrechnungen**, deren Abrechnungszeitraum im gewählten
Zeitraum beginnt. Je Beitrag und je Monat stehen Anzahl, Grundbetrag, zusätzlicher Betrag, **Soll**, **bezahlt**
(zugeordnete Zahlungen und „Zahlung ohne erfassten Umsatz“), **erlassen**, **ausgebucht** und **offen** – nach heutigem
Stand der offenen Posten (§9.3). Stornierte Rechnungen und noch nicht festgeschriebene Entwürfe zählen nicht zum Soll;
ihre Anzahl und Summe stehen unter der Tabelle. Rechnungen über Erlöse gehören nicht dazu.

Der Filter „Beitrag“ beschränkt die Auswertung auf einen Eintrag des Pools; „Mit dem Vorjahr vergleichen“ ergänzt Soll,
bezahlt und offen desselben Zeitraums ein Jahr früher. Ansehen darf, wer offene Posten oder die Buchhaltung sehen darf;
Herunterladen als PDF, CSV oder Excel braucht das Recht „Auswertungen herunterladen“ (`accounting.export`).

### 9.4 Kontoauszüge importieren (ab 0.4.1)

Laden Sie den Kontoauszug im Onlinebanking Ihrer Bank herunter und importieren Sie ihn in der Anwendung. **Es besteht keine Verbindung zur Bank**; die Anwendung liest nur die Datei. Dafür brauchen Sie das Recht „Kontoauszüge importieren“ (`finance.statements.import`, in der Rolle „Finanzen“).

**Formate:**
- **CAMT.053** (Tagesauszug als XML, empfohlen), auch CAMT.052/054 und ZIP-Archive mit mehreren CAMT-Dateien, wie sie viele Banken anbieten;
- **MT940** (älteres SWIFT-Format, Endung meist `.sta`, `.mt940` oder `.txt`);
- **CSV** aus dem Onlinebanking (z. B. „CSV-CAMT“ der Sparkassen oder der Umsatzexport der Volksbanken).

Grenzen: höchstens 20 MB je Datei und 20.000 Umsätze; verschlüsselte ZIP-Dateien werden abgelehnt. Jede Datei wird vor dem Lesen auf Viren geprüft.

**Ablauf:**
1. **Finanzen → Konten und Kassen**, Bankkonto öffnen, **„Kontoauszug importieren“**, Datei wählen, **„Hochladen und prüfen“**.
2. Es erscheint ein **Probelauf**; gebucht ist noch nichts. Er zeigt:
   - die **Prüfung** je Umsatz (Tabelle unten) und die Zahl der Umsätze zur Übernahme;
   - den **Kontostand jetzt und nach der Übernahme**, bei CAMT und MT940 dazu die Salden laut Datei mit „stimmt“ oder „stimmt nicht“;
   - **Fehler** (z. B. die Datei gehört zu einem anderen Konto, IBAN bzw. Bankleitzahl und Kontonummer passen nicht) und **Hinweise** (z. B. die Datei wurde schon einmal übernommen, oder die Salden passen nicht zu den Umsätzen).
3. **Bei CSV** prüfen Sie die **Spaltenzuordnung**: Die Anwendung schlägt sie anhand der Spaltennamen vor. Pflicht sind Buchungstag und Betrag (oder getrennte Spalten für Soll und Haben). Ändern Sie bei Bedarf Kopfzeile, Trennzeichen, Datumsformat, Dezimalzeichen und das Kennzeichen für Vormerkungen (z. B. „Umsatz vorgemerkt“) und wählen Sie **„Zuordnung anwenden“**. Mit der Übernahme merkt sich die Anwendung die Zuordnung für dieses Konto und schlägt sie beim nächsten Mal vor.
4. **„Übernehmen“** und bestätigen. Die Umsätze stehen danach in der Buchungsliste mit dem Hinweis „aus Kontoauszug“. Mit **„Verwerfen“** löschen Sie den Probelauf samt Datei, ohne etwas zu buchen.

| Prüfung | Bedeutung | Übernahme |
|---|---|---|
| neu | noch nicht vorhanden | ja |
| Dublette | dieselbe Bankreferenz gibt es auf dem Konto schon (z. B. derselbe Auszug zweimal) | nein |
| vermutliche Dublette | gleicher Tag, Betrag und Verwendungszweck bzw. gleicher Tag und Betrag, aber ohne Bankreferenz (z. B. derselbe Zeitraum erst als MT940, dann als CAMT) | nein, außer Sie wählen „trotzdem übernehmen“ |
| Vormerkung | noch nicht gebuchter Umsatz | nein; kommt mit einem späteren Auszug |
| außerhalb des Kontozeitraums | Buchungstag vor dem Anfangsdatum des Kontos oder in der Zukunft | nein |
| fehlerhaft | Zeile nicht lesbar (z. B. Datum oder Betrag) | nein |

**Tipps:**
- Importieren Sie lückenlos ab dem **Anfangsdatum** des Kontos. Liegt der Anfangssaldo z. B. auf dem 01.01., zählen nur Umsätze ab dem 01.01.
- Überschneiden sich zwei Auszüge, erkennt die Anwendung die doppelten Umsätze. Vorsicht bei „vermutlichen Dubletten“: Zwei echte gleiche Zahlungen am selben Tag (z. B. zwei Beiträge von 40 €) sind möglich; prüfen Sie im Zweifel den Auszug.
- Die **Originaldatei** bleibt mit dem Import gespeichert und lässt sich über „Originaldatei“ herunterladen (Aufbewahrung von Belegen, S-6).
- **Importierte Umsätze lassen sich nicht ändern** (K-10). Einen falsch importierten Umsatz (z. B. Auszug des falschen Kontos) korrigieren Sie mit **„Stornieren“** und einem Grund; das darf nur, wer Kontoauszüge importieren darf. Ist der Umsatz einer Rechnung zugeordnet, lösen Sie die Zuordnung vorher.
- Zahlungseingänge aus dem Auszug ordnen Sie unter **Offene Posten → Zahlungen** den Rechnungen zu (§9.3).

### 9.5 Lastschriften (ab 0.4.2)

**Finanzen → Lastschriften** (ansehen mit `finance.read`). Die Anwendung erzeugt eine Datei im Format
**pain.008.001.08** (SEPA-Basislastschrift, Entscheidung F-6); diese laden Sie **selbst im Onlinebanking** hoch
(„Sammellastschrift“ bzw. „SEPA-Datei hochladen“). **Es besteht keine Verbindung zur Bank.**

**Voraussetzungen:** Gläubiger-ID und IBAN des Vereins (sys → Organisation), ein Bankkonto unter „Konten und
Kassen“, festgeschriebene und **versendete** Rechnungen mit Zahlungsart SEPA-Lastschrift und ein gültiges Mandat je
Zahler.

**Ablauf:**
1. **„Stapel vorbereiten“** (Recht `finance.debits.prepare`): **Einzugstag** und **Konto des Vereins** wählen.
   Vorgeschlagen ist der nächste mögliche Bankarbeitstag. Die Liste zeigt alle offenen Lastschrift-Rechnungen; einziehen
   lassen sich nur die als „möglich“ gekennzeichneten. Sonst nennt der Hinweis den Grund, z. B. „Erst fällig am …“,
   „noch nicht versendet“, „Vorabinformation läuft noch: Einzug frühestens am …“, „kein gültiges Mandat“. Ein Stapel
   gilt für einen Einzugstag (Entscheidung F-4). Der Einzugstag liegt frühestens morgen und an einem Bankarbeitstag
   (nicht Samstag, Sonntag, 1.1., Karfreitag, Ostermontag, 1.5., 25. und 26.12.).
2. Den Stapel prüfen: Positionen mit Zahler, gekürzter IBAN, Mandatsreferenz, Ende-zu-Ende-Referenz und Betrag.
   Einzelne Positionen lassen sich **entfernen**, der ganze Stapel lässt sich mit Grund **verwerfen**.
3. **„Freigeben“** (Recht `finance.debits.approve`). Ist das Vier-Augen-Prinzip eingeschaltet, gibt eine zweite
   Person frei.
4. **„Datei erzeugen“**: Die Anwendung prüft jede Position noch einmal (Rechnung offen, Mandat gültig, Einzugstag
   möglich), erzeugt die Datei, prüft sie gegen das offizielle Schema und speichert sie unveränderlich mit Prüfsumme.
   Danach lässt sich der Stapel **weder verwerfen noch erneut exportieren**, damit nichts doppelt eingezogen wird.
5. **„Datei herunterladen“** und im Onlinebanking hochladen. Jeder Download steht im Audit-Protokoll.
6. Sobald die Gutschrift im importierten Kontoauszug steht (§9.4):
   - **„Sammelgutschrift zuordnen“**: Sie wählen den Umsatz; jede offene Position wird ihrer Rechnung zugeordnet.
   - **„Einzelgutschriften suchen“**: Bucht die Bank jede Lastschrift einzeln, findet die Anwendung die Umsätze über
     Ende-zu-Ende-Referenz und Betrag. Zugeordnet wird nur bei genau einem Treffer und nur auf Ihren Klick
     (Entscheidung F-7).
   
   Sind alle Positionen bezahlt oder zurückgegeben, steht der Stapel auf „verbucht“.
7. **„Rücklastschrift“** je Position, wenn die Bank eine Lastschrift zurückgibt: Rückgabegrund (z. B. MD06 – Rückgabe
   auf Verlangen des Zahlers, AM04 – keine Deckung) und Notiz. Die Rechnung ist danach **wieder offen**; Gebühren werden
   dem Mitglied nicht berechnet (Entscheidung F-8). War die Position schon bezahlt, wählen Sie die **Rückbuchung** aus
   dem Kontoauszug: Sie wird mit der Gutschrift verrechnet und erscheint nicht als offene Zahlung. Die Rechnung können
   Sie danach in einen neuen Stapel übernehmen oder auf anderem Weg einziehen.

**Hinweise:**
- Eine Rechnung in einem noch offenen Stapel lässt sich nicht stornieren; entfernen Sie sie vorher aus dem Stapel.
- Wiederkehrende Mandate werden immer als Folgelastschrift (RCUR) eingereicht, einmalige als OOFF.
- Die Datei enthält IBAN und Namen der Zahler; laden Sie sie nur auf dem Rechner herunter, mit dem Sie das
  Onlinebanking nutzen, und löschen Sie die heruntergeladene Kopie nach dem Hochladen.

### 9.6 Zuordnungsvorschläge und Umbuchungen (ab 0.4.3)

**Finanzen → Zuordnung** (Recht `receivables.manage`) zeigt die Zahlungseingänge aus den Kontoauszügen und Kassen,
die noch nicht vollständig zugeordnet sind, und schlägt die passende offene Rechnung vor. **Nichts wird automatisch
übernommen** (Entscheidung F-7); Sie bestätigen jeden Vorschlag.

**Woran die Anwendung eine Zahlung erkennt** (die Gründe stehen unter jedem Vorschlag):
- Rechnungsnummer im Verwendungszweck, auch wenn die Bank sie mit Leerzeichen oder Zeilenumbruch trennt;
- Mitglieds- oder Debitorennummer (`10.081` wird auch als `10081` erkannt);
- IBAN des Zahlers, wenn sie bei den Bankverbindungen des Mitglieds oder Rechnungsempfängers hinterlegt ist;
- Mandatsreferenz einer Lastschrift;
- dazu der Betrag: genau der offene Betrag, die Summe mehrerer Rechnungen desselben Zahlers oder ein Teilbetrag.

Der **Betrag allein** ergibt nie einen Vorschlag, weil viele Mitglieder denselben Beitrag zahlen (K-23).

**Sicherheit:**

| Kennzeichen | Bedeutung |
|---|---|
| sicher | Rechnungsnummer oder Mandatsreferenz **und** genau passender Betrag; kein gleich guter anderer Vorschlag |
| wahrscheinlich | mehrere Merkmale passen, z. B. Mitgliedsnummer und IBAN mit passendem Betrag |
| möglich | nur ein schwächeres Merkmal passt; bitte genau prüfen |
| mehrdeutig | zwei oder mehr Vorschläge sind gleich gut; nie „sicher“ (K-24) |

**Bedienung:**
- Oben wählen Sie, was angezeigt wird: mit Vorschlag, nur „sicher“, ohne Vorschlag oder alle.
- **„Übernehmen“** beim Vorschlag ordnet die Zahlung sofort zu. Mehrere Zahlungen: Vorschlag jeweils ankreuzen, dann
  **„Ausgewählte übernehmen“** und bestätigen.
- Hat sich inzwischen etwas geändert (z. B. jemand hat die Rechnung von Hand zugeordnet), wird nichts übernommen und
  die Meldung bittet Sie, die Liste neu zu laden (K-27).
- **Teilzahlung:** Der kleinere Betrag wird als Teilbetrag vorgeschlagen; die Rechnung bleibt teilweise offen.
  **Überzahlung:** Vorgeschlagen wird nur der offene Betrag; der Rest bleibt am Umsatz und kann von Hand zugeordnet
  werden. **Sammelzahlung:** Zahlt jemand mehrere Rechnungen auf einmal, schlägt die Anwendung alle vor, wenn die Summe
  genau passt (K-26).
- Rechnungen in einem **offenen Lastschriftstapel** erscheinen nicht; sie werden über den Stapel zugeordnet (§9.5, K-25).
- Eine übernommene Zuordnung lösen Sie wie gewohnt unter Offene Posten → „Zahlungen“.

Auch im Dialog **„Zahlung zuordnen“** der offenen Posten (§9.3) stehen die vorgeschlagenen Umsätze oben, mit dem
Kennzeichen „Vorschlag: sicher/wahrscheinlich/möglich“ und den Gründen.

**Umbuchungen zwischen Vereinskonten** (z. B. Bareinzahlung aus der Kasse auf das Girokonto oder Übertrag auf ein
Sparkonto) sind keine Einnahme und keine Ausgabe. So verknüpfen Sie sie (Recht `finance.transfers.manage`):
- Auf der Seite **Zuordnung** unter **„Mögliche Umbuchungen zwischen Vereinskonten“**: gleicher Betrag auf zwei
  Vereinskonten, höchstens 5 Tage auseinander. „sicher“, wenn im Umsatz die IBAN des anderen Vereinskontos steht;
  „möglich“ bei Kasse und Bankkonto (K-28). **„Verknüpfen“** verbindet beide Buchungen.
- In der **Umsatzliste eines Kontos** mit **„Als Umbuchung“**: Sie wählen die Gegenbuchung auf einem anderen
  Vereinskonto (umgekehrter Betrag, höchstens 14 Tage auseinander). Bei einem Bankkonto können Sie stattdessen die
  **Gegenbuchung im Kassenbuch erzeugen** lassen (z. B. Bareinzahlung); dafür brauchen Sie zusätzlich das Recht für
  Kassenbuchungen. Die Kassenbuchung erhält das Datum des Bankumsatzes und den Text „Umbuchung von/an …“ (K-30).

Verknüpfte Buchungen tragen das Kennzeichen **„Umbuchung von/an …“** mit Link auf das andere Konto. Sie zählen nicht in
den Summen der Einnahmen und Ausgaben (die Umbuchungen stehen in einer eigenen Zeile darunter), lassen sich keiner
Rechnung zuordnen und nicht stornieren (K-29). **„Umbuchung lösen“** (mit Grund) hebt die Verknüpfung auf; beide
Buchungen bleiben bestehen. Eine erzeugte Kassenbuchung stornieren Sie danach bei Bedarf im Kassenbuch.

### 9.7 Bankzugänge und Umsatzabruf (ab 0.4.4; FinTS ab 0.9.1)

**Finanzen → Bankzugänge** (Recht `finance.banking.use`) ruft Kontostand und Umsätze direkt ab, statt eine Datei
hochzuladen. Es gibt zwei Arten:

- **Onlinebanking (FinTS)** (ab 0.9.1): verbindet sich mit Ihrer Bank, **nur lesend** – Überweisungen oder
  Lastschriften sind darüber nicht möglich. Erscheint erst, wenn die Administration die Bankanbindung unter
  sys → Bankanbindung eingerichtet hat. **Solange eine Bank noch nicht abgenommen ist**, steht auf der Karte gelb „Mit
  dieser Bank noch nicht abgenommen“: Prüfen Sie das Ergebnis mit dem Kontoauszug der Bank und nutzen Sie im Zweifel
  den Datei-Import (§9.4). Den ersten Abruf mit einem echten Vereinskonto nur nach Freigabe durch den Vorstand.
- **Simulation**: verbindet sich mit keiner Bank, liefert erfundene Konten und Umsätze und ist überall gelb als
  **„Simulation“** gekennzeichnet. Sie erscheint nur auf Installationen, auf denen die Administration sie für Test oder
  Schulung eingeschaltet hat.

Ist keines von beiden eingerichtet, importieren Sie Kontoauszüge als Datei (§9.4).

**Bankzugang einrichten:** „Bankzugang einrichten“, Bezeichnung, Art, bei FinTS die **Bank**, und Ihren
**Anmeldenamen** bei der Bank (Anmeldename oder VR-NetKey bzw. Legitimations-ID laut Bank) eintragen. Der Anmeldename wird verschlüsselt gespeichert und nur gekürzt angezeigt. **Bankzugänge gehören Ihnen
persönlich**; andere sehen sie nicht, auch nicht mit denselben Rechten.

**PIN und TAN:** Die PIN geben Sie bei **jedem** Vorgang ein; sie wird **nicht gespeichert**. Verlangt die Bank eine
Freigabe, wird die PIN deshalb zusammen mit der TAN noch einmal abgefragt. Auch die TAN wird nirgends gespeichert.
Senden Sie PIN oder TAN nie per E-Mail oder in Tickets.

**Synchronisieren:** holt die Konten und TAN-Verfahren Ihres Zugangs. Konten mit derselben IBAN wie ein aktives
Vereinskonto werden automatisch verknüpft; sonst steht in der Kontentabelle ein Hinweis (Vereinskonto unter Konten und
Kassen anlegen, dann „verknüpfen“). Das TAN-Verfahren wählen Sie danach in der Auswahl der Karte. Meldet die Bank
mehrere **TAN-Medien** (z. B. zwei Smartphones oder einen TAN-Generator), wählen Sie unter „TAN-Medium“, wo Sie
Freigaben erhalten; gibt es nur eines, wird es automatisch genommen.

**Umsätze abrufen** (zusätzlich Recht „Kontoauszüge importieren“): Vereinskonto, Zeitraum (höchstens bis heute) und
PIN eingeben. Das Ergebnis ist ein **Kontoauszug im Probelauf** wie bei einer hochgeladenen Datei (§9.4): Sie prüfen
Dubletten und Salden und übernehmen erst dann. Ein erneuter Abruf desselben Zeitraums ergibt nur Dubletten.
Bei FinTS holt die Anwendung das Format CAMT, wenn die Bank es anbietet, sonst MT940; **Vormerkposten** (noch nicht
gebuchte Umsätze) werden nie übernommen. Mit jedem Abruf kommt auch der **Kontostand laut Bank** (§9.1).
**Simulierte Umsätze nicht auf einem echten Vereinskonto übernehmen.**

**Freigabe (TAN):** Verlangt die Bank eine TAN, erscheint ihr Hinweistext; TAN und PIN eingeben, „TAN senden“. Bei
einer **Freigabe in der App** bestätigen Sie in der App und klicken dann „Freigabe prüfen“. Bei **photoTAN** erscheint
die Grafik im Dialog; scannen Sie sie mit der App oder dem Lesegerät der Bank. Die Freigabe muss innerhalb
von **5 Minuten** erfolgen; sonst ist der Vorgang abgelaufen und Sie starten neu. Je Zugang läuft höchstens ein
Vorgang; ein offener Vorgang lässt sich auf der Karte freigeben oder abbrechen.

**Fehler und Sperre:** Nach einem Fehler (z. B. falsche TAN, Verbindungsabbruch) wird nichts automatisch wiederholt;
starten Sie den Vorgang neu. Rückmeldungen der Bank stehen mit Code und Text beim Vorgang (unter „Letzte Vorgänge“);
sie helfen bei Rückfragen an die Bank. Nach **3 falschen PINs** ist der Zugang gesperrt. Lassen Sie die Sperre zuerst bei der
Bank aufheben und klicken Sie dann „Sperre zurücksetzen“ (mit Begründung).

**Simulation zum Üben:** Jede PIN außer `0000` gilt; `0000` simuliert eine falsche PIN. Die TAN lautet `123456`;
`000000` simuliert einen Verbindungsabbruch. Für die letzten 90 Tage ist keine TAN nötig, für ältere Zeiträume schon.


## 10. Buchhaltung (ab 0.5.0)

Die Buchhaltung ordnet jeden Umsatz und jede Kassenbuchung fachlich zu. Der Umsatz selbst bleibt unverändert; die
Zuordnung liegt daneben. Die Anwendung ist eine **Einnahmen-/Ausgabenrechnung**, keine doppelte Buchführung.
Benötigte Rechte: „Buchungen ansehen“, „Buchungen zuordnen“, für die Stammdaten „Klassifikation pflegen“, ab 0.5.1
„Buchungen festschreiben“ und „Zeitraum abschließen“ (Rolle „Buchhaltung“). Das Wiederöffnen eines Zeitraums und die
Einstellungen der Buchhaltung sind eigene Rechte außerhalb der Rolle, z. B. für den Vorstand.

### 10.1 Klassifikation

Unter Finanzen → **Klassifikation** pflegen Sie drei Stufen: **Kategorie** (z. B. Verwaltung) → **Kosten- bzw.
Erlösart** (z. B. Telefon/Internet) → **Verwendung** (z. B. Allgemein, Projekt A). Dazu kommen **Projekte**; ein
Projekt kann als Förderprojekt gekennzeichnet werden (Förderangaben und Nachweise ab 0.5.4, §10.8).

- **Vorschlagsliste:** Solange noch keine Kategorie besteht, lässt sich eine Liste für gemeinnützige Vereine
  einspielen (14 Kategorien, jede Art mit der Verwendung „Allgemein“). Danach ist alles frei änderbar. Die Liste ist
  keine steuerliche Beratung.
- **Richtung:** Kategorie und Art gelten für Einnahmen, Ausgaben oder beides. Bei einer Buchung werden nur passende
  Werte angeboten.
- **Steuerlicher Bereich** (ideeller Bereich, Vermögensverwaltung, Zweckbetrieb, wirtschaftlicher Geschäftsbetrieb):
  optional als Vorgabe je Art; bei der Teilposition änderbar.
- **Verwendung mit Projekt:** Ist einer Verwendung ein Projekt zugeordnet, erhält jede Teilposition mit dieser
  Verwendung das Projekt automatisch.
- **Gültigkeit:** „Gültig ab/bis“ begrenzt, für welche Buchungstage ein Wert gewählt werden kann.
- **Deaktivieren statt löschen:** Verwendete Werte (oder Werte mit untergeordneten Werten) lassen sich nur
  deaktivieren. Bestehende Teilpositionen behalten sie. Eine Änderung von Code oder Bezeichnung wird mit dem
  bisherigen Stand protokolliert. Art bzw. Verwendung eines bereits verwendeten Werts lassen sich nicht umhängen;
  legen Sie dafür einen neuen Wert an.

### 10.2 Buchungen zuordnen

Finanzen → **Buchungen** zeigt Umsätze und Kassenbuchungen mit Status:

| Status | Bedeutung |
|---|---|
| offen | noch keine Teilposition |
| teilweise zugeordnet | Teilpositionen vorhanden, aber ein Rest ist offen |
| vollständig zugeordnet | die Teilbeträge ergeben den Umsatz auf den Cent genau |
| festgeschrieben | mit Belegnummer festgeschrieben und unveränderlich (ab 0.5.1) |
| neutral | Umbuchung zwischen Vereinskonten, stornierte Buchung oder Storno-Buchung; wird nicht zugeordnet |

„Zuordnen“ öffnet den Umsatz mit allen Angaben der Bank. Mit **„Teilposition hinzufügen“** legen Sie beliebig viele
Teilpositionen an; der noch offene Betrag wird vorgeschlagen. Je Teilposition: **Betrag ohne Vorzeichen**, Kategorie,
Kosten-/Erlösart, Verwendung, optional Projekt, steuerlicher Bereich und Kommentar. Unter den Teilpositionen steht der
offene Rest. Die Teilbeträge dürfen den Umsatz nicht übersteigen.

**Beispiel:** Telefonrechnung 120 € → 50 € Verwaltung „Allgemein“, 40 € „Projekt A“, 30 € „Projekt B“. Bei 50 + 40 +
29,99 € bleibt die Buchung „teilweise zugeordnet“ mit 0,01 € Rest.

**Umbuchung und Storno:** Ein bereits in Teilpositionen zugeordneter Umsatz lässt sich weder als Umbuchung verknüpfen
noch stornieren. Entfernen Sie zuerst die Teilpositionen (alle entfernen und speichern).

### 10.3 Vorbelegung aus Rechnungen (ab 0.5.1)

Wird ein Zahlungseingang einer Rechnung zugeordnet (Finanzen → Offene Posten oder Zuordnung), legt die Anwendung die
Teilpositionen selbst an. Die Klassifikation dafür hinterlegen Sie unter Finanzen → Klassifikation im Abschnitt
**„Vorgaben für Rechnungen“**:

- **Beitrag** (je Eintrag des Beitrags-Pools) und **zzgl. Betrag** (der individuelle Zusatzbetrag dieses Eintrags).
  Ohne eigene Vorgabe für den zzgl. Betrag gilt die des Beitrags.
- **Erlös** (je Erlös): Eine Rechnung über Erlöse wird nach ihren Positionen aufgeteilt.

Beispiel: Beitrag 40 € mit zzgl. Betrag 10 €, Zahlung 50 € → zwei Teilpositionen über 40 € und 10 €. Zahlt ein Mitglied
mehr als offen ist, bleibt der Rest als „teilweise zugeordnet“ offen (K-6). Vorbelegte Teilpositionen tragen den Hinweis
„Vorbelegt aus Rechnung …“. Gibt es keine Vorgabe, bleibt der Anteil offen.

Die Vorbelegung gilt nur, solange niemand die Buchung von Hand gespeichert hat; danach bleibt Ihre Zuordnung
unverändert. Wird die Zahlungszuordnung gelöst, verschwinden die vorbelegten Teilpositionen wieder. Haben Sie eine
Vorgabe erst nachträglich hinterlegt, holt **„Vorbelegung aus Rechnungen nachholen“** (Finanzen → Buchungen) die
Vorbelegung für alle betroffenen Buchungen nach.

### 10.4 Festschreiben (ab 0.5.1)

Vollständig zugeordnete Buchungen schreiben Sie fest: einzeln im Dialog mit **„Festschreiben“** oder gesammelt, indem
Sie in der Liste die Zeilen ankreuzen und **„Ausgewählte festschreiben“** wählen. Dabei entsteht die **Belegnummer**
je Konto und Geschäftsjahr, z. B. `2027-KASSE-0001`, `2027-GIRO-0001`. Mehrere Buchungen erhalten ihre Nummern in der
Reihenfolge des Buchungstags. Das Jahr in der Nummer ist das Geschäftsjahr, benannt nach dem Jahr seines Beginns.

Das **Kürzel** des Kontos (KASSE, GIRO …) legen Sie unter Finanzen → Konten und Kassen fest. Ohne Angabe wird es aus der
Kontoart vorbelegt (KASSE bzw. BANK, ab dem zweiten Konto mit Ziffer). Nach dem ersten Beleg lässt es sich nicht mehr
ändern.

Danach sind Buchung und Teilpositionen **unveränderlich**; auch der Umsatz lässt sich nicht mehr stornieren. Ist das
**Vier-Augen-Prinzip** eingeschaltet (Finanzen → Periodenabschluss, Abschnitt „Einstellungen der Buchhaltung“), schreibt
nicht fest, wer die Teilpositionen zuletzt gespeichert hat; die Anwendung nennt dann den Grund.

**Korrigieren:** Öffnen Sie die festgeschriebene Buchung und wählen Sie **„Korrigieren“**. Nach Angabe eines Grunds
entsteht eine neue, noch nicht festgeschriebene Buchung mit denselben Teilpositionen, die Sie ändern und erneut
festschreiben; sie erhält eine neue Belegnummer. Die bisherige Buchung bleibt mit Belegnummer und Grund im **Verlauf**
sichtbar.

### 10.5 Periodenabschluss (ab 0.5.1)

Unter Finanzen → **Periodenabschluss** schließen Sie einen frei wählbaren Zeitraum ab, typischerweise einen Monat.
Vor dem Export für die Kassenprüfung (ab 0.5.3) ist das **Geschäftsjahr** abzuschließen; „Geschäftsjahr übernehmen“
trägt Beginn und Ende ein.

1. Zeitraum eintragen und **„Prüfen“** wählen. Die Anwendung zeigt, welche Umsätze noch nicht festgeschrieben sind, und
   die Salden aller Konten zum Ende des Zeitraums.
2. Sind alle Umsätze festgeschrieben oder neutral, bestätigen Sie, dass die Salden mit Kontoauszügen und Kassenzählung
   übereinstimmen, und schließen ab. Die Salden werden mit dem Abschluss gespeichert.

Abschließen lassen sich nur vergangene Zeiträume, die sich mit keinem anderen abgeschlossenen Zeitraum überschneiden.
Im abgeschlossenen Zeitraum sind gesperrt: neue Kassenbuchungen und Stornos, die Übernahme von Kontoauszügen,
Zuordnen, Festschreiben und Korrigieren von Buchungen sowie Umbuchungen verknüpfen und lösen. Maßgeblich ist der
Buchungstag.

**Wiederöffnen** darf nur, wer das eigene Recht dazu hat (nicht in der Rolle „Buchhaltung“), und nur mit Begründung.
Festgeschriebene Buchungen bleiben dabei festgeschrieben. Abschluss und Wiederöffnen stehen im Audit-Protokoll.

### 10.6 Belege (ab 0.5.2)

Unter Finanzen → **Belege** legen Sie Rechnungen, Quittungen, Lieferscheine, Zahlungsnachweise und Förderbescheide als
Datei ab. Erlaubt sind PDF, XML (E-Rechnung), JPEG, PNG, WebP sowie Word (DOCX) und Excel (XLSX) **ohne Makros**, je
höchstens 20 MB. Alte Office-Formate (DOC, XLS), Dateien mit Makros und ZIP-Archive werden abgelehnt. Jede Datei wird
vor dem Speichern auf Viren geprüft und verschlüsselt abgelegt; sie lässt sich danach nicht mehr verändern oder
ersetzen. Dieselbe Datei kann nur einmal abgelegt werden.

**Hochladen:** Dateien auswählen oder in das Feld ziehen, auch mehrere auf einmal. Bei einer **E-Rechnung** (XRechnung
oder ZUGFeRD) übernimmt die Anwendung Nummer, Aussteller, Datum und Betrag aus der Datei, soweit Sie diese Angaben nicht
selbst eingetragen haben; bitte prüfen. Mit „Angaben ergänzen“ tragen Sie Belegart, Nummer, Datum, Aussteller, Betrag
und Beschreibung nach.

**Belegeingang:** Noch nicht verknüpfte Belege stehen im Belegeingang (Anzeige „Belegeingang“). Eingangsrechnungen
werden nicht vorab gebucht: Sie warten im Belegeingang, bis die Zahlung als Umsatz vorliegt, und werden dann damit
verknüpft.

**Verknüpfen:** Im Beleg unter „Mit Umsatz verknüpfen“ den Umsatz suchen; angezeigt werden zuerst Umsätze ohne Beleg.
Optional geben Sie die Nummer der Teilposition an. Ein Beleg kann an mehreren Umsätzen hängen, z. B. eine
Sammelrechnung, die in zwei Raten bezahlt wurde. Alternativ öffnen Sie unter Finanzen → Buchungen den Umsatz und hängen
im Abschnitt **„Belege“** eine neue Datei an oder wählen einen Beleg aus dem Belegeingang; „(Betrag passt)“ markiert
Belege mit gleichem Betrag.

**Belegstatus:** In der Liste der Buchungen zeigt die Spalte „Beleg“ „vorhanden“, „fehlt“ oder „nicht nötig“; der
Filter „Belegstatus“ zeigt z. B. alle Umsätze ohne Beleg. Umbuchungen und Stornos brauchen keinen Beleg. Für andere
Umsätze ohne eigenen Beleg, etwa eine Kontoführungsgebühr, wählen Sie im Buchungsdialog „Beleg nicht nötig, weil …“ mit
Grund. Festschreiben ist auch ohne Beleg möglich.

**Kontoauszug als PDF:** „Kontoauszug (PDF) ablegen“, dann Bankkonto, Auszugsnummer und Zeitraum angeben (die Anwendung
liest das PDF nicht aus). Der Auszug wird mit allen Umsätzen des Kontos in diesem Zeitraum verknüpft, auch mit Umsätzen,
die erst später importiert werden. Als Beleg einer Buchung zählt er nur, wenn Sie ihn dort zusätzlich von Hand anhängen.

**Ändern, Lösen, Verwerfen:** Die Angaben eines Belegs lassen sich ändern, bis er an einer festgeschriebenen Buchung
oder in einem abgeschlossenen Zeitraum hängt. Eine Verknüpfung lösen Sie im Beleg mit Grund, solange die Buchung nicht
festgeschrieben und der Zeitraum offen ist. Einen falsch hochgeladenen Beleg, der nie verknüpft war, können Sie mit Grund
**verwerfen**: Die Datei wird entfernt, der Eintrag bleibt sichtbar („verworfene anzeigen“). Andere Belege lassen sich
nicht löschen; sie werden nach Ablauf der Aufbewahrungsfrist (am Beleg angezeigt, 8 Jahre) über die Löschliste mit
Freigabe durch eine zweite Person bereinigt (ab 0.9.3, Abschnitt 6.8): Die Datei wird gelöscht, die Angaben ohne
Personenbezug bleiben.

Hochladen, Ändern, Verknüpfen, Lösen, Verwerfen und jeder Abruf einer Datei stehen im Audit-Protokoll. Belege ansehen
darf, wer ein Recht der Buchhaltung hat; Belege ablegen und verknüpfen braucht das Recht „Belege“ (`documents.write`).

### 10.7 Auswertungen (ab 0.5.3)

Unter Finanzen → **Auswertungen** stehen sechs Bereiche zur Verfügung. Alle Summen beruhen auf den **Teilpositionen** der
Buchungen (§10.2). Beträge, die noch keiner Teilposition zugeordnet sind, erscheinen getrennt als „nicht zugeordnet“;
Umbuchungen zwischen Vereinskonten und Stornos sind neutral und zählen nicht mit. Maßgeblich ist der **Buchungstag** des
Umsatzes. Damit wird jeder Betrag genau einmal gezählt.

- **Auswertung:** Zeitraum und beliebige Filter (Konto, Einnahmen/Ausgaben, Kategorie, Kosten-/Erlösart, Verwendung,
  Projekt, steuerlicher Bereich, Buchungs- und Belegstatus). Das Ergebnis zeigt Anzahl, Einnahmen, Ausgaben und Saldo je
  Kategorie; mit einem Klick auf die Kategorie klappen Kosten-/Erlösarten und Verwendungen auf. „anzeigen“ listet die
  einzelnen Teilpositionen mit Buchungstag, Text, Belegnummer und Links zu den Belegen. Darunter stehen die Summe der
  zugeordneten Beträge, der nicht zugeordnete Rest und die Gesamtsumme, außerdem die Zahl der neutralen Buchungen und die
  offenen Forderungen nach heutigem Stand (nicht in den Summen).
- **Jahresübersicht:** Einnahmen und Ausgaben je Monat des Geschäftsjahres und Kategorie, mit Summen und Saldo.
- **Umsatzübersicht:** alle Umsätze eines Kontos für einen Tag, einen Kalendermonat oder einen freien Zeitraum (Von und
  Bis jeweils einschließlich), mit Anfangs- und Endsaldo und laufendem Saldo. Sie ist als **„Interne Umsatzübersicht –
  kein Bank-Original“** gekennzeichnet und ersetzt den Kontoauszug der Bank nicht. Hinweise erscheinen, wenn der
  Zeitraum vor dem Anfangsdatum des Kontos beginnt, wenn für ein Bankkonto keine Kontoauszüge importiert sind, wenn
  zwischen den importierten Auszügen Lücken liegen oder wenn ein Endsaldo laut Kontoauszug vom berechneten Saldo
  abweicht. Übereinstimmende Salden werden als bestätigt angezeigt.
- **Kassenbericht:** für eine Barkasse und einen frei wählbaren Zeitraum: Anfangs- und Endbestand, alle Kassenbuchungen
  mit Belegnummer, eine Zeile für den gezählten Bestand und Unterschriftszeilen für Kassenwart/in und Kassenprüfer/in.
- **Fehlende Belege:** Umsätze ohne Beleg, bei denen auch nicht „Beleg nicht nötig“ vermerkt ist (§10.6).
- **Kassenprüfung:** Export aller Umsätze eines Geschäftsjahres mit Teilpositionen, Klassifikation, Belegnummern,
  Belegen und den unveränderlichen Buchungsreferenzen, dazu Bestände je Konto und Summen je Kategorie. Der Export ist erst
  möglich, wenn das Geschäftsjahr abgeschlossen ist, als Jahresabschluss oder lückenlos durch abgeschlossene Zeiträume
  (§10.5).

Jede Ansicht lässt sich als **PDF**, als **CSV** und ab 0.7.0 als **Excel-Datei (XLSX)** herunterladen, der
Kassenbericht als PDF. Die CSV-Dateien sind UTF-8 mit Semikolon, Dezimalkomma und Datum TT.MM.JJJJ; sie öffnen sich in
Excel und LibreOffice. Die Excel-Datei enthält dieselben Zeilen und Summen; Beträge und Datumsangaben sind dort echte
Zahlen bzw. Datumswerte, mit denen sich weiterrechnen lässt. Ist unter sys → Organisation ein Vereinslogo hochgeladen,
steht es oben rechts auf der ersten Seite jedes PDF. Jede Datei nennt
Verein, Zeitraum, Filter und Erstellungszeitpunkt. Ansehen darf, wer ein Recht der Buchhaltung hat; Herunterladen
braucht das Recht „Auswertungen herunterladen“ (`accounting.export`). Jeder Download steht im Audit-Protokoll.

### 10.8 Förderprojekte (ab 0.5.4)

Ein Projekt wird unter Finanzen → **Klassifikation** angelegt und dort als **Förderprojekt** gekennzeichnet (§10.1).
Unter Finanzen → **Förderprojekte** stehen dann alle Förderprojekte mit Fördergeber, Zeitraum, Budget, Einnahmen,
Ausgaben, Restbudget und dem Stand der Nachweise. Ein Klick auf das Projekt öffnet drei Bereiche:

- **Förderangaben:** Fördergeber und bewilligtes Budget (Pflicht), Aktenzeichen, Eigenanteil, Stichtag des
  Verwendungsnachweises, „Aufbewahren bis“ (wenn der Fördergeber länger als 8 Jahre verlangt, Löschkonzept) und
  Hinweise. Darunter wählen Sie die **förderfähigen Kosten** als Prüfhilfe: ganze Kosten-/Erlösarten oder einzelne
  Verwendungen. Ausgaben anderer Arten erscheinen in der Übersicht als „nicht förderfähig?“. Das ist nur ein Hinweis;
  maßgeblich ist der Förderbescheid. Ohne Auswahl gibt es keine Markierung. Ändern darf, wer die Klassifikation pflegt.
- **Projektunterlagen:** Förderbescheid, Antrag oder Schriftwechsel hochladen oder einen vorhandenen Beleg der Art
  „Förderbescheid“ ablegen. Abgelegte Unterlagen stehen nicht mehr im Belegeingang und lassen sich nicht verwerfen;
  entfernen geht nur mit Grund.
- **Übersicht und Nachweispaket:** für einen Zeitraum (vorbelegt aus Laufzeit bzw. Stichtag) alle Teilpositionen, die
  diesem Projekt zugeordnet sind. Gezählt wird nur der Projektanteil: Ist eine Telefonrechnung über 120 € zu 40 € dem
  Projekt zugeordnet, zählen 40 € („von 120,00 €“). Je Position stehen Beleg, Kontoauszug bzw. Kassenbuch und fehlende
  Nachweise:
  - **Beleg fehlt**, wenn kein Beleg am Umsatz hängt und nicht „Beleg nicht nötig“ vermerkt ist (§10.6);
  - **Kontoauszug fehlt**, wenn bei einem Bankkonto kein Kontoauszug-PDF den Buchungstag abdeckt (§10.6). Bei der
    Barkasse ist das Kassenbuch der Zahlungsnachweis.

  Oben stehen Einnahmen, Ausgaben, **Restmittel** (Einnahmen minus Ausgaben) und **Restbudget** (Budget minus
  Ausgaben). Hinweise erscheinen, wenn Nachweise fehlen oder wenn Positionen noch nicht festgeschrieben bzw. der Zeitraum
  nicht abgeschlossen ist; dann kann ein später erzeugtes Paket abweichen.

**Nachweispaket (ZIP):** enthält `00_Uebersicht.pdf` (Projekt, Summen, Belegliste, fehlende Nachweise),
`01_Belegliste.csv`, die **Originale** aller Belege und Kontoauszüge (Ordner `Belege` und `Kontoauszuege`, nummeriert
nach Position), die Projektunterlagen und `MANIFEST.csv` mit Prüfsumme (SHA-256) und Größe jeder Datei. Ein Paket mit
fehlenden Nachweisen ist in Übersicht und Manifest als **„UNVOLLSTÄNDIG“** gekennzeichnet. Einzeln lassen sich auch nur
die PDF-Übersicht oder die Belegliste herunterladen. Herunterladen braucht das Recht „Auswertungen herunterladen“
(`accounting.export`); jeder Download steht im Audit-Protokoll.

**Geschwärzte Kopien:** Muss ein Beleg für den Fördergeber geschwärzt werden (z. B. Namen Dritter), schwärzen Sie eine
Kopie außerhalb der Anwendung und legen sie unter Finanzen → Belege im Beleg unter „Geschwärzte Kopien“ ab. Das Original
bleibt unverändert. Die Kopie wird nie mit Umsätzen verknüpft und erscheint nicht in der Belegliste. Nur wenn Sie beim
Herunterladen „geschwärzte Kopien verwenden“ wählen, ersetzt sie im Paket das Original; die Datei heißt dann
`…_GESCHWAERZT_…` und das Manifest nennt „geschwärzte Kopie, Original intern“.

### 10.9 Budgets und Plan-Ist (ab 0.7.6)

Unter Finanzen → **Budgets** planen Sie für ein Geschäftsjahr Beträge für Einnahmen oder Ausgaben. Ein Budget gilt
für eine **Kosten-/Erlösart**, eine **Verwendung** (die Art wird dann übernommen) oder ein **Projekt**. Sie können
beides kombinieren, z. B. Projekt „Sommerfest“ × Art „Verpflegung“; dann zählt nur die Art innerhalb des Projekts. Die
Richtung muss zur Art passen. Je Geschäftsjahr gibt es jede Kombination nur einmal. Budgets lassen sich für die
letzten 10 und die nächsten 5 Geschäftsjahre erfassen.

- **Ist** sind alle zugeordneten Teilpositionen nach Buchungstag, ohne Umbuchungen und Stornos (wie in den
  Auswertungen, §10.7). Der **festgeschriebene** Anteil steht daneben.
- **Rest** = Plan minus Ist; **%** = Ist im Verhältnis zum Plan.
- Die Budgets stehen nach Einnahmen und Ausgaben und je **Kategorie**; hat eine Kategorie mehrere Budgets, folgt eine
  Zeile mit ihrer Summe.
- **Stand** gibt es nur bei Ausgaben: „Warnschwelle erreicht“ ab der Warnschwelle (Voreinstellung 90 %, einstellbar
  zwischen 50 und 100 %), „überschritten“ über 100 %. Ein Plan von 0 € mit Ausgaben gilt als überschritten.
  Einnahmen über Plan sind kein Problem und werden nicht markiert. **Es wird nie gesperrt.**
- Überschneiden sich Budgets (z. B. Art „Bürobedarf“ und dieselbe Art im Projekt), zählt eine Teilposition in beiden;
  die Seite weist darauf hin. Die Summen unten zählen sie dann doppelt. Darunter steht das Ist des Geschäftsjahres
  insgesamt, auch für Arten ohne Budget.
- Bei **Förderprojekten** steht zusätzlich das bewilligte Förderbudget über die ganze Laufzeit mit den bisherigen
  Ausgaben (§10.8). Es ist vom Jahresbudget getrennt.
- **Vorjahr übernehmen** kopiert die Budgets des Vorjahres mit ihren Beträgen ins gewählte Jahr. Kombinationen, die es
  dort schon gibt, bleiben unverändert.
- Herunterladen als PDF, CSV oder Excel braucht das Recht „Auswertungen herunterladen“; jeder Download steht im
  Audit-Protokoll.

**Hinweis beim Zuordnen:** Ordnen Sie unter Finanzen → Buchungen eine Ausgabe zu, mit der ein Ausgabenbudget die
Warnschwelle erreicht oder überschreitet, erscheint im Dialog ein Hinweis mit dem Stand nach dem Speichern. Speichern
bleibt möglich. Die Übersicht (Startseite) zeigt eine Kachel „Budgets“ mit überschrittenen und fast ausgeschöpften
Budgets des laufenden Geschäftsjahres, sobald Budgets geplant sind.

Anlegen, Ändern, Löschen, Vorjahr übernehmen und die Warnschwelle brauchen das Recht „Klassifikation pflegen“
(`accounting.master_data`), Ansehen ein Recht der Buchhaltung.

### 10.10 Export für die Steuerberatung (ab 0.7.6)

Unter Finanzen → **Steuerberatung** hinterlegen Sie **Kontonummern** und laden den Export für Ihre Steuerberatung
herunter.

- **Kontonummern:** je Kosten-/Erlösart (Konto) und je Vereinskonto oder Kasse (Gegenkonto), nur Ziffern, 1 bis 8
  Stellen. Es gibt keinen vorgegebenen Kontenrahmen: Stimmen Sie die Nummern mit Ihrer Steuerberatung ab. Leer lassen
  geht; der Export nennt dann die fehlenden Nummern. Ändern braucht das Recht „Klassifikation pflegen“; jede Änderung
  steht im Audit-Protokoll.
- **Export (CSV oder Excel)** für einen frei wählbaren Zeitraum (Buchungstag): eine Zeile je **festgeschriebener**
  Teilposition mit Datum, Belegnummer, Vereinskonto, Gegenkonto, Konto, Einnahme/Ausgabe, Betrag, Kosten-/Erlösart,
  Verwendung, Projekt, Bereich und Buchungstext. **Umbuchungen** zwischen Vereinskonten stehen als „Geldtransit“ mit
  beiden Gegenkonten. Stornos und stornierte Umsätze fehlen. Am Ende stehen die Summen.
- **Vorläufig:** Ist der Zeitraum nicht abgeschlossen (§10.5) oder sind Umsätze darin noch nicht festgeschrieben, steht
  „VORLÄUFIG“ im Kopf der Datei mit der Anzahl der fehlenden Umsätze. Die Seite zeigt diesen Stand vor dem Herunterladen.
- Ein DATEV-Format gibt es nicht. Herunterladen braucht das Recht „Auswertungen herunterladen“; jeder Download steht im
  Audit-Protokoll.

### 10.11 Datenübernahme aus WISO (ab 0.9.0)

Unter Finanzen → **Datenübernahme** gleichen Sie die aus WISO übernommenen Daten zum Stichtag ab und dokumentieren das
Ergebnis (Abnahmetest AT-15). Den Ablauf des Umstiegs beschreibt `MIGRATION.md` §4. Die Seite braucht das Recht
„Datenübernahme“ (`migration.reconcile`).

- **Stichtag der Übernahme:** erster Tag eines Geschäftsjahres. Er gilt für neue Protokolle; vorhandene behalten ihren
  Stichtag. Fehlt der Abrechnungsbeginn (Beiträge → Abrechnungseinstellungen) oder weicht er vom Stichtag ab,
  erscheint ein gelber Hinweis, auch im PDF. Er ist kein Hindernis, sollte vor dem Umstieg aber geklärt sein.
- **Neues Protokoll:** Bezeichnung angeben, z. B. „Testmigration 1“. Es gibt beliebig viele Protokolle.
- **Werte eintragen:** In der Spalte **WISO** tragen Sie den Wert aus WISO zum Stichtag ein (Anzahlen als ganze Zahl,
  Beträge wie 1.234,56). Daneben steht der Wert der Anwendung, die Abweichung (WISO minus VAMIREO.verein) und das
  Ergebnis: „stimmt überein“, „weicht ab“ oder „nicht verglichen“. Die Zeilen: Kontakte und Mitglieder, je Beitrag
  Anzahl und Jahressumme der gültigen Zuordnungen, Bankverbindungen und Mandate, je Vereinskonto und Kasse der Bestand
  zu Beginn des Stichtags. Mit **Freie Zeile hinzufügen** ergänzen Sie weitere Vergleiche; dort tragen Sie beide Werte
  selbst ein.
- **Begründung:** Jede Abweichung und jede Zeile ohne WISO-Wert braucht eine Begründung mit mindestens 10 Zeichen.
  Solange eine fehlt, lässt sich das Protokoll nicht vorlegen. **Speichern** sichert den Entwurf; solange er Entwurf
  ist, rechnet die Anwendung ihre Werte bei jedem Aufruf neu.
- **Vorlegen:** speichert und hält die Werte der Anwendung fest. Danach ändert sich nichts mehr am Inhalt.
- **Bestätigen:** Zwei verschiedene Personen mit dem Recht bestätigen; die vorlegende Person darf eine davon sein.
  Mit der zweiten Bestätigung ist das Protokoll unveränderlich und als **PDF** abrufbar. Bestätigte Protokolle lassen
  sich nicht löschen. Wer vorlegt und bestätigt, erhalten alle mit dem Recht als Hinweis in der Glocke.
- **Zurückweisen:** mit Grund (mindestens 10 Zeichen). Das Protokoll wird wieder ein Entwurf; vorhandene Bestätigungen
  entfallen.
- **Entwurf löschen:** nur Entwürfe.
- Der monatliche Vergleich in den drei Monaten nach dem Umstieg läuft außerhalb der Anwendung (`MIGRATION.md` §4.3).
  Jeder Schritt steht im Audit-Protokoll.

## 11. Mitgliederportal (ab 0.6.0, noch nicht veröffentlicht)

Das Mitgliederportal ist die öffentliche Seite des Vereins unter `https://<host>/portal/`, ohne Anmeldung. Mit 0.6.0
zeigt es eine Begrüßung, Satzung, Beitragsordnung und Datenschutzhinweise als PDF und das Impressum. Ein- und
ausgeschaltet wird es von der Administration (sys → Vereinseinstellungen → Mitgliederportal); voreingestellt ist es aus.
Anträge auf Beitragsänderung folgen mit 0.6.2. Das Portal wird erst nach der Abnahme (0.6.3) und Freigabe des Vereins
veröffentlicht.

### 11.1 Beiträge im Portal anbieten (ab 0.6.1)

Welche Beiträge im Aufnahmeantrag wählbar sind, legt die Beitragsverwaltung fest: Beiträge → Beiträge und Spenden →
Eintrag bearbeiten → Abschnitt **Mitgliederportal**.

- **Im Portal anbieten:** Der Beitrag erscheint im Antrag mit Bezeichnung, Beschreibung, heutigem Betrag und Intervall.
  Nur aktive Beiträge, keine Spenden.
- **Nachweis im Portal:** Bei diesem Beitrag (z. B. „ermäßigt“) kann ein Nachweis als PDF oder Bild (JPEG, PNG,
  höchstens 10 MB) hochgeladen werden. Der Nachweis ist freiwillig; fehlt er, fragen Sie nach.

### 11.2 Aufnahmeantrag im Portal (ab 0.6.1)

Antragstellende füllen unter **Aufnahmeantrag** aus: Person (Anrede, Vorname, Nachname, Geburtsdatum) oder Organisation
(Name, Ansprechperson), Anschrift, E-Mail, auf Wunsch Titel, Ortsteil, Telefon und Bemerkung; den Beitrag und einen
freiwilligen zusätzlichen Betrag in ganzen Euro; die Zahlung per Überweisung oder Lastschrift (dann die IBAN – das
Mandat schickt der Verein nach der Aufnahme auf Papier); den gewünschten Eintritt (heute bis 6 Monate voraus) und die
Kenntnisnahme von Satzung, Beitragsordnung und Datenschutzhinweisen in der gültigen Fassung. Bei Personen unter 18
Jahren sind Name und E-Mail der **gesetzlichen Vertretung** Pflicht.

Nach dem Absenden kommt eine E-Mail mit einem **Bestätigungslink** (24 Stunden gültig) – bei Minderjährigen an die
gesetzliche Vertretung, die damit zustimmt. Erst nach dem Klick auf „Antrag bestätigen“ ist der Antrag eingegangen; die
antragstellende Person erhält eine Eingangsbestätigung mit der **Referenz** (z. B. A-7K3M9QXP). Unbestätigte Anträge
werden nach 7 Tagen gelöscht.

### 11.3 Aufnahmeanträge bearbeiten (ab 0.6.1)

**Mitglieder → Aufnahmeanträge** (Recht `portal.applications`, in der Rolle „Mitgliederverwaltung“ bei
Neuinstallation). Bei neuen Anträgen erscheint eine Benachrichtigung; zusätzlich geht eine E-Mail an das Sammelpostfach
des Vereins, nur mit Referenz und Link.

Die Liste zeigt die offenen Anträge (Filter auch für angenommene, abgelehnte und zurückgezogene). Die Detailseite zeigt
alle Angaben, die IBAN nur gekürzt, den Nachweis zum Herunterladen (wird protokolliert), welche Fassungen der
Rechtstexte bestätigt wurden, den Verlauf und **mögliche Dubletten** (gleiche E-Mail, gleicher Name mit Geburtsdatum,
gleiche Anschrift).

| Aktion | Wirkung |
|---|---|
| Prüfung beginnen | Status „in Prüfung“, damit andere sehen, dass jemand den Antrag bearbeitet |
| Rückfrage … | E-Mail an die antragstellende Person mit Ihrer Frage und einem Link zur Antwort (14 Tage gültig). Der Antrag wartet; die Antwort erscheint im Verlauf, Sie werden benachrichtigt. Die Person kann den Antrag über den Link auch zurückziehen |
| Annehmen … | legt ein **neues Mitglied** an (Angaben vorbelegt und änderbar), Mitgliedsnummer aus dem Nummernkreis oder von Hand, Eintritt, Beitrag mit zusätzlichem Betrag ab dem Eintritt und – bei Lastschrift – die Bankverbindung. Ein **Mandat entsteht nicht**: Erfassen Sie es nach Eingang des unterschriebenen Mandats in der Mitgliedsmaske. Die Person erhält eine Willkommens-E-Mail mit Mitgliedsnummer und Eintritt, ohne Bankdaten |
| Ablehnen … | mit interner Begründung (nicht in der E-Mail) und optionaler Mitteilung an die Person, die per E-Mail geht |
| Als zurückgezogen kennzeichnen … | wenn die Person den Rückzug auf anderem Weg mitteilt; keine E-Mail |

Ist die Person schon als Kontakt erfasst (Dublettenhinweis), legt die Annahme trotzdem einen neuen Kontakt an. Lehnen
Sie in diesem Fall ab oder führen Sie die Kontakte danach von Hand zusammen; eine Verknüpfung mit einem bestehenden
Kontakt gibt es noch nicht.

### 11.4 Beitragsänderung im Portal (ab 0.6.2)

Mitglieder beantragen unter **Beitrag ändern** einen anderen Beitrag oder einen anderen freiwilligen zusätzlichen
Betrag:

1. Mitgliedsnummer (mit oder ohne Punkt) und die beim Verein **hinterlegte** E-Mail-Adresse eingeben, „Link anfordern“.
   Das Portal antwortet immer gleich; nur wenn beides zu einem aktiven Mitglied passt, geht ein Link an diese Adresse
   (30 Minuten gültig, einmal nutzbar). Ist keine oder eine andere Adresse hinterlegt, bleibt nur der schriftliche Weg.
2. Über den Link sieht das Mitglied seinen bisherigen Beitrag und wählt einen angebotenen Beitrag (oder behält den
   bisherigen), den zusätzlichen Betrag in ganzen Euro und den Termin – **frühestens zum Beginn des nächsten
   Abrechnungszeitraums**, höchstens 12 Monate später. Eine Bemerkung ist möglich, ein Nachweis wird bei Bedarf per
   Rückfrage angefordert.
3. Das Mitglied erhält eine Eingangsbestätigung mit Referenz (B-…). Solange ein Antrag offen ist, ist kein weiterer
   möglich.

### 11.5 Beitragsänderungen bearbeiten (ab 0.6.2)

**Mitglieder → Beitragsänderungen** (dasselbe Recht `portal.applications` wie für Aufnahmeanträge). Die Detailseite
zeigt den bisherigen und den beantragten Beitrag, Wunschtermin und frühesten Termin, Hinweise auf Rechnungsentwürfe ab
dem Termin und den Verlauf.

| Aktion | Wirkung |
|---|---|
| Prüfung beginnen | Status „in Prüfung“ |
| Rückfrage … | E-Mail an die hinterlegte Adresse mit Antwortlink (14 Tage); das Mitglied kann antworten oder zurückziehen |
| Genehmigen … | Termin vorbelegt (Wunschtermin, frühestens der früheste Termin), änderbar. **„Ändern ab“:** Die bisherige Beitragszuordnung endet am Vortag, ab dem Termin gilt die neue. Liegen schon Rechnungen oder Entwürfe für Zeiträume ab dem Termin vor, verwerfen Sie die Entwürfe zuerst bzw. wählen einen späteren Termin. Das Mitglied erhält eine E-Mail mit Beitrag und Termin |
| Ablehnen … | mit interner Begründung und optionaler Mitteilung per E-Mail; der bisherige Beitrag bleibt |
| Als zurückgezogen kennzeichnen … | Rückzug auf anderem Weg; keine E-Mail |

### 11.6 Anträge in der Löschliste (ab 0.6.2)

Abgelehnte und zurückgezogene Aufnahmeanträge und Anträge auf Beitragsänderung erscheinen **6 Monate nach der
Entscheidung** in der Löschliste (Abschnitt 6.8) und werden wie Personen und Bankdaten von einer Person vorgeschlagen und
von einer zweiten freigegeben. Gelöscht werden Antrag, Verlauf und Nachweis; im Verlauf der Löschliste bleibt nur die
Referenz. Wird eine Person anonymisiert, werden auch ihre Anträge aus dem Portal gelöscht.


## 12. Kurzanleitungen je Rolle (ab 0.9.4)

Die Kurzanleitungen führen durch die häufigsten Aufgaben einer Rolle. Ausführlich ist jeder Schritt im genannten
Abschnitt beschrieben. Die Bildschirmfotos stammen aus der **Übungsinstallation** mit erfundenen Daten (rotes Band
„ÜBUNG – erfundene Daten“); Ihre Installation zeigt dasselbe ohne dieses Band. Zum Üben richtet die Administration eine
Übungsinstallation ein (Administrationshandbuch, „Übungsinstallation“); dort können Sie alles ausprobieren, ohne dass
eine E-Mail hinausgeht oder eine Bank angesprochen wird. Die Kurzanleitung für die Systemadministration steht im
Administrationshandbuch.

Was Sie sehen, hängt von Ihren Rechten ab. Fehlt eine Seite oder Schaltfläche, fehlt Ihnen das Recht dafür; die Rollen
vergibt die Administration.

### 12.1 Mitgliederverwaltung

![Übersicht mit Kennzahlen](bilder/uebersicht.png)

**Nach der Anmeldung** zeigt die Übersicht die Kennzahlen, die zu Ihren Rechten passen (Abschnitt 1). Gelb hinterlegt
ist, was erledigt werden sollte; ein Klick führt in die passende, schon gefilterte Liste.

![Liste der Mitglieder und Kontakte](bilder/mitglieder-liste.png)

**Mitglied suchen:** Mitglieder → **Mitglieder und Kontakte**, Namen, Nummer oder Ort ins Suchfeld. Filter (Status,
Funktion, Gruppe, fehlende Angaben) grenzen die Liste ein; die Auswahl bleibt in der Adresszeile und lässt sich als
Lesezeichen speichern (6.1).

![Mitgliedsmaske mit Reitern](bilder/mitglied-maske.png)

**Neues Mitglied anlegen:**
1. **Neu anlegen**, Stammdaten und Anschrift eintragen.
2. Reiter **Mitgliedschaft**: „Mitglied“ ankreuzen, Eintritt eintragen, Nummer automatisch vergeben lassen (6.2).
3. Reiter **Beiträge & Spenden**: Beitrag aus dem Pool zuordnen (8.4), bei Lastschrift im Reiter **Bankverbindung** die
   IBAN und das Mandat hinterlegen (6.6, 6.7).
4. Bei Minderjährigen im Reiter **Familie & Vertretung** die gesetzliche Vertretung eintragen (6.13).

**Austritt:** Reiter Mitgliedschaft, **Austritt** mit dem letzten Tag der Mitgliedschaft. Die Beitragszuordnung endet
nicht von selbst; im Reiter Beiträge & Spenden das Ende eintragen (8.4). Nicht löschen: Ausgetretene bleiben erhalten,
bis sie in der Löschliste fällig sind (6.8).

**Listen und Rundschreiben:** Adress-, Geburtstags- und Jubiläumslisten, Etiketten (6.10, 6.14), Rundschreiben per
E-Mail oder Brief (6.11, Recht `members.communicate`).

### 12.2 Beiträge und Abrechnung

![Rechnungen mit Entwürfen zur Freigabe](bilder/beitraege-rechnungen.png)

**Rechnungen freigeben und festschreiben** (8.5):
1. Beiträge → **Rechnungen**, Reiter **Entwürfe**. Jeden Morgen entstehen Entwürfe für fällige Beiträge; die Glocke
   meldet sie. **Fällige jetzt erzeugen** startet denselben Lauf sofort (in der Übung ist das laufende Jahr noch nicht
   abgerechnet; so beginnen Sie dort).
2. Entwürfe prüfen (Betrag, Zahler, Zeitraum), auswählen und **Freigeben**.
3. Freigegebene Rechnungen auswählen und **Festschreiben**: Erst jetzt erhalten sie ihre Nummer und sind unveränderlich.
4. **Versenden** (8.6): per E-Mail, ohne gültige E-Mail-Adresse auf die **Druckliste**. Dort das Sammel-PDF drucken,
   zur Post geben und die Einträge als versendet markieren.

![Mahnvorschläge](bilder/beitraege-mahnungen.png)

**Mahnen** (8.9):
1. Vorher die aktuellen Kontoumsätze übernehmen und zuordnen lassen (Finanzen), sonst warnt die Seite.
2. Beiträge → **Mahnungen**, Reiter Vorschläge: Zahler auswählen, **Entwürfe erstellen**.
3. Entwürfe ansehen (PDF-Vorschau), **Freigeben**, dann **Versenden**.

**Spenden bestätigen:** Beiträge → **Zuwendungsbestätigungen**, im Januar die Sammelbestätigungen des Vorjahres
erstellen, freigeben und unterschreiben (8.10).

### 12.3 Finanzen

![Offene Posten mit Altersstruktur](bilder/finanzen-offene-posten.png)

**Kontoauszug übernehmen und Zahlungen zuordnen** (9.4, 9.6):
1. Finanzen → **Konten und Kassen**, Bankkonto öffnen, **Kontoauszug importieren** (oder unter Bankzugänge abrufen,
   9.7). Den Probelauf prüfen und **Übernehmen**.
2. Finanzen → **Zuordnung**: Die Anwendung schlägt zu jedem Zahlungseingang die passende Rechnung vor. Vorschläge
   prüfen und bestätigen.
3. Finanzen → **Offene Posten** zeigt, was noch offen oder überfällig ist (9.3). Dort auch stunden oder mit Begründung
   ohne Umsatz ausgleichen.

![Lastschriftstapel](bilder/finanzen-lastschriften.png)

**Lastschriften einziehen** (9.5):
1. Finanzen → **Lastschriften**, **Stapel vorbereiten**, Einzugstag und Konto wählen.
2. Positionen prüfen, **Freigeben** (bei eingeschaltetem Vier-Augen-Prinzip eine zweite Person).
3. **Datei erzeugen**, herunterladen und **selbst im Onlinebanking** hochladen. Die heruntergeladene Kopie danach
   löschen.
4. Nach dem Einzug den Kontoauszug übernehmen und am Stapel **Sammelgutschrift zuordnen** (oder Einzelgutschriften
   suchen). Gibt die Bank eine Lastschrift zurück, an der Position **Rücklastschrift** erfassen; die Rechnung ist dann
   wieder offen.

**Kasse:** Finanzen → Konten und Kassen, Kasse öffnen, Einnahmen und Ausgaben mit Beleg erfassen (9.2).

### 12.4 Buchhaltung

![Buchungen mit Status](bilder/buchhaltung-buchungen.png)

**Buchungen zuordnen und festschreiben** (10.2 bis 10.4):
1. Finanzen → **Buchungen**, Filter „offen“ oder „teilweise zugeordnet“.
2. **Zuordnen**: Teilpositionen mit Kategorie, Kosten-/Erlösart und Verwendung anlegen, bis kein Rest bleibt. Zahlungen
   auf Rechnungen sind schon vorbelegt.
3. **Beleg** hochladen oder zuordnen (10.6); fehlende Belege zeigt die Übersicht.
4. Vollständige Buchungen auswählen und **Ausgewählte festschreiben**. Korrekturen danach nur über „Korrigieren“.

**Monats- oder Jahresabschluss:** Finanzen → **Periodenabschluss** (10.5): Abschluss erst, wenn alle Buchungen des
Zeitraums festgeschrieben sind; die Seite nennt, was noch fehlt.

**Budgets und Steuerberatung:** Plan-Ist unter Finanzen → **Budgets** (10.9), Export für die Steuerberatung unter
Finanzen → **Steuerberatung** (10.10).

### 12.5 Kassenprüfung

![Auswertungen](bilder/kassenpruefung-auswertungen.png)

Die Kassenprüfung sieht alles, was sie prüfen muss, und ändert nichts.

1. Finanzen → **Auswertungen** (10.7): **Kassenbericht** je Barkasse als PDF mit Zeile für den gezählten Bestand und
   Unterschriftszeilen, **Umsatzübersicht** je Konto für den Abgleich mit den Kontoauszügen der Bank, Auswertung nach
   Kategorie mit den einzelnen Teilpositionen, Liste der **fehlenden Belege**.
2. Stichproben: in der Auswertung die Teilpositionen anzeigen und den verknüpften **Beleg** öffnen (10.6).
3. **Export für die Kassenprüfung**: alle Umsätze des Geschäftsjahres mit Teilpositionen, Belegen und Beständen. Er
   ist erst möglich, wenn die Buchhaltung das Geschäftsjahr abgeschlossen hat (10.5).
4. Das Ergebnis der Prüfung hält der Verein außerhalb der Anwendung fest (Prüfbericht).
