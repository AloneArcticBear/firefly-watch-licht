#!/usr/bin/env bash
#claude  Baut die interaktive LED-Scan-Firmware und verpackt sie als DFU-ZIP.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="../.."
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -nostdlib \
  -nostartfiles -Wall -Wextra -Werror -T app.ld -o led_step.elf led_step.c
arm-none-eabi-objcopy -O binary led_step.elf led_step.bin
"$ROOT/.venv/bin/python" "$ROOT/make_dfu_claude.py" build led_step.bin -o led_step_v2_dfu.zip
