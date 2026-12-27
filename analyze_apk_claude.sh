#!/usr/bin/env bash
#claude
# APK-Analyse fuer das Lumos/LumenLabs Firefly.
# Dekompiliert eine APK mit jadx und durchsucht den Quellcode nach dem
# BLE-Steuerprotokoll (Nordic-UART-UUID, Write-Aufrufe, Befehls-Bytes).
#
# Nutzung:
#   ./analyze_apk_claude.sh apk_analysis_claude/incoming/lumos.apk
#
# Die APK wird nur gelesen/dekompiliert, nie ausgefuehrt.

set -euo pipefail

INPUT="${1:-}"
if [[ -z "$INPUT" || ! -f "$INPUT" ]]; then
  echo "Nutzung: $0 <pfad-zur .apk / .xapk / .apkm>"
  echo "Lege die Datei z. B. unter apk_analysis_claude/incoming/ ab."
  exit 1
fi

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT="$ROOT/apk_analysis_claude/decompiled"
EXTRACT="$ROOT/apk_analysis_claude/extracted"
REPORT="$ROOT/apk_analysis_claude/report_claude.txt"

# XAPK/APKM/ZIP sind Container mit mehreren .apk drin -> auspacken
APKS=()
case "$INPUT" in
  *.xapk|*.apkm|*.zip)
    echo "==> Container erkannt, entpacke $INPUT ..."
    rm -rf "$EXTRACT"; mkdir -p "$EXTRACT"
    unzip -q -o "$INPUT" -d "$EXTRACT"
    oldIFS="$IFS"; IFS=$'\n'
    APKS=($(find "$EXTRACT" -name '*.apk' | sort))
    IFS="$oldIFS"
    if [[ ${#APKS[@]} -eq 0 ]]; then
      echo "Keine .apk im Container gefunden."; exit 1
    fi
    echo "   gefundene APKs: ${#APKS[@]}"
    printf '   - %s\n' "${APKS[@]##*/}"
    ;;
  *.apk)
    APKS=("$INPUT")
    ;;
  *)
    echo "Unbekanntes Format: $INPUT"; exit 1
    ;;
esac

echo "==> Dekompiliere mit jadx (kann 1-3 Min dauern) ..."
rm -rf "$OUT"
mkdir -p "$OUT"
# Alle APKs zusammen an jadx geben; der Java-Code steckt in der base.apk,
# Splits liefern ggf. Ressourcen/Native-Libs. Fehler einzelner Klassen ignorieren.
jadx --show-bad-code -d "$OUT" "${APKS[@]}" >/dev/null 2>&1 || true
echo "==> Fertig. Quellen unter: $OUT/sources"

SRC="$OUT/sources"
[[ -d "$SRC" ]] || SRC="$OUT"

echo "==> Durchsuche nach Protokoll-Hinweisen -> $REPORT"
{
  echo "# APK-Analyse-Report  ($(date))"
  echo "# Quelle: $INPUT"
  echo "# APKs: ${APKS[*]##*/}"
  echo

  echo "=================================================================="
  echo "1) Nordic-UART-UUIDs (6e4000xx)  -- das Steuer-Interface"
  echo "=================================================================="
  grep -rniE "6e4000(01|02|03)" "$SRC" 2>/dev/null | head -40 || echo "(keine Treffer)"
  echo

  echo "=================================================================="
  echo "2) Characteristic-Write-Aufrufe  -- hier gehen Befehle raus"
  echo "=================================================================="
  grep -rniE "writeCharacteristic|setValue\(|writeValue|writeType|GATT_WRITE" "$SRC" 2>/dev/null | head -40 || echo "(keine Treffer)"
  echo

  echo "=================================================================="
  echo "3) Steuer-Wortschatz (an/aus/Helligkeit/Modus/Befehl)"
  echo "=================================================================="
  grep -rniE "firefly|lumos|lumen|brightness|turnOn|turnOff|\\bmode\\b|\\bcmd\\b|command|flash|blink|\\bLED\\b" "$SRC" 2>/dev/null | head -60 || echo "(keine Treffer)"
  echo

  echo "=================================================================="
  echo "4) Byte-Array-/Hex-Konstanten in der Naehe von 'write'"
  echo "=================================================================="
  grep -rniE "byte\\[\\]|\\(byte\\)\\s*0x|new byte" "$SRC" 2>/dev/null | head -40 || echo "(keine Treffer)"
  echo

  echo "=================================================================="
  echo "5) Dateien, die die UART-UUID erwaehnen (hier weitersuchen!)"
  echo "=================================================================="
  grep -rliE "6e400001|NordicUART|UartService|RxCharacteristic|TxCharacteristic" "$SRC" 2>/dev/null | head -20 || echo "(keine Treffer)"
} > "$REPORT"

echo
echo "================= KURZ-ERGEBNIS ================="
echo "UART-UUID-Treffer : $(grep -rciE '6e4000(01|02|03)' "$SRC" 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')"
echo "Write-Aufrufe     : $(grep -rciE 'writeCharacteristic|setValue\(' "$SRC" 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')"
echo
echo "Voller Report:  $REPORT"
echo "Schick mir den Report (oder die unter Punkt 5 genannten Dateien) -"
echo "dann lese ich die Befehls-Bytes heraus."
