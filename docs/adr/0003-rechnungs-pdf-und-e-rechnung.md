# ADR 0003 – Rechnungs-PDF und E-Rechnung (XRechnung, ZUGFeRD)

| | |
|---|---|
| Status | **Angenommen** – vom Auftraggeber freigegeben am 21.12.2026 (Entscheidungsvorlage 0.3, C-3) |
| Umsetzung | Rechnungs-PDF umgesetzt in 0.3.3 (ohne PDF/A), E-Rechnung umgesetzt in 0.3.8 (Ergebnis unten). Versionen und Lizenzen werden vor dem Einbau erneut geprüft. Keine E-Rechnung für Beitragsanforderungen, solange S-1/S-5 nichts anderes festlegen |
| Datum | 21.12.2026 |
| Anforderungen | V-B-05, V-B-03, V-G-04, TA-O03, AT-04 |

## Kontext

V-B-05 verlangt eine PDF-Ansicht im Vereinsdesign und für passende Vorgänge strukturierte E-Rechnungen als
XRechnung (XML) und ZUGFeRD im Profil EN 16931 (PDF/A-3 mit eingebettetem XML). Verlangt sind aktuelle
Standardversionen, Prüfung mit Schema und Schematron, gepflegte lokale Bibliotheken mit GPL-Kompatibilität
(das Projekt steht unter GPL-3.0) und die Archivierung von Original und Prüfbericht. Externe Laufzeitdienste
sind ausgeschlossen (V-G-04): Erzeugung und Prüfung müssen lokal laufen.

## Geprüfte Bausteine (Stand 21.12.2026)

Lizenzen aus den Paketangaben bzw. den Lizenzdateien der Projekte; Versionen vom Prüftag, vor dem Einbau erneut
zu prüfen.

| Baustein | Zweck | Lizenz | GPL-3.0-verträglich |
|---|---|---|---|
| WeasyPrint 70.0 | PDF aus HTML/CSS im Vereinsdesign, Ausgabe auch als PDF/A-3b | BSD | ja |
| drafthorse 2025.2.0 | XML im Format UN/CEFACT CII für ZUGFeRD/Factur-X und XRechnung (CII-Syntax) | Apache-2.0 | ja (GPL-3.0) |
| factur-x 7.10 | XML in PDF/A-3 einbetten, Metadaten | BSD | ja |
| lxml 6.2.1 | XML-Verarbeitung, Schemaprüfung (XSD) | BSD-3-Clause | ja |
| KoSIT-Prüfwerkzeug (validator) v1.6.3 | Referenzprüfung für XRechnung: Schema und Schematron, Prüfbericht | Apache-2.0 | ja |
| KoSIT-Konfiguration XRechnung (Stand `v2026-08-31`) | Prüfszenarien und Schematron für XRechnung | Apache-2.0 | ja |
| EN-16931-Schematron (CEN, in der Konfiguration enthalten) | Geschäftsregeln der Norm | EUPL-1.2 | ja (Verträglichkeitsklausel der EUPL nennt die GPL-3.0); als unveränderte Datendatei mitgeliefert |
| Mustang (ZUGFeRD-Projekt) | Alternative für Erzeugung und Prüfung von ZUGFeRD | Apache-2.0 | ja (nur Rückfallebene) |

**Eingebaut in 0.3.3** (geprüft am 21.12.2026 anhand der Paketangaben):

| Baustein | Zweck | Lizenz | GPL-3.0-verträglich |
|---|---|---|---|
| WeasyPrint 70.0 mit pydyf 0.13.0, tinyhtml5 2.1.0, tinycss2 1.5.1, cssselect2 0.10.1, Pyphen 0.19.0, Pillow 13.0.0, fontTools 4.69.1, Brotli 1.2.1, zopfli 0.4.3, cffi 2.1.1, pycparser 3.12, webencodings 0.6.1 | Satz des Rechnungs-PDF | BSD, MIT, MIT-CMU, Apache-2.0, MIT-0, BSD-3-Clause; Pyphen wahlweise GPL-2.0+/LGPL-2.1+/MPL-1.1 | ja |
| pypdf 7.4.2 | Briefpapier prüfen und unter die Seiten legen | BSD-3-Clause | ja |
| segno 1.6.6 (war schon für TOTP-QR-Codes enthalten) | GiroCode nach EPC069-12 | BSD | ja |
| Pango, HarfBuzz, Schrift DejaVu (Debian-Pakete im Backend-Image) | Textsatz und Schrift | LGPL-2.1+, MIT, freie DejaVu-Lizenz | ja |

