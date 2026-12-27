<!-- #claude -->
# Firefly: Bluetooth-Befehle der Original-Firmware V1.26

Aus dem Maschinencode gelesen (Image = `RESTORE_Firefly_V1.2.6.zip`), **noch nicht an der Lampe getestet.**
Senden an NUS RX `6e400002-...`, Antworten kommen auf TX `6e400003-...`.
Die **Länge muss exakt stimmen** (kein Zeilenende anhängen), denn die Firmware sortiert zuerst nach Länge.

## LED-Kanäle (aus der entpackten Tabelle 0x200020B0)

| Kanal | Pin | Ansteuerung | aktiv bei | Rolle laut Code |
|---|---|---|---|---|
| 0 | P0.29 | an/aus (Software-Dimmen) | LOW | nur in Front-Profilen, vermutlich Anzeige |
| 1 | P0.09 | app_pwm | HIGH | Hauptlicht vorne |
| 2 | P0.10 | PWM | HIGH | Rücklicht/Bremse, Teil 1 |
| 3 | P0.08 | PWM | HIGH | Rücklicht/Bremse, Teil 2 |
| 4 | P0.12 | PWM | HIGH | Hauptlicht hinten |
| 5 | P0.13 | PWM | HIGH | Blinker/Warnblinker |
| 6 | P0.18 | an/aus | HIGH | unklar |
| 7 | P0.30 | app_pwm | LOW | vermutlich Statusanzeige |
| 8 | P0.31 | an/aus (Software-Dimmen) | LOW | vermutlich Statusanzeige |

Farben und Positionen stehen nicht im Code.

## A) Nur lesen (ändert nichts)

| Befehl | Antwort |
|---|---|
| `BL` | Akku in %, z. B. `BL:087` |
| `BS` | Bremslicht-Funktion an (`BO:...`) / aus (`BC:...`) |
| `BB` | gespeicherter Wert, Bedeutung unklar |
| `PROFILE ??` | aktives Profil |
| `VERH` | Hardware-/Build-Datum |

## B) Wirkt sofort, wird nicht gespeichert (Lampe muss eingeschaltet sein)

Zwei Zeichen: Blinker `O` aus, `L` links, `R` rechts, `E` Warnblinker + Bremse `K` an, `N` aus.

| Befehl | Wirkung |
|---|---|
| `EN` | Warnblinker: nur Kanal 5, 250 ms an / 250 ms aus |
| `LN` / `RN` | Blinker, aber nur wenn das Profil links bzw. rechts ist; endet nach 45 s |
| `OK` | Kanäle 2, 3, 4 auf 100 %; nur in Profil 00/04/05/06 und bei aktiver Bremslicht-Funktion |
| `ON` | alles zurück auf normal |
| `POWEROFF` | Lampe ausschalten |

## C) Wird gespeichert (überschreibt deine App-Einstellungen)

**Modus wählen** (5 Bytes): `f` + Ziffer `0`-`2` + 3 beliebige Bytes. Andere Ziffern NICHT senden, sie werden nicht geprüft.

**Helligkeit** (4 Bytes): `42 4D <Modus 00-05> <Prozent 00-64 hex>`. Die Firmware begrenzt zusätzlich selbst.

**Eigenes Muster pro Kanal** (5 Bytes): `46 <Modus*32 + Kanal> <b0> <b1> <b2>`
- b0 zuerst (niederwertig). 24 Bit = 12 Schritte zu je 2 Bit, ein Durchlauf ca. 2 s.
- Pro Schritt: `00` aus, `11` ganz an, `01`/`10` kurzer Blitz.
- Nur Modus 0-5 verwenden. Kanal `1F` setzt Kanal 1 und 4 zugleich.
- Abgespielt werden nur Kanal 1 (Front-Profile) sowie 2, 3, 4 (Rück-Profile und Default).
  Für 0 und 5-8 wird das Muster gespeichert, aber nirgends als Muster abgespielt.
- Der Befehl wechselt zugleich in den angegebenen Modus.

Werkseinstellung der Muster (ungenannte Kanäle = 0):

