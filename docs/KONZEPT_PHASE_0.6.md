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
| 0.6.3 | **Abnahme:** Fachabnahme AT-12, Sicherheitsprüfung des öffentlichen Teils (automatischer Schwachstellenscan, Prüfung der Rechte jedes öffentlichen Endpunkts, Missbrauchstests), Betriebsanleitung für den Betrieb unter `/portal/` hinter dem Reverse-Proxy mit TLS (umgesetzt 0.6.3, §12) | – |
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
4. *Angenommen:* Die Person legt Mitglied (oder verknüpft kontrolliert mit einem bestehenden Kontakt – in 0.6.1 noch
   nicht, siehe U-10), Eintrittsdatum,
   Mitgliedsnummer (**W-15**), Beitragszuordnung ab Eintritt und ggf. die Bankverbindung an. Bei Lastschrift
   entsteht noch **kein Mandat**: Die Annahme-Mitteilung weist auf das Mandat auf Papier hin, das der Verein zuschickt
   und nach Eingang von Hand erfasst (W-5). Die Angaben aus dem
   Antrag sind vorbelegt und vor dem Speichern änderbar. Bestätigungsmail an den Antragsteller (**W-16**), ohne
   Bankdaten.
5. *Abgelehnt* mit Begründung (intern) und Mitteilung (Text frei, Vorlage), *zurückgezogen* durch den Antragsteller.

Jeder Statuswechsel steht mit Zeitpunkt und Person im Verlauf des Antrags und im Audit-Protokoll (V-X-03).

## 5. Beitragsänderung (V-P-03, umgesetzt 0.6.2, Einzelheiten §11)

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

## 10. Festlegungen der Umsetzung 0.6.1 (bestätigt 28.12.2026, OE-31)

Bei der Umsetzung des Aufnahmeantrags habe ich folgende Regeln festgelegt. Sie folgen den Antworten auf W-2 bis W-16,
legen aber Einzelheiten fest, die dort offen waren. U-10 und U-11 weichen von §4 bzw. W-12 ab; der Verein hat am
28.12.2026 alle Festlegungen wie umgesetzt bestätigt, einschließlich dieser Abweichungen (OE-31).

