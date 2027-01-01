# ADR 0001 – Bankanbindung über FinTS/HBCI

| | |
|---|---|
| Status | **Angenommen** – vom Auftraggeber freigegeben am 21.12.2026 (OE-03; V-G-04, V-F-03) |
| Datum | 21.12.2026 |
| Anforderungen | V-F-02, V-F-03, V-F-04, V-F-06, V-F-08, V-G-04, TA-G11, TA-G02 |
| Umsetzung | frühestens 0.4.x; vorher **keine** Verbindung zu Banken und keine Bankbibliothek im Code. Die Freigabe gilt der Architektur; Bankadressen, TAN-Verfahren und Produktregistrierung klärt OE-04, echte Abrufe brauchen eine gesonderte Freigabe (V-F-08) |
| Stand | 0.4.4: Schnittstelle `BankingAdapter` und Simulation. **0.9.1:** FinTS-Adapter mit python-fints 5.0.1 (`app/domain/fints_adapter.py`), nur lesend (Synchronisieren, Saldo, Umsätze CAMT/MT940), Banken unter sys → Bankanbindung mit Positivliste `VEREIN_FINTS_ALLOWED_HOSTS` (FT-1 bis FT-8, OE-45). Getestet nur mit nachgebildeten Bankantworten; **mit keiner echten Bank abgenommen** (AT-05 offen, OE-04) |

## Kontext

VAMIREO.verein soll Umsätze, Salden und TAN-Verfahren der Vereinskonten bei der **Harzer Volksbank eG**
und der **Harzsparkasse** über FinTS (PIN/TAN) abrufen und SEPA-Lastschriften als pain.008-Datei
erzeugen; die direkte Einreichung per FinTS ist SOLL und erst nach erfolgreichem Banktest freizugeben.
Das Backend bleibt Python/FastAPI. Der Spike sollte HBCI4Java (bevorzugter Kandidat laut Pflichtenheft),
Hibiscus/Hibiscus Server und eine geeignete Alternative auf Pflegezustand, Lizenz im konkreten Release,
transitive Abhängigkeiten, Produktregistrierung, Bankdialoge, CAMT, TAN und Lastschriften prüfen.

Vorgehen: Quelltexte der Releases lokal gelesen (Lizenzdateien, Datei-Kopfzeilen, Build-Dateien,
veröffentlichte POM/Paketmetadaten). Nicht geprüft werden konnten offene Fehlerberichte der Projekte
(Issue-Tracker im Spike nicht erreichbar). Es wurde **keine** Verbindung zu einer Bank aufgebaut.

## Befunde

| Kriterium | HBCI4Java 4.1.18 (Java) | Hibiscus Server 2.14.0 | python-fints 5.0.1 (Python) |
|---|---|---|---|
| Lizenz im Release | LGPL-2.1-or-later (Datei-Kopfzeilen); README/POM nennen „LGPL 2.1“; 75 Dateien ohne Kopfzeile | „GPL“ ohne Versionsangabe, GPL-2-Text, keine `LICENSE` – **mehrdeutig** | LGPL-3.0-or-later (`pyproject.toml`, `LICENSE.txt`) |
| Vereinbar mit GPL-3.0-or-later (TA-G11) | ja (LGPL-2.1 §3 erlaubt die Überführung in die GPL); als getrennter Dienst ohnehin | nur, wenn „or later“ gilt – ungeklärt | ja, auch bei direktem Import |
| Abhängigkeiten | JAXB (EDL-1.0, BSD-artig) | Jameica, eigene Datenbank | requests, bleach (Apache-2.0), mt-940 (BSD-3), sepaxml (MIT), enum-tools (LGPL-3.0+), lxml (BSD-3) |
| Letztes Release | 15.12.2026; sehr aktiv (Atruvia-, VoP-Anpassungen) | 16.12.2026 | 09.10.2026; laut README „mit begrenzter Kapazität“ gepflegt |
| HKTAN 7 / entkoppelte Freigabe (SecureGo plus, pushTAN) | ja | ja (über HBCI4Java) | ja (Abfrage in Schleife durch die Anwendung) |
| chipTAN-Flicker / photoTAN | ja | ja | ja |
| Saldo, MT940, CAMT | ja / ja / camt.052 | ja | ja / ja / CAMT über HKCAZ |
| Lastschrift (pain.008, HKDSE/HKDME) | ja, PAIN-Version automatisch | nicht über die REST-Schnittstelle | ja; pain.008 wird **nicht** erzeugt, sondern übergeben; voreingestellte PAIN-Kennung veraltet → ausdrücklich setzen |
| TAN-Ablauf | blockierender Rückruf (Thread bleibt offen) | eigener Rückruf | Vorgang serialisierbar und später fortsetzbar – passt zu Anfrage/Antwort im Web |
| Bankenliste (BLZ → FinTS-Adresse) | mitgeliefert | mitgeliefert | keine |
| Produktregistrierung | Test-Produkt-ID eingebaut (darf nicht produktiv genutzt werden) | – | Produkt-ID Pflicht |
| Betrieb | zusätzlicher JVM-Dienst, eigenes internes HTTP-Protokoll nötig | eigener Server mit eigener Datenhaltung und Oberfläche | keiner zusätzlich |
| Belegte Tests mit den Zielbanken | keine Angabe | keine Angabe | keine Angabe (getestet u. a. Postbank, Sparkasse Heidelberg; keine Atruvia-Volksbank mit 5.x) |