| Modus | Helligkeit | Kanal 1 | Kanal 2 | Kanal 3 | Kanal 4 |
|---|---|---|---|---|---|
| 0 | 40 % | FFFFFF | 0 | 0 | FFFFFF |
| 1 | 50 % | 550550 | 0 | 0 | 001001 |
| 2 | 20 % | 001001 | 550550 | 550550 | FFFFFF |

Ich habe keinen Befehl gefunden, der die aktuellen Muster ausliest. Vorher in der Lumos-App notieren!

**Profil** (10 Zeichen): `PROFILE 00` Default, `01` Front, `02` FrontLeft, `03` FrontRight, `04` Rear,
`05` RearLeft, `06` RearRight, `07` LeftOnly, `08` RightOnly.

**Bremslicht-Funktion**: `BO` an, `BC` aus.

## D) Finger weg

| Befehl | Grund |
|---|---|
| jede Nachricht mit genau **6 Bytes** | kann als Adresse einer gekoppelten Gegenstelle gespeichert werden |
| `DEL REMOTES`, `NETID ...`, `NETID RESET`, `PAIRING-Y/N`, `TPAIR` | verändert Kopplungen/Netzwerk |
| `TWSN...` | überschreibt die Seriennummer |
| `TGW...`, `TREST`, 8 Bytes mit `X`/`Y`/`Z`/`T` am Anfang | verstellt die Sensor-Kalibrierung |
| `TESTT`, `TSHUT`, `NO_PR`, `POWERON0/1`, `POWEROFF0/1` | Werkstest bzw. Ein-/Ausschaltverhalten |
| Schreiben auf den DFU-Dienst `00001530-...` | startet den Update-Modus |

## Erster Muster-Test (2026-12-27) — nur Modus 0, Kanäle 1 und 4

Byte 2 = Modus*32 + Kanal. Modus 0 → Kanal 1 = `01`, Kanal 4 = `04`.
Musterwert 24 Bit = 12 Schritte à 2 Bit, b0 zuerst (niederwertig).

**Langsames Blinken** (Schritte 0–5 an, 6–11 aus) = Wert `0x000FFF` → b0=FF, b1=0F, b2=00:
```
46 01 FF 0F 00      # Kanal 1 (Hauptlicht vorne), blinkt, schaltet auf Modus 0
46 04 FF 0F 00      # Kanal 4 (Hauptlicht hinten), blinkt
```

**Zurück auf Werkseinstellung Modus 0** (beide Kanäle = Dauerlicht `0xFFFFFF`):
```
46 01 FF FF FF      # Kanal 1 zurück
46 04 FF FF FF      # Kanal 4 zurück
```

Hinweise:
- Der `F`-Befehl schaltet die Lampe zugleich auf den angegebenen Modus (hier 0).
- Welcher Kanal sichtbar leuchtet, hängt vom Profil ab (vorne → Kanal 1, hinten/Default → 2/3/4).
  Deshalb beide Hauptkanäle setzen; einer davon ist aktiv.
- Werkswerte Modus 0 (falls mehr Kanäle zurückgesetzt werden müssen): Kanal 1 und 4 = FFFFFF,
  alle anderen = 000000. Helligkeit Modus 0 ab Werk 40 %.

## Offene Frage (2026-12-27): Muster-Bytes → sichtbarer Effekt
Beobachtung an der Lampe: Wert `0x000FFF` und `0x000033` auf Modus 0 / Kanal 1 ergaben
denselben sichtbaren Effekt (schnelles Dauerblinken). Mein Modell "12 Schritte à 2 Bit,
00=aus/11=an/01-10=Blitz, Periode ~2 s über RTC1.COUNTER" passt also NICHT zur Beobachtung.
Mögliche Ursachen: (a) Kanal 1 ist im aktiven Profil gar nicht der sichtbare Kanal;
(b) Modus 0 spielt kein Custom-Muster, sondern ein festes Verhalten; (c) Bit→Zeit-Mapping anders.
Nächster Schritt: empirisch messen mit Voll-aus `46 01 00 00 00` vs. Dauerlicht `46 01 FF FF FF`.
