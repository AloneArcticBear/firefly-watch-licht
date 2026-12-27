<!-- #claude -->
# 🚲 Firefly: Fahrradlicht, das mit der Apple Watch angeht

**Training auf der Uhr starten, Licht geht an. Training beenden, Licht geht aus.**

Das Projekt besteht aus einer eigenen Firmware für das Fahrradlicht *Lumos Firefly* und einer Mac-App zum Einstellen.

**[⬇️ Fertige Firmware und Mac-App herunterladen](https://github.com/AloneArcticBear/firefly-watch-licht/releases/latest)**

![Mac-App: einen Licht-Modus einstellen](bilder_claude/modus.png)

> [!WARNING]
> Inoffizielles Bastelprojekt, nicht von Lumos. Flashen auf eigene Gefahr: Die Lampe kann dabei kaputtgehen.

## Das Ziel

Vor jeder Fahrt das Licht von Hand einzuschalten, vergisst man leicht. Das Rad-Training auf der Uhr startet man sowieso. Also soll die Uhr das Licht gleich mit einschalten, ohne extra App auf Uhr oder iPhone.

## Was es kann

- **Automatisch an und aus** mit dem Rad-Training der Apple Watch
- **Eigene Licht-Modi:** fünf LEDs einzeln einstellbar, mit 11 Mustern, Helligkeit, Tempo und Versatz
- **Strom sparen:** Die Lampe hört nur zu bestimmten Zeiten auf die Uhr, auf Wunsch passend zum Stundenplan im Kalender
- **Akku im Blick:** Stand, Verlauf der letzten 7 Tage, Warnung und eine Vorhersage für morgen
- **Ganz aus:** kein Licht und kein Funk, bis man die Taste drückt oder die Lampe aufs Ladepad legt

| Zuhören nach Kalender | Akku-Verlauf |
|---|---|
| ![Zeiten aus dem Kalender](bilder_claude/kalender.png) | ![Akku-Verlauf](bilder_claude/akku.png) |

*Die Bilder zeigen Beispieldaten.*

## Wie es funktioniert

```mermaid
flowchart LR
    U["⌚ Apple Watch<br>Rad-Training"] -- "verbindet sich mit<br>dem Trittfrequenz-Sensor" --> L["💡 Firefly<br>mit eigener Firmware"]
    M["💻 Mac-App"] -- "Modi, Zeiten, Uhrzeit" --> L
    L -- "Akku, Verlauf, Status" --> M
```

1. Die Lampe gibt sich per Bluetooth als **Trittfrequenz-Sensor** aus. Solche Sensoren unterstützt die Apple Watch von Haus aus.
2. Startet ein Rad-Training, fragt die Uhr den Sensor nach Daten. Daran erkennt die Lampe: Licht an.
3. Endet das Training, hört die Uhr damit auf. Licht aus.

Die Mac-App braucht man nur zum Einstellen. Danach läuft alles ohne Mac.

## Die Taste

| Taste | Was passiert |
|---|---|
| 1-mal drücken | Licht an, nächster Modus, am Ende aus |
| 2-mal schnell | Akkustand: einmal blinken = 10 % |
| 3-mal schnell | mit der Mac-App verbinden |
| 5-mal schnell | ganz aus |
| 2 s halten, bei Blau loslassen | mit der Mac-App verbinden |
| 5 s halten, bis alle Farben leuchten | Update-Modus |

## Selbst ausprobieren

**Du brauchst:** eine Lumos Firefly, ein iPhone mit der kostenlosen App *nRF Connect for Mobile*, eine Apple Watch und einen Mac ab macOS 14. Getestet wurde nur mit einer einzigen Lampe (Original-Firmware V1.26).

**Vorher:** Besorg dir die Original-Firmware. Sie liegt hier nicht bei, weil sie Lumos gehört. Ohne sie kommst du nicht zurück zum Original.

1. Lampe laden.
2. `firefly_v10_dfu.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/latest) aufs iPhone laden.
3. In nRF Connect mit der Lampe verbinden (sie heißt `FFPVT`), auf das DFU-Symbol tippen und die Datei auswählen.
4. Taste einmal kurz drücken. Das Licht muss angehen.
5. `Firefly-Mac-App-1.8.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/latest) laden, entpacken und `Firefly_10.app` öffnen (Mac mit Apple-Chip). macOS blockiert den ersten Start: Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“. Oder selbst bauen, dafür reichen Apples Command Line Tools:
   ```bash
   cd mac_app_claude && ./app_bauen.sh
   ```
6. Taste dreimal schnell drücken. Die App verbindet sich.
7. Unter „Allgemein“ **Rad-Training auf der Apple Watch** wählen, speichern und auf „Fertig“ klicken.
8. Auf der Uhr: Einstellungen → Bluetooth → Firefly.

## Sicherheit

- Nur Pakete aus `firefly_v…` flashen. Die anderen Ordner sind alte Versuche.
- Die Firmware enthält immer einen Weg zurück in den Update-Modus: Taste 5 s halten. Zusätzlich gibt es ein Zeitlimit.
- Bootloader und Bluetooth-Teil der Lampe werden nicht überschrieben.
- **Deutschland:** Scheinwerfer und Rücklicht dürfen am Fahrrad nicht blinken (§ 67 StVZO).

## Für Bastler

| Ordner / Datei | Inhalt |
|---|---|
| [`custom_fw_claude/firefly_v10/`](custom_fw_claude/firefly_v10/) | aktuelle Firmware in C, Simulator und Tests |
| [`mac_app_claude/`](mac_app_claude/) | Mac-App in SwiftUI |
| [`FINDINGS_claude.md`](FINDINGS_claude.md) | alles über Hardware, Pins und Versionen |
| [`BLUETOOTH_BEFEHLE_claude.md`](BLUETOOTH_BEFEHLE_claude.md) | Befehle der Original-Firmware |
| [`ZURUECK_ZUM_ORIGINAL_claude.md`](ZURUECK_ZUM_ORIGINAL_claude.md) | zurück zum Original |

Firmware bauen und testen:

```bash
cd custom_fw_claude/firefly_v10 && ./build.sh && ./test_alles.sh
```

Nötig sind `arm-none-eabi-gcc`, eine Python-Umgebung in `.venv` mit `capstone` und das Nordic nRF5 SDK 11.0.0 unter `nordic_sdk/nRF5_SDK_11.0.0/`. Die Tests führen die echte Firmware in einem Simulator aus, mit nachgespielter Uhr, iPhone und Mac.


