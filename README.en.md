<!-- #claude -->
# 🚲 Firefly: a bike light that turns on with your Apple Watch

[Deutsch](README.md) | **English**

**Start a workout on the watch, the light turns on. End the workout, the light turns off.**

This project consists of custom firmware for the *Lumos Firefly* bike light and a Mac app to set it up.

**[⬇️ Download the ready-made firmware and Mac app](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16)**

![Mac app: setting up a light mode](bilder_claude/modus.png)

> [!WARNING]
> Unofficial hobby project, not made by Lumos. Flash at your own risk: the light can break.

## The goal

It is easy to forget to turn on the light by hand before every ride. You start the cycling workout on the watch anyway. So the watch should turn on the light too, without an extra app on the watch or iPhone.

## What it can do

- **Automatically on and off** with the cycling workout on the Apple Watch
- **Your own light modes:** five LEDs you can set one by one, with 11 patterns, brightness, speed and offset
- **Save power:** the light only listens for the watch at certain times, if you like based on the timetable in your calendar
- **Battery at a glance:** level, history of the last 7 days, a warning and a forecast for tomorrow
- **Battery reserve:** if the battery runs low on the road, the light slowly gets dimmer, down to 30% at most. That way it does not go off suddenly
- **Ride list:** the Mac app shows when and how long you rode with light and roughly how much battery it used
- **Power use per mode:** the Mac app shows roughly how much battery each light mode uses and how long it will still last
- **Brake light and turn signals:** the light can receive the radio signals of a Lumos remote. This is off by default. [Here is how](#brake-light-and-turn-signals)
- **Own name and several lights:** each Firefly can have its own name, and the app keeps their settings apart. [Here is how](#name-and-several-lights)
- **Share modes:** save light modes as a file and load them again
- **Completely off:** no light and no radio until you press the button or put the light on the charging pad
- **Charging display:** on the charging pad the light shows how full it is
- **Battery on the iPhone:** the light reports its battery to the paired iPhone. [Here is how](#battery-on-the-iphone)
- **App in five languages:** German, English, French, Spanish and Italian. It uses the language of your Mac, and you can change it under "General"
- **Back to the original:** [a guide](#back-to-the-original) to putting the Lumos firmware back on

| Listening by calendar | Battery history |
|---|---|
| ![Times from the calendar](bilder_claude/kalender.png) | ![Battery history](bilder_claude/akku.png) |

| Power use per mode | Ride list |
|---|---|
| ![Power use per mode](bilder_claude/verbrauch.png) | ![Ride list in the Mac app](bilder_claude/fahrten.png) |

*The pictures show sample data and the German version of the app.*

## How it works

```mermaid
flowchart LR
    U["⌚ Apple Watch<br>cycling workout"] -- "connects to the<br>cadence sensor" --> L["💡 Firefly<br>with custom firmware"]
    M["💻 Mac app"] -- "modes, times, clock" --> L
    L -- "battery, history, status" --> M
```

1. Over Bluetooth, the light pretends to be a **cadence sensor**. The Apple Watch supports such sensors out of the box.
2. When a cycling workout starts, the watch asks the sensor for data. That tells the light: turn on.
3. When the workout ends, the watch stops asking. Light off.

You only need the Mac app for setting things up. After that everything works without the Mac.

## The button

| Button | What happens |
|---|---|
| press once | light on, next mode, off at the end |
| 2 quick presses | battery level: one blink = 10% |
| 3 quick presses | connect to the Mac app |
| 5 quick presses | completely off |
| hold 2 s, let go at blue | connect to the Mac app |
| hold 5 s until all colours light up | update mode |

## Battery reserve and rides

**Battery reserve** (from firmware 14):

- Below about 30%, while the light is on, it estimates how long the battery will last in this mode.
- If that is less than an hour, the light gets dimmer in small steps, down to 30% of the brightness you set at most. It only goes off when the battery is really empty.
- It does not get brighter again by itself during the ride. The light estimates again the next time you turn it on, after a mode change and while charging.
- How much longer the light really lasts this way has not been measured on a real light yet.

**Rides** (from firmware 14):

- The light remembers the last 66 rides. Breaks of up to 5 minutes belong to the same ride, less than 3 minutes of light does not count.
- The list is in the Mac app on the "Rides" page. It stays in the light and is not sent anywhere.
- The battery use is an estimate, so it says "about".
- After a restart, the light only knows the time again once it connects to the app. Rides before that may stay without a time.

## Power use per mode

From version 1.15, on the "Power use" page of the Mac app:

- For each mode it shows roughly how many percent of battery it uses per hour. This starts as an estimate; after longer use the light measures it.
- Below that you see which mode was on, when and for how long. The light remembers the last 66 entries.
- The history on the "Battery" page marks when the light was on and in which mode.
- For tinkering there is a debug mode on the "Light" page. On the "Battery" page it shows the raw battery voltage and, from version 1.16, also what the light measures and how that becomes volts (calculated, not compared with a meter).

## Name and several lights

From version 1.16, with the Mac app:

- **Rename:** on the "Light" page, type the name and click **Rename**. 12 characters at most; letters with accents count double, emojis usually four times. The iPhone and watch may keep showing the old name for a while.
- **Several Fireflys:** if more than one is in connect mode, the app asks "Which light?". Switch with **Other light** at the top right. Each light keeps its own settings. This has only been tested with simulated lights, not with two real ones.

## Share modes

Next to "Add mode" there is a share button. Use it to save one or all modes as a file, or to load some. Before you apply them, the app shows what is in the file. Loaded modes are only stored on the light after you save them to the light.

## Brake light and turn signals

From version 1.15 the light can receive the brake, turn signals and group mode of a Lumos remote (the newer Bluetooth kind, not the old Lumos radio).

> [!WARNING]
> Do not rely on this in traffic. Keep using hand signals when you turn.

1. Connect the light to the Mac app (press the button three times quickly).
2. On the "Signals" page, click **Pair remote**. The light searches for 60 seconds.
3. Start pairing on the remote and hold it right next to the light.
4. Set where the light is mounted: left, middle or right. In the middle it only shows the brake light and hazard lights.

- The brake light and turn signals only appear while the light is on.
- Listening uses some battery. How much has not been measured yet. You can turn it off on the "Signals" page.
- **Tested** so far only with an ESP32 that imitates the remote: pairing, brake and turn signals work on a real light. It has not been tested with a real Lumos remote.
- No remote? The [program for the ESP32](esp32_fernbedienung_claude/README_claude.md) (in German) is included. It is only meant for testing with your own light.

## Battery signal while the light is on

From version 1.15 the light also broadcasts its battery level while it is on, even while the watch is connected. In nRF Connect, under "Scanner", it is then called "Firefly 50 %", for example. The iPhone itself does not show the battery during a workout, because the light is then connected to the watch.

## While charging

1. Put the light on the charging pad. All LEDs blink the battery level dimly, one time through: **one blink = 10%**. If you put it on again shortly afterwards, this does not repeat right away (at most once per hour).
2. After that the small LED shows how far it is:

| Small LED | Battery |
|---|---|
| 🔴 blinks red | below 30% |
| 🟡 blinks yellow | 30 to 79% |
| 🟢 blinks green | 80 to 94% |
| 🟢 stays green | 95% and above |

> [!IMPORTANT]
> Was the battery completely empty? Then press the button once after putting the light on the pad, and turn the light off again. Otherwise the light enters update mode after 60 minutes for safety reasons (it blinks blue).

**Read it without pairing:** on the charging pad the light broadcasts its battery level to everyone nearby.

- **Mac app:** it shows "Charging: 50%", even without a connection. The app has to be open.
- **iPhone:** in nRF Connect, under "Scanner", the light is then called "Firefly 50 %", for example.
- While this is running, the watch cannot find the light. Take it off the pad or press the button and it is findable again.
- For the first 2 minutes after a button press the broadcast pauses.
- The broadcast only runs while the iPhone is **not** connected to the light. If it is connected, the Mac app no longer shows the charge without a connection. The level should then be on the iPhone: [Battery on the iPhone](#battery-on-the-iphone).

If the Mac app is connected, it shows a bar while charging and "About +x% since it was put on the pad".

## Battery on the iPhone

From firmware 12 on, the light reports its battery to the paired iPhone. It should then appear under Settings → Bluetooth and in the Batteries widget.

> [!NOTE]
> It worked with one light and one iPhone: the battery level is shown. Apple does not promise this for home-made devices, though. You may only see the Bluetooth symbol next to the battery level, and no charging symbol.

**Pair once (from firmware 13, with the Mac app):**

1. iPhone: open Settings → Bluetooth. Is "Firefly" already listed? Then tap the (i) and choose **Forget This Device**.
2. Connect the light to the Mac app (press the button three times quickly) and click **Pair iPhone** on the "Light" or "Battery" page. The small LED blinks purple.
3. Within the next **3 minutes**, tap "Firefly" under "Other Devices" on the iPhone and confirm **Pair**. When the LED turns green, it worked.

This works with and without the charging pad. Pressing the button on the light cancels pairing.

<details>
<summary>Without the Mac app, or with firmware 12</summary>

1. iPhone: open Settings → Bluetooth. Is "Firefly" already listed? Then tap the (i) and choose **Forget This Device**.
2. Is the Mac app connected? Then click "Done" there first. After that, press the button on the light twice quickly. It blinks the battery level.
3. Put the light on the charging pad and wait **2 minutes**. Until then it still belongs to the watch. Don't press anything meanwhile, or the wait starts again.
4. Within the next **4 minutes**, tap "Firefly" under "Other Devices" (the percentage is not always shown there) and confirm **Pair**. Too late? Repeat from step 2.

</details>

After that the iPhone normally connects by itself when the light is on the charging pad. If not, tap the light in the Bluetooth settings.

**When is the light connected to the iPhone?**

| What turns the light on | Connection to the iPhone |
|---|---|
| Cycling workout on the Apple Watch | only on the charging pad. Off the pad, the light belongs to the watch again. iPhone notifications do not turn on the light. |
| iPhone notification | all the time, even without the charging pad |

With the watch as the trigger, the connection on the pad pauses while the light or a workout is on, and for 2 minutes after a button press.

## Try it yourself

**You need:** a Lumos Firefly, an iPhone with the free app *nRF Connect for Mobile*, an Apple Watch and a Mac with macOS 14 or later. It has only been tested with a single light (original firmware V1.26).

**Before you start:** get the original firmware and write down your version. [Here is how](BACK_TO_ORIGINAL_claude.md#step-1-get-the-original-file). It is not included here because it belongs to Lumos. Without it you cannot go back to the original.

1. Charge the light.
2. Download `Firefly-Firmware-1.16.zip` from the [release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16) to your iPhone. Do not unpack it.
3. Connect to the light in nRF Connect (it is called `FFPVT`), tap the DFU icon and choose the file. Already have an older custom firmware on it? Then first hold the button for 5 s until all colours light up. After that the light often appears without a name or as `DfuTarg`.
4. Press the button once briefly. The light must turn on.
5. Download `Firefly-Mac-App-1.16.zip` from the [release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v1.16), unpack it and open `Firefly_1.16.app` (Mac with Apple chip). macOS blocks the first start: System Settings → Privacy & Security → "Open Anyway". If macOS then asks about Bluetooth, click "Allow", otherwise the app cannot find the light. From version 1.16 the app tells you if that question is still open. Or build it yourself, Apple's Command Line Tools are enough:
   ```bash
   cd mac_app_claude && ./app_bauen.sh
   ```
6. Press the button three times quickly. The app connects.
7. Under "General", choose **Cycling workout on the Apple Watch**, save and click "Done".
8. On the watch: Settings → Bluetooth → Firefly.

## Back to the original

Want the Lumos firmware back? In short:

1. **Get the original file.** It is inside the Lumos app for Android. For V1.26 it is called `FireflyPVT_V1.2(6).zip`.
2. **Turn on update mode:** hold the button for 5 s until all colours of the small LED light up, then let go. Shortly after, it blinks blue.
3. **Flash:** connect to the light in nRF Connect, tap the DFU icon, choose the ZIP and wait until 100%.
4. **Clean up:** remove "Firefly" from the Bluetooth devices on the iPhone and Apple Watch.

**[➡️ Detailed guide with troubleshooting](BACK_TO_ORIGINAL_claude.md)**

Putting V1.26 back worked on one light. Going back directly from the custom firmware (10 or newer) has no documented test yet.

## Safety

- **Version 1.16 runs on a real light.** The new features (name, several lights, sharing modes, measurements) have not been confirmed there one by one yet; they are tested in the simulator. Confirmed with version 1.15: light and button, the way into update mode, the cycling workout on the watch, the Mac app, the battery signal while the light is on, and pairing, brake and turn signals with the ESP32. Confirmed with firmware 12: charging is detected, the iPhone pairs and shows the battery. The battery reserve and the "Pair iPhone" button have only been tested in the simulator so far. [Firmware 10](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v10) has been in use for longer.
- Only flash packages from `firefly_v…`. The other folders are old experiments.
- The firmware has a built-in way back to update mode: hold the button for 5 s. If the light is not used for a long time (30 days, or 90 days when completely off), it enters update mode by itself. After flashing, or if the battery was completely empty, this already happens after 60 minutes if you never press the button.
- The light's bootloader and Bluetooth part are not overwritten. Some risk still remains.
- **Germany:** front and rear lights on a bicycle must not blink (§ 67 StVZO). Other countries have their own rules.

## For tinkerers

Most of these files are in German.

| Folder / file | Contents |
|---|---|
| [`custom_fw_claude/firefly_v16/`](custom_fw_claude/firefly_v16/) | current firmware in C, simulator and tests |
| [`mac_app_claude/`](mac_app_claude/) | Mac app in SwiftUI |
| [`esp32_fernbedienung_claude/`](esp32_fernbedienung_claude/README_claude.md) | test remote for the ESP32 |
| [`FINDINGS_claude.md`](FINDINGS_claude.md) | everything about hardware, pins and versions |
| [`BLUETOOTH_BEFEHLE_claude.md`](BLUETOOTH_BEFEHLE_claude.md) | commands of the original firmware |
| [`BACK_TO_ORIGINAL_claude.md`](BACK_TO_ORIGINAL_claude.md) | back to the original |

Build and test the firmware:

```bash
cd custom_fw_claude/firefly_v16 && ./build.sh && ./test_alles.sh
```

You need `arm-none-eabi-gcc`, a Python environment in `.venv` with `capstone`, and the Nordic nRF5 SDK 11.0.0 in `nordic_sdk/nRF5_SDK_11.0.0/`. The tests also compare with version 1.15, so run `custom_fw_claude/firefly_v15/build.sh` first. They run the real firmware in a simulator, with a simulated watch, iPhone and Mac.
