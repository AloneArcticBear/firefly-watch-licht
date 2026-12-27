#!/usr/bin/env bash
#claude  Baut die Rueckweg-Test-Firmware und verpackt sie als DFU-ZIP (flasht nichts).
set -euo pipefail
cd "$(dirname "$0")"
ROOT="../.."
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -nostdlib \
  -nostartfiles -Wall -Wextra -Werror -T app.ld -o dfu_return_test.elf dfu_return_test.c
arm-none-eabi-objcopy -O binary dfu_return_test.elf dfu_return_test.bin
"$ROOT/.venv/bin/python" "$ROOT/make_dfu_claude.py" build dfu_return_test.bin -o UNGETESTET_dfu_return_test.zip
