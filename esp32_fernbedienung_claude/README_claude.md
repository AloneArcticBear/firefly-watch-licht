<!-- #claude -->
# Test-Fernbedienung mit dem ESP32

Der ESP32 spielt eine Lumos-Fernbedienung nach. Damit kannst du an deiner eigenen Firefly-Lampe testen,
ob Bremse, Blinker, Koppeln und Gruppe ankommen, ohne eine echte Fernbedienung zu kaufen.

**Nur zum Testen, nicht im Straßenverkehr benutzen.** Verlass dich beim Fahren nie darauf: Zeig mit der Hand an,
wohin du abbiegst.

**Stand:** Mit einem ESP32 und einer Firefly mit eigener Firmware 1.15 klappen Koppeln, Bremse und Blinker (28.12.2026).
Mit einer echten Lumos-Fernbedienung wurde noch nicht verglichen: Wie die Nachrichten aussehen, ist aus dem Programmcode
des Originals abgeleitet. Benutze das Programm nur mit deinen eigenen Lampen.
Die Lampe braucht außerdem die neue eigene Firmware mit Empfang. Die Original-Firmware 1.2 kann diese Nachrichten nicht hören.

## Welche Boards gehen?

| Board | Bluetooth | Stand |
|---|---|---|
| ESP32 (auf dem Metalldeckel steht meist ESP32-WROOM-32) | ja | auf diesem Mac gebaut, passt |
| ESP32-S3, ESP32-C3, ESP32-C6 | ja | vorgesehen, aber noch nicht gebaut: Auf diesem Mac fehlen die Zusatzdateien dafür |
| ESP32-S2, ESP8266 | nein | geht nicht, es kommt eine klare Fehlermeldung |

## Aufspielen

**Achtung: Was jetzt auf dem ESP ist, wird überschrieben.**

1. ESP mit einem USB-Kabel anschließen, das auch Daten kann (nicht nur Laden).
2. Doppelklick auf `esp32_fernbedienung_claude.ino`. Die Arduino IDE geht auf.
3. **Werkzeuge > Board > esp32**: dein Board wählen. Beim normalen ESP32 ist das **ESP32 Dev Module**.
4. **Werkzeuge > Port**: den Eintrag mit `usbserial`, `wchusbserial`, `SLAB` oder `usbmodem` wählen.
5. Oben links auf den Pfeil (**Hochladen**) klicken und warten. Das dauert etwa eine Minute.
6. Bleibt es bei `Connecting...` hängen: BOOT-Taste halten, bis es weitergeht.
7. **Werkzeuge > Serieller Monitor** öffnen und rechts im Monitor **115200 Baud** einstellen.
8. RESET-Taste (EN) drücken. Jetzt kommt die Hilfe, am Ende steht `Bereit.`

Kommt bei S3, C3 oder C6 kein Text: **Werkzeuge > USB CDC On Boot > Enabled** wählen und noch einmal hochladen.

## Bedienen am Mac

Buchstaben in das Eingabefeld des seriellen Monitors tippen und Enter drücken. Groß und klein ist ein Unterschied.

| Taste | Was passiert |
|---|---|
| `l` | links blinken, nochmal `l` = aus |
| `r` | rechts blinken, nochmal `r` = aus |
| `w` | Warnblinker, nochmal `w` = aus |
| `a` | alles aus |
| `b` | einmal kurz bremsen (etwa 1,5 Sekunden) |
| `B` | Bremse halten, nochmal `B` = loslassen |
| `k` | koppeln (5 Sekunden) |
| `z` | Gruppe an, nochmal `z` = Gruppe aus |
| `h` | mithören an/aus |
| `n` | NETID anzeigen |
| `N11223344` | NETID ändern (8 Zeichen aus 0-9 und A-F), bleibt gespeichert |
| `?` | Hilfe |

Wie am Original:

- Beim Blinken gibt es keine Bremse.
- Links und rechts enden nach 45 Sekunden, **ohne** dass eine Nachricht kommt. Die Lampe muss dann selbst aufhören.

## Bedienen mit der BOOT-Taste

| Drücken | Was passiert |
|---|---|
| 1x kurz | einmal bremsen |
| 2x schnell | links |
| 3x schnell | rechts |
| 3 Sekunden halten | koppeln |
| irgendwie, während geblinkt wird | aus |

BOOT erst drücken, wenn der ESP schon läuft. Beim Einschalten gehalten startet er sonst im Upload-Modus.

Hat das Board eine eingebaute LED, zeigt sie mit: dauernd an = Bremse, blinkt = Blinker, flackert = koppeln.
Bei **ESP32 Dev Module** ist keine LED eingetragen. Dann oben in der `.ino` bei `EIGENER_LED_PIN` den Pin eintragen (oft 2).

## Mit der Lampe koppeln

Die NETID ist eine Nummer mit 8 Zeichen. Die Lampe hört nur auf die Fernbedienung mit der NETID, die sie kennt.

1. Lampe (Firmware 1.15) mit der Mac-App verbinden: Taste dreimal schnell drücken. In der App auf der Seite „Signale“ auf **Fernbedienung koppeln** klicken. Die Lampe sucht dann 60 Sekunden lang.
2. ESP daneben legen.
3. `k` tippen oder BOOT 3 Sekunden halten. Die Lampe merkt sich dabei die NETID.
4. Mit `l`, `r` und `b` ausprobieren.

`z` = Gruppe aus gilt für alle Lampen mit derselben NETID.

## Mithören

`h` zeigt, was der ESP empfängt, zum Beispiel:

    Firefly: 57 %, Licht an (-61 dBm)
    Lumos-Nachricht: links, Bremse aus | NETID 11223344 (gleiche wie hier) | Gerät 42 = Fernbedienung | -70 dBm

Je näher der dBm-Wert an 0 ist, desto stärker ist das Signal (-50 ist nah, -90 ist weit weg).
Beim Senden macht das Mithören Pause und geht danach von selbst weiter.

## So sehen die Pakete aus

Beispiel mit NETID 11223344. Beim Start prüft der ESP, dass kein Paket länger als 31 Byte ist.

    links       03 19 00 00 02 01 06 0C FF 04 0F 07 CC 11 22 33 44 00 42 10 04 09 4C 4D 4D
    Bremse an   03 19 00 00 02 01 06 0C FF 04 0F 07 CC 11 22 33 44 00 42 01 04 09 4C 4D 4D
    Bremse aus  03 19 00 00 02 01 06 0C FF 04 0F 07 CC 11 22 33 44 00 42 00 04 09 4C 4D 4D
    koppeln     03 19 00 00 02 01 06 0B FF 04 0F 01 CC 11 22 33 44 00 42 04 09 4C 4D 4D

## Dateien

- `esp32_fernbedienung_claude.ino`: das Programm
- `protokoll_claude.h`: Nachrichten bauen und lesen
- `ablauf_claude.h`: Zeiten und Tastendrücke
- `test/test_claude.c`: Test auf dem Mac, der Befehl steht oben in der Datei
