#!/usr/bin/env bash
#claude  Fuehrt alle Simulator-Teile gleichzeitig aus (flasht nichts).
cd "$(dirname "$0")"; D=$(mktemp -d); T="phone rescue mac limits watch times plan phase akku lernen aus tasten verlauf laden ansage iphone koppeln reserve reserve_mehr fahrten"
for t in $T; do ( ../../.venv/bin/python emu_claude.py firefly_v14.elf $t > $D/$t 2>&1; echo $? > $D/$t.rc ) & done; wait
O=$(mktemp -d); H=../../nordic_sdk/nRF5_SDK_11.0.0/components/softdevice/s132/headers
clang -O2 -w -D_FORTIFY_SOURCE=0 -fshort-enums -DNRF52 -DS132 -DSOFTDEVICE_PRESENT -Istub -I"$H" lernen_claude.c -o "$O/l"      # 40 Tage mit nachgebautem Akku: Zufall, Verbrauch, Ruhestrom, Minuten
for a in "1 150 1 60" "2 300 1 60" "3 80 1 60" "4 220 1 30" "5 150 3 60" "6 500 1 45" "7 300 1 150"; do ( "$O/l" $a > "$O/${a%% *}.txt" || touch "$O/schlecht" ) & done; 
clang -O2 -w -D_FORTIFY_SOURCE=0 -fshort-enums -DNRF52 -DS132 -DSOFTDEVICE_PRESENT -Istub -I"$H" reserve_claude.c -o "$O/r"      # Akku leer fahren, mit und ohne Reserve
for a in "150 0.12 1" "400 0.12 0" "80 0.3 0" "300 0 1" "150 0.5 1"; do ( "$O/r" $a > "$O/r${a// /_}.txt" || touch "$O/schlecht" ) & done; wait; cat "$O"/*.txt | grep Verbrauch
r=0; [ -e "$O/schlecht" ] && { echo "!! lernen_claude"; r=1; }; rm -rf "$O"; for t in $T; do grep -E "^OK" $D/$t; if [ "$(cat $D/$t.rc)" != 0 ]; then r=1; echo "!! $t:"; tail -1 $D/$t; grep -E "line [0-9]+, in t_" $D/$t | tail -1; fi; done; rm -rf "$D"; [ $r = 0 ] && echo "ALLE OK"; exit $r
