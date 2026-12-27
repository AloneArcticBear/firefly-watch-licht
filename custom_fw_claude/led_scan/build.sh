#!/usr/bin/env bash
#claude  Baut die LED-Scan-Firmware und verpackt sie als DFU-ZIP.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="../.."
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -nostdlib \
  -nostartfiles -Wall -Wextra -T app.ld -o led_scan.elf led_scan.c
arm-none-eabi-objcopy -O binary led_scan.elf led_scan.bin
"$ROOT/.venv/bin/python" "$ROOT/make_dfu_claude.py" build led_scan.bin -o led_scan_dfu.zip