| Nr. | Festlegung |
|---|---|
| U-1 | **Referenz und Bestätigung:** Jeder Antrag erhält eine Referenz „A-“ und 8 Zeichen ohne verwechselbare Zeichen. Er gilt erst als eingegangen, wenn der Bestätigungslink (24 Stunden gültig) eingelöst ist. Unbestätigte Anträge sind intern nicht sichtbar und werden nach 7 Tagen nachts gelöscht, mit Nachweis. Das Token steht im Fragment des Links (`#t=…`) und gelangt so nicht in Server-Protokolle; bestätigt wird erst mit dem Klick auf „Antrag bestätigen“, nie beim bloßen Aufruf. |
| U-2 | **Minderjährige (W-6):** Maßgeblich ist das Alter am Tag des Antrags (unter 18). Die Bestätigungsmail geht an die gesetzliche Vertretung; ihre Bestätigung gilt als Zustimmung. Die Eingangsbestätigung erhalten beide. Name und E-Mail der Vertretung stehen nach der Annahme in der Notiz des Mitglieds. |
| U-3 | **Pflichtfelder (W-2):** Person: Anrede (Frau, Herr, Divers, Keine Angabe), Vorname, Nachname, Geburtsdatum, Straße, PLZ, Ort, E-Mail. Organisation: Name, Ansprechperson, Anschrift, E-Mail. Telefon, Titel, Ortsteil und Bemerkung (höchstens 2000 Zeichen) sind freiwillig. |
| U-4 | **Wählbare Beiträge und Nachweis (W-3, W-4):** Wählbar sind aktive Beiträge (keine Spenden) mit „Im Portal anbieten“ und einem heute gültigen Betrag. Ein Nachweis ist nur bei „Nachweis im Portal“ möglich und freiwillig; PDF, JPEG oder PNG nach Inhalt erkannt, höchstens 10 MB, mit Virenprüfung (ohne erreichbaren Scanner abgelehnt). Er liegt verschlüsselt in der Dokumentablage; jeder Abruf steht im Verlauf und im Audit-Protokoll. |
| U-5 | **Zusätzlicher Betrag:** in ganzen Euro, 0 bis 1.000.000, je Beitragszeitraum. |
| U-6 | **Kenntnisnahme (W-7):** Alle drei gültigen Fassungen müssen bestätigt sein. Hat sich eine Fassung zwischen Laden und Absenden geändert, wird der Antrag mit Hinweis abgelehnt. Gespeichert werden Art, Fassung, Prüfsumme und Zeitpunkt. |
| U-7 | **IBAN (W-5):** geprüft, verschlüsselt am Antrag, intern nur gekürzt, nie in E-Mails. Bei Annahme wird sie als Bankverbindung ab Eintritt übernommen (abwählbar); ein Mandat entsteht nicht. |
| U-8 | **Missbrauch (T-5):** Verstecktes Feld, zu schnelles Absenden und erreichter Grenzwert für Bestätigungsmails führen zu derselben Antwort wie ein erfolgreicher Antrag, ohne Antrag. Der Grenzwert je IP-Adresse wird mit „Zu viele Anträge …“ gemeldet; Versände mit Eingabefehlern zählen nicht mit. |
| U-9 | **Ablauf intern:** eingegangen → in Prüfung → Rückfrage → angenommen, abgelehnt oder zurückgezogen. Annehmen geht nicht, solange eine Rückfrage offen ist; Ablehnen und „als zurückgezogen kennzeichnen“ aus jedem offenen Status. Rückfrage per E-Mail mit Antwortlink (14 Tage, ohne Grenzwert je Adresse, da von einer angemeldeten Person ausgelöst); über den Link kann die Person antworten oder den Antrag zurückziehen. Ablehnung mit interner Begründung und optionaler Mitteilung in der E-Mail; „als zurückgezogen kennzeichnen“ ohne E-Mail. |
| U-10 | **Annahme (abweichend von §4):** legt immer einen **neuen** Kontakt an; Dubletten werden nur angezeigt, eine Verknüpfung mit einem bestehenden Kontakt gibt es in 0.6.1 nicht. Mitgliedsnummer leer = nächste aus dem Nummernkreis, bei ausgeschalteter automatischer Vergabe Pflicht. Die Notiz des Mitglieds nennt Referenz, gesetzliche Vertretung und Bemerkung. Für die Annahme genügt `portal.applications`; Beitrag und Bankverbindung entstehen ohne Beitrags- oder Bankrechte, mit Audit-Eintrag. |
| U-11 | **Benachrichtigung (teilweise abweichend von W-12):** in der Anwendung an alle mit `portal.applications`; E-Mail an das Sammelpostfach nur mit Referenz und Link. Eine Benutzereinstellung „zusätzlich per E-Mail“ gibt es noch nicht. |
| U-12 | **Noch nicht umgesetzt (vor der Veröffentlichung):** Abgelehnte und zurückgezogene Anträge erscheinen noch nicht nach 6 Monaten in der Löschliste (W-13; vorgesehen 0.6.2). Der Bestätigungslink steht – wie jede E-Mail – im Text der ausgehenden Nachricht in der Datenbank; im E-Mail-Protokoll unter sys ist der Text nicht sichtbar. |

## 11. Festlegungen der Umsetzung 0.6.2 (bestätigt 28.12.2026, OE-32)

