//#claude
// Lumos-Funknachrichten (Protokoll B, Fernbedienung mit USB-C) bauen und lesen.
// Reines C ohne Arduino, damit es auch auf dem Mac getestet werden kann.
//
// So sieht ein ganzes Paket aus (Beispiel: links, NETID 11223344):
//
//   03 19 00 00 | 02 01 06 | 0C FF 04 0F 07 CC 11 22 33 44 00 42 10 | 04 09 4C 4D 4D
//   Aussehen    | Merker   | Hersteller-Daten                       | Name "LMM"
//
//   04 0F = Firma 0x0F04, 07 = Art (Licht), CC = immer gleich, dann 4 Byte NETID,
//   00, 42 = "ich bin eine Fernbedienung", 10 = Blinker x 16 + Bremse
//
//   links      ... 0C FF 04 0F 07 CC 11 22 33 44 00 42 10 ...
//   Bremse an  ... 0C FF 04 0F 07 CC 11 22 33 44 00 42 01 ...
//   Bremse aus ... 0C FF 04 0F 07 CC 11 22 33 44 00 42 00 ...
//   koppeln    ... 0B FF 04 0F 01 CC 11 22 33 44 00 42 ...
//
// Quelle: aus dem Programmcode des Originals abgeleitet, nicht mit einer echten Lumos-Fernbedienung verglichen.
#ifndef PROTOKOLL_CLAUDE_H
#define PROTOKOLL_CLAUDE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define FUNK_PAKET_MAX 31          // mehr passt nicht in ein Bluetooth-Paket
#define FUNK_NUTZLAST_MAX 6        // so viel bleibt fuer die Nutzlast uebrig

#define LUMOS_TYP_KOPPELN 1        // "das ist meine NETID"
#define LUMOS_TYP_AKKU 3           // 1 Byte Prozent
#define LUMOS_TYP_ZEIT 5           // 3 Byte Zaehler
#define LUMOS_TYP_GRUPPE 6         // 1 Byte: 1 = an, 0 = aus
#define LUMOS_TYP_LICHT 7          // 1 Byte: Blinker x 16 + Bremse

#define LUMOS_GERAET_FERNBEDIENUNG 0x42

#define BLINKER_AUS 0
#define BLINKER_LINKS 1
#define BLINKER_RECHTS 2
#define BLINKER_WARN 3

#define FIREFLY_LAEDT 0x01         // Bit 0 im Statusbyte der Lampe
#define FIREFLY_LICHT_AN 0x02      // Bit 1

typedef struct {
  uint8_t typ;
  uint8_t netid[4];
  uint8_t stufe;                   // Byte 6, bei der Fernbedienung immer 0
  uint8_t geraet;                  // Byte 7, Fernbedienung = 0x42
  uint8_t nutzlast[FUNK_NUTZLAST_MAX];
  uint8_t laenge;                  // Laenge der Nutzlast
} lumos_nachricht_t;

typedef struct {
  uint8_t prozent;
  uint8_t status;
} firefly_akku_t;

// ---------------------------------------------------------------- bauen

static inline uint8_t licht_byte(uint8_t blinker, bool bremse) {
  return (uint8_t)((blinker << 4) | (bremse ? 1 : 0));
}

// Baut das ganze Paket. Ergebnis: Laenge in Byte, 0 = passt nicht.
static inline size_t lumos_paket_bauen(uint8_t *ziel, size_t platz, uint8_t typ, const uint8_t netid[4],
                                       const uint8_t *nutzlast, size_t laenge) {
  const size_t hersteller = 2 + 8 + laenge;                 // Firma + Kopf + Nutzlast
  const size_t gesamt = 4 + 3 + (2 + hersteller) + 5;
  if (laenge > FUNK_NUTZLAST_MAX || gesamt > platz || gesamt > FUNK_PAKET_MAX) {
    return 0;
  }
  uint8_t *p = ziel;
  *p++ = 3; *p++ = 0x19; *p++ = 0; *p++ = 0;                // Aussehen: unbekannt
  *p++ = 2; *p++ = 0x01; *p++ = 0x06;                       // Merker: nur Bluetooth LE
  *p++ = (uint8_t)(1 + hersteller); *p++ = 0xFF;            // Hersteller-Daten
  *p++ = 0x04; *p++ = 0x0F;                                 // Firma 0x0F04
  *p++ = typ;
  *p++ = 0xCC;
  memcpy(p, netid, 4); p += 4;
  *p++ = 0;
  *p++ = LUMOS_GERAET_FERNBEDIENUNG;
  if (laenge > 0) {
    memcpy(p, nutzlast, laenge); p += laenge;
  }
  *p++ = 4; *p++ = 0x09; *p++ = 'L'; *p++ = 'M'; *p++ = 'M';
  return (size_t)(p - ziel);
}

