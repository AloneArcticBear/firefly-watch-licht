<!-- #claude -->
# 🔦 Firefly GPIO-Scan — Notier-Protokoll

> **Überholt:** Die ⭐-Kandidaten waren falsch. Die echten Pins stehen in BLUETOOTH_BEFEHLE_claude.md.


> ## ⛔ STOPP (Korrektur 2026-12-27): `gpio_scan_dfu.zip` NICHT flashen
> Die Scan-Firmware enthält weder Bluetooth noch einen Weg in den DFU-Modus.
> Bisher war der einzige bestätigte Weg dorthin der Bluetooth-Befehl an die **Original**-Firmware.
> Eine Tastenkombination ist nur vermutet, nie getestet. Ein intakter Bootloader allein
> garantiert daher KEINEN Rückweg: Im schlimmsten Fall hilft nur Gerät öffnen + SWD.
> Der validierte Restore gilt nur, solange die Original-Firmware läuft oder der DFU-Modus aktiv ist.
> Anderslautende Aussagen in dieser Datei sind überholt.


Zum Ausfüllen beim Flashen von `gpio_scan_dfu.zip` (via nRF Connect).

## So läuft der Scan
- Firmware läuft in **Endlosschleife**.
- **4 s komplett dunkel** = Startmarkierung → ab hier zählen.
- Dann je Pin: **1 s HIGH**, dann **1 s LOW** (also 2 s pro Schritt), dann nächster Pin.
- **Schritt N → Pin P0.(N−1).** Eine ganze Runde = ~64 s, dann wieder 4 s dunkel.

## So trägst du ein
- Leuchtet bei einem Schritt eine LED? → Zeile ausfüllen.
- **Phase**: leuchtet sie in der **HIGH**-Sekunde (active-high) oder **LOW**-Sekunde (active-low)?
- **Farbe/Ort**: weiß/rot/amber, Front/Heck/Blinker-links/rechts.
- Tipp: ruhig **2–3 Runden** schauen, dann ist man sicher.

## ⭐ Heiße Kandidaten (aus Firmware-Analyse)
Besonders auf diese Schritte achten: **1, 2, 4, 5, 6** (= P0.0, P0.1, P0.3, P0.4, P0.5).

## Tabelle

| Schritt | Pin | LED leuchtet? | Farbe / Ort | Phase (HIGH/LOW) | Notiz |
|:--:|:--:|:--:|:--|:--:|:--|
| 1 ⭐ | P0.0 |  |  |  |  |
| 2 ⭐ | P0.1 |  |  |  |  |
| 3 | P0.2 |  |  |  |  |
| 4 ⭐ | P0.3 |  |  |  |  |
| 5 ⭐ | P0.4 |  |  |  |  |
| 6 ⭐ | P0.5 |  |  |  |  |
| 7 | P0.6 |  |  |  |  |
| 8 | P0.7 |  |  |  |  |
| 9 | P0.8 |  |  |  |  |
| 10 | P0.9 |  |  |  | evtl. NFC, reagiert ggf. nicht |
| 11 | P0.10 |  |  |  | evtl. NFC, reagiert ggf. nicht |
| 12 | P0.11 |  |  |  |  |
| 13 | P0.12 |  |  |  |  |
| 14 | P0.13 |  |  |  |  |
| 15 | P0.14 |  |  |  |  |
| 16 | P0.15 |  |  |  |  |
| 17 | P0.16 |  |  |  |  |
| 18 | P0.17 |  |  |  |  |
| 19 | P0.18 |  |  |  | evtl. Reset-Leitung |
| 20 | P0.19 |  |  |  |  |
| 21 | P0.20 |  |  |  |  |
| 22 | P0.21 |  |  |  | evtl. RESET → Gerät startet neu |
| 23 | P0.22 |  |  |  |  |
| 24 | P0.23 |  |  |  |  |
| 25 | P0.24 |  |  |  |  |
| 26 | P0.25 |  |  |  |  |
| 27 | P0.26 |  |  |  |  |
| 28 | P0.27 |  |  |  |  |
| 29 | P0.28 |  |  |  |  |
| 30 | P0.29 |  |  |  |  |
| 31 | P0.30 |  |  |  |  |
| 32 | P0.31 |  |  |  |  |

## Ergebnis-Zusammenfassung (danach ausfüllen)

| Kanal | Pin | Farbe / Funktion | active-high/low |
|:--:|:--:|:--|:--:|
| 1 |  |  |  |
| 2 |  |  |  |
| 3 |  |  |  |
| 4 |  |  |  |
| 5 |  |  |  |

**Beobachtungen / Sonstiges:**
-
-

---
**Nach dem Scan:** `RESTORE_Firefly_V1.2.6.zip` via nRF Connect flashen → zurück auf V1.26.
Dann bauen wir aus dieser Tabelle deine Minimal-Firmware.