Bei der Umsetzung der Beitragsänderung und der Löschliste für Anträge habe ich folgende Regeln festgelegt; der Verein
hat sie am 28.12.2026 alle wie umgesetzt bestätigt, einschließlich V-5 ohne Nachweis-Upload. Sie folgen
W-9, W-10 und W-13, legen aber Einzelheiten fest, die dort offen waren. V-5 weicht von W-4 ab (kein Nachweis-Upload bei
der Beitragsänderung).

| Nr. | Festlegung |
|---|---|
| V-1 | **Identifizierung (W-9):** Die Mitgliedsnummer wird ohne Punkte und Leerzeichen und ohne Unterschied von Groß- und Kleinschreibung verglichen (`10081` = `10.081`), die E-Mail-Adresse ohne Unterschied der Schreibweise. Einen Link erhält nur ein aktives Mitglied (Mitglied, nicht archiviert, nicht anonymisiert, nicht ausgetreten) mit verwendbarer hinterlegter Adresse; ohne hinterlegte Adresse nur schriftlich. Die Antwort ist immer gleich, auch bei verstecktem Feld, zu schnellem Absenden und erreichtem Grenzwert für E-Mails (3 je Adresse und Tag). Nur der Grenzwert je IP-Adresse wird gemeldet (429). |
| V-2 | **Einmallink:** 30 Minuten gültig, an das Mitglied gebunden, nur einmal einlösbar. Ansehen des Formulars und Eingabefehler verbrauchen ihn nicht; erst der erfolgreiche Antrag. Das Token steht im Fragment des Links (`#t=…`). |
| V-3 | **Bezug:** Geändert wird die zuletzt beginnende, heute oder künftig gültige Zuordnung eines **Beitrags**; Spenden werden im Portal nicht geändert. Hat ein Mitglied keine Zuordnung, entsteht bei Genehmigung eine neue. |
| V-4 | **Frühester Termin (W-10):** Beginn des nächsten Abrechnungszeitraums der Zuordnung nach heute (bzw. nach ihrem Beginn); ist sie bis zu ihrem Ende abgerechnet, der Tag danach; ohne Zuordnung morgen. Wählbar bis 12 Monate nach dem frühesten Termin. Bei der Genehmigung wird der früheste Termin neu berechnet. |
| V-5 | **Wählbar und Betrag (abweichend von W-4):** Beiträge mit „Im Portal anbieten“ und der bisherige Beitrag (damit nur der zusätzliche Betrag geändert werden kann). Zusätzlicher Betrag in ganzen Euro wie im Aufnahmeantrag (U-5). Die Änderung muss sich vom bisherigen Stand unterscheiden. Einen Nachweis-Upload gibt es bei der Beitragsänderung nicht; ein Nachweis wird bei Bedarf per Rückfrage angefordert. |
| V-6 | **Ein offener Antrag je Mitglied** (auch in der Datenbank geprüft). Ein weiterer ist erst nach der Entscheidung möglich; das Portal nennt die Referenz des offenen Antrags. |
| V-7 | **Genehmigung:** Termin vorbelegt mit dem Wunschtermin, frühestens dem neu berechneten frühesten Termin, nicht nach dem Austritt; nur der Termin ist änderbar, nicht Beitrag oder Betrag. „Ändern ab“: Die bisherige Zuordnung endet am Vortag, die neue übernimmt Zahler und Zahlungsbedingung, bei gleichem Beitrag auch Intervall und Textbaustein. Liegen Rechnungen (auch Entwürfe) der bisherigen Zuordnung für Zeiträume ab dem Termin vor, ist die Genehmigung nicht möglich; die Detailseite weist Entwürfe aus. Festgeschriebene Rechnungen werden nie geändert. |
| V-8 | **Rechte und Ablauf:** dasselbe Recht `portal.applications` wie für Aufnahmeanträge (W-11), keine Beitragsrechte nötig, Audit-Eintrag. Ablauf, Rückfrage (Antwortlink 14 Tage, auch zum Zurückziehen), Ablehnung und „als zurückgezogen kennzeichnen“ wie beim Aufnahmeantrag (U-9). Referenz „B-“ und 8 Zeichen. |
| V-9 | **E-Mails:** Link, Eingang, Rückfrage, Genehmigung (Beitrag, Betrag, gültig ab) und Ablehnung an die hinterlegte Adresse; Sammelpostfach nur Referenz und Link. Neue Vorlagen unter sys → E-Mail-Vorlagen. |
| V-10 | **Löschliste (W-13):** Abgelehnte und zurückgezogene Aufnahmeanträge und Anträge auf Beitragsänderung werden am Tag 6 Monate nach der Entscheidung fällig. Vorschlag und Freigabe durch zwei Personen wie bisher. Ausgeführt wird der Antrag mit Verlauf und Nachweisdatei gelöscht; der Eintrag im Verlauf der Löschliste behält nur die Referenz. Bei der Anonymisierung einer Person werden auch ihre angenommenen Aufnahmeanträge (mit Nachweis und Angaben zur Kenntnisnahme) und alle ihre Anträge auf Beitragsänderung gelöscht. |
| V-11 | **Auskunft:** Die Auskunft nach Art. 15 enthält die Anträge der Person aus dem Portal (Datum, Art, Referenz, Status). |
| V-12 | **Noch nicht umgesetzt:** persönliche Einstellung „zusätzlich per E-Mail“ (U-11), Verknüpfung eines Aufnahmeantrags mit einem bestehenden Kontakt (U-10), Nachweis-Upload bei der Beitragsänderung (V-5). Abnahme und Sicherheitsprüfung folgen mit 0.6.3. |

