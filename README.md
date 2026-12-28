<!-- #claude -->
# 🚲 Firefly: Fahrradlicht, das mit der Apple Watch angeht

**Deutsch** | [English](README.en.md)

**Training auf der Uhr starten, Licht geht an. Training beenden, Licht geht aus.**

Das Projekt besteht aus einer eigenen Firmware für das Fahrradlicht *Lumos Firefly* und einer Mac-App zum Einstellen.

**[⬇️ Fertige Firmware und Mac-App herunterladen](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16)**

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
- **Akku-Reserve:** Wird der Akku unterwegs knapp, wird das Licht langsam dunkler, höchstens bis auf 30 %. So geht es nicht plötzlich aus
- **Fahrten-Liste:** Die Mac-App zeigt, wann und wie lange du mit Licht gefahren bist und wie viel Akku das etwa gekostet hat
- **Verbrauch pro Modus:** Die Mac-App zeigt, wie viel Akku jeder Licht-Modus etwa braucht und wie lange er noch reicht
- **Bremslicht und Blinker:** Die Lampe kann die Funk-Signale einer Lumos-Fernbedienung empfangen. Ab Werk ist das aus. [So geht’s](#bremslicht-und-blinker)
- **Eigener Name und mehrere Lampen:** Jede Firefly kann einen eigenen Namen bekommen, die App hält ihre Einstellungen getrennt. [So geht’s](#name-und-mehrere-lampen)
- **Modi teilen:** Licht-Modi als Datei sichern und wieder laden
- **Lade-Anzeige:** Auf dem Ladepad zeigt die Lampe, wie voll sie ist
- **Akku auf dem iPhone:** Die Lampe meldet ihren Akku ans gekoppelte iPhone. [So geht’s](#akku-auf-dem-iphone)
- **App in fünf Sprachen:** Deutsch, Englisch, Französisch, Spanisch und Italienisch. Sie nimmt die Sprache vom Mac, unter „Allgemein“ kannst du sie ändern
- **Zurück zum Original:** [Anleitung](#zurück-zum-original), wie die Firmware von Lumos wieder drauf kommt
- **Ganz aus:** kein Licht und kein Funk, bis man die Taste drückt oder die Lampe aufs Ladepad legt

| Zuhören nach Kalender | Akku-Verlauf |
|---|---|
| ![Zeiten aus dem Kalender](bilder_claude/kalender.png) | ![Akku-Verlauf](bilder_claude/akku.png) |

| Verbrauch pro Modus | Fahrten-Liste |
|---|---|
| ![Verbrauch pro Modus](bilder_claude/verbrauch.png) | ![Fahrten-Liste in der Mac-App](bilder_claude/fahrten.png) |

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

## Akku-Reserve und Fahrten

**Akku-Reserve** (ab Firmware 14):

- Unter etwa 30 % schätzt die Lampe beim Leuchten, wie lange der Akku mit diesem Modus noch reicht.
- Ist es weniger als eine Stunde, wird das Licht in kleinen Schritten dunkler, höchstens bis auf 30 % der eingestellten Helligkeit. Erst wenn der Akku wirklich leer ist, geht es aus.
- Während der Fahrt wird es nicht von selbst wieder heller. Beim nächsten Einschalten, nach einem Moduswechsel und beim Laden schätzt die Lampe neu.
- Wie viel länger das Licht damit wirklich hält, ist noch nicht an einer echten Lampe gemessen.

**Fahrten** (ab Firmware 14):

- Die Lampe merkt sich die letzten 66 Fahrten. Pausen bis 5 Minuten zählen zur selben Fahrt, unter 3 Minuten Licht zählt nicht.
- Die Liste steht in der Mac-App auf der Seite „Fahrten“. Sie bleibt in der Lampe und geht nirgendwohin.
- Der Akkuverbrauch ist geschätzt, deshalb steht dort „etwa“.
- Nach einem Neustart kennt die Lampe die Uhrzeit erst wieder, wenn sie sich mit der App verbindet. Fahrten davor können ohne Zeit bleiben.

## Verbrauch pro Modus

Ab Version 1.15, in der Mac-App auf der Seite „Verbrauch“:

- Zu jedem Modus steht dort, wie viel Prozent Akku er etwa pro Stunde braucht. Zuerst ist das geschätzt, nach längerer Benutzung misst die Lampe nach.
- Darunter steht, welcher Modus wann wie lange an war. Die Lampe merkt sich die letzten 66 Einträge.
- Im Akku-Verlauf auf der Seite „Akku“ ist markiert, wann das Licht an war und in welchem Modus.
- Zum Tüfteln gibt es auf der Seite „Lampe“ einen Debug-Modus. Er zeigt auf der Seite „Akku“ die rohe Akku-Spannung und ab Version 1.16 auch, was die Lampe misst und wie daraus Volt werden (berechnet, nicht mit einem Messgerät verglichen).

## Name und mehrere Lampen

Ab Version 1.16, mit der Mac-App:

- **Umbenennen:** Auf der Seite „Lampe“ den Namen eintippen und auf **Umbenennen** klicken. Höchstens 12 Zeichen; Umlaute zählen doppelt, Emojis meistens vierfach. iPhone und Uhr zeigen vielleicht noch eine Zeit lang den alten Namen.
- **Mehrere Fireflys:** Sind mehrere im Verbinden-Modus, fragt die App „Welche Lampe?“. Oben rechts wechselst du mit **Andere Lampe**. Jede Lampe behält ihre eigenen Einstellungen. Geprüft ist das nur mit nachgebauten Lampen, nicht mit zwei echten.

## Modi teilen

Neben „Modus dazu“ ist ein Teilen-Knopf. Damit sicherst du einen oder alle Modi als Datei oder lädst welche. Vor dem Übernehmen zeigt die App, was in der Datei steckt. Dauerhaft auf der Lampe sind geladene Modi erst nach **Auf Lampe speichern**.

## Bremslicht und Blinker

Ab Version 1.15 kann die Lampe Bremse, Blinker und Gruppen-Modus einer Lumos-Fernbedienung empfangen (die neuere Bluetooth-Art, nicht den alten Lumos-Funk).

> [!WARNING]
> Verlass dich im Straßenverkehr nicht darauf. Zeig weiter mit der Hand an, wohin du abbiegst.

1. Lampe mit der Mac-App verbinden (Taste dreimal schnell drücken).
2. Auf der Seite „Signale“ auf **Fernbedienung koppeln** klicken. Die Lampe sucht 60 Sekunden.
3. An der Fernbedienung das Koppeln starten und sie direkt an die Lampe halten.
4. Einstellen, wo die Lampe sitzt: links, Mitte oder rechts. In der Mitte zeigt sie nur Bremse und Warnblinker.

- Bremslicht und Blinker erscheinen nur, wenn das Licht an ist.
- Das Zuhören kostet etwas Akku. Wie viel, ist noch nicht gemessen. Auf der Seite „Signale“ kannst du es ausschalten.
- **Geprüft** ist das bisher nur mit einem ESP32, der die Fernbedienung nachspielt: Koppeln, Bremse und Blinker klappen an einer echten Lampe. Mit einer echten Lumos-Fernbedienung ist es noch nicht getestet.
- Keine Fernbedienung? Das [Programm für den ESP32](esp32_fernbedienung_claude/README_claude.md) liegt bei. Es ist nur zum Testen an der eigenen Lampe gedacht.

## Akku-Signal bei Licht

Ab Version 1.15 sendet die Lampe ihren Akkustand auch bei eingeschaltetem Licht aus, auch während die Uhr verbunden ist. In nRF Connect heißt sie dann unter „Scanner“ zum Beispiel „Firefly 50 %“. Das iPhone selbst zeigt den Akku während des Trainings nicht an, weil die Lampe dann mit der Uhr verbunden ist.

## Beim Laden

1. Leg die Lampe aufs Ladepad. Alle LEDs blinken einmal schwach den Akkustand: **einmal blinken = 10 %**. Legst du sie kurz danach noch einmal auf, kommt das nicht sofort wieder (höchstens einmal pro Stunde).
2. Danach zeigt die kleine LED, wie weit sie ist:

| Kleine LED | Akku |
|---|---|
| 🔴 blinkt rot | unter 30 % |
| 🟡 blinkt gelb | 30 bis 79 % |
| 🟢 blinkt grün | 80 bis 94 % |
| 🟢 leuchtet dauernd grün | ab 95 % |

> [!IMPORTANT]
> War der Akku ganz leer? Dann drück nach dem Auflegen einmal die Taste und schalte das Licht wieder aus. Sonst geht die Lampe nach 60 Minuten aus Sicherheitsgründen in den Update-Modus (sie blinkt blau).

**Ohne Koppeln ablesen:** Auf dem Ladepad funkt die Lampe ihren Akkustand für alle in der Nähe aus.

- **Mac-App:** Sie zeigt „Lädt: 50 %“, auch ohne Verbindung. Die App muss dafür offen sein.
- **iPhone:** In nRF Connect heißt die Lampe unter „Scanner“ dann zum Beispiel „Firefly 50 %“.
- Solange das läuft, findet die Uhr die Lampe nicht. Nimm sie vom Pad oder drück die Taste, dann sucht sie wieder normal.
- In den ersten 2 Minuten nach einem Tastendruck macht die Durchsage Pause.
- Die Durchsage läuft nur, solange das iPhone **nicht** mit der Lampe verbunden ist. Ist es verbunden, zeigt die Mac-App den Ladestand nicht mehr ohne Verbindung. Dann soll er auf dem iPhone stehen: [Akku auf dem iPhone](#akku-auf-dem-iphone).

Ist die Mac-App verbunden, zeigt sie beim Laden einen Balken und „Seit dem Auflegen etwa +x %“.

## Akku auf dem iPhone

Ab Firmware 12 meldet die Lampe ihren Akku ans gekoppelte iPhone. Er soll dann unter Einstellungen → Bluetooth und im Batterien-Widget stehen.

> [!NOTE]
> Mit einer Lampe und einem iPhone hat es geklappt: Der Akkustand wird angezeigt. Apple verspricht das für selbst gebaute Geräte aber nicht. Vielleicht erscheint neben dem Akkustand nur das Bluetooth-Symbol und kein Ladesymbol.

**Einmal koppeln (ab Firmware 13, mit der Mac-App):**

1. iPhone: Einstellungen → Bluetooth öffnen. Steht dort schon „Firefly“? Dann auf das (i) tippen und **Dieses Gerät ignorieren** wählen.
2. Lampe mit der Mac-App verbinden (Taste dreimal schnell drücken) und auf der Seite „Lampe“ oder „Akku“ auf **iPhone koppeln** klicken. Die kleine LED blinkt violett.
3. In den nächsten **3 Minuten** auf dem iPhone unter „Andere Geräte“ auf „Firefly“ tippen und **Koppeln** bestätigen. Wird die LED grün, hat es geklappt.

Das geht mit und ohne Ladepad. Ein Druck auf die Taste bricht das Koppeln ab.

<details>
<summary>Ohne Mac-App oder mit Firmware 12</summary>

1. iPhone: Einstellungen → Bluetooth öffnen. Steht dort schon „Firefly“? Dann auf das (i) tippen und **Dieses Gerät ignorieren** wählen.
2. Ist die Mac-App verbunden? Dann dort zuerst auf „Fertig“ klicken. Danach die Taste an der Lampe zweimal schnell drücken. Sie blinkt den Akkustand.
3. Lampe aufs Ladepad legen und **2 Minuten** warten. So lange gehört sie noch der Uhr. In der Zeit nichts drücken, sonst fängt das Warten von vorne an.
4. In den nächsten **4 Minuten** unter „Andere Geräte“ auf „Firefly“ tippen (die Prozentzahl steht dort nicht immer) und **Koppeln** bestätigen. Zu spät? Ab Schritt 2 wiederholen.

</details>

Danach verbindet sich das iPhone auf dem Ladepad normalerweise von selbst. Wenn nicht: die Lampe in den Bluetooth-Einstellungen antippen.

**Wann ist die Lampe mit dem iPhone verbunden?**

| Licht geht an durch | Verbindung zum iPhone |
|---|---|
| Rad-Training auf der Apple Watch | nur auf dem Ladepad. Vom Pad genommen, gehört die Lampe wieder der Uhr. Mitteilungen vom iPhone schalten kein Licht. |
| iPhone-Mitteilung | dauernd, auch ohne Ladepad |

Mit der Uhr als Auslöser macht die Verbindung auf dem Pad Pause, solange Licht oder Training an ist, und 2 Minuten lang nach einem Tastendruck.

## Selbst ausprobieren

**Du brauchst:** eine Lumos Firefly, ein iPhone mit der kostenlosen App *nRF Connect for Mobile*, eine Apple Watch und einen Mac ab macOS 14. Getestet wurde nur mit einer einzigen Lampe (Original-Firmware V1.26).

**Vorher:** Besorg dir die Original-Firmware und notiere deine Version. [So geht’s](ZURUECK_ZUM_ORIGINAL_claude.md#schritt-1-original-datei-besorgen). Sie liegt hier nicht bei, weil sie Lumos gehört. Ohne sie kommst du nicht zurück zum Original.

1. Lampe laden.
2. `Firefly-Firmware-1.16.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16) aufs iPhone laden. Nicht entpacken.
3. In nRF Connect mit der Lampe verbinden (sie heißt `FFPVT`), auf das DFU-Symbol tippen und die Datei auswählen. Hast du schon eine ältere eigene Firmware drauf? Dann vorher die Taste 5 s halten, bis alle Farben leuchten. Die Lampe steht danach oft ohne Namen oder als `DfuTarg` in der Liste.
4. Taste einmal kurz drücken. Das Licht muss angehen.
5. `Firefly-Mac-App-1.16.zip` aus dem [Release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16) laden, entpacken und `Firefly_1.16.app` öffnen (Mac mit Apple-Chip). macOS blockiert den ersten Start: Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“. Fragt macOS danach nach Bluetooth, klick auf „Erlauben“, sonst findet die App die Lampe nicht. Ab Version 1.16 sagt sie dir, wenn die Frage noch offen ist. Oder selbst bauen, dafür reichen Apples Command Line Tools:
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

Das Zurückspielen von V1.26 hat an einer Lampe geklappt. Direkt von der eigenen Firmware (10 oder neuer) aus ist es noch nicht dokumentiert ausprobiert.

## Sicherheit

- **Version 1.16 läuft auf einer echten Lampe.** Die neuen Funktionen (Name, mehrere Lampen, Modi teilen, Messwerte) sind dort noch nicht einzeln bestätigt, im Simulator sind sie getestet. Mit Version 1.15 bestätigt: Licht und Taste, der Weg in den Update-Modus, Rad-Training auf der Uhr, die Mac-App, das Akku-Signal bei Licht sowie Koppeln, Bremse und Blinker mit dem ESP32. Mit Firmware 12 bestätigt: Laden wird erkannt, das iPhone koppelt sich und zeigt den Akku. Bisher nur im Simulator getestet sind die Akku-Reserve und der Knopf „iPhone koppeln“. Länger im Einsatz ist [Firmware 10](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v10).
- Nur Pakete aus `firefly_v…` flashen. Die anderen Ordner sind alte Versuche.
- In die Firmware ist ein Weg zurück in den Update-Modus eingebaut: Taste 5 s halten. Wird die Lampe lange nicht benutzt (30 Tage, ganz aus 90 Tage), geht sie von selbst in den Update-Modus. Nach dem Flashen, oder wenn der Akku ganz leer war, passiert das schon nach 60 Minuten, wenn du nie die Taste drückst.
- Bootloader und Bluetooth-Teil der Lampe werden nicht überschrieben. Ein Restrisiko bleibt trotzdem.
- **Deutschland:** Scheinwerfer und Rücklicht dürfen am Fahrrad nicht blinken (§ 67 StVZO).

## Für Bastler

| Ordner / Datei | Inhalt |
|---|---|
| [`custom_fw_claude/firefly_v16/`](custom_fw_claude/firefly_v16/) | aktuelle Firmware in C, Simulator und Tests |
| [`mac_app_claude/`](mac_app_claude/) | Mac-App in SwiftUI |
| [`esp32_fernbedienung_claude/`](esp32_fernbedienung_claude/README_claude.md) | Test-Fernbedienung für den ESP32 |
| [`FINDINGS_claude.md`](FINDINGS_claude.md) | alles über Hardware, Pins und Versionen |
| [`BLUETOOTH_BEFEHLE_claude.md`](BLUETOOTH_BEFEHLE_claude.md) | Befehle der Original-Firmware |
| [`ZURUECK_ZUM_ORIGINAL_claude.md`](ZURUECK_ZUM_ORIGINAL_claude.md) | zurück zum Original |

Firmware bauen und testen:

```bash
cd custom_fw_claude/firefly_v16 && ./build.sh && ./test_alles.sh
```

Nötig sind `arm-none-eabi-gcc`, eine Python-Umgebung in `.venv` mit `capstone` und das Nordic nRF5 SDK 11.0.0 unter `nordic_sdk/nRF5_SDK_11.0.0/`. Die Tests vergleichen auch mit Version 1.15, dafür vorher `custom_fw_claude/firefly_v15/build.sh` ausführen. Sie führen die echte Firmware in einem Simulator aus, mit nachgespielter Uhr, iPhone und Mac.
