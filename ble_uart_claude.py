#claude
"""
Interaktive Nordic-UART-Konsole fuer das Lumos/LumenLabs Firefly.

Verbindet sich, abonniert die TX-Notify-Characteristic (Antworten des Geraets)
und sendet, was du eingibst, an die RX-Write-Characteristic. So spielst du
mitgesniffte App-Befehle ab oder probierst eigene Bytes aus.

Standard-UUIDs sind auf das Firefly voreingestellt (Nordic UART Service).

Nutzung (aus deinem eigenen Terminal, wegen Bluetooth-Freigabe):

    # interaktive Konsole:
    python3 ble_uart_claude.py GERAETE-ID

    # einen Befehl schicken und 5 s auf Antwort lauschen:
    python3 ble_uart_claude.py <UUID> --send "01 0a ff" --listen 5

Eingabeformat in der Konsole:
    01 0a ff   -> wird als 3 Bytes 0x01 0x0A 0xFF gesendet (Leerzeichen egal)
    0x1,0x2    -> ebenfalls erlaubt (Kommas/0x werden entfernt)
    "text"     -> in Anfuehrungszeichen wird als ASCII-Text gesendet
    q / quit   -> beenden

Nur mit deinem eigenen Geraet verwenden.
"""

import argparse
import asyncio
import sys
from bleak import BleakClient

NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # schreiben
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # notify


def parse_payload(text: str) -> bytes:
    text = text.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1].encode("utf-8")
    cleaned = text.replace("0x", "").replace(",", " ")
    parts = cleaned.split()
    if not parts:
        return b""
    # Entweder getrennte Bytes ("01 0a") oder ein Hex-String am Stueck ("010aff")
    if len(parts) == 1 and len(parts[0]) > 2:
        return bytes.fromhex(parts[0])
    return bytes(int(p, 16) for p in parts)


def on_notify(_handle, data: bytearray):
    hexs = data.hex(" ")
    ascii_ = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    print(f"\n<< RX  {hexs}   |{ascii_}|")
    print("> ", end="", flush=True)


async def run(address: str, send: str | None, listen: float, rx: str, tx: str):
    print(f"Verbinde mit {address} ...")
    async with BleakClient(address, timeout=20.0) as client:
        print("Verbunden.")
        try:
            await client.start_notify(tx, on_notify)
            print(f"Lausche auf TX {tx}")
        except Exception as e:
            print(f"(konnte TX nicht abonnieren: {e})")

        if send is not None:
            payload = parse_payload(send)
            print(f">> TX  {payload.hex(' ')}")
            await client.write_gatt_char(rx, payload, response=False)
            await asyncio.sleep(listen)
            return

        print("Interaktive Konsole. Bytes eingeben, 'q' zum Beenden.\n")
        loop = asyncio.get_event_loop()

        async def reconnect():
            # Das Firefly legt nach kurzer Ruhe von selbst auf -> neu verbinden.
            nonlocal client
            print("  (Verbindung weg - verbinde neu ...)")
            try:
                await client.disconnect()
            except Exception:
                pass
            client = BleakClient(address, timeout=20.0)
            await client.connect()
            try:
                await client.start_notify(tx, on_notify)
            except Exception:
                pass
            print("  (wieder verbunden)")

        while True:
            try:
                line = await loop.run_in_executor(None, lambda: input("> "))
            except (EOFError, KeyboardInterrupt):
                break
            if line.strip().lower() in ("q", "quit", "exit"):
                break
            if not line.strip():
                continue
            # Fuehrendes '!' = bewusste Bestaetigung fuer sonst blockierte Befehle.
            confirmed = line.strip().startswith("!")
            text = line.strip()[1:] if confirmed else line
            try:
                payload = parse_payload(text)
            except ValueError as e:
                print(f"  (ungueltiges Format: {e})")
                continue
            # Sicherung: 6-Byte-Befehle koennen eine Kopplungs-Adresse ueberschreiben.
            if len(payload) == 6 and not confirmed:
                print("  (BLOCKIERT: 6-Byte-Befehl kann eine Kopplung ueberschreiben.")
                print("   Falls wirklich gewollt, dieselbe Zeile mit '!' davor senden.)")
                continue
            for attempt in (1, 2):
                try:
                    if not client.is_connected:
                        await reconnect()
                    await client.write_gatt_char(rx, payload, response=False)
                    print(f">> TX  {payload.hex(' ')}")
                    break
                except Exception as e:
                    if attempt == 1:
                        try:
                            await reconnect()
                            continue
                        except Exception as re:
                            print(f"  (Neuverbinden fehlgeschlagen: {re})")
                            break
                    print(f"  (Schreiben fehlgeschlagen: {e})")
        try:
            await client.disconnect()
        except Exception:
            pass
        print("Getrennt.")


def main():
    p = argparse.ArgumentParser(description="Nordic-UART-Konsole fuers Firefly")
    p.add_argument("address", help="macOS-UUID des Geraets")
    p.add_argument("--send", help="einen Befehl senden statt interaktiv")
    p.add_argument("--listen", type=float, default=5.0, help="Sekunden auf Antwort warten (mit --send)")
    p.add_argument("--rx", default=NUS_RX, help="Write-Characteristic")
    p.add_argument("--tx", default=NUS_TX, help="Notify-Characteristic")
    args = p.parse_args()
    try:
        asyncio.run(run(args.address, args.send, args.listen, args.rx, args.tx))
    except KeyboardInterrupt:
        print("\nAbgebrochen.")
        sys.exit(130)


if __name__ == "__main__":
    main()
