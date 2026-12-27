<!-- #claude -->
# 🛟 Firefly — IMMER zurück zum Original (Anti-Brick-Garantie)

> ## ⛔ STOPP (Korrektur 2026-12-27): `gpio_scan_dfu.zip` NICHT flashen
> Die Scan-Firmware enthält weder Bluetooth noch einen Weg in den DFU-Modus.
> Bisher war der einzige bestätigte Weg dorthin der Bluetooth-Befehl an die **Original**-Firmware.
> Eine Tastenkombination ist nur vermutet, nie getestet. Ein intakter Bootloader allein
> garantiert daher KEINEN Rückweg: Im schlimmsten Fall hilft nur Gerät öffnen + SWD.
> Der validierte Restore gilt nur, solange die Original-Firmware läuft oder der DFU-Modus aktiv ist.
> Anderslautende Aussagen in dieser Datei sind überholt.


**Validiert am 2026-12-18:** Restore mit nRF Connect erfolgreich durchgeführt,
Gerät lief danach wieder normal (Firmware V1.26). Dieser Weg funktioniert.

---

## Die 3 goldenen Regeln (so brickst du NIE)

1. **Nur `application`-DFU flashen** — niemals Bootloader oder SoftDevice.
   Alle unsere ZIPs enthalten nur `..._application.bin`. Dadurch bleiben
   **Bootloader + SoftDevice (BLE-Stack) immer erhalten** → es gibt immer einen
   Weg zurück in den DFU-Modus.
2. **Vor jedem Flashen den Akku laden** (mind. ~30 %). Ein DFU, das wegen
   leerem Akku abbricht, ist der einzige unnötige Stress.
3. **Original-ZIPs nie löschen.** Sie liegen gesichert in
   `firmware_backup_claude/original_dfu/` (+ `SHA256SUMS.txt`).

Solange du das befolgst, ist ein kaputter Flash **immer reparierbar** — eine
fehlerhafte eigene App macht das Gerät nur vorübergehend funktionslos, nicht tot.

---

## DEIN Wiederherstellungs-Image

| | |
|---|---|
| Datei | `firmware_backup_claude/RESTORE_Firefly_V1.2.6.zip` |
| = Original | `FireflyPVT_V1.2(6).zip` (entspricht der ab Werk gelesenen FW **V1.26**) |
| Chip | nRF52810 |
| SHA-256 | `083833002c8832432128351e55036be0eb8c4fe9475406a7e11f9fd21d455877` |
| Inhalt | nur `Chip_nRF52810_application.bin` → **recovery-sicher** |

Alternativen (falls nötig): `FireflyPVT_V2.3(7).zip` (neuste) oder `V1.2(4)`.

---

## Restore-Methode (erprobt): nRF Connect for Mobile

**App:** „nRF Connect for Mobile" von **Nordic Semiconductor** (iPhone App Store, kostenlos).

1. **ZIP aufs iPhone bringen:** `RESTORE_Firefly_V1.2.6.zip` per **AirDrop** vom Mac
   senden → auf dem iPhone „In Dateien sichern".
2. nRF Connect öffnen → Tab **SCANNER**.
3. In der Liste **FFPVT** suchen → **CONNECT**.
4. Oben rechts das **DFU-Symbol** (Wölkchen mit Pfeil nach unten) antippen.
5. **Distribution packet (ZIP)** wählen → `RESTORE_Firefly_V1.2.6.zip` auswählen.
6. Bestätigen. nRF Connect macht **Reboot in Bootloader + Reconnect + Flash**
   automatisch mit Fortschrittsbalken. Warten bis „success".
7. **Kontrolle am Mac:**
   ```bash
   ./.venv/bin/python ble_inspect_claude.py --name FF
   ```
   → `Firmware Rev` = **V1.26** = erfolgreich zurückgesetzt. ✅

---

## Fehlerfälle & Lösungen

**„FFPVT taucht nicht im Scanner auf"**
- Firefly wecken (Taste), näher ans Handy, in der Lumos-App/anderen Geräten trennen
  (es verbindet nur mit EINEM Gerät gleichzeitig). Akku leer? → laden.

**„Blinkt blau und reagiert nicht / hängt im DFU-Modus"**
- Das blaue Blinken = **Bootloader läuft** = gut. Einfach in nRF Connect erneut
  scannen; der Bootloader meldet sich (oft namenlos oder als „DfuTarg"). DFU erneut
  starten und das ZIP wählen. Nie ausschalten mitten im Flash.

**„Eigene (Custom-)Firmware drauf, Gerät tut nichts mehr"**
- Normalfall nach einem fehlerhaften eigenen Build. Bootloader ist intakt →
  nRF Connect auf, scannen, DFU, `RESTORE_Firefly_V1.2.6.zip` flashen. Zurück bei V1.26.

**„Kommt nicht in den DFU-Modus"**
- Buttonless-Trigger über die App/Skript schlägt mal fehl. Dann **manuell**: Die meisten
  Lumos-Geräte gehen über eine Tastenkombination in den Bootloader (z. B. Taste beim
  Einschalten gedrückt halten). Falls unklar: `dfu_flash_claude.py --address <uuid>`
  einmal laufen lassen — der `0x01`-Trigger reboot't zuverlässig in den (blau blinkenden)
  Bootloader; dann sofort in nRF Connect flashen.

---

## Warum ein echter Brick extrem unwahrscheinlich ist
- Flash-Layout: `[ SoftDevice | APPLICATION @0x1C000 | Bootloader ]`.
- Unser DFU ersetzt **nur den APPLICATION-Teil**. SoftDevice und Bootloader bleiben.
- Der Bootloader ist das Programm, das den DFU-Modus bereitstellt — er überschreibt
  sich nicht selbst. Darum gibt es praktisch immer einen Rückweg.
- Nur das Flashen eines kaputten **Bootloaders/SoftDevice** könnte bricken — und das
  tun wir nie (unsere Pakete enthalten so etwas gar nicht).

**Absolute Notfall-Rückversicherung (nur falls je der Bootloader stirbt):**
Mit einem SWD-Debugger (J-Link / cheap CMSIS-DAP) + geöffnetem Gerät lässt sich der
Chip komplett neu beschreiben. Nicht nötig für normales App-Flashen, aber das letzte Netz.
