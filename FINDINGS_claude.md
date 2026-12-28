<!-- #claude -->
# Lumos Firefly — Reverse-Engineering-Stand

Gerät: **Lumos Firefly** (beworbener BLE-Name `FFPVT` = "FireflyPvt").
Hersteller-String in Firmware: **LumenLabs**. Firmware auf dem Gerät: **V1.26**.

## Hardware / Plattform
- **SoC:** Nordic **nRF52810** (aus DFU-Manifest).
- **App:** `com.lumos.lumostool` 6.1.0 — **Flutter**-App (`libapp.so`, `libflutter.so`).
  BLE-Logik liegt als Dart-AOT in `libapp.so`, **nicht** im Java/Dex → jadx zeigt sie nicht.
- Dart-Pakete: `flutter_blue_plus`, `nordic_dfu`.

## BLE-GATT (per ble_inspect_claude.py ausgelesen)
| Service | UUID | Zweck |
|---|---|---|
| Nordic UART (NUS) | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` | Steuerung |
| → RX (write) | `6e400002-…` | **Befehle an das Gerät schreiben** |
| → TX (notify) | `6e400003-…` | Antworten vom Gerät |
| Battery | `0000180f` / `0000180a` (`2a19`) | Akkustand (war 60 %) |
| Device Info | `0000180a` (`2a29`=Manufacturer "LumenLabs", `2a26`=FW "V1.26") | Info |
| **DFU (Legacy)** | `00001530-1212-efde-1523-785feabcd123` | **Firmware-Update** |

**Kein Pairing/Bonding nötig** → GATT-Verkehr sehr wahrscheinlich unverschlüsselt (Klartext).

## Steuer-Protokoll (NUS) — TEILWEISE bekannt
- Befehle gehen über RX `6e400002`. Aufbau laut Dart-Symbolen: "Prefix + Daten".
- Relevante Code-Symbole in `libapp.so`:
  `FlashPatternCommandUtil`, `flashingPatternCommandPrefixDecimal`,
  `BrightnessControlMixin`, `TurnSignalControlMixin`, `FireflyLightSettings`,
  `FrontRearFlashPatternSettingsMixin`, `Brightness read prefix: `.
- **Konkrete Byte-Opcodes: NOCH OFFEN.** Liegen als AOT-Konstanten vor (nicht als String).
  → Weg: Funk-/HCI-Sniff der App ODER `blutter`/Frida-Hook auf flutter_blue_plus-Write.

## Custom-Firmware (DFU) — WEIT OFFEN
Aus `assets/dfu/FireflyPVT_V2.3(5).zip`:
- Inhalt: `Chip_nRF52810_application.bin` (46 KB), `…application.dat` (14 B), `manifest.json`.
- `dfu_version: 0.5`, **Legacy DFU, UNSIGNIERT** — Validierung nur per `firmware_crc16`,
  `device_type`/`device_revision` = `0xFFFF` (Wildcard), `softdevice_req` = `0xFFFE`.
- **Folge:** Eigene nRF52810-Firmware baubar + über DFU flashbar, **ohne Signatur**.
  Original-Images aller Lumos-Geräte liegen in `assets/dfu/` (Restore möglich).

## Tooling im Projekt
- `ble_scan_claude.py` — BLE-Scanner (findet auch nicht-gekoppelte Geräte).
- `ble_inspect_claude.py` — verbindet + listet GATT-Tabelle.
- `ble_uart_claude.py` — interaktive NUS-Konsole (Bytes senden / TX mitlesen).
- `analyze_apk_claude.sh` — XAPK/APK → jadx-Dekompilat + Protokoll-Grep.

## Custom-FW Vorarbeit (gelöst, 2026-12-18)
- **Flash-Layout:** `[ SoftDevice | APPLICATION @0x1C000 | Bootloader ]`.
  Vektortabelle der Stock-App: Initial SP `0x20005670`, Reset `0x0001C5B4` -> App-Base **0x1C000** (korrigiert 2026-12-27, vorher faelschlich 0x19000).
- **CRC bestätigt:** Nordic `crc16_compute` (CRC-16/CCITT) ergibt exakt den manifest-Wert.
  → `make_dfu_claude.py` baut gültige DFU-ZIPs (Selbsttest: Original-.dat byte-genau reproduziert).
- **Init-Packet-Format (14 B):** `device_type ffff | device_rev ffff | app_ver ffffffff |
  sd_count 0001 | sd[0] feff | crc16(2 LE)`.
- **LED-Ansteuerung (statisch):** Stock-FW nutzt GPIO `OUTSET/OUTCLR/DIRSET` (direkt an/aus),
  `PWM0` (Dimmen), `GPIOTE` (Tasten/Routing). Es gibt einzeln ansteuerbare Pins; exakte
  Pin→LED-Zuordnung gelöst → siehe BLUETOOTH_BEFEHLE_claude.md.
- **Restore validiert** (siehe firmware_backup_claude/ZURUECK... bzw. RESTORE_claude.md).

## Nächster Schritt (Custom-FW)
1. Toolchain: `arm-none-eabi-gcc` (brew) für Bare-Metal-nRF52810-App @0x1C000.
2. **GPIO-Scan-Firmware**: jeden Pin einzeln toggeln → LEDs live zuordnen.
3. Mit `make_dfu_claude.py build app.bin -o x.zip` verpacken, via nRF Connect flashen.
4. Danach eigene Minimal-Firmware mit genau den gewünschten LED-Funktionen.

## (Parkplatz) Alternative A: Steuerung Stock-FW
NUS-Befehls-Bytes ermitteln (Sniff/Frida), dann Steuer-Skript über 6e400002.

## DFU-Rückweg (statische Analyse der Stock-App V1.2(6), 2026-12-27)
**App-Base 0x1C000:** Nur dort zeigen Vektoren auf echte Handler (33 `b .`-Treffer, bei
0x18000-0x1F000 sonst 0); Reset 0x1C5B4 ist dort ein normaler Startup.
Die alte `gpio_scan_dfu.zip` war auf 0x19000 gelinkt und wäre schon beim Start abgestürzt.

Funktion **0x212E8** (Aufruf aus dem Handler 0x21BF8) wechselt in den Bootloader:
1. `GPREGRET = 0xB1` über SVC 0x44 (Merker "DFU starten")
2. SoftDevice abschalten (SVC 0x11)
3. Vektortabelle auf Bootloader setzen (SVC 0x13), Adresse aus UICR `0x10001014`
4. Interrupts sperren/löschen, dann Stackpointer laden und zum Bootloader springen (0x1C580)

Das entspricht dem Legacy-DFU-Ablauf des Nordic SDK. Es ist ein direkter Sprung, KEIN Reset.
Eigene Firmware kann dieselben Schritte ausführen. **Noch nicht auf dem Gerät getestet.**
Offen: Bootloader-Verhalten bei Timeout; Taste für DFU; Bootloader-Binary liegt nicht vor.

**LED-Pins (gelöst):** Die alte Liste P0.0/1/3/4/5 war falsch. Echte Tabelle: 9 Kanäle auf
P0.29, 9, 10, 8, 12, 13, 18, 30, 31. Details und Bluetooth-Befehle: `BLUETOOTH_BEFEHLE_claude.md`.

### Rückweg-Test-Firmware (gebaut 2026-12-27, NICHT geflasht)
`custom_fw_claude/dfu_return_test/UNGETESTET_dfu_return_test.zip` (App 416 Bytes, Base 0x1C000).
Springt sofort in den DFU-Bootloader; keine GPIO-Zugriffe, keine Flash-Schreibzugriffe.
Bei ungültigen Bootloader-Daten oder Absturz: Merker 0xB1 setzen + Reset.
- Geprüft: Maschinencode simuliert (Gutfall + 6 Fehlerfälle), CRC unabhängig nachgerechnet.
- Nicht prüfbar ohne Gerät: echter Bootloader und SoftDevice (in der Simulation nur nachgestellt).
- Erwartung auf dem Gerät: blinkt dauerhaft blau, auch nach Neustart, bis das Original drauf ist.

### DURCHBRUCH 2026-12-27: Custom-FW-Kreislauf am Gerät bewiesen
- **Hardware-Rettung bestätigt (Firefly):** Power-Taste halten + aufs Ladepad legen → blaues
  Blinken = Bootloader/DFU. NUR mit Original-Firmware getestet; ob es mit eigener Firmware geht, ist OFFEN.
- **Flash-Kreislauf bewiesen:** UNGETESTET_dfu_return_test.zip via nRF Connect geflasht →
  Lampe blinkte danach VON SELBST wieder blau. Das zeigt: eigener Code läuft @0x1C000 und
  der DFU-Rücksprung (Original-Methode) funktioniert real.
- Bewiesen ist damit nur der eingebaute Rücksprung. Jede eigene Firmware MUSS ihn enthalten
  (inkl. Zeitlimit). Restore via RESTORE_Firefly_V1.2.6.zip.

### Korrektur 2026-12-27: LED-Scan und Taste
- led_scan war fehlerhaft: `pin_out(ch)` statt `pin_out(pin[ch])`, also P0.00-P0.08 als Ausgang statt
  der LED-Pins. Nur P0.08 (Kanal 3) stimmte. Ergebnis "nur mittlere LED" sagt nichts über die anderen
  Kanäle; mittlere LED = vermutlich Kanal 3. Außerdem kein Rückweg. Gesperrt.
- Taste: P0.07, Pull-up, gedrückt = LOW (Tabelle 0x20002220). NICHT P0.04 (vermutlich Ladeerkennung).
- P0.27: Stock setzt beim Start HIGH, beim Ausschalten LOW, vermutlich Versorgung LEDs/Sensoren.
- Nachfolger: custom_fw_claude/led_step (Taste schaltet weiter, 3 s halten oder 5 min = Update-Modus,
  LEDs 10 %). Logik am Mac getestet, noch nicht am Gerät.

### Rückweg-Test 2026-12-27 (nach led_scan)
- Nutzer meldet: Power halten + Ladepad -> blaues Blinken, vermutlich mit led_scan auf der Lampe
  (nicht ausdrücklich bestätigt). led_scan hat keinen eigenen Rücksprung, der Einstieg käme dann
  aus dem Bootloader. Rücksprung + Zeitlimit trotzdem weiter in jede eigene Firmware einbauen.

### Korrektur 2026-12-27: LED-Pegel waren vertauscht
- Tabellenfeld +0x14 ist der AUS-Pegel. AN: Kanal 0/7/8 bei LOW, Kanal 1-6 bei HIGH (0x1DAD8, 0x1DB48).
- led_step v1 (gesperrt) hatte dadurch die "ausgeschalteten" LEDs voll an. Beobachtung: nur kurzer
  heller Blitz beim Abnehmen vom Pad, evtl. Unterspannung/Schutzabschaltung (nicht belegt).
- Auch die Deutung von led_scan ist damit hinfällig.
- Taste P0.07 zusätzlich durch den Werkstest (0x23814: warten auf LOW, dann ausschalten) bestätigt.
- Im Werkstest gehen Kanal 0+7+8 gemeinsam an, vermutlich die drei Farben einer Status-LED.

### LED-Karte, am Gerät gesehen 2026-12-27 (led_step v2)
Nummern des Nutzers = Kanalnummern (Zählung begann offenbar bei Kanal 1, weil Kanal 0 dunkel blieb).
Zuordnung daraus abgeleitet, passt zu den Rollen im Stock-Code.

| Kanal | Pin | AN bei | Gesehen |
|---|---|---|---|
| 1 | P0.09 | HIGH | weiß, frontal |
| 2 | P0.10 | HIGH | rot hell, rechts |
| 3 | P0.08 | HIGH | rot hell, links |
| 4 | P0.12 | HIGH | roter Ring |
| 5 | P0.13 | HIGH | gelber Ring (Blinker) |
| 6 | P0.18 | HIGH | nichts |
| 7 | P0.30 | LOW | Status grün |
| 8 | P0.31 | LOW | Status rot/orange |
| 0 | P0.29 | LOW | Status blau (vom Nutzer bestätigt) |

Taste P0.07 und led_step v2 funktionieren am Gerät.

### Ziel und Ansatz 2026-12-27: Lampe an bei Apple-Watch-Training
- Stock schaltet beim Ausschalten sehr wahrscheinlich in System OFF (0x1DD70, dann SVC 0x3C bei 0x1DE18),
  geweckt über Taste P0.07 (SENSE low). Dann ist kein Bluetooth-Einschalten möglich.
- Idee ohne iOS-App (ungetestet): eigene FW mit SoftDevice, im Standby langsam sichtbar, mit dem iPhone
  gekoppelt, liest Mitteilungen per ANCS. Kurzbefehle-Automation "Apple Watch-Training" zeigt eine
  Mitteilung, die Lampe reagiert auf deren Text.
- Alternative: eigene iOS-App mit Kurzbefehle-Aktion, die per BLE schreibt (Xcode ist nicht installiert).

### watch_licht v1 (gebaut 2026-12-27, noch nicht am Gerät)
- SoftDevice = S132 v2.0 (App 0x1C000, RAM 0x20002080, SVC-Nummern passen), SDK 11.0.0 in nordic_sdk/.
- Koppelt per Just Works, liest iPhone-Mitteilungen (ANCS): "Firefly an" / "Firefly aus" schaltet Ring + Weiß (20 %).
- Kopplung in Flash-Seite 0x27000 (Codebereich der Stock-App). Original flashen löscht sie.
- Watchdog 4 s; Hänger, Absturz, Taste halten, 60 min -> Watchdog-Reset -> Bootloader. Dieser Weg ist am Gerät noch unbewiesen,
  der Bootloader-Sprung selbst ist bewiesen. SDK-Beispiel nicht nutzen: CONFIG_GPIO_AS_PINRESET schreibt UICR.
- Logik am Mac mit nachgespieltem iPhone getestet (host_test.c).

### watch_licht v2 (gebaut 2026-12-27, noch nicht am Gerät) – ersetzt v1
- Neu: verpasste Befehle werden nach dem Neuverbinden nachgeholt (Zeitstempel), verlorene Antworten bis zu 3x angefragt,
  nur ganze Wörter "an"/"aus", Fremde können nicht koppeln (nur ohne Kopplung oder 60 s nach Tastendruck),
  unverschlüsselte Verbindungen fliegen nach 60 s raus, Akkuschutz, sparsamere Verbindung.
- Zeitlimit 60 min; nach dem ersten kurzen Tastendruck 12 h.
- Akkumessung aus dem Original: AIN4 (P0.28), Gain 1/2, 0,6 V intern, 10 Bit. Ohne Lader: 874 = 100 %, 853 = 98 %, 725 = 1 %.
  Am Lader: 896 = 100 %, 746 = 1 %. P0.04 LOW = wird geladen (aus dem Code gelesen, nicht am Gerät geprüft).
- Tests: host_test.c (Logik) und emu_claude.py (führt die echte .bin aus). 14 absichtlich eingebaute Fehler wurden alle gefunden.
- Nicht testbar am Mac: echter Funk, iOS-Verhalten, echte Helligkeit, Akkulaufzeit.

## Firmware 3 + Mac-App (2026-12-27)
- **watch_licht v2 auf der Lampe bestaetigt**: Mitteilung "Firefly an" schaltet das Licht. Nutzer findet den Weg ueber Mitteilungen aber unpraktisch.
- **Helligkeitsgrenze im Original** (Funktion 0x2302C): max % = min(100, Budget / gesetzte Bits im 24-Bit-Muster). Budget 960, wenn helles Rot dabei ist, sonst 2400. Dauerlicht mit hellem Rot also max. 40 %.
- **S132 v2.0 kann nur eine Verbindung als Lampe.** Deshalb Einstell-Modus mit eigener Adresse (addr[0] ^ 0x20), Uhr-Versuch mit addr[0] ^ 0x10.
- `custom_fw_claude/firefly_v3/`: 5 Modi, 6 Effekte, Einstell-Modus, Protokoll, Versuch "Uhr als Ausloeser" (CSC 0x1816). Zip SHA-256 c5087a64792ee090a18125c61a55e965759331e0e83e26e7245c531185af7766. Zeitlimit: 60 min ohne Tastendruck, sonst 30 Tage nach dem letzten.
- Flash-Seite 0x27000: 2 x 36 Byte Kopplung (Platz 0 wie v2), dann Magic 0x46464331, 68 Byte Einstellungen, Summe.
- Bluetooth-Dienst 854F0001-0084-467D-8F10-CCD6211ED290: 0002 Befehl, 0003 Status, 0004 Einstellungen, 0005 Protokoll. Befehle stehen in `mac_cmd()`.
- Tests: `test_alles.sh` (Simulator mit echter .bin), `fuzz_claude.c` (2,4 Mio. Runden, keine Speicherfehler), 10 absichtliche Fehler alle gefunden.
- `mac_app_claude/`: Firefly.app, gebaut mit `app_bauen.sh` ohne Xcode (@State geht dort nicht). `--test` spricht mit der Firmware im Simulator: alles OK.
- **Noch offen, nur am Geraet pruefbar:** v3 auf der Lampe, echte Bluetooth-Verbindung Mac-Lampe, rote/gelbe LEDs ueber PWM0, ob eine Apple Watch den Sensor annimmt und nur im Training abonniert.

## Firmware 4 + App 1.1 (2026-12-27)
- **Vom Nutzer bestaetigt: Mac-App verbindet sich und steuert die Lampe mit Firmware 3** (echtes Bluetooth).
- **Korrektur LED-Karte:** Es gibt zwei getrennte Ringe (rot P0.12, gelb P0.13). Rot links und rechts sitzen innerhalb der Ringe. Welcher Ring aussen liegt, ist nicht bekannt.
- Firmware 4 (`custom_fw_claude/firefly_v4/`): 5 unabhaengige LEDs. Gelb laeuft ueber TIMER1 + PPI 0/1 + GPIOTE 0, der Rest ueber PWM0. Beide Ringe zusammen nie heller als einer allein (je max. 50 %, mit hellem Rot im Mittel 20 %).
- Einstellungen Format 2: Modus = 5 Helligkeiten, 5 Effekte, Tempo, 0. Format 1 (Firmware 3) wird beim Start umgerechnet. Zip SHA-256 aa8b8bd3a62ff1098b564cbfe7ecb466d12022c5f3c2e988356691ef89a187f2.
- App 1.1 = `mac_app_claude/Firefly_4.app`, braucht Firmware 4 und erkennt Firmware 3 (`--test-alt`). `Firefly.app` gehoert zu Firmware 3.
- Offen: Firmware 4 auf der Lampe, Uhr als Ausloeser mit echter Apple Watch.

## Firmware 5 + App 1.2 (2026-12-27)
- **Vom Nutzer bestaetigt: Apple Watch schaltet das Licht beim Rad-Training ein** (Lampe als Trittfrequenz-Sensor).
- **Bremslicht:** Die Stock-Firmware liest keinen Bewegungssensor. Kein TWI-Zugriff ausser dem uebrig gebliebenen Interrupt-Handler, kein Schreiben auf TWI-ADDRESS. Das Bremssignal kommt per Funk von der Lumos-Fernbedienung (0x1E440 und 0x23B24): Zeichen 1 = L/R/E/O (Blinker), Zeichen 2 = K (bremsen) / N (normal). Bremsen = Kanal 2, 3, 4 mit 100 %, Ende spaetestens nach 2 s (0x1CDC0). App-Text: "Nur Lumos Remote unterstuetzt Bremslichter". Ob ein ungenutzter Sensor verbaut ist, ist nicht bekannt. Der Funk der Fernbedienung ist ein eigenes Protokoll ueber Timeslots (SVC 0x4F/0x50, RADIO-Interrupt 0x1EEE8), kein BLE.
- **P0.27:** Stock schaltet es nur direkt vor System OFF ab (0x1DD88); der Chip laeuft dabei weiter.
- Firmware 5 (`custom_fw_claude/firefly_v5/`, Zip SHA-256 5a4ae0811fc79279b025c955a5c535af3c2eef4cb597baf16f6568a4c40832e9): Zeiten (Tage in flags Bit 1-7, from/to in Viertelstunden, Format bleibt 2). Ausserhalb: kein Funk, keine LED, P0.27 aus. Uhrzeit per Befehl 0x31 vom Mac, nur im RAM. Nach 3 min ohne Verbindung funkt sie alle 546 statt 211 ms. Zeitlimit 30 Tage zaehlt jetzt ab der letzten Benutzung (vorher Tastendruck).
- Status-Merkmal 20 Byte: Byte 14 Uhr gestellt, Byte 16-19 Schritte seit Effektstart. Die App rechnet damit das Bild im Takt der Lampe (Simulator: hoechstens 16 ms Abweichung).
- App 1.2 = `mac_app_claude/Firefly_5.app`, braucht Firmware 5.
- Offen: Firmware 5 auf der Lampe, echter Stromverbrauch (nicht gemessen), Gleichlauf am echten Bluetooth, Bremslicht.

## Firmware 6 + App 1.3 (2026-12-27): Zeitplan aus dem Kalender
- **Beschleunigungssensor:** Laut Produktangaben im Netz steckt er in der Lumos-Fernbedienung, nicht in der Firefly. Passt zum Code (kein Sensorzugriff). Die Platine selbst wurde nicht angesehen. Der Nutzer hat keine Fernbedienung.
- Firmware 6 (`custom_fw_claude/firefly_v6/`, Zip SHA-256 987c74f2adf33a775c5e616c5ce815d429fd106f938e34454b75dd2b165056f1, CRC 0xABCA). Einstellungs-Format unveraendert (2), ersetzt Firmware 5 vollstaendig.
- Befehl 0x31: Ortszeit jetzt in Sekunden seit Mo 1.1.2024 (vorher Sekunde der Woche).
- Befehl 0x32 [Nummer, bis zu 4 x (von, bis) LE16 in Minuten], 0x33 [Anzahl, Anfang LE32, Laenge LE16 in Minuten, CRC16]. Laenge 0 = Plan loeschen. Hoechstens 128 Zeiten, 45 Tage, nur im RAM.
- Plan gilt vor den Wochenzeiten. Abgelaufen, geloescht oder nach Neustart: Wochenzeiten bzw. immer zuhoeren. Status Byte 15 = Resttage.
- App 1.3 = `mac_app_claude/Firefly_6.app`, liest die Kalender-App (EventKit, nur lesen), schickt bei jedem Verbinden 6 Wochen. Regel in `Kalender.swift`: vor der ersten Stunde bis 15 min danach, 15 min vor Ende der letzten Stunde bis danach.
- Geprueft: Simulator, 4 x 600.000 Zufallsrunden, 32 absichtliche Fehler gefunden, App gegen Simulator mit erfundenem Kalender. **Offen:** auf der echten Lampe, Zugriff auf den echten Kalender.
- Bremslicht ohne Fernbedienung: Bluetooth-Geschwindigkeitssensor am Rad (Idee, nichts gebaut).

## App 1.4 (2026-12-27): ruhige Akku-Anzeige
- Nutzer: Akku-Anzeige springt hin und her. Ursache im Code: Die Lampe misst alle 10 s ein einziges Mal, auch waehrend LEDs leuchten (Spannung sinkt), und die Lade-Kurve des Originals passt oben nicht zur normalen Kurve (Messwert 870: 82 % am Lader, 99 % ohne). An der echten Lampe nicht nachgemessen.
- App 1.4 = `mac_app_claude/Firefly_6.1.app`, laeuft mit Firmware 6, kein neues Flashen. `BatteryGauge` in `Modell.swift`: nur Messungen ohne Licht, Median der letzten Minute, am Lader 22 abziehen, 5-%-Schritte. Bei Licht bleibt der Wert stehen.
- App nur ueber Finder/`open` starten. Direkt aus der Konsole bricht sie ab (134, vermutlich fehlende Bluetooth-Erlaubnis der Konsole).

### Taste (Firmware 6)
- Kurz: an (Modus 1) -> naechster Modus -> ... -> aus. Im Einstell-Modus: beendet ihn. Danach 10 min zuhoeren, 60 s lang darf sich ein neues Geraet koppeln.
- 1,5 bis 5 s halten, loslassen bei Blau: Einstell-Modus. Ab 5 s (alle Farben): Update-Modus.
- Beim Start gehalten (z. B. auf das Ladepad legen): Bootloader.

### Bremslicht ueber die Apple Watch (Idee)
- Die Trainings-App der Uhr gibt keine Bewegungsdaten an Sensoren weiter. Noetig waere eine eigene Watch-App (Xcode, nicht installiert), die Bewegung misst und die Lampe per Bluetooth steuert. Nichts gebaut.

## Firmware 7 + App 1.5 (2026-12-27): 11 Muster, Tempo und Versatz je LED
- Firmware 7 (`custom_fw_claude/firefly_v7/`, Zip SHA-256 c8e764d945d91c9f16cf3b676628d29e3b90fa6ebb268344b9d25f58014d7e74, CRC 0x5533). App 1.5 = `mac_app_claude/Firefly_7.app`, braucht Firmware 7.
- Einstellungs-Format 3 (83 Bytes): je Modus 15 Bytes = 5 Helligkeiten, 5 x (Muster Bit 0-3, Versatz in 1/16 Durchlauf Bit 4-7), 5 Tempi in 1/16 s. Format 1 und 2 (Firmware 3 bis 6) werden beim Start uebernommen, "blinken versetzt" wird blinken mit Versatz 8/16. Vorschau-Befehl 0x03 hat jetzt 16 Bytes.
- Muster: 0 dauernd, 1 blinken, 2 hell/schwach (10 zu 1), 3 Blitz, 4 Doppelblitz, 5 pulsieren, 6 Dreifachblitz, 7/8 Dauerlicht 20 % + Blitz/Doppelblitz, 9 atmen, 10 ausklingen. Schnellstes Tempo je Muster so begrenzt, dass keine LED oefter als 3,2 mal pro Sekunde blitzt.
- Helligkeitsgrenze rechnet jetzt mit 1/10 genauem Leuchtanteil, der Durchschnitt bleibt unter der Original-Grenze.
- **Studien:** Rea & Bullough 2016 (Warnleuchten, Labor, 1 Hz, 50 %): nie ganz aus (mindestens 10 %) und zwei Lichter -> Abstandsaenderung schneller erkannt als bei ganz an/ganz aus. Bishop u. a. 2023 (Fahrrad-Ruecklicht, Film): blinkend -> Abstand besser geschaetzt, Entdecken nicht schneller als Dauerlicht. Madsen u. a. 2013 (Odense, 3845 Radfahrer): Dauer-Tagfahrlicht -> 19 % weniger Unfaelle, selbst gemeldet. Ein direkter Vergleich vieler Muster am Fahrrad wurde nicht gefunden.
- § 67 StVZO Abs. 3 und 4: blinkende Scheinwerfer und Schlussleuchten sind unzulaessig.
- Geprueft: Simulator (8580 Schritte je LED gegen eigene Rechnung), 4 x 600.000 Zufallsrunden, absichtliche Fehler, App gegen Simulator. Offen: auf der echten Lampe.
- Nutzer will keine eigene Watch-App fuers Bremslicht.

## Firmware 8 + App 1.6 (2026-12-27): Akku-Anzeige, Warnung, Vorhersage, Modi sortieren
- Firmware 8 (`custom_fw_claude/firefly_v8/`, Zip SHA-256 856ce3a0b5a50639d766a61283be86f81d4b071167d155969d28fc649a41c2cf, CRC 0xF42A). App 1.6 = `mac_app_claude/Firefly_8.app`, braucht Firmware 8.
- Taste dreimal schnell (hoechstens 0,44 s zwischen zwei Druecken): alle 5 LEDs blinken mit 5 %, einmal je 10 % (gerundet, mindestens einmal), Pause nach 5. Danach geht das Licht weiter wie vorher. Ein Druck bricht ab. Einmal lang = Akkustand unbekannt.
- Warnung, nur gelber Ring mit 10 %: 3 x beim Einschalten bei hoechstens 20 %, 5 x etwa 1,5 s nach dem Ausschalten bei hoechstens 20 % oder wenn fuer morgen keine 10 % Reserve bleiben. Nicht am Lader.
- Akkustand kommt jetzt fertig aus der Lampe: nur Messungen ohne Licht (nach 12 s, Mitte der letzten 5), bei Licht wird mit dem gelernten Verbrauch weitergerechnet. Am Lader 22 abgezogen.
- Verbrauch: Last = Summe der LED-Prozente mal Stunden (%h). Startwert 0,15 % Akku je %h aus den Herstellerangaben, danach gelernt aus Akku vorher/nachher (abzueglich 1 % je Tag Ruhe).
- Gewohnheit: die letzten 10 Tage mit Licht (ab 3 min) liegen im Flash hinter den Einstellungen (Speicher jetzt 256 Bytes, eigene Pruefsumme), hoechstens einmal am Tag geschrieben. Vorhersage = Schnitt der letzten 3 Wochen, Mo-Fr und Wochenende getrennt. Braucht die Uhrzeit von der App; nach leerem Akku einmal verbinden.
- Befehl 0x35 1: Merkmal 0005 zeigt "USE1" + Verbrauch, 0x35 0: wieder Protokoll. Einstellungs-Format bleibt 3, Modi aus Firmware 3 bis 7 bleiben erhalten.
- App: Modi mit der Maus ziehen (Startmodus wandert mit), Seite "Akku" mit Vorhersage und Verlauf.
- Geprueft: Simulator, 40-Tage-Rechnung mit 7 nachgebauten Akkus (Vorhersage im Schnitt hoechstens 2 % daneben), Zufallsdaten, absichtliche Fehler, echte Maus-Ereignisse. Offen: auf der echten Lampe, vor allem wie stark ihre Spannung unter Licht sinkt und der wahre Verbrauch.

## Firmware 9 + App 1.7 (2026-12-27): Ganz aus
- Firmware 9 (`custom_fw_claude/firefly_v9/`, Zip SHA-256 8c7a96b456cee2944d0fa8e81471d1d7ea7a1854c90033f83f26bf0ddb68c871, CRC 0x4801). App 1.7 = `mac_app_claude/Firefly_9.app`, geht mit Firmware 8 und 9 (Ausschalten nur mit 9).
- Ganz aus: Taste fuenfmal schnell (roter Ring geht 1 s langsam aus) oder Befehl 0x36 / Knopf "Ganz ausschalten" auf der Seite "Lampe". Kein Funk, keine LED, P0.27 aus.
- Bewusst kein System OFF wie im Original: Die innere Uhr laeuft weiter (Uhrzeit, Kalender und Verlauf bleiben), Watchdog und Rueckweg bleiben aktiv. Der Unterschied im Verbrauch ist nach Datenblatt nur wenige Mikroampere, nicht gemessen.
- Wecken: ein Druck (Licht an), 2 s halten (Einstell-Modus) oder aufs Ladepad legen (Ladepin muss 2 s HIGH, dann 2 s LOW sein). Ob der Ladepin bei abgeschalteter Versorgung stimmt, ist am Geraet nicht geprueft.
- Zeitlimit: ganz aus 90 Tage, sonst weiter 30 Tage nach der letzten Benutzung. Dann Update-Modus.
- Dreimal druecken zeigt den Akku auch im Ganz-aus. Ruheverbrauch (1 % am Tag) wird nur noch abgezogen, solange die Lampe wach ist.
- Beim Beenden des Einstell-Modus nimmt die Lampe keine Befehle mehr an (fand der Zufallstest).
- Offen: auf der echten Lampe.

## Firmware 10 und App 1.8 (`firefly_v10/`, `Firefly_10.app`)
- Schnelle Drücke (höchstens 0,34 s Pause dazwischen): 2 = Akkustand, 3 = Einstell-Modus für die App, 4 = nichts, 5 = ganz aus. Langsame Drücke schalten die Modi weiter. Halten bleibt: 2 s Einstell-Modus, 5 s Bootloader.
- Der erste Druck wirkt sofort und wird ab dem zweiten zurückgenommen. Bei 3 wartet die Lampe 0,34 s, ob noch ein Druck kommt.
- Akku-Verlauf: 168 Stundenwerte im RAM (7 Tage), Bit 7 = am Lader. Nach Flashen oder Neustart leer. In der Ruhe und bei "ganz aus" misst die Lampe dafür einmal pro Stunde etwa 1 s, ohne Funk und ohne Licht.
- Befehl 0x35 2 und 3 legt die beiden Hälften auf Merkmal 0005 ("BAT1", Hälfte, Anzahl, Alter in min, jetzt, Lader, 3 frei, 84 Werte, neuester zuerst).
- Behoben: Direkt nach dem Licht zählten Messungen von vor der Fahrt mit, die Akkuanzeige sprang deshalb kurz nach oben (seit Firmware 8 oder früher).
- Im Simulator geprüft. Nutzer meldet: läuft auf der Lampe (Einzelheiten nicht abgefragt). Offen: ob der Lade-Pin nach dem stündlichen Einschalten in echt sofort stimmt, und der echte Stromverbrauch der Messung.

## Firmware 11 und App 1.9 (`firefly_v11/`, `Firefly_1.9.app`)
- Auflegen: einmal der Akkustand (alle LEDs, 1 x je 10 %), höchstens einmal pro Stunde. Danach Status-LED: rot unter 30 %, gelb unter 80 %, grün, ab 95 % dauernd grün. Geht auch in der Ruhezeit. Bei "ganz aus" auf dem Pad bleibt sie dunkel.
- Lade-Durchsage ohne Kopplung: nicht verbindbare Werbung (ADV_SCAN_IND) mit Dienst 180F, Herstellerdaten `FF FF "FFLY" Prozent 01`, Name in der Scan-Antwort "Firefly 50 %". FFFF ist die Test-Nummer, keine eigene Firmen-Kennung.
- Während der Durchsage gibt es keine normale Werbung: Uhr und iPhone finden die Lampe dann nicht. Licht, laufendes Training, Einstell-Modus und 2 min nach einem Tastendruck gehen vor.
- Falscher Ladepin bei abgeschalteter Versorgung: weckt höchstens einmal pro Stunde.
- App: fünf Sprachen (Texte.swift, Prüfung `--test-sprachen`), Ladebalken, Durchsage lesen (`--test-durchsage`).
- Nicht im Batterien-Widget vom iPhone: Dafür müsste die Lampe verbunden sein und den Akkudienst 180F als echten Dienst anbieten. Nicht gebaut, nicht geprüft.
- Nur im Simulator geprüft. Offen: alles auf der echten Lampe, vor allem Ladepin, Farben und ob die Lampe eine eigene Lade-LED hat.

## Firmware 12 und App 1.11 (`firefly_v12/`, `Firefly_1.11.app`)
- Zip SHA-256 943bf35f8d4f326cb4db5621ef9da8d2830ee1fc73b34d71c7469e96dc7b6bb7, CRC 0xFB8E, 14916 Bytes.
- Akkudienst 180F (2A19 lesen + melden, offen) und Geräteinfos 180A (Modell, Firmware) hinter den alten Diensten. Lassen sie sich nicht anlegen, läuft alles andere ohne sie weiter.
- Auslöser Uhr: Die Lampe wechselt nur auf dem Ladepad in die iPhone-Rolle (eigene Adresse, eigener Kopplungsplatz). Licht, Training, Einstell-Modus, Ganz-aus und 2 min nach der Taste gehen vor. Mitteilungen werden dann nicht gelesen. Auslöser iPhone: Akku dauernd lesbar.
- Die Lade-Durchsage ist jetzt verbindbar: Werbung mit 180F und ANCS-Suche, Name und Herstellerdaten in der Scan-Antwort. Ist das iPhone verbunden, gibt es keine Durchsage.
- Eine gültige Kopplung lässt sich nur nach einem Tastendruck ersetzen (auf dem Pad 2 bis 6 min danach). Das Abo des iPhones wird im RAM gemerkt und beim Wiederverbinden eingesetzt.
- Bei der unabhängigen Prüfung gefunden und behoben: alte Mitteilung aus der Ruhezeit konnte später Licht einschalten; Kopplung war ohne Taste ersetzbar; kurz abgenommen und wieder aufgelegt sperrte die Anzeige bis zu 1 h (jetzt Sperre nur unter 4 s, 10 min).
- Vorbild: Die PineTime (InfiniTime, kein HID) erschien mit Akkudienst und ANCS-Kopplung im Batterien-Widget (Apple Developer Forums, Thread 799176, ein Erfahrungsbericht). Apple garantiert das nirgends, soweit gefunden.
- Bekannt: Nach ganz leerem Akku ohne Tastendruck geht die Lampe nach 60 min in den Update-Modus (Sicherheitsregel seit früher).
- **Auf der echten Lampe bestätigt (2026-12-27):** Ladepin wird erkannt, Mac-App verbindet sich, iPhone koppelt und zeigt den Akkustand.
- Stolperstein beim ersten Versuch: Die alte iPhone-Kopplung war noch in der Lampe, ohne Tastendruck kam "Fremdes Gerät abgelehnt". Lösung: 2-mal drücken, 2 min auf dem Pad warten, dann koppeln. Das iPhone zeigt in den Einstellungen nur "Firefly" ohne Prozent.
- Offen: ob sich das iPhone auf dem Pad jedes Mal von selbst verbindet, die Farben der kleinen LED, Training mit Firmware 12.

## Firmware 13 und App 1.12 (`firefly_v13/`, `Firefly_1.12.app`): Knopf "iPhone koppeln"
- Zip SHA-256 aac4843bf19712878c975b7c85f0b626380c51d42936817becc73a59f8900b7b, CRC 0x129A, 15132 Bytes.
- Befehl 0x37 (1 Byte): Die Lampe verlässt den Einstell-Modus und nimmt 3 min lang ein neues iPhone an, mit und ohne Ladepad, auch in der Ruhezeit. Kleine LED blinkt violett, grün heißt gekoppelt. Danach 20 s Zeit zum Akku-Lesen, dann wieder Uhr (auf dem Pad bleibt das iPhone verbunden).
- `may_pair()` ist die einzige Regel, wer koppeln darf. Nach dem Knopf gilt das Zeitfenster der Taste nicht mehr. Die Taste bricht ab. Wer kurz vor Schluss verbunden hat, darf zu Ende koppeln (höchstens 245 s).
- Durch Tests und die unabhängige Prüfung gefunden und behoben: altes Tasten-Fenster blieb nach dem Knopf offen; ein schon bekanntes iPhone galt als "neu gekoppelt" und schloss das Fenster; grün schon vor dem Speichern der Kopplung; Trennung mitten im Koppeln bei 180 s.
- Bekannt: Ist ein altes gekoppeltes iPhone in der Nähe verbunden, belegt es den einzigen Platz. Dort Bluetooth ausschalten.
- Nur im Simulator geprüft, noch nicht auf der Lampe.

## Firmware 14 und App 1.13 (`firefly_v14/`, `Firefly_1.13.app`): Akku-Reserve und Fahrten-Liste
- Zip SHA-256 6bfda4143bf6d916d074d7793a21171fdcc32a6c1a5b60853e94e8c1bc62bfc3, CRC 0xE4B4, 16292 Bytes. Enthält alles aus Firmware 13 (die wurde nie geflasht).
- **Akku-Reserve** (`dim_aim`, `dim_tick`): alle 10 s Median der letzten 5 Messwerte unter Licht. Ab 30 % wird mit gelerntem Verbrauch und mittlerer Helligkeit des Musters gerechnet, wie lange es bis zur Abschaltung (Messwert 730, etwa 5 %) reicht. Unter 1 h wird gedimmt, höchstens auf 30 % der Einstellung, 1 Punkt alle 2 s. Zweimal hintereinander höchstens 730 (und der Median bestätigt es): 4 Punkte je Sekunde. Abgeschaltet wird erst, wenn auf 30 % gedimmt ist.
- Während der Fahrt wird es nur wieder heller, wenn der Akku doch über 60 % hat. Neu gerechnet wird beim Einschalten, beim Moduswechsel und beim Laden. Vorschau und Akku-Anzeige sind nie gedimmt.
- Akku-Modell (`reserve_claude.c`, 25 Fälle): Ab dem ersten Dimmen hält das Licht etwa doppelt so lange wie ohne Reserve oder länger (kleinster Faktor 1,97). Mit einer Akku-Kurve, die am Ende steil abfällt, waren es in der unabhängigen Prüfung im Mittel 25 statt 12 min. Das ist gerechnet, nicht an der Lampe gemessen.
- **Fahrten** (`ride_t`, 8 Bytes, 66 Stück): hinter dem bisherigen Speicher auf Seite 0x27000, eigene Prüfsumme. Die ersten 256 Bytes sind unverändert, Einstellungen und Kopplungen überleben das Update und den Weg zurück zu Firmware 12.
- Lesen: Befehl 0x35 mit 4 bis 9, dann Merkmal 0005: "RID1", Seite, 66, 11, 0, 11 Fahrten (Tag seit 1.1.2024, Minute und Marken, Minuten mit Licht, Last in 0,1 %h). Marken: 0x800 Uhr, 0x1000 gedimmt, 0x2000 noch ohne Uhrzeit.
- Pausen bis 5 min gehören zur selben Fahrt, unter 3 min Licht zählt nicht, Licht vom Mac auch nicht. Ohne Uhrzeit wird beim nächsten Verbinden nachgetragen, nach einem Neustart bleibt die Zeit unbekannt.
- Protokoll-Eintrag 23: "Akku knapp, Licht wird dunkler".
- Bei der unabhängigen Prüfung gefunden und behoben: zwei falsche Messwerte dimmten bei gutem Akku für die ganze Fahrt; ständiges Aus und An verhinderte das Abschalten bei leerem Akku; eine helle Vorschau vom Mac dimmte das Licht dahinter.
- Bekannt: Wird die Taste gleich nach einer Fahrt 5 s gehalten (Update-Modus), fehlt diese Fahrt in der Liste. Absichtlich so, der Rückweg soll einfach bleiben.
- 28 absichtlich eingebaute Fehler werden von den Tests alle gefunden. Über 30 % Akku verhält sich 14 im Zufalls-Vergleich genau wie 13.
- **Läuft auf der echten Lampe** (Nutzer meldet am 2026-12-27: "hat geklappt"). Offen: Akku-Reserve (Akku war noch voll), Knopf "iPhone koppeln" nicht einzeln abgefragt, Standby-Verbrauch.

## Version 1.15 (`firefly_v15/`, `Firefly_1.15.app`): Signale, Verbrauch pro Modus, Akku-Signal bei Licht
- Firmware und Mac-App tragen ab jetzt dieselbe Nummer. Zip SHA-256 29a24958bbaa0433923327dbad00f9d2f2d3de02289655f0be39509d41fb671e, CRC 0xF31F, 21648 Bytes.
- **Signale:** hört auf Bluetooth-Werbung der Firma 0x0F04 (Art, CC, vier Bytes Gruppennummer, Gruppe, Gerät, Wert; Wert = Blinker x 16 + Bremse). Ab Werk aus, sendet selbst nichts davon. Der alte Lumos-Funk (kein Bluetooth) wird nicht unterstützt.
- Grenzen: links und rechts enden nach 45 s, Warnblinker nach 10 min, höchstens 3 neue Blitze pro Sekunde je LED-Gruppe, Blinker geht vor Bremse, nur bei eingeschaltetem Licht.
- **Akku-Signal bei Licht:** Name "Firefly 50 %" und Herstellerdaten wie beim Laden, letztes Byte 2 (am Lader 3). Neben einer Verbindung als eigene Werbung etwa jede Sekunde.
- **Verbrauch:** 66 Einträge, welcher Modus wann wie lange an war, dazu die Summe je Modus. Die App rechnet daraus Prozent pro Stunde.
- **App:** Seiten "Verbrauch" und "Signale", Licht-Zeiten im Akku-Verlauf, Debug-Modus mit roher Akku-Spannung. Behoben: Die Kurve stieg ohne Laden an; das Fenster stockte einmal pro Sekunde.
- **Auf der echten Lampe bestätigt (2026-12-28):** Licht, 5 s halten, Rad-Training auf der Uhr, Mac-App, Koppeln mit dem ESP32, Bremse, Blinker.
- Stolperstein: Nach jedem Neubau fragt macOS neu nach Bluetooth. Solange das unbeantwortet ist, zeigt die App nur "Suche die Lampe".
- Nachtrag 2026-12-28: Akku-Signal während des Trainings bestätigt (nRF Connect zeigt Prozent). Das iPhone zeigt den Akku erst nach dem Training, die Uhr belegt die einzige Verbindung.
- Offen: echte Lumos-Fernbedienung, Verbrauch beim Zuhören, Standby-Verbrauch, Akku-Reserve.

## Version 1.16 (`firefly_v16/`, `Firefly_1.16.app`): Name, mehrere Lampen, Modi teilen
- Zip SHA-256 309923b405a543dee634ddae8a21184453b01d9c3b4ab6d46bbfd621c1703348, CRC 0x21BF, 22708 Bytes, Statusbyte 16.
- **Name:** Befehl 0x3B, höchstens 12 Bytes UTF-8, ohne Bytes wieder "Firefly". Gespeichert ab Versatz 1420 (Seite jetzt 1440 Bytes, davor alles wie in 1.15). Gesperrt sind "ffpvt", "dfu", "lumos" und "lmm", damit die Lumos-App die Lampe nicht für eine im Update-Modus hält. Klappt ein Name im Funk nicht, heißt sie so lange "Firefly".
- **Ansicht 18:** Name. **Ansicht 19:** Messwerte (Mittelwert, vier Einzelmessungen, Ruhewert, letzte Ruhe-Messungen, Alter).
- **Spannung:** Pin = Messwert x 1,2 V / 1024, Akku = Pin x 4. Der Faktor 4 ist hergeleitet (896 am vollen Akku auf dem Lader = 4,20 V), nicht nachgemessen.
- **App:** Auswahl bei mehreren Lampen, Einstellungen je Lampe getrennt, Modi als Datei (JSON), Hinweis bei offener Bluetooth-Frage von macOS.
- Ohne Namen verhält sich 1.16 im Zufalls-Vergleich Schritt für Schritt wie 1.15. 36 absichtlich eingebaute Fehler werden von den Tests alle gefunden.
- **Läuft auf der echten Lampe** (Nutzer meldet am 2026-12-28). Die neuen Funktionen sind dort nicht einzeln abgefragt. Offen: zwei echte Lampen, Standby-Verbrauch, Akku-Reserve.
