#!/usr/bin/env bash
#claude  Baut die Watch-Licht-Firmware und verpackt sie als DFU-ZIP (flasht nichts).
set -euo pipefail
cd "$(dirname "$0")"
ROOT="../.."; H="$ROOT/nordic_sdk/nRF5_SDK_11.0.0/components/softdevice/s132/headers"
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -fshort-enums -fno-strict-aliasing \
  -fno-tree-loop-distribute-patterns -nostdlib -nostartfiles -DNRF52 -DS132 -DSOFTDEVICE_PRESENT \
  -Wall -Wextra -Werror -Wno-array-bounds -Istub -isystem "$H" -T app.ld -o watch_licht.elf main.c -lgcc
arm-none-eabi-objcopy -O binary watch_licht.elf watch_licht.bin
"$ROOT/.venv/bin/python" "$ROOT/make_dfu_claude.py" build watch_licht.bin -o watch_licht_v2_dfu.zip
