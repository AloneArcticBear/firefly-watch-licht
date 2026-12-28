#!/usr/bin/env bash
#claude  Baut Firefly.app ohne Xcode (nur Command Line Tools). Laedt nichts herunter.
set -euo pipefail; cd "$(dirname "$0")"
A=${1:-Firefly_1.16.app}; T=$(mktemp -d); mkdir -p "$T/$A/Contents/MacOS" "$T/$A/Contents/Resources" "$T/i.iconset"
swiftc -O -swift-version 5 -parse-as-library -target "$(uname -m)-apple-macos14.0" -o "$T/$A/Contents/MacOS/Firefly" App.swift Texte.swift Modell.swift Bluetooth.swift Kalender.swift Akku.swift Verlauf.swift Fahrten.swift Verbrauch.swift Signale.swift Messwerte.swift Lampen.swift Teilen.swift TexteTeilen.swift TexteLampen.swift Oberflaeche.swift
"$T/$A/Contents/MacOS/Firefly" --icon "$T/i.png"
for s in 16 32 128 256 512; do sips -z $s $s "$T/i.png" --out "$T/i.iconset/icon_${s}x$s.png" >/dev/null; sips -z $((s*2)) $((s*2)) "$T/i.png" --out "$T/i.iconset/icon_${s}x$s@2x.png" >/dev/null; done
iconutil -c icns -o "$T/$A/Contents/Resources/Icon.icns" "$T/i.iconset"
cat > "$T/$A/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- #claude -->
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.firefly.einstellen</string>
<key>CFBundleName</key><string>Firefly</string>
<key>CFBundleExecutable</key><string>Firefly</string>
<key>CFBundleIconFile</key><string>Icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.16</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleDevelopmentRegion</key><string>de</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSBluetoothAlwaysUsageDescription</key><string>Damit stellt die App deine Firefly-Lampe ein.</string>
<key>NSCalendarsFullAccessUsageDescription</key><string>Damit weiß die Lampe, wann du zur Schule fährst. Die App liest nur und ändert nichts.</string>
</dict></plist>
P
# Fragen von macOS und Menues in der Sprache vom Mac
lang() { mkdir -p "$T/$A/Contents/Resources/$1.lproj"; printf '"NSBluetoothAlwaysUsageDescription" = "%s";\n"NSCalendarsFullAccessUsageDescription" = "%s";\n' "$2" "$3" > "$T/$A/Contents/Resources/$1.lproj/InfoPlist.strings"; plutil -lint -s "$T/$A/Contents/Resources/$1.lproj/InfoPlist.strings"; }
lang de "Damit stellt die App deine Firefly-Lampe ein." "Damit weiß die Lampe, wann du zur Schule fährst. Die App liest nur und ändert nichts."
lang en "The app uses this to set up your Firefly light." "This tells the light when you ride. The app only reads and changes nothing."
lang fr "L’app s’en sert pour régler ta lampe Firefly." "La lampe sait ainsi quand tu roules. L’app lit seulement et ne change rien."
lang es "La app lo usa para configurar tu luz Firefly." "Así la luz sabe cuándo vas en bici. La app solo lee y no cambia nada."
lang it "L’app lo usa per impostare la tua luce Firefly." "Così la luce sa quando vai in bici. L’app legge soltanto e non cambia nulla."
codesign --force --sign - "$T/$A"; rm -rf "./$A"; mv "$T/$A" "./$A"; rm -rf "$T"; codesign --verify --strict "$A" && echo "OK: $A"