// ---------------------------------------------------------------- lesen

// Sucht die Hersteller-Daten (Art 0xFF) einer Firma im empfangenen Paket.
// Die Reihenfolge der Teile ist dabei egal. Ergebnis: Zeiger hinter die Firma oder NULL.
static inline const uint8_t *hersteller_suchen(const uint8_t *daten, size_t laenge, uint16_t firma, size_t *rest) {
  size_t i = 0;
  while (i < laenge) {
    const size_t teil = daten[i];
    if (teil == 0) {                                        // Fuellbyte, einfach weiter
      i++;
      continue;
    }
    if (i + 1 + teil > laenge) {                            // Paket ist abgeschnitten
      return NULL;
    }
    if (teil >= 3 && daten[i + 1] == 0xFF && (uint16_t)(daten[i + 2] | (daten[i + 3] << 8)) == firma) {
      *rest = teil - 3;
      return &daten[i + 4];
    }
    i += 1 + teil;
  }
  return NULL;
}

static inline bool lumos_lesen(const uint8_t *daten, size_t laenge, lumos_nachricht_t *n) {
  size_t rest = 0;
  const uint8_t *p = hersteller_suchen(daten, laenge, 0x0F04, &rest);
  if (p == NULL || rest < 8 || p[1] != 0xCC) {
    return false;
  }
  memset(n, 0, sizeof(*n));
  n->typ = p[0];
  memcpy(n->netid, &p[2], 4);
  n->stufe = p[6];
  n->geraet = p[7];
  rest -= 8;
  n->laenge = (uint8_t)(rest > FUNK_NUTZLAST_MAX ? FUNK_NUTZLAST_MAX : rest);
  memcpy(n->nutzlast, &p[8], n->laenge);
  return true;
}

static inline uint8_t licht_blinker(uint8_t wert) { return (uint8_t)(wert >> 4); }
static inline bool licht_bremse(uint8_t wert) { return (wert & 0x0F) != 0; }

// Akku-Meldung der eigenen Lampe: FF FF "FFLY" Prozent Status
static inline bool firefly_lesen(const uint8_t *daten, size_t laenge, firefly_akku_t *a) {
  size_t rest = 0;
  const uint8_t *p = hersteller_suchen(daten, laenge, 0xFFFF, &rest);
  if (p == NULL || rest < 6 || memcmp(p, "FFLY", 4) != 0 || p[4] > 100) {
    return false;
  }
  a->prozent = p[4];
  a->status = p[5];
  return true;
}

// ---------------------------------------------------------------- NETID

// 0 und FFFFFFFF bedeuten oft "leer", deshalb nicht erlauben.
static inline bool netid_gueltig(const uint8_t netid[4]) {
  const uint8_t und = netid[0] & netid[1] & netid[2] & netid[3];
  const uint8_t oder = netid[0] | netid[1] | netid[2] | netid[3];
  return oder != 0x00 && und != 0xFF;
}

// Macht aus der Chip-Adresse eine feste 4-Byte-Nummer (FNV-1a).
static inline void netid_aus_mac(const uint8_t mac[6], uint8_t netid[4]) {
  uint32_t h = 2166136261u;
  for (int i = 0; i < 6; i++) {
    h = (h ^ mac[i]) * 16777619u;
  }
  for (int i = 0; i < 4; i++) {
    netid[i] = (uint8_t)(h >> (24 - 8 * i));
  }
  if (!netid_gueltig(netid)) {
    netid[3] ^= 0x01;
  }
}

static inline int hex_wert(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// 8 Hex-Zeichen -> 4 Byte, in derselben Reihenfolge wie in der Luft.
static inline bool netid_aus_text(const char *text, uint8_t netid[4]) {
  uint8_t neu[4];
  for (int i = 0; i < 4; i++) {
    const int hoch = hex_wert(text[2 * i]);
    const int tief = hoch < 0 ? -1 : hex_wert(text[2 * i + 1]);
    if (tief < 0) {
      return false;
    }
    neu[i] = (uint8_t)(hoch * 16 + tief);
  }
  if (!netid_gueltig(neu)) {
    return false;
  }
  memcpy(netid, neu, 4);
  return true;
}

#endif