## 12. Abnahme und Sicherheitsprüfung 0.6.3 (Festlegungen bestätigt 28.12.2026, OE-33)

Der Verein hat X-1 bis X-7 am 28.12.2026 wie umgesetzt bestätigt.

**Ergebnis:** Fachabnahme AT-12 als automatischer Test bestanden (Aufnahme erst nach Annahme, historischer Tarif
bleibt, fremder Zugriff verweigert). Sicherheitsprüfung in der Testumgebung: Prüfung der Proxy-Grenze ohne Fehler,
ZAP-Basisscan von Portal und Anwendung ohne Fehler, aktiver ZAP-Scan der öffentlichen Schnittstelle ohne Fehler und ohne
Serverfehler. Einzelheiten im Testreport. Das Portal bleibt ausgeschaltet; Einschalten nach der Checkliste in
`ADMINISTRATION.md` §14b und mit Freigabe des Vereins.

| Nr. | Festlegung |
|---|---|
| X-1 | **Steuerzeichen:** In allen Eingaben aus dem Portal (Aufnahmeantrag, Beitragsänderung, Antwort auf Rückfragen) werden Steuerzeichen abgelehnt, mit Hinweis am Feld; Zeilenumbruch und Tabulator nur in Bemerkung und Antwort. Grund: Sie würden sonst in Stammdaten, E-Mails, PDF und SEPA-Dateien gelangen (XML erlaubt sie nicht). |
| X-2 | **Sicherheits-Header:** einheitlich aus einer Datei für alle Seiten, Programmdateien und das App-Manifest (zuvor fehlten auf `/app/` und `/portal/` Permissions-Policy und Cross-Origin-Opener-Policy, weil nginx sie dort nicht erbte); neu Cross-Origin-Resource-Policy. HSTS setzt der externe Reverse-Proxy. |
| X-3 | **Besucheradresse:** sys → Mitgliederportal zeigt, welche Adresse die Anwendung für die eigene Anfrage erkennt, mit Hinweis bei interner Adresse. Nur Hinweis, keine Voraussetzung zum Einschalten (die Seite kann auch aus dem Vereinsnetz aufgerufen werden). |
| X-4 | **Dauerhafte Prüfung:** `scripts/check-security.sh` und ein ZAP-Basisscan von `/portal/` und `/app/` laufen in der CI bei jeder Version gegen den vollständigen Stack. Der aktive Scan der öffentlichen Schnittstelle lief einmalig lokal gegen die Testumgebung. |
| X-5 | **Akzeptierte Hinweise der Scans:** Zeitstempel im Formular-Token (gewollt, signiert, Grundlage der Mindestausfüllzeit); Logo als WebP (gewollt); „verdächtige Kommentare“ im Programmcode (Fehlalarm: Menübezeichnungen im gebündelten Code); „moderne Web-Anwendung“ (Hinweis auf JavaScript-Oberfläche); „nicht speicherbarer Inhalt“ (gewollt: `no-store` für Seiten und Schnittstelle); fehlende Cross-Origin-Embedder-Policy (bewusst nicht gesetzt: Die Anwendung lädt keine fremden Inhalte, und die Kopfzeile könnte die Vorschau von Belegen im Browser stören). |
| X-6 | **Nicht geprüft:** Installation des Vereins und dessen Reverse-Proxy; aktiver Scan der internen Schnittstelle mit Anmeldung (Rechte je Endpunkt prüfen die automatischen Tests); Lasttests. Restrisiken in `ADMINISTRATION.md` §14b. |
| X-7 | **Freigabe:** AT-12 gilt als Testfall bestanden; die Fachabnahme durch den Verein und das Einschalten des Portals bleiben Entscheidung des Vereins (V-P-04). |

