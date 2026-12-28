<!-- #claude -->
# Back to the original firmware

[Deutsch](ZURUECK_ZUM_ORIGINAL_claude.md) | **English**

This is how you put the Lumos firmware back on the Firefly.

**In short:** get the original file → switch the light to update mode → load the file onto the light with nRF Connect.

> [!WARNING]
> There is no guarantee. First read [what has been tested and what has not](#what-has-been-tested).

## What you need

- an iPhone with the free app **nRF Connect for Mobile** by Nordic Semiconductor
- the light, well charged
- the original file (step 1)

## Step 1: Get the original file

It is best to do this **before** you flash custom firmware for the first time.

The file is not in this repo because it belongs to Lumos. It is inside the official Lumos app for Android.

### Which file is the right one?

Write down your version before the first flash: connect to the light (`FFPVT`) in nRF Connect, then look at **Device Information → Firmware Revision**.

This guide is for **V1.26**:

| | |
|---|---|
| File | `FireflyPVT_V1.2(6).zip` |
| Size | 49971 bytes |
| SHA-256 | `083833002c8832432128351e55036be0eb8c4fe9475406a7e11f9fd21d455877` |

- You have a different version? Then it has not been tested here which file fits. It is best to ask Lumos support.
- Only use files whose name starts with `FireflyPVT`. **Never use files for other Lumos devices**, such as helmets.

### Option A: from your own Android phone

You need an Android phone, a USB cable and a Mac with `adb` (part of Google's "Android SDK Platform-Tools").

1. Install the Lumos app from the Google Play Store.
2. Turn on **USB debugging** in the phone's developer options. Connect it to the Mac and allow the connection.
3. In Terminal, ask where the app is stored:
   ```bash
   adb shell pm path com.lumos.lumostool
   ```
   You will see one or more lines. You need the one that ends in `base.apk`.
4. Copy this file to the Mac. Put in your own path, without the `package:` in front:
   ```bash
   adb pull "/data/app/YOUR_PATH/base.apk" base.apk
   ```
5. Take out the firmware. The single quotes matter because the name contains brackets:
   ```bash
   unzip -j base.apk 'assets/flutter_assets/assets/dfu/FireflyPVT_V1.2(6).zip'
   ```
6. Check the file:
   ```bash
   shasum -a 256 'FireflyPVT_V1.2(6).zip'
   ```
   The long number must match the table above **exactly**. If not, do not flash it.
7. Send the ZIP to the iPhone with AirDrop and save it in "Files". **Do not unpack it.**

This was checked with app version 6.1.0. The file may be missing in other versions. This shows which ones are there:

```bash
unzip -l base.apk 'assets/flutter_assets/assets/dfu/FireflyPVT*'
```

### Option B: without an Android phone

Ask Lumos support for the Firefly firmware. It is not certain that they will give it to you.

Do not download the app from third-party APK sites. You cannot know whether someone has changed the file.

*For the owner of this repo: the same file is kept as a local backup only, at `firmware_backup_claude/RESTORE_Firefly_V1.2.6.zip`.*

## Step 2: Turn on update mode

In update mode the light waits for new firmware. You can tell because the small LED **blinks blue**. The normal light does not work during this time.

**Way 1: with the button** (on the custom firmware)

1. Hold the button. After about 2 seconds the small LED turns blue. Keep holding.
2. After about 5 seconds **all colours** of the small LED light up. Let go.
3. Wait a few seconds. Then it blinks blue.

**Way 2: with the Mac app**

1. Press the button three times quickly. The app connects.
2. Click **Light → Update mode …** and then **Start update mode**.
3. The small LED blinks blue.

**Way 3: if nothing responds**

1. Take the light off the charging pad.
2. Hold the button and put the light on the charging pad **while holding it**.
3. Once the small LED blinks blue, you can let go.

Way 3 is confirmed with the original firmware. It probably also worked after a custom test firmware, but that is not certain.

## Step 3: Flash the original

1. Put the light and the iPhone right next to each other.
2. Open nRF Connect and go to **Scanner**.
3. Look for the light. In update mode it often appears **without a name** or as `DfuTarg`. Tip: the entry with the strongest signal is usually the right one.
4. Tap **Connect**.
5. Tap the **DFU icon**.
6. Choose the ZIP file, not unpacked.
7. Start the update. Do not move the iPhone away **until it reaches 100%**, and keep the app open.

The light then restarts by itself.

## Step 4: Check

- [ ] The light turns on normally with the button.
- [ ] In nRF Connect it is called `FFPVT` again.
- [ ] **Device Information → Firmware Revision** says `V1.26`.
- [ ] The Lumos app finds the light.

## Step 5: Clean up

1. iPhone: Settings → Bluetooth → "Firefly" → **Forget This Device**. From firmware 12 on, do this even if you only paired the iPhone for the battery display.
2. Apple Watch: Settings → Bluetooth → remove "Firefly" there too.

Your own modes, the battery history and the pairings of the custom firmware are gone.

## If something goes wrong

| Problem | What you can do |
|---|---|
| **Light is not found** | Is it really blinking blue? Move closer to the iPhone, turn Bluetooth off and on, scan again. Look for entries without a name. Close the Mac app and the Lumos app. |
| **Transfer stops** | Charge the light. If it still blinks blue, just connect again and restart the update. Otherwise go back to step 2. |
| **Still blinks blue afterwards** | It is still in update mode, so no complete firmware is running. Check the file's checksum and repeat step 3. |
| **Nothing responds** | Charge it for a while first. Then try way 3 from step 2 several times. |
| **Nothing helps** | Last resort: open the light and rewrite the chip through a cable (SWD). This has not been tried here, needs special hardware and can damage the light. |

## What has been tested

| | Status |
|---|---|
| Putting V1.26 back with nRF Connect | worked on **one** light on 18 December 2026 |
| Jumping from custom firmware into update mode | works on the light |
| Holding the button + charging pad (way 3) | confirmed with the original firmware, only assumed with custom firmware |
| Going straight from the custom firmware (10 or newer) back to the original | **no documented test yet** |

The original package only replaces the program part. The bootloader (which provides update mode) and the Bluetooth part stay as they are. That is why you can normally start again after an interrupted update.

**Some risk remains:** if the light can no longer enter update mode, only opening it and using SWD will help.

## Back to the custom firmware

That works too: [guide in the README](README.en.md#try-it-yourself).
