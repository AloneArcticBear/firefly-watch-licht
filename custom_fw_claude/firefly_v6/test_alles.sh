#!/usr/bin/env bash
#claude  Fuehrt alle Simulator-Teile gleichzeitig aus (flasht nichts).
cd "$(dirname "$0")"; D=$(mktemp -d); T="phone rescue mac limits watch times plan phase"
for t in $T; do ( ../../.venv/bin/python emu_claude.py firefly_v6.elf $t > $D/$t 2>&1; echo $? > $D/$t.rc ) & done; wait
r=0; for t in $T; do grep -E "^OK" $D/$t; if [ "$(cat $D/$t.rc)" != 0 ]; then r=1; echo "!! $t:"; tail -1 $D/$t; grep -E "line [0-9]+, in t_" $D/$t | tail -1; fi; done; rm -rf "$D"; [ $r = 0 ] && echo "ALLE OK"; exit $r
