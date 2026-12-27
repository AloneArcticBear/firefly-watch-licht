<!-- #claude -->
# 🚲 Firefly: a bike light that turns on with your Apple Watch

[Deutsch](README.md) | **English**

**Start a workout on the watch, the light turns on. End the workout, the light turns off.**

This project consists of custom firmware for the *Lumos Firefly* bike light and a Mac app to set it up.

**[⬇️ Download the ready-made firmware and Mac app](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11)**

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
- **Completely off:** no light and no radio until you press the button or put the light on the charging pad
- **Charging display:** on the charging pad the light shows how full it is
- **App in five languages:** German, English, French, Spanish and Italian. It uses the language of your Mac, and you can change it under "General"
- **Back to the original:** [a guide](#back-to-the-original) to putting the Lumos firmware back on

| Listening by calendar | Battery history |
|---|---|
| ![Times from the calendar](bilder_claude/kalender.png) | ![Battery history](bilder_claude/akku.png) |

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

## While charging

1. Put the light on the charging pad. All LEDs blink the battery level dimly, one time through: **one blink = 10%**. If you put it on again shortly afterwards, this does not repeat right away (at most once per hour).
2. After that the small LED shows how far it is:

| Small LED | Battery |
|---|---|
| 🔴 blinks red | below 30% |
| 🟡 blinks yellow | 30 to 79% |
| 🟢 blinks green | 80 to 94% |
| 🟢 stays green | 95% and above |

**Read it without pairing:** on the charging pad the light broadcasts its battery level to everyone nearby.

- **Mac app:** it shows "Charging: 50%", even without a connection. The app has to be open.
- **iPhone:** in nRF Connect, under "Scanner", the light is then called "Firefly 50 %", for example.
- While this is running, the watch cannot find the light. Take it off the pad or press the button and it is findable again.
- For the first 2 minutes after a button press the broadcast pauses.
- The light does not appear in the iPhone's Batteries widget.

If the Mac app is connected, it shows a bar while charging and "About +x% since it was put on the pad".

## Try it yourself

**You need:** a Lumos Firefly, an iPhone with the free app *nRF Connect for Mobile*, an Apple Watch and a Mac with macOS 14 or later. It has only been tested with a single light (original firmware V1.26).

**Before you start:** get the original firmware and write down your version. [Here is how](BACK_TO_ORIGINAL_claude.md#step-1-get-the-original-file). It is not included here because it belongs to Lumos. Without it you cannot go back to the original.

1. Charge the light.
2. Download `firefly_v11_dfu.zip` from the [release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11) to your iPhone. Do not unpack it.
3. Connect to the light in nRF Connect (it is called `FFPVT`), tap the DFU icon and choose the file. Already have an older custom firmware on it? Then first hold the button for 5 s until all colours light up. After that the light often appears without a name or as `DfuTarg`.
4. Press the button once briefly. The light must turn on.
5. Download `Firefly-Mac-App-1.9.zip` from the [release](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v11), unpack it and open `Firefly_1.9.app` (Mac with Apple chip). macOS blocks the first start: System Settings → Privacy & Security → "Open Anyway". Or build it yourself, Apple's Command Line Tools are enough:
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

Putting V1.26 back worked on one light. Going back directly from firmware 10 or 11 has no documented test yet.

## Safety

- **Firmware 11 has only been tested in the simulator so far**, not yet on a real light. New compared to firmware 10 are the charging display and the battery broadcast. Firmware 10 runs on the light; you can find it in [release v10](https://github.com/AloneArcticBear/firefly-watch-licht/releases/tag/v10).
- Only flash packages from `firefly_v…`. The other folders are old experiments.
- The firmware has a built-in way back to update mode: hold the button for 5 s. If the light is not used for a long time (30 days, or 90 days when completely off), it enters update mode by itself. After flashing this already happens after 60 minutes if you never press the button.
- The light's bootloader and Bluetooth part are not overwritten. Some risk still remains.
- **Germany:** front and rear lights on a bicycle must not blink (§ 67 StVZO). Other countries have their own rules.

## For tinkerers

Most of these files are in German.

| Folder / file | Contents |
|---|---|
| [`custom_fw_claude/firefly_v11/`](custom_fw_claude/firefly_v11/) | current firmware in C, simulator and tests |
| [`mac_app_claude/`](mac_app_claude/) | Mac app in SwiftUI |
| [`FINDINGS_claude.md`](FINDINGS_claude.md) | everything about hardware, pins and versions |
| [`BLUETOOTH_BEFEHLE_claude.md`](BLUETOOTH_BEFEHLE_claude.md) | commands of the original firmware |
| [`BACK_TO_ORIGINAL_claude.md`](BACK_TO_ORIGINAL_claude.md) | back to the original |

Build and test the firmware:

```bash
cd custom_fw_claude/firefly_v11 && ./build.sh && ./test_alles.sh
```

You need `arm-none-eabi-gcc`, a Python environment in `.venv` with `capstone`, and the Nordic nRF5 SDK 11.0.0 in `nordic_sdk/nRF5_SDK_11.0.0/`. The tests run the real firmware in a simulator, with a simulated watch, iPhone and Mac.
