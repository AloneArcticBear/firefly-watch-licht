#!/usr/bin/env bash
#claude  Fuehrt alle Pruefungen aus, 3 gleichzeitig (flasht nichts). "test_alles.sh 2/6" macht nur das zweite Sechstel.
cd "$(dirname "$0")" || exit 1
if [ "$1" = _ ]; then      # ein einzelner Teil, Aufruf von unten; die Zeilen mit OK kommen in die Datei
  n=${3//:/ }; case $3 in v:*) ../../.venv/bin/python emu_claude.py firefly_v16.elf vergleich ${3#v:} > "$2/$3" 2>&1;; l:*|r:*|f:*|n:*) "$2/${3%%:*}" ${n#* } > "$2/$3" 2>&1;; *) ../../.venv/bin/python emu_claude.py firefly_v16.elf $3 > "$2/$3" 2>&1;; esac; echo $? > "$2/$3.rc"; exit 0
fi
T="phone rescue mac limits watch times plan phase akku lernen aus tasten verlauf laden ansage iphone koppeln reserve reserve_mehr fahrten"
T="$T signal signal_mehr signal_zeit funkfehler finden modi modi_faelle schnitt messen update"      # neu in 1.15: Akku-Signal bei Licht, Modus-Statistik
T="$T funk_stellen funk_liste funk_zeigt funk_blitz1 funk_blitz2 funk_bremsen funk_vorrang funk_hand funk_luecke funk_kette funk_werbung funk_lang0 funk_lang1 funk_lang2 funk_lang3 funk_lang4 funk_lang5 funk_lang6 funk_lang7 funk_lang8 funk_lang9 funk_lang10 funk_lang11 funk_taste funk_gruppe funk_lernen funk_test funk_uhr funk_faelle funk_flut funk_akku funk_strecke funk_speicher funk_aus erholen"      # neu in 1.15: Signale empfangen
T="$T name name_falsch name_rolle name_speicher name_fehler messwerte n:1 v:1 v:2 v:3 v:4 v:5 v:6"      # neu in 1.16: Name, Messwerte, Schritt fuer Schritt wie 1.15 (braucht ../firefly_v15 fertig gebaut)
T="$T l:1:150:1:60 l:2:300:1:60 l:3:80:1:60 l:4:220:1:30 l:5:150:3:60 l:6:500:1:45 l:7:300:1:150"   # 40 Tage mit nachgebautem Akku: Zufall, Verbrauch, Ruhestrom, Minuten
T="$T r:150:0.12:1 r:400:0.12:0 r:80:0.3:0 r:300:0:1 r:150:0.5:1"                                   # Akku leer fahren, mit und ohne Reserve
T="$T f:1 f:2 f:3 f:4 f:5 f:6 f:7 f:8 f:9 f:10 f:11 f:12 f:13 f:14 f:15 f:16 f:17 f:18 f:19 f:20 f:21 f:22 f:23 f:24"                                           # Zufallsdaten, mit Speicherpruefung
if [ -n "$1" ]; then k=0; N=""; for t in $T; do k=$((k + 1)); [ $((k % ${1#*/})) = $((${1%/*} % ${1#*/})) ] && N="$N $t"; done; T=$N; fi
D=$(mktemp -d); H=../../nordic_sdk/nRF5_SDK_11.0.0/components/softdevice/s132/headers; F="-w -D_FORTIFY_SOURCE=0 -fshort-enums -DNRF52 -DS132 -DSOFTDEVICE_PRESENT -Istub"
clang -O2 $F -I"$H" lernen_claude.c -o "$D/l" && clang -O2 $F -I"$H" reserve_claude.c -o "$D/r" && clang -O2 $F -I"$H" name_claude.c -o "$D/n" && clang -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=undefined $F -I"$H" fuzz_claude.c -o "$D/f" || exit 1
printf "%s\n" $T | xargs -P 3 -n 1 ./test_alles.sh _ "$D"
r=0; for t in $T; do grep -hE "^OK|Verbrauch" "$D/$t" | cut -c1-300; if [ "$(cat "$D/$t.rc")" != 0 ]; then r=1; echo "!! $t:"; tail -1 "$D/$t"; grep -E "line [0-9]+, in t_" "$D/$t" | tail -1; fi; done
rm -rf "$D"; [ $r = 0 ] && echo "ALLE OK"; exit $r
