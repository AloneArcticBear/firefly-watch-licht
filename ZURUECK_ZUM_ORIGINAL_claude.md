<!-- #claude -->
# Zurück zur Original-Firmware

**Deutsch** | [English](BACK_TO_ORIGINAL_claude.md)

So kommt die Firmware von Lumos wieder auf die Firefly.

**Kurz:** Original-Datei besorgen → Lampe in den Update-Modus schalten → Datei mit nRF Connect auf die Lampe laden.

> [!WARNING]
> Eine Garantie gibt es nicht. Lies zuerst, [was geprüft ist und was nicht](#was-geprüft-ist).

## Was du brauchst

- ein iPhone mit der kostenlosen App **nRF Connect for Mobile** von Nordic Semiconductor
- die Lampe, gut geladen
- die Original-Datei (Schritt 1)

## Schritt 1: Original-Datei besorgen

Am besten machst du das, **bevor** du zum ersten Mal eine eigene Firmware flashst.

Die Datei liegt nicht in diesem Repo, weil sie Lumos gehört. Sie steckt in der offiziellen Android-App von Lumos.

### Welche Datei passt?

Notiere vor dem ersten Flashen deine Version: in nRF Connect mit der Lampe (`FFPVT`) verbinden, dann **Device Information → Firmware Revision** ansehen.

Diese Anleitung ist für **V1.26**:

| | |
|---|---|
| Datei | `FireflyPVT_V1.2(6).zip` |
| Größe | 49971 Bytes |
| SHA-256 | `083833002c8832432128351e55036be0eb8c4fe9475406a7e11f9fd21d455877` |

- Steht bei dir eine andere Version? Dann ist hier nicht geprüft, welche Datei passt. Frag am besten den Lumos-Support.
- Nimm nur Dateien, die mit `FireflyPVT` anfangen. **Nie Dateien von anderen Lumos-Geräten**, zum Beispiel Helmen.

### Weg A: vom eigenen Android-Handy

Du brauchst ein Android-Handy, ein USB-Kabel und einen Mac mit `adb` (gehört zu Googles „Android SDK Platform-Tools“).

1. Installiere die Lumos-App aus dem Google Play Store.
2. Schalte auf dem Handy in den Entwickleroptionen **USB-Debugging** ein. Schließ es an den Mac an und erlaube die Verbindung.
3. Frag im Terminal, wo die App liegt:
   ```bash
   adb shell pm path com.lumos.lumostool
   ```
   Es erscheinen eine oder mehrere Zeilen. Du brauchst die mit `base.apk` am Ende.
4. Kopiere diese Datei auf den Mac. Setz deinen Pfad ein, ohne das `package:` davor:
   ```bash
   adb pull "/data/app/DEIN_PFAD/base.apk" base.apk
   ```
5. Hol die Firmware heraus. Die einfachen Anführungszeichen sind wichtig, weil der Name Klammern hat:
   ```bash
   unzip -j base.apk 'assets/flutter_assets/assets/dfu/FireflyPVT_V1.2(6).zip'
   ```
6. Prüf die Datei:
   ```bash
   shasum -a 256 'FireflyPVT_V1.2(6).zip'
   ```
   Die lange Zahl muss **genau** so aussehen wie in der Tabelle oben. Wenn nicht: nicht flashen.
7. Schick die ZIP per AirDrop aufs iPhone und sichere sie in „Dateien“. **Nicht entpacken.**

Geprüft wurde das mit der App-Version 6.1.0. In anderen Versionen kann die Datei fehlen. So siehst du, welche da sind:

```bash
unzip -l base.apk 'assets/flutter_assets/assets/dfu/FireflyPVT*'
```

### Weg B: ohne Android-Handy

Frag den Lumos-Support nach der Firmware für die Firefly. Ob du sie bekommst, ist nicht sicher.

Lade die App nicht von fremden APK-Seiten. Dort weißt du nicht, ob jemand die Datei verändert hat.

*Für den Besitzer dieses Repos: Die gleiche Datei liegt als Sicherung nur lokal unter `firmware_backup_claude/RESTORE_Firefly_V1.2.6.zip`.*

## Schritt 2: Update-Modus einschalten

Im Update-Modus wartet die Lampe auf eine neue Firmware. Du erkennst ihn daran, dass die kleine LED **blau blinkt**. Das normale Licht geht dann nicht.

**Weg 1: mit der Taste** (bei der eigenen Firmware)

1. Halte die Taste gedrückt. Nach etwa 2 Sekunden leuchtet die kleine LED blau. Halte weiter.
2. Nach etwa 5 Sekunden leuchten **alle Farben** der kleinen LED. Lass los.
3. Warte ein paar Sekunden. Dann blinkt sie blau.

**Weg 2: mit der Mac-App**

1. Drück die Taste dreimal schnell. Die App verbindet sich.
2. Klick auf **Lampe → Update-Modus …** und dann auf **Update-Modus starten**.
3. Die kleine LED blinkt blau.

**Weg 3: wenn nichts reagiert**

1. Nimm die Lampe vom Ladepad.
2. Halte die Taste gedrückt und leg die Lampe **dabei** aufs Ladepad.
3. Blinkt die kleine LED blau, kannst du loslassen.

Weg 3 ist mit der Original-Firmware bestätigt. Er hat vermutlich auch nach einer eigenen Test-Firmware geklappt, das ist aber nicht sicher.

## Schritt 3: Original flashen

1. Leg Lampe und iPhone direkt nebeneinander.
2. Öffne nRF Connect und geh auf **Scanner**.
3. Such die Lampe. Im Update-Modus steht sie oft **ohne Namen** oder als `DfuTarg` in der Liste. Tipp: Der Eintrag mit dem stärksten Signal ist meistens der richtige.
4. Tipp auf **Connect**.
5. Tipp auf das **DFU-Symbol**.
6. Wähl die ZIP-Datei aus, nicht entpackt.
7. Starte das Update. Leg das iPhone **bis 100 %** nicht weg und lass die App offen.

Die Lampe startet danach von selbst neu.

## Schritt 4: Prüfen

- [ ] Die Lampe geht mit der Taste normal an.
- [ ] In nRF Connect heißt sie wieder `FFPVT`.
- [ ] Unter **Device Information → Firmware Revision** steht `V1.26`.
- [ ] Die Lumos-App findet die Lampe.

## Schritt 5: Aufräumen

1. iPhone: Einstellungen → Bluetooth → „Firefly“ → **Dieses Gerät ignorieren**. Das ist ab Firmware 12 auch nötig, wenn du das iPhone nur für die Akku-Anzeige gekoppelt hast.
2. Apple Watch: Einstellungen → Bluetooth → „Firefly“ ebenfalls entfernen.

Deine eigenen Modi, der Akku-Verlauf und die Kopplungen der eigenen Firmware sind weg.

## Wenn etwas nicht klappt

| Problem | Was du tun kannst |
|---|---|
| **Lampe wird nicht gefunden** | Blinkt sie wirklich blau? Näher ans iPhone gehen, Bluetooth aus- und einschalten, neu scannen. Auf Einträge ohne Namen achten. Mac-App und Lumos-App schließen. |
| **Übertragung bricht ab** | Lampe laden. Blinkt sie noch blau, einfach neu verbinden und noch einmal starten. Sonst zurück zu Schritt 2. |
| **Blinkt danach weiter blau** | Sie ist noch im Update-Modus, es läuft also keine fertige Firmware. Prüfsumme der Datei kontrollieren und Schritt 3 wiederholen. |
| **Nichts reagiert** | Erst einige Zeit laden. Dann Weg 3 aus Schritt 2 mehrmals probieren. |
| **Hilft alles nicht** | Letzter Ausweg: Lampe öffnen und den Chip über ein Kabel (SWD) neu beschreiben. Das ist hier nicht ausprobiert, braucht Spezialgerät und kann die Lampe beschädigen. |

## Was geprüft ist

| | Stand |
|---|---|
| V1.26 mit nRF Connect zurückspielen | hat am 18.12.2026 an **einer** Lampe geklappt |
| Aus eigener Firmware in den Update-Modus springen | funktioniert an der Lampe |
| Taste halten + Ladepad (Weg 3) | mit Original-Firmware bestätigt, mit eigener nur vermutet |
| Direkt von der eigenen Firmware (10 oder neuer) zurück zum Original | **noch nicht dokumentiert ausprobiert** |

Das Original-Paket ersetzt nur den Programmteil. Der Bootloader (er macht den Update-Modus) und der Bluetooth-Teil bleiben, wie sie sind. Deshalb kann man nach einem abgebrochenen Update normalerweise neu anfangen.

**Ein Restrisiko bleibt:** Kommt die Lampe nicht mehr in den Update-Modus, hilft nur noch Öffnen und SWD.

## Wieder zur eigenen Firmware

Das geht auch: [Anleitung in der README](README.md#selbst-ausprobieren).
