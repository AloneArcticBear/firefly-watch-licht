<!-- #claude -->
# 🚲 Firefly: Fahrradlicht, das mit der Apple Watch angeht

**Deutsch** | [English](README.en.md)

**Training auf der Uhr starten, Licht geht an. Training beenden, Licht geht aus.**

Das Projekt besteht aus einer eigenen Firmware für das Fahrradlicht *Lumos Firefly* und einer Mac-App zum Einstellen.

**[⬇️ Fertige Firmware und Mac-App herunterladen](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11)**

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
- **Lade-Anzeige:** Auf dem Ladepad zeigt die Lampe, wie voll sie ist
- **App in fünf Sprachen:** Deutsch, Englisch, Französisch, Spanisch und Italienisch. Sie nimmt die Sprache vom Mac, unter „Allgemein“ kannst du sie ändern
- **Zurück zum Original:** [Anleitung](#zurück-zum-original), wie die Firmware von Lumos wieder drauf kommt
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

## Beim Laden

1. Leg die Lampe aufs Ladepad. Alle LEDs blinken einmal schwach den Akkustand: **einmal blinken = 10 %**. Legst du sie kurz danach noch einmal auf, kommt das nicht sofort wieder (höchstens einmal pro Stunde).
2. Danach zeigt die kleine LED, wie weit sie ist:

| Kleine LED | Akku |
|---|---|
| 🔴 blinkt rot | unter 30 % |
| 🟡 blinkt gelb | 30 bis 79 % |
| 🟢 blinkt grün | 80 bis 94 % |
| 🟢 leuchtet dauernd grün | ab 95 % |

**Ohne Koppeln ablesen:** Auf dem Ladepad funkt die Lampe ihren Akkustand für alle in der Nähe aus.

- **Mac-App:** Sie zeigt „Lädt: 50 %“, auch ohne Verbindung. Die App muss dafür offen sein.
- **iPhone:** In nRF Connect heißt die Lampe unter „Scanner“ dann zum Beispiel „Firefly 50 %“.
- Solange das läuft, findet die Uhr die Lampe nicht. Nimm sie vom Pad oder drück die Taste, dann sucht sie wieder normal.
- In den ersten 2 Minuten nach einem Tastendruck macht die Durchsage Pause.
- Im Batterien-Widget vom iPhone erscheint die Lampe nicht.

Ist die Mac-App verbunden, zeigt sie beim Laden einen Balken und „Seit dem Auflegen etwa +x %“.

## Selbst ausprobieren

**Du brauchst:** eine Lumos Firefly, ein iPhone mit der kostenlosen App *nRF Connect for Mobile*, eine Apple Watch und einen Mac ab macOS 14. Getestet wurde nur mit einer einzigen Lampe (Original-Firmware V1.26).

**Vorher:** Besorg dir die Original-Firmware und notiere deine Version. [So geht’s](ZURUECK_ZUM_ORIGINAL_claude.md#schritt-1-original-datei-besorgen). Sie liegt hier nicht bei, weil sie Lumos gehört. Ohne sie kommst du nicht zurück zum Original.

1. Lampe laden.
2. `firefly_v11_dfu.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11) aufs iPhone laden. Nicht entpacken.
3. In nRF Connect mit der Lampe verbinden (sie heißt `FFPVT`), auf das DFU-Symbol tippen und die Datei auswählen. Hast du schon eine ältere eigene Firmware drauf? Dann vorher die Taste 5 s halten, bis alle Farben leuchten. Die Lampe steht danach oft ohne Namen oder als `DfuTarg` in der Liste.
4. Taste einmal kurz drücken. Das Licht muss angehen.
5. `Firefly-Mac-App-1.9.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11) laden, entpacken und `Firefly_1.9.app` öffnen (Mac mit Apple-Chip). macOS blockiert den ersten Start: Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“. Oder selbst bauen, dafür reichen Apples Command Line Tools:
   ```bash
   cd mac_app_claude && ./app_bauen.sh
   ```
6. Taste dreimal schnell drücken. Die App verbindet sich.
7. Unter „Allgemein“ **Rad-Training auf der Apple Watch** wählen, speichern und auf „Fertig“ klicken.
8. Auf der Uhr: Einstellungen → Bluetooth → Firefly.

## Zurück zum Original

Du willst wieder die Firmware von Lumos? Kurz geht das so:

1. **Original-Datei besorgen.** Sie steckt in der Android-App von Lumos. Für V1.26 heißt sie `FireflyPVT_V1.2(6).zip`.
2. **Update-Modus einschalten:** Taste 5 s halten, bis alle Farben der kleinen LED leuchten, dann loslassen. Kurz danach blinkt sie blau.
3. **Flashen:** In nRF Connect mit der Lampe verbinden, auf das DFU-Symbol tippen, die ZIP auswählen und bis 100 % warten.
4. **Aufräumen:** „Firefly“ auf iPhone und Apple Watch aus den Bluetooth-Geräten entfernen.

**[➡️ Genaue Anleitung mit Hilfe bei Problemen](ZURUECK_ZUM_ORIGINAL_claude.md)**

Das Zurückspielen von V1.26 hat an einer Lampe geklappt. Direkt von Firmware 10 oder 11 aus ist es noch nicht dokumentiert ausprobiert.

## Sicherheit

- **Firmware 11 ist bisher nur im Simulator getestet**, noch nicht auf einer echten Lampe. Neu gegenüber Firmware 10 sind die Lade-Anzeige und die Akku-Durchsage. Firmware 10 läuft auf der Lampe, du findest sie im [Release v10](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v10).
- Nur Pakete aus `firefly_v…` flashen. Die anderen Ordner sind alte Versuche.
- In die Firmware ist ein Weg zurück in den Update-Modus eingebaut: Taste 5 s halten. Wird die Lampe lange nicht benutzt (30 Tage, ganz aus 90 Tage), geht sie von selbst in den Update-Modus. Nach dem Flashen passiert das schon nach 60 Minuten, wenn du nie die Taste drückst.
- Bootloader und Bluetooth-Teil der Lampe werden nicht überschrieben. Ein Restrisiko bleibt trotzdem.
- **Deutschland:** Scheinwerfer und Rücklicht dürfen am Fahrrad nicht blinken (§ 67 StVZO).

## Für Bastler

| Ordner / Datei | Inhalt |
|---|---|
| [`custom_fw_claude/firefly_v11/`](custom_fw_claude/firefly_v11/) | aktuelle Firmware in C, Simulator und Tests |
| [`mac_app_claude/`](mac_app_claude/) | Mac-App in SwiftUI |
| [`FINDINGS_claude.md`](FINDINGS_claude.md) | alles über Hardware, Pins und Versionen |
| [`BLUETOOTH_BEFEHLE_claude.md`](BLUETOOTH_BEFEHLE_claude.md) | Befehle der Original-Firmware |
| [`ZURUECK_ZUM_ORIGINAL_claude.md`](ZURUECK_ZUM_ORIGINAL_claude.md) | zurück zum Original |

Firmware bauen und testen:

```bash
cd custom_fw_claude/firefly_v11 && ./build.sh && ./test_alles.sh
```

Nötig sind `arm-none-eabi-gcc`, eine Python-Umgebung in `.venv` mit `capstone` und das Nordic nRF5 SDK 11.0.0 unter `nordic_sdk/nRF5_SDK_11.0.0/`. Die Tests führen die echte Firmware in einem Simulator aus, mit nachgespielter Uhr, iPhone und Mac.