## 13. Zweiter Faktor je Konto 0.6.4 (Festlegungen bestätigt 28.12.2026, OE-35)

Der Verein hat Y-1 bis Y-7 am 28.12.2026 wie umgesetzt bestätigt.

**Anlass:** Entscheidung OE-34 vom 28.12.2026 – die interne Anwendung ist aus dem Internet erreichbar (W-1a); die
Administration kann den zweiten Faktor deshalb je Konto verlangen.

| Nr. | Festlegung |
|---|---|
| Y-1 | **Schalter je Konto** unter sys → Benutzer und Rechte → Benutzer („Zwei-Faktor verlangen“), Recht `system.users.manage`; Voreinstellung aus, bestehende Konten bleiben beim Update unverändert. In der Oberfläche nur für andere Konten. |
| Y-2 | **Gilt für jedes Konto und jeden Anmeldeweg:** lokale Konten und Verzeichniskonten, Anmeldung mit Passwort und Windows-Anmeldung. Konten mit Administrationsrechten brauchen den zweiten Faktor wie bisher immer (TA-P03). |
| Y-3 | **Einschalten:** Ist der zweite Faktor noch nicht eingerichtet, enden laufende Anmeldungen des Kontos sofort; bei der nächsten Anmeldung muss die Person ihn einrichten, vorher hat sie keinen Zugriff. Ist er schon eingerichtet, bleiben laufende Anmeldungen bestehen. |
| Y-4 | **Solange verlangt,** kann die Person den zweiten Faktor nicht selbst abschalten (Hinweis unter Mein Konto). „Zwei-Faktor zurücksetzen“ durch die Administration bleibt möglich; danach muss die Person ihn bei der nächsten Anmeldung neu einrichten. |
| Y-5 | **Aufheben:** Danach gilt wieder das Bisherige – ohne Administrationsrechte kann die Person den zweiten Faktor selbst abschalten; ein eingerichteter zweiter Faktor bleibt aktiv. |
| Y-6 | **Nachvollziehbarkeit:** Jede Änderung steht im Audit-Protokoll („Benutzer geändert“ mit dem neuen Wert); die Benutzerliste zeigt eine Spalte Zwei-Faktor („Aktiv“ oder „Verlangt, nicht eingerichtet“). |
| Y-7 | **Nicht enthalten:** kein Schalter für alle Konten auf einmal und keine Regel nach Netz (z. B. ohne zweiten Faktor im Vereinsnetz) – nach OE-34 bewusst je Konto. |

