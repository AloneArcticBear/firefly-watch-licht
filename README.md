<!-- #claude -->
# Firefly: Fahrradlicht mit der Apple Watch schalten

Eigene Firmware für die Lumos Firefly und eine Mac-App zum Einstellen. Startest du auf der Apple Watch ein Rad-Training, geht das Licht an. Endet es, geht das Licht aus. Die Lampe meldet sich dafür als Trittfrequenz-Sensor.

**Inoffizielles Bastelprojekt**, nicht von Lumos. Flashen auf eigene Gefahr.

## Aktueller Stand
- Firmware 10: [`custom_fw_claude/firefly_v10/`](custom_fw_claude/firefly_v10/), fertiges Paket `firefly_v10_dfu.zip`
- Mac-App 1.8: [`mac_app_claude/`](mac_app_claude/)
- Ältere Versionen und Testprogramme liegen daneben.

## Taste
| Taste | Wirkung |
|---|---|
| 1-mal | an, nächster Modus, am Ende aus |
| 2-mal schnell | Akkustand, einmal blinken = 10 % |
| 3-mal schnell | mit der Mac-App verbinden |
| 5-mal schnell | ganz aus |
| 2 s halten, bei Blau loslassen | mit der Mac-App verbinden |
| 5 s halten, bis alle Farben leuchten | Update-Modus |

## Mac-App
Modi, Muster, Tempo und Reihenfolge einstellen, Zuhör-Zeiten aus dem Kalender, Akku-Verlauf und Vorhersage.

```bash
cd mac_app_claude && ./app_bauen.sh
```

## Firmware bauen
Nötig sind `arm-none-eabi-gcc`, Python in `.venv` und das Nordic nRF5 SDK 11.0.0 unter `nordic_sdk/nRF5_SDK_11.0.0/` (nicht enthalten).

```bash
cd custom_fw_claude/firefly_v10 && ./build.sh && ./test_alles.sh
```

`test_alles.sh` führt die gebaute Firmware in einem Simulator aus und braucht das Python-Paket `capstone`.

## Sicherheit
- Nur Pakete aus `firefly_v…` flashen. Sie enthalten den Rückweg in den Update-Modus und ein Zeitlimit.
- Die Original-Firmware liegt aus rechtlichen Gründen nicht bei. Sichere sie dir vorher selbst.
- In Deutschland dürfen Scheinwerfer und Rücklicht nicht blinken (§ 67 StVZO).

## Notizen
- [FINDINGS_claude.md](FINDINGS_claude.md): alles über Hardware, Firmware und Versionen
- [BLUETOOTH_BEFEHLE_claude.md](BLUETOOTH_BEFEHLE_claude.md): Befehle der Original-Firmware
- [ZURUECK_ZUM_ORIGINAL_claude.md](ZURUECK_ZUM_ORIGINAL_claude.md): Original wieder aufspielen
