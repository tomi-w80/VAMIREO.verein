# Feinkonzept Phase 0.6 – Mitgliederportal

| Merkmal | Wert |
|---|---|
| Stand | 27.12.2026; Fragen W-1 bis W-16 am 27.12.2026 entschieden (`ENTSCHEIDUNGSVORLAGE_0.6.md`); Detaildefinition am 27.12.2026 vom Verein freigegeben (V-P-04); Version 0.6.0 (Grundgerüst) umgesetzt, Festlegungen T-1 bis T-8 (§9) am 27.12.2026 vom Verein bestätigt (OE-30) |
| Grundlage | Pflichtenheft §11 (V-P-01 bis V-P-05), V-R-02, V-R-03, V-X-03, §14 (AT-12); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`), insbesondere TA-G02 (keine externen Dienste, kein CAPTCHA-Dienst), TA-X01 bis TA-X07 |
| Entscheidungen | OE-07 (Portaldefinition); Fragen in `ENTSCHEIDUNGSVORLAGE_0.6.md` (W-1 bis W-16) |
| Baut auf | Mitglieder und Nummernkreis (0.2), Beitrags-Pool und Beitragszuordnungen mit Zeiträumen (0.3), Bankverbindungen und SEPA-Mandate (0.3.7, 0.4.2), E-Mail-Versand, Benachrichtigungen, Löschliste (0.5.5) |

Dieses Dokument beschreibt, **wie** das Mitgliederportal gebaut werden soll. Wo eine fachliche Regel offen ist, steht
der Verweis auf die Frage in der Entscheidungsvorlage (z. B. **W-3**).

**Freigabemeilenstein (V-P-04):** Die Antworten auf W-1 bis W-16 bilden zusammen mit diesem Konzept die
Portal-Detaildefinition. Sie wird vom Verein ausdrücklich freigegeben, **bevor** die Antragsformulare gebaut werden.
Bis zur Fachabnahme (AT-12), zur Sicherheitsprüfung und zur ausdrücklichen Freigabe der Veröffentlichung bleibt das
Portal **ausgeschaltet**; entwickelt und getestet wird nur mit erfundenen Daten in der Testumgebung. Die Anwendung
schaltet das Portal nie selbst ein.

## 1. Zuschnitt in Teilversionen

| Version | Inhalt | Voraussetzung |
|---|---|---|
| 0.6.0 | **Portal-Grundgerüst:** eigener Portal-Einstieg und eigene Proxy-Grenze, Schalter (Voreinstellung aus), Portal-Einstellungen in Sys → Vereinseinstellungen, Impressum und Datenschutzhinweise, versionierte Rechtstexte (Satzung, Beitragsordnung, Datenschutzhinweise), Missbrauchsschutz (Formular-Token, verstecktes Feld, Mindestausfüllzeit, Anfragebegrenzung) und E-Mail-Bestätigung als Bausteine | W-1, W-7, W-14 |
| 0.6.1 | **Aufnahmeantrag:** Formular, E-Mail-Bestätigung, Antragseingang mit Referenz, interne Benachrichtigung, Prüfansicht mit Dublettenvorschlägen, Rückfrage, Annahme mit Anlage des Mitglieds, der Beitragszuordnung und ggf. des Mandats, Ablehnung mit Begründung | Freigabe der Detaildefinition; W-2 bis W-8, W-11 bis W-13, W-15, W-16 |
| 0.6.2 | **Beitragsänderung bestehender Mitglieder:** Identifizierung über einen einmaligen, befristeten Link an die hinterlegte E-Mail, Antrag mit gewünschtem Wirksamkeitsdatum, Bearbeitung bis zur neuen zeitlichen Beitragszuordnung | W-9, W-10, W-11 |
| 0.6.3 | **Abnahme:** Fachabnahme AT-12, Sicherheitsprüfung des öffentlichen Teils (automatischer Schwachstellenscan, Prüfung der Rechte jedes öffentlichen Endpunkts, Missbrauchstests), Betriebsanleitung für Subdomain und TLS | – |
| später | Self-Service nach V-P-05 (KANN): Adress- und Bankänderung, Austrittsantrag, eigene Rechnungen, Mitgliedsbescheinigung | eigene Entscheidung |

## 2. Aufbau und Grenzen (V-P-01, V-R-03)

- **Eigener Einstieg:** Das Portal ist eine eigene, kleine Oberfläche (`portal.html`) mit eigenen Routen. Sie teilt keine
  Seiten, keine Menüs und keine Sitzung mit der internen Anwendung.
- **Eigene API-Grenze:** Öffentlich erreichbar sind nur Endpunkte unter `/api/public/v1/portal/…`. Sie sind in einer
  eigenen Liste erfasst; ein Test stellt sicher, dass kein anderer öffentlicher Endpunkt hinzukommt.
- **Adresse (W-1, entschieden):** Das Portal liegt unter dem Pfad **`/portal/`** der bestehenden Adresse; seine
  Schnittstelle unter `/api/public/v1/portal/…`. Der Proxy erhält dafür eigene `location`-Blöcke mit eigenen
  Anfragegrenzen. Die interne Anwendung bleibt unter `/app/` auf derselben Adresse. Portal-Endpunkte lesen keine
  Sitzung der internen Anwendung, und das Portal setzt keine eigenen Sitzungs-Cookies.
- **Schalter:** Portal an/aus unter Sys → Vereinseinstellungen → Portal (Sys-Recht, Audit). Ausgeschaltet antworten alle
  Portal-Endpunkte mit „Das Portal ist derzeit nicht verfügbar“; es werden keine Daten angenommen.
- **Keine Identität aus der internen Anwendung:** Portal-Nutzer haben keine Benutzerkonten, keine Rollen und keine
  Verbindung zu Sys oder AD. Eine Portal-Identität ist eine bestätigte E-Mail-Adresse, beim Änderungsantrag zusätzlich
  die Bindung an genau ein Mitglied über einen einmaligen Link (W-9).
- **Keine erratbaren Kennungen:** Anträge tragen eine zufällige Referenz (z. B. `A-2027-7K3P9X`); interne IDs erscheinen
  im Portal nie. Status und Rückfragen erreicht man nur über Links mit unvermutbarem, gehashtem, befristetem Token.
- **Keine Auskunft über fremde Mitglieder:** Antworten auf Identifizierung und Dubletten sind immer gleich („Falls die
  Angaben zu einem Mitglied passen, erhalten Sie eine E-Mail“); Antwortzeiten werden angeglichen.

### 2.1 Folgen der Entscheidung W-1 (freigegebene Abweichung von V-P-01)

Der Verein hat entschieden, dass Portal und interne Anwendung dieselbe Adresse nutzen und die interne Anwendung
**einschließlich sys** aus dem Internet erreichbar ist. V-P-01 empfiehlt eine eigene Subdomain und verlangt, die interne
Administration nicht öffentlich freizuschalten. Die Abweichung ist in `OFFENE_ENTSCHEIDUNGEN.md` (OE-07) und in der
Anforderungsmatrix als vom Verein freigegeben vermerkt. Sie bleibt dort sichtbar und wird nicht als erfüllt ausgewiesen.

Folgen und Schutzmaßnahmen, die unabhängig davon gelten bzw. umgesetzt werden:

- Anmeldung nur über HTTPS; HSTS und Sicherheits-Header wie bisher (TA-X01).
- Anfragebegrenzung und Sperre nach Fehlversuchen bei der Anmeldung bestehen bereits; die Administration meldet sich
  weiter nur mit zweitem Faktor an (TA-P03).
- Die Sicherheitsprüfung in 0.6.3 schließt die aus dem Internet erreichbare interne Anwendung ein, nicht nur das Portal.
- **Empfehlung, nicht entschieden:** Zwei-Faktor-Anmeldung auch für fachliche Konten mit Zugriff auf Mitglieder- und
  Bankdaten. Eine spätere Trennung (Subdomain oder Beschränkung von `/app/` und sys auf Netze) ist ohne Umbau der
  Anwendung möglich, nur durch Proxy-Einstellungen.

## 3. Missbrauchsschutz ohne externe Dienste (TA-G02)

- **Formular-Token** mit Ausstellungszeit (signiert), **Mindestausfüllzeit** (z. B. 5 Sekunden) und **verstecktes
  Feld** (Honeypot); auffällige Anfragen werden verworfen, ohne dem Absender den Grund zu nennen.
- **Anfragebegrenzung** im Proxy und in der Anwendung (je IP und je E-Mail-Adresse, z. B. 5 Anträge je Stunde und IP,
  3 Bestätigungsmails je Adresse und Tag).
- **E-Mail-Bestätigung (Double-Opt-in):** Ein Antrag gilt erst als eingegangen, wenn der Link in der Bestätigungsmail
  geöffnet wurde (gültig 24 Stunden). Unbestätigte Anträge werden nach 7 Tagen automatisch gelöscht (W-13).
- **Größenbegrenzung** der Anfragen. **Uploads (W-4):** nur der freiwillige Nachweis für ermäßigte Tarife, eine Datei
  (PDF, JPEG, PNG) bis 10 MB, Prüfung der Dateiart am Inhalt und ClamAV wie bei Belegen; ist der Virenscanner nicht
  erreichbar, wird der Upload abgelehnt. Die Datei liegt verschlüsselt beim Antrag und folgt dessen Aufbewahrung (W-13).
- **Keine automatische Aufnahme** und keine automatische Beitragsänderung: Jede Entscheidung trifft eine Person.

## 4. Aufnahmeantrag (V-P-02, 0.6.1)

**Formular:** Pflicht- und Kannfelder nach **W-2**; Beitrag aus den für das Portal freigegebenen Pooleinträgen (**W-3**)
mit optionalem zzgl. Betrag in ganzen Euro und, bei ermäßigten Tarifen, freiwilligem Nachweis (**W-4**); Zahlweise
Lastschrift oder Überweisung, bei Lastschrift nur die IBAN – das Mandat folgt auf Papier (**W-5**); gewünschter Eintritt (**W-8**); bei
Minderjährigen die gesetzliche Vertretung (**W-6**); Kenntnisnahme von Satzung, Beitragsordnung und
Datenschutzhinweisen **in der jeweils gültigen Fassung** (Version und Zeitpunkt werden am Antrag gespeichert, **W-7**);
freiwillige Einwilligungen gibt es vorerst nicht (W-7).

**Ablauf intern** (neue Seite Mitglieder → Anträge, Recht nach **W-11**):

1. *Eingegangen* (nach E-Mail-Bestätigung): interne Benachrichtigung an alle mit `portal.applications` und E-Mail an
   das Sammelpostfach des Vereins, nur mit Referenz und Link (**W-12**); der Antrag erscheint in der Liste.
2. *In Prüfung:* Prüfansicht mit allen Angaben, **Dublettenvorschlägen** (gleiche E-Mail, gleicher Name mit
   Geburtsdatum, gleiche Anschrift – nur Hinweise, keine automatische Zusammenführung, wie V-I-04).
3. *Rückfrage:* Nachricht an den Antragsteller per E-Mail mit Link zur Antwort im Portal; der Antrag wartet.
4. *Angenommen:* Die Person legt Mitglied (oder verknüpft kontrolliert mit einem bestehenden Kontakt), Eintrittsdatum,
   Mitgliedsnummer (**W-15**), Beitragszuordnung ab Eintritt und ggf. die Bankverbindung an. Bei Lastschrift
   entsteht noch **kein Mandat**: Die Annahme-Mitteilung weist auf das Mandat auf Papier hin, das der Verein zuschickt
   und nach Eingang von Hand erfasst (W-5). Die Angaben aus dem
   Antrag sind vorbelegt und vor dem Speichern änderbar. Bestätigungsmail an den Antragsteller (**W-16**), ohne
   Bankdaten.
5. *Abgelehnt* mit Begründung (intern) und Mitteilung (Text frei, Vorlage), *zurückgezogen* durch den Antragsteller.

Jeder Statuswechsel steht mit Zeitpunkt und Person im Verlauf des Antrags und im Audit-Protokoll (V-X-03).

## 5. Beitragsänderung (V-P-03, 0.6.2)

- **Identifizierung (W-9):** Das Mitglied gibt Mitgliedsnummer und E-Mail-Adresse ein. Passen beide zu einem aktiven
  Mitglied mit dieser hinterlegten Adresse, geht an **diese** Adresse ein einmaliger Link (30 Minuten gültig, nur einmal
  nutzbar, an das Mitglied gebunden). Die Antwort im Portal ist in jedem Fall gleich. Mitgliedsnummer und Geburtsdatum
  allein genügen nie.
- **Antrag:** Das Portal zeigt nur den aktuellen Beitrag des Mitglieds und die freigegebenen Tarife; gewünschter Tarif
  bzw. zzgl. Betrag und gewünschtes Wirksamkeitsdatum (frühestens nach **W-10**).
- **Bearbeitung:** eingereicht → in Prüfung → Rückfrage → genehmigt / abgelehnt / zurückgezogen. Die Genehmigung kann
  einen abweichenden Termin festlegen und erzeugt eine **neue zeitliche Beitragszuordnung** ab diesem Tag; bestehende
  Zuordnungen enden am Vortag. Festgeschriebene Rechnungen werden nie geändert; bereits erzeugte Entwürfe für spätere
  Zeiträume weist die Prüfansicht aus.

## 6. Datenmodell (Entwurf)

| Tabelle | Inhalt |
|---|---|
| `portal_settings` (Einstellung) | Schalter, öffentliche Portal-Adresse, Texte (Begrüßung, Impressum, Datenschutzhinweise), Absender, Grenzwerte |
| `legal_documents` | versionierte Rechtstexte: Art (Satzung, Beitragsordnung, Datenschutzhinweise, ggf. Mandatstext), Version, gültig ab, Datei bzw. Text, Prüfsumme; unveränderlich nach Veröffentlichung |
| `portal_verifications` | E-Mail-Bestätigungen und Einmallinks: Zweck, gehashter Token, E-Mail, ggf. Mitglied, gültig bis, verwendet am |
| `membership_applications` | Aufnahmeantrag: Referenz, Status, Angaben (strukturiert), gewählter Tarif und zzgl. Betrag, Zahlweise, IBAN bei Lastschrift (verschlüsselt), Nachweis-Datei (verschlüsselt), Vertretung, Kenntnisnahmen mit Version und Zeitpunkt, Einwilligungen, Bearbeitung (Person, Zeitpunkte, Begründung), angelegtes Mitglied, Version |
| `contribution_change_requests` | Änderungsantrag: Referenz, Mitglied, gewünschter Tarif und Betrag, gewünschtes und genehmigtes Datum, Status, Bearbeitung, erzeugte Beitragszuordnung, Version |
| `portal_messages` | Rückfragen und Antworten je Antrag (Richtung, Text, Zeitpunkt) |

Pooleinträge erhalten ein Kennzeichen „im Portal anbieten“ (**W-3**). Alle Fristen der Anträge fließen in die
Löschliste ein (**W-13**).

## 7. Rechte (W-11 entschieden)

| Recht | Zweck |
|---|---|
| `portal.applications` | Aufnahme- und Änderungsanträge ansehen, Rückfragen stellen, annehmen und ablehnen; bei Neuinstallation in der Rolle „Mitgliederverwaltung“ (W-11), bestehende Rollen erhalten es beim Update nicht |
| `system.portal.read` / `system.portal.write` | Portal-Einstellungen, Schalter und Rechtstexte unter Sys (Administration, getrennt nach Ansehen und Ändern wie OE-12) |

Die Annahme eines Aufnahmeantrags legt ein Mitglied an; die Rolle braucht dafür kein `members.write`, die Anlage ist
Teil des Antragsrechts und steht im Audit-Protokoll. Die Administration erhält `portal.applications` nicht.

## 8. Tests und Abnahme

- Backend: Grenze der öffentlichen Endpunkte (Liste, kein Zugriff auf interne Endpunkte vom Portal-Host), Schalter,
  Missbrauchsschutz (Token, Mindestzeit, Honeypot, Grenzwerte), E-Mail-Bestätigung und Ablauf, gleiche Antworten bei
  unbekannten Mitgliedern, Workflow beider Anträge, AT-12 (neuer Antrag erst nach Freigabe aufgenommen, Änderung in der
  Zukunft lässt historischen Tarif unverändert, fremder Zugriff verweigert).
- Browser: Portal mobil (360 px) und barrierearm (axe), interne Bearbeitung.
- Sicherheitsprüfung vor Veröffentlichung (0.6.3): automatischer Schwachstellenscan des Portal-Hosts, Prüfung der
  Proxy-Grenze, Missbrauchstests. Ergebnisse im Testreport; nicht ausgeführte Prüfungen werden als solche ausgewiesen.
- Alle Tests mit erfundenen Daten; E-Mails nur an die Test-Mailbox (Mailpit).

## 9. Festlegungen der Umsetzung 0.6.0 (bestätigt 27.12.2026, OE-30)

Bei der Umsetzung von 0.6.0 habe ich folgende Regeln festgelegt. Sie folgen den Antworten auf W-1, W-7 und W-14,
legen aber Einzelheiten fest, die dort offen waren.

| Nr. | Festlegung |
|---|---|
| T-1 | **Datenschutzhinweise als PDF-Rechtstext:** Satzung, Beitragsordnung und Datenschutzhinweise werden gleich behandelt: je Fassung eine PDF-Datei. Einen zusätzlichen Datenschutztext in den Portal-Einstellungen gibt es nicht; der Fuß des Portals verweist auf die gültige Fassung der Datenschutzhinweise. |
| T-2 | **Impressum und Voraussetzungen:** Das Impressum entsteht aus sys → Organisation (Name, Anschrift, Telefon, E-Mail, Internet, Vereinsregister, Vertretung, USt-IdNr.) und einer freien Ergänzung. Einschalten lässt sich das Portal nur mit: eigenem Vereinsnamen, Anschrift, E-Mail-Adresse, mindestens einer vertretungsberechtigten Person, je einer gültigen Fassung der drei Rechtstexte, öffentlicher Adresse der Anwendung und eingeschaltetem E-Mail-Versand. Ausschalten geht jederzeit. |
| T-3 | **Fassungen der Rechtstexte:** PDF bis 10 MB mit Virenprüfung; nach dem Hochladen unveränderlich; eine neue Fassung muss später gelten als die letzte (nicht zurückgezogene) derselben Art. Zurückziehen nur, solange eine Fassung noch nicht gilt, und nur mit Grund; die Datei bleibt gespeichert. Die Dateien liegen unverschlüsselt in der Datenbank, weil sie öffentlich sind. |
| T-4 | **Logo:** Das Portal zeigt nur ein vom Verein hochgeladenes Logo; ohne eigenes Logo nur den Vereinsnamen, nicht das Logo von VAMIREO.verein. |
| T-5 | **Grenzwerte und Fristen:** Voreinstellung Mindestausfüllzeit 5 Sekunden, 5 Anträge je IP-Adresse und Stunde, 3 Bestätigungsmails je Adresse und Tag (unter sys änderbar); Formular-Token 2 Stunden gültig. Gespeichert werden nur HMAC-Werte von IP-Adresse und E-Mail und der Hash des Bestätigungs-Tokens. Abgelaufene Bestätigungen werden 7 Tage nach Ablauf, Zählereignisse nach 2 Tagen nachts gelöscht. |
| T-6 | **Rechte:** `system.portal.read` und `system.portal.manage` sind Sys-Rechte. Die bestehende Rolle „Systemadministration“ erhält beide mit dem Update (wie bei früheren Sys-Rechten); fachliche Rollen nicht. |
| T-7 | **Proxy:** `/portal/` hat einen eigenen Abschnitt im mitgelieferten Proxy; die Portal-Schnittstelle eine eigene, engere Anfragegrenze (5 Anfragen je Sekunde und Adresse, kurze Spitzen bis 20). Ausgeschaltet meldet `/info` „Das Portal ist derzeit nicht verfügbar.“, alle anderen Portal-Endpunkte antworten mit 503. Das Portal sendet keine Cookies der internen Anwendung mit. |
| T-8 | **Umfang 0.6.0:** Das Portal zeigt Begrüßung, Rechtstexte und Impressum. Anträge, Bestätigungsmails und das Formular-Token im Portal kommen erst mit 0.6.1 und 0.6.2; die Bausteine dafür sind vorhanden und getestet, im Portal aber noch nicht sichtbar. |