Keine Rechtsberatung; die Lizenzeinordnung beruht auf den Lizenztexten der genannten Releases.

## Entscheidung

1. **Eigene Schnittstelle `BankingAdapter` im Backend**, unabhängig von der Bibliothek: Konten, TAN-Verfahren
   und -Medien, Saldo, Umsätze (CAMT/MT940 roh), Lastschrift-Einreichung, TAN-Aufforderung, Fortsetzung,
   Abbruch. Dazu ein **Simulationsadapter** für CI und Entwicklung, in Oberfläche und Testreport
   ausdrücklich als „Simulation“ gekennzeichnet (V-F-08).
2. **Erste Implementierung mit python-fints** im Backend (keine zweite Laufzeitumgebung; serialisierbarer
   TAN-Zustand, verschlüsselt serverseitig gespeichert, nie im Browser). Version fest pinnen.
3. **pain.008 erzeugt VAMIREO.verein selbst** und prüft es gegen das XSD der von der Bank in HISPAS
   gemeldeten Version. Die Dateiausgabe (V-F-06) funktioniert ohne jede Bankverbindung.
4. **Früher, nur lesender Echttest (AT-05)** bei beiden Banken (TAN-Verfahren, Saldo, Umsätze), bevor
   weitere Bankfunktionen gebaut werden – nur nach ausdrücklicher Freigabe, mit Testkonto bzw. freigegebenem
   Vereinskonto, ohne Zahlungen.
5. **Plan B: HBCI4Java als interner Dienst** (Java 17, eigener Compose-Dienst nur im internen Netz, kein
   veröffentlichter Port, Authentisierung zwischen Backend und Dienst, Schlüsselmaterial auf
   verschlüsseltem Volume). Wechsel, wenn python-fints bei einer der beiden Banken scheitert und der
   Fehler nicht mit vertretbarem Aufwand behebbar ist. Der Wechsel betrifft nur den Adapter.
6. **Hibiscus Server wird nicht verwendet** (doppelte Datenhaltung, unklare Lizenzversion, Lastschriften
   nicht über REST).
7. **Netz:** ausgehende TLS-Verbindungen nur zu den bestätigten FinTS-Adressen der beiden Banken
   (Positivliste im Proxy bzw. Firewall), Zertifikatsprüfung nicht abschaltbar.
8. **Sicherheit:** keine TAN speichern, protokollieren oder per E-Mail senden (V-F-04); PIN nur für die
   laufende Sitzung; dauerhafte PIN-Speicherung nur nach eigener Freigabe. Keine automatischen
   Wiederholungen mit PIN/TAN.

## Folgen

- Kein zusätzlicher Dienst in der Grundinstallation; Abweichung von TA §2.2 entsteht erst bei Plan B und
  wird dann gesondert freigegeben (V-G-04).
- Abhängigkeit von einem Ein-Personen-Projekt: Fehler bei Atruvia-Banken müssen ggf. selbst behoben und
  zurückgemeldet werden (eigener Fork möglich, LGPL).
- Produkt-ID: Für den produktiven Betrieb ist eine Registrierung bei der Deutschen Kreditwirtschaft nötig
  (siehe offene Punkte); ohne sie wird kein Echttest durchgeführt.

## Offene Punkte für den Auftraggeber (OFFENE_ENTSCHEIDUNGEN, OE-04)

1. **Bankleitzahl/BIC der Harzer Volksbank eG bestätigen.** Die zunächst angenommene BLZ 81093274 gehört laut
   aktueller Bankenliste von HBCI4Java (Stand 16.10.2026) zur *Volksbank Magdeburg eG*; „Harzer Volksbank“
   ist dort nicht verzeichnet.
2. FinTS-Adressen beider Banken bestätigen lassen (Community-Liste: Harzsparkasse BLZ 81052000,
   `https://banking-st5.s-fints-pt-st.de/fints30`; Atruvia `https://fints1.atruvia.de/cgi-bin/hbciservlet`
   bzw. `fints2`) – **nicht verifiziert**.
3. FinTS-Freischaltung des Vereinskontos, berechtigte Personen, verfügbare TAN-Verfahren (SecureGo plus,
   S-pushTAN, chipTAN/photoTAN) und HKTAN-Version.
4. Lastschrift über FinTS: Inkassovereinbarung, Limits, Freischaltung HKDSE/HKDME, unterstützte
   pain.008-Versionen, Vorlauffristen; gewünscht ist zunächst nur die Dateiausgabe.
5. Umsatzformat und Historie (CAMT-Version über HKCAZ und/oder MT940), Vormerkposten, SCA-Ausnahmen
   (z. B. 90/180 Tage ohne TAN).
6. Produktregistrierung für VAMIREO.verein bei der Deutschen Kreditwirtschaft; Klärung, wie die
   Produkt-ID in selbst gehosteten Installationen verwendet werden darf.

Bank-PIN und TAN gehören weder in Tickets noch in dieses Repository.
