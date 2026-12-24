# Feinkonzept Phase 0.4 – Vereinskonten, offene Posten, Bankumsätze und SEPA

| Merkmal | Wert |
|---|---|
| Stand | 22.12.2026; §1 Zuschnitt, §2 und §3 für Version 0.4.0 umgesetzt; übrige Abschnitte Entwurf |
| Grundlage | Pflichtenheft §6 (V-F-01 bis V-F-08), V-B-06 (offene Posten), §12, §14 (AT-05, AT-06); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`) |
| Entscheidungen | OE-04 (Bankdaten, Produktregistrierung) – blockiert nur den echten Bankabruf (0.4.4); Fragen für spätere Schritte in `ENTSCHEIDUNGSVORLAGE_0.4.md` |
| Technische Grundsatzentscheidung | ADR 0001 (Bankanbindung), angenommen 21.12.2026 (OE-03) |

Dieses Dokument beschreibt, **wie** Phase 0.4 umgesetzt wird. Wo eine fachliche Regel offen ist, steht der Verweis
auf die Frage in der Entscheidungsvorlage (z. B. **F-3**). Festlegungen, die die Entwicklung für 0.4.0 selbst
getroffen hat, stehen als **K-1** bis **K-8** in §4 und sind dort zur Bestätigung markiert.

## 1. Zuschnitt in Teilversionen

| Version | Inhalt | Anforderungen | Abnahme | Braucht vorher |
|---|---|---|---|---|
| **0.4.0** (umgesetzt) | **Vereinskonten** (Bank und Kasse) mit Anfangssaldo, **Kassenbuch** mit Erfassung und Storno, **offene Posten** mit Zahlungsstatus, Fälligkeit und Altersstruktur, **Zahlungszuordnung** (viele-zu-viele) und **Ausgleich ohne Umsatz** mit Begründung, Storno einer Rechnung nur ohne Zuordnung | V-F-01 (ohne Bankzugänge), V-B-06 (offene Posten) | – | keine |
| **0.4.1** (umgesetzt) | **Dateiimport** von Kontoauszügen: CAMT.053 (XML, sicher geparst), MT940, CSV mit Profil und Spaltenvorschau; Original mit Prüfsumme, Dublettenprüfung über Bankreferenz bzw. Fingerabdruck, Vormerkungen getrennt; Umsätze zuordnen wie in 0.4.0 | V-F-05 | – | keine (E-07 nicht nötig; §5) |
| **0.4.2** (umgesetzt) | **SEPA-Mandate** je Bankverbindung (Mandatsreferenz, Erteilung, Nachweis, Status, Widerruf, letzte Nutzung), **Lastschriftstapel** aus offenen Posten mit Vorschau, Vier-Augen-Freigabe, **pain.008**-Datei mit Prüfsumme, Statusfolge; **Rücklastschrift** öffnet die Forderung wieder | V-F-06 | AT-06 | F-1 bis F-6 |
| **0.4.3** (umgesetzt) | **Zuordnungsvorschläge** aus Verwendungszweck (Rechnungsnummer, Mitglieds- bzw. Debitorennummer), IBAN des Zahlers und Mandatsreferenz, mit Betrag, Teil- und Sammelzahlung; nie automatisch (F-7), kein „sicherer“ Vorschlag bei Mehrdeutigkeit; **Umbuchungen** zwischen Vereinskonten verknüpfen (nicht als Einnahme oder Ausgabe); die Ende-zu-Ende-ID gleicht weiterhin der Lastschriftstapel ab (0.4.2) | V-F-07 (SOLL, vorgezogen) | – | F-7 |
| **0.4.4** (umgesetzt: Simulation) | **Bankabruf** als Zustandsmaschine über einen internen Adapter (ADR 0001): zuerst **Simulation** (sichtbar gekennzeichnet, CI), danach FinTS für Harzer Volksbank und Harzsparkasse; Bankzugang je Person, keine TAN-Speicherung | V-F-02, V-F-04, V-F-08 | AT-05 | OE-04, Freigabe für Echttests |

Nicht in Phase 0.4: Buchung, Aufteilung und Klassifikation der Umsätze (0.5), Belege (0.5), Mahnwesen V-B-07 (0.7).

## 2. Datenmodell 0.4.0

Alle Beträge `numeric(12,2)` (V-K-01), Fachdaten als `date` in Europe/Berlin, Zeitpunkte UTC, IDs UUIDv7.

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `finance_accounts` | Art (`bank`, `cash`), Bezeichnung, bei Bank: IBAN, BIC, Bank, Kontoinhaber; Währung (nur EUR), Anfangssaldo und -datum, aktiv, `version` | IBAN je Konto eindeutig, Prüfziffer geprüft; Kasse ohne IBAN; Konten mit Bewegungen werden nur deaktiviert, nie gelöscht |
| `account_transactions` | Konto, Buchungstag, Wertstellung, Betrag (Vorzeichen: + Eingang, − Ausgang), Gegenpartei (Name, IBAN), Verwendungszweck, Herkunft (`manual` in 0.4.0, `import`/`bank` ab 0.4.1), Storno-Verweis, Ersteller | **unveränderlich** (Datenbank-Trigger); Korrektur nur durch Gegenbuchung („Storno“) mit Begründung; manuelle Buchungen nur auf Kassen (Pflichtenheft: Kasse nicht als fiktiver Bankumsatz) |
| `payment_allocations` | Umsatz, Rechnung, Betrag, Ersteller; gelöst am/von/Grund | Betrag > 0; Summe der aktiven Zuordnungen je Umsatz ≤ Eingangsbetrag und je Rechnung ≤ Rechnungsbetrag (Prüfung unter Zeilensperre); Lösen statt Löschen |
| `receivable_settlements` | Ausgleich ohne Umsatz: Rechnung, Art (`external_payment` Zahlung ohne erfassten Umsatz, `waiver` Erlass, `write_off` Ausbuchung), Betrag, Datum, Begründung, Ersteller; zurückgenommen am/von/Grund | Begründung Pflicht; Rücknahme statt Löschen |

**Offener Betrag** einer festgeschriebenen Rechnung = Rechnungsbetrag − aktive Zuordnungen − aktive Ausgleiche.
Daraus der **Zahlungsstatus**: `open` (nichts bezahlt), `partial` (teilweise), `paid` (ausgeglichen); zusätzlich
**überfällig**, wenn offen und das Fälligkeitsdatum vor heute liegt. Der Zahlungsstatus wird berechnet, nicht
gespeichert; so kann er nie vom Ausgleich abweichen. Eine **Überzahlung** bleibt am Umsatz als nicht zugeordneter
Rest sichtbar (nicht an der Rechnung).

**Kontostand** = Anfangssaldo + Summe der Umsätze ab Anfangsdatum. Bei Bankkonten ist das bis 0.4.1/0.4.4 nur der
Stand aus erfassten Umsätzen und wird so beschriftet; der Bankstand mit Abrufzeitpunkt folgt mit dem Abruf.

## 3. Rechte und Rollen 0.4.0

| Recht | Bedeutung |
|---|---|
| `finance.read` | Vereinskonten, Kontostände, Umsätze und Kassenbuch ansehen |
| `finance.accounts.manage` | Vereinskonten und Kassen anlegen, ändern, deaktivieren |
| `finance.cash.write` | Kassenbuchungen erfassen und stornieren |
| `receivables.read` | offene Posten mit Zahlungsstatus, Zuordnungen und Ausgleichen ansehen |
| `receivables.manage` | Zahlungen zuordnen und Zuordnungen lösen, Ausgleich ohne Umsatz erfassen und zurücknehmen (mit Begründung) |

Neue Standardrolle **„Finanzen“** (Schatzmeister) mit allen fünf Rechten, nur bei Neuinstallation angelegt; bei
einem Update ergänzt die Administration sie über sys → Rollen (bestehende Rollen werden nie verändert). Die
Vergabe erfordert eine Begründung (Finanz- und Personendaten). Die **Kassenprüfung** bekommt später nur
`finance.read` und `receivables.read` (Rollenmatrix `ROLLEN_RECHTE.md` §4). Die Administration erhält keines
dieser Rechte (Regel 5).

## 4. Festlegungen der Entwicklung für 0.4.0 (bestätigt am 23.12.2026)

| Nr. | Festlegung | Begründung |
|---|---|---|
| K-1 | Manuelle Buchungen nur auf **Kassen**; Bankumsätze entstehen erst durch Import (0.4.1) oder Abruf (0.4.4) | Pflichtenheft V-F-01: Kasse nicht als fiktiver Bankumsatz |
| K-2 | Buchungen sind **unveränderlich**; Korrektur nur als Storno-Gegenbuchung mit Begründung; eine Buchung mit Zuordnung muss vor dem Storno gelöst werden | Nachvollziehbarkeit des Kassenbuchs |
| K-3 | Bis zum Import der Kontoauszüge lassen sich Überweisungen als **„Zahlung ohne erfassten Umsatz“** mit Begründung ausgleichen | sonst blieben alle Rechnungen bis 0.4.1 offen |
| K-4 | **Erlass** und **Ausbuchung** als eigene Ausgleichsarten, jeweils mit Begründung, rücknehmbar | V-B-06 „manueller Ausgleich mit Begründung“ |
| K-5 | Eine Rechnung mit Zahlungen oder Ausgleichen lässt sich erst **stornieren**, wenn diese gelöst bzw. zurückgenommen sind | sonst hinge eine Zahlung an einer stornierten Forderung |
| K-6 | **Überzahlungen** bleiben als nicht zugeordneter Rest am Umsatz; eine Rechnung wird nie über ihren Betrag hinaus ausgeglichen | Erstattung oder Verrechnung entscheidet der Verein im Einzelfall |
| K-7 | **Altersstruktur** der offenen Posten nach Tagen seit Fälligkeit: nicht fällig, 1–30, 31–60, 61–90, über 90 | üblich, ohne Mahnwesen (V-B-07 kommt in 0.7) |
| K-8 | Nur **EUR** | Vereinskonten in Deutschland; andere Währungen bei Bedarf später |

## 5. Kontoauszug-Import (umgesetzt in 0.4.1)

- **Formate:** CAMT.053/052/054 (auch ZIP) mit `defusedxml` (keine DTD, keine Entitäten, keine externen Verweise),
  namensraumunabhängig; MT940 mit eigenem Parser (Felder `:25:`, `:60F:`, `:61:`, `:86:` mit SEPA-Unterfeldern,
  `:62F:`; MT942 abgelehnt); CSV mit Spaltenzuordnung, Vorschlag aus den Spaltennamen gängiger Banken und Profil je
  Konto. Grenzen: 20 MB, 20.000 Umsätze, ZIP höchstens 100 Dateien bzw. 50 MB entpackt, keine verschlüsselten ZIP.
- **Ablauf:** Upload mit Virenprüfung → Probelauf mit Prüfung jeder Zeile (Datenmodell §3f) → Übernahme unter
  Kontosperre mit erneuter Prüfung (hat sich seit dem Probelauf etwas geändert, wird neu berechnet und nicht gebucht)
  → unveränderliche Buchungen mit Quelle `import`. Audit: `finance.statement_uploaded`, `_mapping_changed`,
  `_applied`, `_discarded`, `_downloaded`, `_rejected`.
- **Statt Dateispeicher** liegt die Originaldatei mit SHA-256 in der Datenbank (`statement_imports`), damit sie mit
  der Datensicherung erfasst ist.
- Den WISO-Export E-07 braucht der Import nicht; die Formate sind veröffentlicht (DK-Spezifikation, SWIFT).

### 5.1 Festlegungen der Entwicklung für 0.4.1 (bestätigt am 23.12.2026)

| Nr. | Festlegung | Begründung |
|---|---|---|
| K-9 | Die **Originaldatei** bleibt nach der Übernahme gespeichert und herunterladbar; nur „Verwerfen“ löscht sie (Löschfristen mit OE-15) | Beleg für die Buchungen, Aufbewahrung S-6 |
| K-10 | Importierte Umsätze sind **unveränderlich**; Korrektur per Storno mit Grund, nur mit `finance.statements.import`, nicht bei zugeordneter Zahlung | wie K-2; Kassenrecht allein genügt nicht |
| K-11 | **Dubletten** mit gleicher Bankreferenz werden nie übernommen; **vermutliche Dubletten** (ohne Bankreferenz) nur nach Entscheidung je Zeile | doppelte Buchungen verfälschen den Kontostand; echte gleiche Zahlungen am selben Tag sind möglich |
| K-12 | **Vormerkungen** und Umsätze **vor dem Anfangsdatum oder in der Zukunft** werden nicht übernommen | Vormerkungen können sich ändern; der Anfangssaldo enthält ältere Umsätze bereits |
| K-13 | Gehört die Datei erkennbar zu **einem anderen Konto** (IBAN bzw. BLZ/Konto), ist die Übernahme gesperrt; passen nur die **Salden** nicht, gibt es einen Hinweis | falsches Konto ist ein harter Fehler; Saldenabweichungen entstehen auch durch Lücken |
| K-14 | Die **CSV-Zuordnung** wird mit der Übernahme je Konto gemerkt und beim nächsten Import vorgeschlagen | Banken liefern je Konto stets dieselbe Spaltenfolge |

## 6. SEPA-Lastschrift (umgesetzt in 0.4.2)

- **Mandate** (`sepa_mandates`) hängen an einer Bankverbindung des Mitglieds (`member_bank_accounts`), werden von
  Hand erfasst (F-2) und tragen Referenz (Vorschlag `Mitgliedsnummer-lfd. Nr.`, z. B. `10.081-01`, F-1; eigene
  Referenzen nach SEPA-Zeichensatz, höchstens 35 Zeichen, eindeutig), Art (wiederkehrend/einmalig), Datum der
  Unterschrift, Gläubiger-ID zum Zeitpunkt der Erfassung, Nachweis, letzte Nutzung, Zahl der Einzüge und Widerruf.
  Status gültig, widerrufen, verfallen (36 Monate ohne Einzug) oder verbraucht (einmaliges Mandat nach dem Einzug).
- **Zahlungsart „SEPA-Lastschrift“** (`payment_terms.method = direct_debit`): Beim Festschreiben braucht die Rechnung
  ein am Fälligkeitstag nutzbares Mandat sowie IBAN und Gläubiger-ID des Vereins. Die Fälligkeit wird auf
  `max(Zahlungsziel, Rechnungsdatum + Frist der Vorabinformation)` gesetzt und auf den nächsten Bankarbeitstag
  verschoben. Das PDF ersetzt den Überweisungskasten durch „Zahlung per SEPA-Lastschrift“ mit Betrag, Einzugstag,
  gekürzter IBAN, Mandatsreferenz und Gläubiger-ID; damit ist die Rechnung die **Vorabinformation** (F-3).
  Neue Platzhalter `{glaeubiger_id}` und `{einzugsdatum}`, `{mandatsreferenz}` ist jetzt belegt.
- **Stapel** (`direct_debit_batches`, `direct_debit_items`): je Einzugstag und Vereinskonto, aus festgeschriebenen,
  versendeten, am Einzugstag fälligen Rechnungen mit Lastschrift und nutzbarem Mandat (F-4). Statusfolge
  vorbereitet → freigegeben → exportiert → verbucht; verworfen nur vor dem Export. Eine Rechnung steht höchstens in
  einer offenen oder bezahlten Position (Teilindex). Vor Freigabe und Export wird jede Position erneut geprüft.
- **Datei pain.008.001.08** (F-6) aus `app/domain/pain008.py`: SEPA-Basislastschrift (CORE), eine Zahlungsgruppe je
  Sequenz (RCUR/OOFF), Zeichensatz nach DK-Regelwerk (Umlaute umgeschrieben), Ende-zu-Ende-Referenz je Position,
  Änderungsmeldung bei Kontowechsel; Prüfung gegen das ISO-20022-Schema ohne Netzzugriff
  (`app/schemas/sepa/`). Die Datei liegt verschlüsselt mit SHA-256 in der Datenbank und ist per Trigger
  unveränderlich; jeder Abruf steht im Audit-Protokoll. **Keine Verbindung zur Bank:** Der Verein lädt die Datei
  selbst im Onlinebanking hoch.
- **Gutschrift** aus dem importierten Kontoauszug: Sammelgutschrift für alle offenen Positionen oder Einzelgutschriften
  über Ende-zu-Ende-Referenz und Betrag (nur eindeutige Treffer, nur auf Knopfdruck, F-7). Jede Position wird ihrer
  Rechnung zugeordnet (Zahlungszuordnung aus 0.4.0).
- **Rücklastschrift** je Position mit Rückgabegrund (ISO-Code, z. B. MD06, AM04): Zuordnung gelöst, Rechnung wieder
  offen, keine Gebühr (F-8). Die Rückbuchung aus dem Kontoauszug wird mit der Gutschrift verrechnet
  (`transaction_offsets`), damit sie weder als offene Zahlung noch als Ausgabe ohne Gegenstück stehen bleibt.
- **Rechte:** `finance.debits.prepare` (Stapel vorbereiten, Datei erzeugen und herunterladen, Gutschrift zuordnen,
  Rücklastschrift erfassen), `finance.debits.approve` (Stapel freigeben); Mandate pflegt, wer
  `members.bank.write` hat. Vier-Augen-Prinzip für Stapel einschaltbar, zunächst aus (F-5).
- Audit: `members.mandate.created`, `.changed`, `.revoked`, `.deleted`; `finance.debit_batch_created`, `_approved`,
  `_exported`, `_booked`, `_cancelled`, `finance.debit_file_downloaded`, `finance.debit_item_removed`,
  `finance.debit_items_matched`, `finance.debit_returned`.

### 6.1 Festlegungen der Entwicklung für 0.4.2 (bestätigt am 23.12.2026)

| Nr. | Festlegung | Begründung |
|---|---|---|
| K-15 | Eingezogen wird nur eine Rechnung, die **versendet** ist; die Frist der Vorabinformation (Voreinstellung 5 Tage, F-3) läuft ab dem Versandtag | ohne Versand keine Vorabinformation; Einzug ohne Vorabinformation berechtigt zur Rückgabe |
| K-16 | Wiederkehrende Mandate werden **immer als RCUR** eingereicht, auch beim ersten Einzug; einmalige als OOFF, danach ist das Mandat verbraucht | seit dem DK-Regelwerk 2016 ist FRST nicht mehr nötig; weniger Fehlerquellen |
| K-17 | Ein Mandat **verfällt nach 36 Monaten** ohne Einzug; der **Widerruf** ist endgültig; nach dem ersten Einzug sind Referenz, Art und Datum der Unterschrift fest; löschen nur ungenutzt | SEPA-Regelwerk; Nachvollziehbarkeit gegenüber Mitglied und Bank |
| K-18 | Wechselt bei einem genutzten Mandat die Bankverbindung, bleibt das Mandat bestehen und der nächste Einzug enthält die **Änderungsmeldung** (ursprüngliche IBAN bzw. „anderes Institut“) | SEPA-Regelwerk; sonst wäre ein neues Mandat nötig |
| K-19 | Der **Einzugstag** liegt frühestens morgen und nur an **TARGET2-Bankarbeitstagen** (nicht Sa/So, 1.1., Karfreitag, Ostermontag, 1.5., 25./26.12.) | sonst verschiebt die Bank den Einzug, und die Vorabinformation stimmt nicht mehr |
| K-20 | Nach dem **Export** lässt sich ein Stapel weder verwerfen noch erneut exportieren; die Datei bleibt unverändert gespeichert | eine hochgeladene Datei lässt sich nicht zurückholen; doppelter Einzug ist auszuschließen |
| K-21 | Eine Rechnung in einem **offenen Stapel** lässt sich nicht stornieren; vorher die Position entfernen oder den Stapel verwerfen | sonst würde eine stornierte Rechnung eingezogen |
| K-22 | Die **Rückbuchung** einer Rücklastschrift wird mit der Gutschrift verrechnet; die Rechnung kann danach in einen neuen Stapel | Kontostand stimmt, die Forderung bleibt offen (F-8) |

## 7. Zuordnungsvorschläge und Umbuchungen (umgesetzt in 0.4.3)

- **Ort:** Finanzen → **Zuordnung** (Recht `receivables.manage`); zusätzlich im Dialog „Zahlung zuordnen“ der offenen
  Posten (Vorschläge oben, gekennzeichnet) und in der Umsatzliste eines Kontos („Als Umbuchung“, „Umbuchung lösen“).
- **Berechnung:** bei jedem Abruf neu, nichts gespeichert (`app/domain/payment_matching.py`, reine Logik mit
  Unit-Tests). Merkmale und Gewichte: Rechnungsnummer im Verwendungszweck 60 (auch mit Leerzeichen oder Zeilenumbruch
  der Bank, mit Wortgrenzen), Mandatsreferenz 40, Mitglieds- oder Debitorennummer 30 (`10.081` auch als `10081`),
  IBAN des Zahlers bei den Bankverbindungen des Mitglieds oder Rechnungsempfängers 30 (Abgleich über HMAC, ohne
  Entschlüsselung), Betrag gleich offenem Betrag +25, Summe mehrerer Rechnungen +20, Teilzahlung +5.
- **Übernehmen:** je Vorschlag ein Klick oder mehrere ausgewählte nach Bestätigung; es entstehen gewöhnliche
  Zahlungszuordnungen (lösbar wie in 0.4.0). Audit `receivables.suggestion_accepted` mit Merkmalen und Sicherheit.
- **Umbuchung:** Tabelle `account_transfers` verknüpft Ausgang und Eingang gleichen Betrags auf zwei Vereinskonten;
  wird gelöst statt gelöscht. Recht `finance.transfers.manage`; die Gegenbuchung im Kassenbuch zusätzlich mit
  `finance.cash.write`. Audit `finance.transfer_linked` und `finance.transfer_released`.
- **Nicht umgesetzt:** konfigurierbare Regeln für eine **automatische** Zuordnung (V-F-07 „nur nach konfigurierbaren,
  geprüften Regeln“) – nach F-7 bewusst nicht; Vorschläge für Ausgaben (z. B. Rechnungen von Lieferanten, Phase 0.5).

### 7.1 Festlegungen der Entwicklung für 0.4.3 (bestätigt am 23.12.2026)

| Nr. | Festlegung | Begründung |
|---|---|---|
| K-23 | Ein Vorschlag braucht mindestens eine **Referenz** (Rechnungsnummer, Mitglieds-/Debitorennummer, IBAN aus den Bankverbindungen, Mandatsreferenz); der **Betrag allein** ergibt nie einen Vorschlag | gleiche Beträge (z. B. 40 € Beitrag) sind im Verein die Regel; ein Treffer nur über den Betrag wäre meist falsch |
| K-24 | **„sicher“** nur bei Rechnungsnummer oder Mandatsreferenz **und** genau passendem Betrag bzw. passender Summe; gibt es einen gleich guten anderen Vorschlag, ist er **mehrdeutig** und höchstens „wahrscheinlich“ | V-F-07: nie automatisch bei Mehrdeutigkeit; „sicher“ soll ohne Nachrechnen bestätigt werden können |
| K-25 | Rechnungen in einem **offenen Lastschriftstapel** erscheinen nicht in den Vorschlägen; sie werden über den Stapel zugeordnet (Sammel- oder Einzelgutschrift, 0.4.2) | sonst würde dieselbe Forderung doppelt bedient und der Stapel stünde falsch |
| K-26 | **Teilzahlung:** kleinerer Betrag wird als Teilbetrag vorgeschlagen; **Überzahlung:** nur der offene Betrag, der Rest bleibt am Umsatz; **Sammelzahlung** eines Zahlers nur bei genau passender Summe | nachvollziehbar; ein Rest bleibt sichtbar und kann von Hand zugeordnet werden |
| K-27 | Übernommen wird nur ein Vorschlag, der beim Übernehmen **unverändert** besteht; mehrere auf einmal nur nach Bestätigung; keine automatische Übernahme | F-7; verhindert das Bestätigen eines veralteten Vorschlags |
| K-28 | **Umbuchungsvorschläge:** gleicher Betrag, höchstens **5 Tage** auseinander, und entweder die IBAN des anderen Vereinskontos im Umsatz („sicher“) oder Kasse ↔ Bankkonto („möglich“); sonst keiner; nie automatisch | Bareinzahlungen tragen meist keine IBAN; zwei Bankkonten ohne IBAN-Bezug wären zu unsicher |
| K-29 | Eine verknüpfte Umbuchung zählt **nicht** in den Summen der Einnahmen und Ausgaben, lässt sich **keiner Rechnung** zuordnen und erst nach dem **Lösen** (mit Grund) stornieren; Umsätze mit Zuordnung oder Rücklastschrift lassen sich nicht verknüpfen | V-F-07: nicht als zusätzlichen Ertrag/Aufwand zählen; eindeutige Verwendung jedes Umsatzes |
| K-30 | Die **Gegenbuchung im Kassenbuch** erhält das Datum des Bankumsatzes und den Text „Umbuchung von/an …“; sie braucht das Recht für Kassenbuchungen und liegt frühestens am Anfangsdatum der Kasse | Kassenbuch bleibt lückenlos; keine Kassenbuchung ohne Kassenrecht |

## 8. Bankabruf (umgesetzt in 0.4.4, nur Simulation)

- **Ort:** Finanzen → **Bankzugänge** (Recht `finance.banking.use`). Jede Person richtet ihre eigenen Zugänge ein;
  fremde Zugänge sind weder sichtbar noch nutzbar. Ein Umsatzabruf braucht zusätzlich `finance.statements.import`.
- **Adapter** (ADR 0001, `app/domain/banking.py`): Schnittstelle `BankingAdapter` mit Synchronisieren, Umsatzabruf und
  Fortsetzen nach Freigabe. In 0.4.4 gibt es nur den **Simulationsadapter**; er wird nur angeboten, wenn
  `VEREIN_BANKING_SIMULATION=true` gesetzt ist (Vorgabe `false`), und ist in der Oberfläche überall als
  „Simulation“ gekennzeichnet. Er liefert zwei erfundene Konten mit Beispiel-IBANs aus Bankdokumentationen und
  reproduzierbar erfundene Umsätze ab 01.01.2025 als CAMT.053; keine Netzwerkverbindung. **FinTS** für Harzer
  Volksbank und Harzsparkasse ist nicht enthalten und erscheint nirgends als verfügbar (OE-04, Freigabe für Echttests).
- **Zustände:** Bankzugang `noch nicht synchronisiert` → `synchronisiert` (Konten und TAN-Verfahren der Bank
  bekannt) bzw. `gesperrt`. Vorgang (Synchronisierung oder Umsatzabruf): `wartet auf Freigabe` → `abgeschlossen`,
  `fehlgeschlagen`, `abgebrochen` oder `abgelaufen`. Tabellen `bank_connections`, `bank_connection_accounts`,
  `bank_sync_runs` (Migration 0018).
- **Ergebnis eines Abrufs** ist immer ein **Kontoauszug-Import im Probelauf** (§5) mit Herkunft „Bankabruf“ bzw.
  „Simulation“; übernommen wird erst nach Prüfung von Dubletten und Salden. Ein wiederholter Abruf desselben Zeitraums
  ergibt nur Dubletten (K-11).
- **Audit:** `banking.connection_created/updated/deleted/unlocked`, `banking.account_linked`, `banking.run_started`,
  `banking.run_finished` – nie mit PIN, TAN oder Anmeldenamen.

### 8.1 Festlegungen der Entwicklung für 0.4.4 (bestätigt am 24.12.2026)

| Nr. | Festlegung | Begründung |
|---|---|---|
| K-31 | Die **PIN** wird bei jedem Vorgang eingegeben, nur an den Adapter weitergereicht und **nicht gespeichert** – auch nicht für die Dauer einer Freigabe; sie wird deshalb beim Freigeben erneut abgefragt. Eine **TAN** wird ebenfalls nur weitergereicht | V-F-04; ohne gespeicherte PIN braucht die Fortsetzung nach der TAN die PIN noch einmal |
| K-32 | Der **Anmeldename** bei der Bank wird verschlüsselt gespeichert und nur gekürzt angezeigt (z. B. „ka…iv“); der Zwischenstand eines offenen Vorgangs ist verschlüsselt, enthält weder PIN noch TAN und wird nach dem Ende gelöscht | Zugangsdaten sind vertraulich; ein Datenbankauszug verrät keinen Zugang |
| K-33 | **Bankzugänge gehören einer Person**; andere – auch mit denselben Rechten – sehen und nutzen sie nicht | Pflichtenheft §5.2 „Bankzugänge je Person“; Haftung für die eigene PIN |
| K-34 | Je Bankzugang höchstens **ein offener Vorgang**; die Freigabe läuft nach **5 Minuten** ab, eine App-Freigabe wird höchstens 60-mal geprüft; **keine automatische Wiederholung** – nach Fehler, Abbruch oder Ablauf starten Sie den Vorgang neu | V-F-02 „Wiederanlauf ohne doppelte Ausführung“; Banken verwerfen alte Dialoge |
| K-35 | Nach **3 falschen PINs** in Folge ist der Bankzugang **gesperrt**; zurücksetzen nur mit Begründung, nachdem die Bank den Zugang wieder freigegeben hat; ein erfolgreicher Vorgang setzt den Zähler zurück | Banken sperren nach wenigen Fehlversuchen; weitere Versuche würden die Sperre verlängern |
| K-36 | Konten der Bank werden beim Synchronisieren mit dem **aktiven Vereinskonto gleicher IBAN** verknüpft, sonst von Hand; Umsätze nur für ein verknüpftes Konto, Zeitraum höchstens bis heute und so weit zurück, wie der Adapter erlaubt (Simulation: 730 Tage; TAN nötig für Zeiträume älter als 90 Tage) | eindeutige Zuordnung; die IBAN-Prüfung des Imports (K-13) verhindert Umsätze auf dem falschen Konto |
| K-37 | Der **Simulationsadapter** ist nur mit `VEREIN_BANKING_SIMULATION=true` verfügbar und nur für Test- und Schulungsinstallationen gedacht; er liefert nur erfundene IBANs, sodass seine Umsätze nicht auf einem echten Vereinskonto landen können | kein fingiertes Onlinebanking (CLAUDE.md Regel 2); simulierte Buchungen lassen sich nach der Übernahme nur stornieren |

**Nicht umgesetzt (0.4.4):** echter Bankabruf per FinTS (braucht OE-04 und die Freigabe des Vereins für einen Test
mit einem echten Konto), automatischer Abruf im Hintergrund, Saldenabfrage ohne Umsätze.