Die Rechnungs-PDFs von 0.3.3 sind **kein PDF/A**: Das Briefpapier des Vereins ist ein beliebiges PDF und erfüllt die
Archivregeln nicht zwingend. PDF/A-3 entsteht erst mit der E-Rechnung (0.3.7); dafür muss das Briefpapier geprüft
bzw. umgewandelt werden.

## Entscheidung

1. **Eine Quelle, zwei Formate:** Aus der festgeschriebenen Rechnung entsteht zuerst ein CII-Datensatz
   (drafthorse). Daraus werden die XRechnung (CII-Syntax mit der XRechnung-Kennung) und die ZUGFeRD-Datei
   (EN 16931) erzeugt. Das Sichtdokument (WeasyPrint, PDF/A-3b) wird aus **denselben** Werten gerendert; ein Test
   vergleicht Beträge, Nummern und Daten zwischen XML und Sichtdokument.
2. **Prüfung lokal mit dem Referenzwerkzeug:** Das KoSIT-Prüfwerkzeug läuft als **eigener interner Dienst** im
   Compose-Stack (Java, Betriebsart „Daemon“ mit HTTP nur im internen Netz, ohne Internetzugang, ohne
   Veröffentlichung eines Ports). Der Worker sendet jede erzeugte E-Rechnung dorthin; der Prüfbericht wird mit dem
   Original archiviert. Eine E-Rechnung mit Fehlern wird nicht versendet.
3. **Versionen fest:** Werkzeug und Konfiguration werden mit Version und Prüfsumme im Image gebaut; ein Update ist
   eine eigene Änderung mit Testlauf.
4. **Keine E-Rechnung für Beitragsanforderungen**, solange der Verein für den Dokumenttyp nichts anderes festlegt
   (Pflichtenheft §5, S-1/S-5). Das PDF allein gilt nicht als E-Rechnung.
5. **Eingangs-E-Rechnungen** (V-B-05, letzter Satz) werden als Original gespeichert, mit demselben Dienst geprüft
   und über ein fest vorgegebenes Darstellungs-XSLT (KoSIT „xrechnung-visualization“, Apache-2.0) als
   skriptfreie HTML-Ansicht dargestellt – nie als ausführbarer Inhalt im Browser.

## Alternativen

| Alternative | Bewertung |
|---|---|
| Schematron-Prüfung in Python (Saxon-Bindung) | weniger Bausteine, aber nicht das Referenzwerkzeug, Lizenz der Bindung noch zu prüfen; nur als Rückfallebene |
| Prüfung über einen Webdienst | ausgeschlossen (V-G-04, Datenschutz) |
| reportlab/fpdf2 statt WeasyPrint | PDF/A-3 und Vereinsdesign aufwendiger; fpdf2 steht unter LGPL-3.0 (verträglich), bringt aber keinen Vorteil |
| Mustang als gemeinsamer Java-Dienst für Erzeugung und Prüfung | weniger Python-Code, aber Rechnungslogik zweimal (Java und Python); nur Rückfallebene |

## Folgen

- Zusätzlicher Container mit Java-Laufzeit (Größe, Sicherheitsupdates, Trivy-Scan in der CI).
- WeasyPrint benötigt Systembibliotheken (Pango) im Backend-Image; das Image wird größer.
- Lizenzhinweise der Bausteine kommen in die Software-Info (Drittanbieter) und in `README.md`.
- Vor dem Einbau (0.3.7): Spike mit einer erfundenen Rechnung – Erzeugung, Prüfung mit dem Werkzeug, Vergleich
  XML/PDF, PDF/A-Prüfung; Ergebnis in diesem ADR nachtragen.
