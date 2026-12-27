#!/usr/bin/env bash
#claude  Baut die GPIO-Scan-Firmware und verpackt sie als DFU-ZIP.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="../.."   # Projektwurzel (fuer make_dfu + venv)

CC=arm-none-eabi-gcc
OBJCOPY=arm-none-eabi-objcopy
FLAGS="-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -nostdlib -nostartfiles -Wall -ffunction-sections -fdata-sections"

echo "==> Kompiliere ..."
$CC $FLAGS -T nrf52810_app.ld -Wl,--gc-sections -o gpio_scan.elf gpio_scan.c
$OBJCOPY -O binary gpio_scan.elf gpio_scan.bin

echo "==> ELF-Check (Vektortabelle):"
arm-none-eabi-objdump -h gpio_scan.elf | sed -n '1,12p'
echo "   .bin Groesse: $(wc -c < gpio_scan.bin) Bytes"
echo "   Vektortabelle (SP, Reset):"
xxd gpio_scan.bin | head -1

echo "==> Verpacke als DFU-ZIP ..."
"$ROOT/.venv/bin/python" "$ROOT/make_dfu_claude.py" build gpio_scan.bin -o gpio_scan_dfu.zip

echo "==> Fertig: custom_fw_claude/gpio_scan/gpio_scan_dfu.zip"
