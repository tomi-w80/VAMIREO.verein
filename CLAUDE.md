# CLAUDE.md – Arbeitsregeln für VAMIREO.verein

Verbindliche Grundlagen, in dieser Rangfolge:

1. **VAMIREO-Systemvorgabe** – https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md
   (eingesehen: Fassung 1.3 vom 11.12.2026, Blob `e81d45b5ffa3be7b1eac20013cd24661c251bf10`). Sie wird
   **referenziert, nicht kopiert** (V-G-01). Vor jeder Phase prüfen, ob eine neuere Fassung vorliegt.
2. **Pflichtenheft** – `docs/PFLICHTENHEFT_VAMIREO.verein.md` (Fassung 0.1 vom 21.12.2026). Kennungen
   `V-…` bleiben dauerhaft.
3. Planungsdokumente in `docs/` (Architektur, Datenmodell, Rollen, Entwicklungsplan, Anforderungsmatrix
   mit allen `V-` und `TA-` Kennungen, offene Entscheidungen, ADRs in `docs/adr/`).

## Projektstand

- Aktuelle Phase steht in `docs/ENTWICKLUNGSPLAN.md` (Zeile „Aktueller Projektstatus“). Bei Phasenwechsel aktualisieren.
- Die Anwendung niemals als produktionsbereit bezeichnen, solange die Definition of Done (Pflichtenheft §14)
  nicht erfüllt und die Freigabe durch den Auftraggeber nicht erfolgt ist (TA-V05).

## Nicht verhandelbare Regeln

1. **Keine realen Mitglieder-, Bank- oder Zugangsdaten** in Code, Tests, Fixtures, Logs, Commits, Screenshots,
   Tickets oder externen Diensten (V-X-04). Nur fiktive Daten; Testimporte nur mit künstlichen CSV-Dateien.
2. **Keine Bank-PIN und keine TAN** speichern, protokollieren, per E-Mail senden oder in Tickets notieren (V-F-04).
   Kein Test mit echten Kontodaten und keine echte Zahlung ohne ausdrückliche Freigabe (V-F-08).
   Kein fingiertes Onlinebanking: Simulationen sind sichtbar als „Simulation“ gekennzeichnet.
3. **Keine produktiven Bankaktionen, keine Veröffentlichung des Portals, keine Löschung von Altbeständen**
   ohne Freigabe des Auftraggebers.
4. **Jede fachliche Aktion serverseitig autorisieren** über `app/authz` (Recht, objektbezogen). Neue Endpunkte ohne
   Rechteprüfung lassen den Rechteabdeckungstest fehlschlagen – nicht umgehen.
5. **Administratoren erhalten nie automatisch fachliche Rechte** und können sich keine geben. Neue Benutzer haben
   keine Rechte. Rollen werden nur intern vergeben, nie aus AD-Gruppen. Sys-Rechte nur für lokale Konten.
6. **Genau eine AD-Zugangsgruppe.** LDAP-Zertifikatsprüfung ist nicht abschaltbar.
7. **Keine Geheimnisse** im Repository, in Logs oder API-Antworten.
8. **Original-Logo** aus `assets/branding/` unverändert verwenden; kein Ersatzlogo erzeugen.
9. **Keine Platzhalter als fertig ausgeben.** Nicht umgesetzte Funktionen erscheinen weder in der Oberfläche noch
   in der Anforderungsmatrix als umgesetzt (V-G-03, TA-G09).
10. **Keine externen Laufzeitabhängigkeiten** (CDN, Webfonts, CAPTCHA-, Analyse- oder KI-Dienste). Ausnahme ist
    allein die freigegebene Bankanbindung (V-G-04, ADR 0001).
11. **Keine Datenverlustmigrationen.** Importe sind verlustfrei, Originalwerte bleiben erhalten; keine stillen
    Konvertierungen (V-I-03).
12. **Geldbeträge nie als Gleitkommazahl** – `Decimal` bzw. `numeric` (V-K-01).
13. **Keine Änderungen an anderen VAMIREO-Repositories** ohne Freigabe (V-G-03). Verbesserungen an der
    Grundausstattung als Vorschlag für die Vorlage dokumentieren.

## Arbeitsweise

- **Versionen und Updates:** Jede fertige Version (CI grün, `VERSION`, `CHANGELOG.md` und Handbücher nachgetragen)
  wird mit einem Merge-Commit vom Arbeitszweig nach `main` übernommen und auf `main` mit einem annotierten Tag
  `vX.Y.Z` gekennzeichnet (Vorgabe des Auftraggebers vom 22.12.2026). Danach wird der Arbeitszweig auf `main`
  vorgespult. Installation und Update beim Verein erfolgen nur über diese Tags (`docs/INSTALLATION.md` §3.1, §5.3).
  Diese Sitzungsumgebung kann keine Tags nach GitHub pushen: Den Tag setzt der Auftraggeber selbst (GitHub →
  Releases oder `git tag -a vX.Y.Z -m "VAMIREO.verein X.Y.Z" <Commit> && git push origin vX.Y.Z`); er erhält dazu
  mit jeder Version den Befehl mit dem Merge-Commit. Nicht umgehen.
  Einmal gesetzte Tags werden nie verschoben; ein Fehler wird mit einer neuen Version behoben.
- Oberfläche, Fehlermeldungen und Dokumentation auf Deutsch; Code-Bezeichner auf Englisch.
- Zeitpunkte als UTC speichern, fachlich in `Europe/Berlin` rechnen und anzeigen.
- Arbeitszweig, kleine überprüfbare Phasen; nach jeder Phase: Tests ausführen, `docs/TESTREPORT.md` und
  `docs/ANFORDERUNGSMATRIX.md` aktualisieren, `CHANGELOG.md` ergänzen, dem Auftraggeber Zusammenfassung,
  geänderte Dateien, Testergebnisse, offene Entscheidungen und nächste Schritte bereitstellen.
- Nicht ausgeführte Tests nie als bestanden ausweisen; Simulationen (Test-AD, Mailpit, Bank-Simulation) kennzeichnen.
- Entscheidungen mit Auswirkung auf den Auftraggeber in `docs/OFFENE_ENTSCHEIDUNGEN.md` eintragen statt
  stillschweigend festzulegen; technische Grundsatzentscheidungen als ADR in `docs/adr/`.
- **Handbuch fortschreiben:** Jede Änderung an Bedienung oder Administration ergänzt im selben Commit
  `docs/BENUTZERHANDBUCH.md` bzw. `docs/ADMINISTRATION.md` (TA-H03). `CHANGELOG.md` speist Software-Info und
  Update-Mitteilung (TA-C02).