- Nach B-14 (21.12.2026) trägt die Rechnung einen GiroCode (EPC-QR-Code). Er entsteht mit segno (BSD, oben), das
  bereits für die QR-Codes der Zwei-Faktor-Anmeldung enthalten war; keine zusätzliche Bibliothek.

## Ergebnis der Umsetzung in 0.3.8 (22.12.2026)

**Spike** mit erfundenen Rechnungen gegen das Prüfwerkzeug (Daemon, lokal): XRechnung und ZUGFeRD mit Positionen
zu 19 % und steuerfrei (S + E), nur „nicht steuerbar“ (O), mit USt-IdNr. sowie Gutschrift (Art 381) zum Storno in
beiden Formaten – **alle angenommen**. Erkenntnisse, die in die Erzeugung eingeflossen sind:

| Regel | Umsetzung |
|---|---|
| BR-CO-26 (Verkäuferkennung) | ohne USt-IdNr.: Registereintrag als Kennung der juristischen Person, sonst die Steuernummer als Verkäuferkennung |
| BR-O-05 / BR-DE-14 | bei „nicht steuerbar“ kein Satz an der Position, aber Satz 0 in der Steueraufschlüsselung |
| BR-O-02 / BR-O-11 | bei nur „nicht steuerbar“ keine USt-IdNr.; „nicht steuerbar“ nicht mit anderen Kategorien in einer Rechnung (wird vor der Erzeugung abgewiesen) |
| BR-DE-1 bis BR-DE-15 (XRechnung) | Zahlungsart 58 mit IBAN, Telefon und E-Mail des Vereins, E-Mail des Empfängers, Käuferreferenz/Leitweg-ID Pflicht |

**Abweichungen von der Entscheidung oben:**

1. **factur-x wird nicht eingebaut.** drafthorse 2025.2.0 bringt mit `drafthorse.pdf.attach_xml` das Einbetten der
   XML-Datei samt XMP-Metadaten selbst mit (Abhängigkeiten lxml und pypdf, bereits vorhanden). Ein Baustein weniger.
2. **Kein bescheinigtes PDF/A-3.** Das Rechnungs-PDF liegt auf dem Briefpapier des Vereins (beliebiges PDF, S-4);
   eine PDF/A-3-Prüfung (z. B. veraPDF) läuft nicht. Geprüft wird die eingebettete XML-Datei mit dem
   Prüfwerkzeug. Offene Entscheidung OE-21.
3. **Eingangs-E-Rechnungen** (Punkt 5) sind nicht enthalten; sie folgen mit den Belegen (Phase 0.5).
4. **Prüfung beim Festschreiben im Backend** statt im Worker: Die Rechnung wird nur festgeschrieben, wenn die
   E-Rechnung gültig ist; sonst wird keine Nummer verbraucht (Transaktion wird zurückgerollt).

**Eingebaut** (Prüfung am 22.12.2026 anhand der Paketangaben bzw. Release-Seiten):

| Baustein | Version, Herkunft | Prüfsumme (SHA-256) | Lizenz |
|---|---|---|---|
| drafthorse | 2025.2.0 (PyPI) | über `pip` | Apache-2.0 |
| KoSIT-Prüfwerkzeug | `validator-1.6.3.zip`, github.com/itplr-kosit/validator, Release v1.6.3 | `95d5a399ff5186dae5ddb7edd9a14a9c8352610159a90bfa27d4739a8bc37822` | Apache-2.0 |
| Prüfkonfiguration XRechnung 3.0.2 | `xrechnung-3.0.2-validator-configuration-2026-08-31.zip`, Release v2026-08-31 | `2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8` | Apache-2.0 (EN-16931-Schematron: EUPL-1.2, unverändert) |
| Java-Laufzeit | Basis-Image `eclipse-temurin:21-jre-noble` | Digest beim Bau | GPL-2.0 mit Classpath-Ausnahme (getrennter Prozess) |

Die Prüfsummen werden beim Bau des Images geprüft (`deploy/einvoice-validator/fetch.py`); bei Abweichung bricht der
Bau ab. Der Container läuft schreibgeschützt, ohne Capabilities, als eigener Benutzer, nur im internen Netz und
ohne Weboberfläche (`--disable-gui`).
