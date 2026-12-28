//#claude
// Test auf dem Mac, ohne ESP32:
//   clang -std=c11 -Wall -Wextra -Werror test_claude.c -o /tmp/test_claude && /tmp/test_claude
#include <stdio.h>
#include <stdlib.h>

#include "../ablauf_claude.h"
#include "../protokoll_claude.h"

static int geprueft = 0, fehler = 0;

#define PRUEFE(bedingung) pruefe((bedingung), #bedingung, __LINE__)
static void pruefe(bool gut, const char *text, int zeile) {
  geprueft++;
  if (!gut) {
    fehler++;
    printf("FEHLER Zeile %d: %s\n", zeile, text);
  }
}

static const uint8_t ID[4] = {0x11, 0x22, 0x33, 0x44};

static void paket(const char *name, uint8_t typ, uint8_t wert, uint8_t laenge, const char *soll) {
  uint8_t p[FUNK_PAKET_MAX];
  char ist[3 * FUNK_PAKET_MAX + 1] = "";
  const size_t n = lumos_paket_bauen(p, sizeof(p), typ, ID, &wert, laenge);
  for (size_t i = 0; i < n; i++) {
    snprintf(ist + 3 * i - (i ? 1 : 0), 4, i ? " %02X" : "%02X", p[i]);
  }
  printf("%-11s %2zu Byte  %s\n", name, n, ist);
  pruefe(strcmp(ist, soll) == 0, name, __LINE__);
  lumos_nachricht_t m;
  PRUEFE(lumos_lesen(p, n, &m) && m.typ == typ && m.laenge == laenge && m.geraet == 0x42 && m.stufe == 0);
  PRUEFE(memcmp(m.netid, ID, 4) == 0 && (laenge == 0 || m.nutzlast[0] == wert));
}

static void protokoll(void) {
  // Bytes aus der Notiz (Abschnitt B2): Daten "07 CC 11 22 33 44 00 42 10" fuer links,
  // letztes Byte 10 links, 20 rechts, 30 Warnblinker, 01 Bremse, 00 alles aus.
#define VORN "03 19 00 00 02 01 06 "
#define NAME " 04 09 4C 4D 4D"
  paket("links", 7, licht_byte(BLINKER_LINKS, false), 1, VORN "0C FF 04 0F 07 CC 11 22 33 44 00 42 10" NAME);
  paket("rechts", 7, licht_byte(BLINKER_RECHTS, false), 1, VORN "0C FF 04 0F 07 CC 11 22 33 44 00 42 20" NAME);
  paket("Warnblinker", 7, licht_byte(BLINKER_WARN, false), 1, VORN "0C FF 04 0F 07 CC 11 22 33 44 00 42 30" NAME);
  paket("Bremse an", 7, licht_byte(BLINKER_AUS, true), 1, VORN "0C FF 04 0F 07 CC 11 22 33 44 00 42 01" NAME);
  paket("Bremse aus", 7, licht_byte(BLINKER_AUS, false), 1, VORN "0C FF 04 0F 07 CC 11 22 33 44 00 42 00" NAME);
  paket("koppeln", 1, 0, 0, VORN "0B FF 04 0F 01 CC 11 22 33 44 00 42" NAME);
  paket("Gruppe an", 6, 1, 1, VORN "0C FF 04 0F 06 CC 11 22 33 44 00 42 01" NAME);
  paket("Gruppe aus", 6, 0, 1, VORN "0C FF 04 0F 06 CC 11 22 33 44 00 42 00" NAME);

  // Groesse: nie mehr als 31 Byte, sonst 0
  uint8_t p[64];
  const uint8_t voll[FUNK_NUTZLAST_MAX + 1] = {0};
  PRUEFE(lumos_paket_bauen(p, sizeof(p), 7, ID, voll, FUNK_NUTZLAST_MAX) == 30);
  PRUEFE(lumos_paket_bauen(p, sizeof(p), 7, ID, voll, FUNK_NUTZLAST_MAX + 1) == 0);
  PRUEFE(lumos_paket_bauen(p, 24, 7, ID, voll, 1) == 0);
  PRUEFE(lumos_paket_bauen(p, 25, 7, ID, voll, 1) == 25);

  // Lesen: andere Reihenfolge, Fuellbytes, abgeschnitten, fremde Firma
  lumos_nachricht_t m;
  const uint8_t anders[] = {4, 9, 'L', 'M', 'M', 0, 0, 0x0C, 0xFF, 4, 0x0F, 7, 0xCC, 1, 2, 3, 4, 0x20, 0xB1, 0x31};
  PRUEFE(lumos_lesen(anders, sizeof(anders), &m) && m.stufe == 0x20 && m.geraet == 0xB1);
  PRUEFE(licht_blinker(m.nutzlast[0]) == 3 && licht_bremse(m.nutzlast[0]));
  for (size_t n = 0; n < sizeof(anders); n++) {
    PRUEFE(!lumos_lesen(anders, n, &m));
  }
  const uint8_t ohne_cc[] = {0x0C, 0xFF, 4, 0x0F, 7, 0xCD, 1, 2, 3, 4, 0, 0x42, 0x10};
  PRUEFE(!lumos_lesen(ohne_cc, sizeof(ohne_cc), &m));
  const uint8_t kurz[] = {0x0A, 0xFF, 4, 0x0F, 7, 0xCC, 1, 2, 3, 4, 0};
  PRUEFE(!lumos_lesen(kurz, sizeof(kurz), &m));

  // Akku-Meldung der Lampe (Vertrag, Abschnitt 1)
  firefly_akku_t a;
  uint8_t lampe[] = {2, 1, 6, 5, 9, 'F', 'i', 'r', 'e', 9, 0xFF, 0xFF, 0xFF, 'F', 'F', 'L', 'Y', 57, 2};
  PRUEFE(firefly_lesen(lampe, sizeof(lampe), &a) && a.prozent == 57 && a.status == FIREFLY_LICHT_AN);
  PRUEFE(!lumos_lesen(lampe, sizeof(lampe), &m));
  lampe[17] = 101;
  PRUEFE(!firefly_lesen(lampe, sizeof(lampe), &a));
  lampe[17] = 57;
  lampe[16] = 'X';
  PRUEFE(!firefly_lesen(lampe, sizeof(lampe), &a));

  // Zufallsdaten: darf nie ausserhalb lesen (mit -fsanitize=address pruefen)
  srand(1);
  for (int i = 0; i < 200000; i++) {
    const size_t n = (size_t)(rand() % 63);
    uint8_t *z = malloc(n ? n : 1);
    for (size_t k = 0; k < n; k++) z[k] = (uint8_t)(rand() % 4 ? rand() % 16 : (rand() % 2 ? 0xFF : 0x0F));
    if (lumos_lesen(z, n, &m) && m.laenge > FUNK_NUTZLAST_MAX) fehler++;
    (void)firefly_lesen(z, n, &a);
    free(z);
  }

  // NETID
  uint8_t id[4] = {9, 9, 9, 9};
  PRUEFE(netid_aus_text("11223344", id) && memcmp(id, ID, 4) == 0);
  PRUEFE(netid_aus_text("aAbBcCdD", id) && id[0] == 0xAA && id[3] == 0xDD);
  PRUEFE(!netid_aus_text("1122334", id) && !netid_aus_text("", id) && !netid_aus_text("1122334G", id));
  PRUEFE(!netid_aus_text("00000000", id) && !netid_aus_text("FFFFFFFF", id) && id[0] == 0xAA);
  const uint8_t mac1[6] = {1, 2, 3, 4, 5, 6}, mac2[6] = {1, 2, 3, 4, 5, 7};
  uint8_t id2[4];
  netid_aus_mac(mac1, id);
  netid_aus_mac(mac2, id2);
  PRUEFE(netid_gueltig(id) && memcmp(id, id2, 4) != 0);
}

// Laesst die Zeit laufen und liefert die naechste Meldung mit ihrem Zeitpunkt.
static ab_ereignis_t bis(ablauf_t *a, uint32_t *t, uint32_t ende) {
  while (*t != ende) {
    (*t)++;
    const ab_ereignis_t e = ab_takt(a, *t);
    if (e != AB_NICHTS) return e;
  }
  return AB_NICHTS;
}

static bool sendet(ablauf_t *a, uint8_t typ, uint8_t wert) {
  const bool gut = a->sendet && a->neu && a->typ == typ && a->wert == wert;
  a->neu = false;
  return gut;
}

static void ablauf(uint32_t start) {
  ablauf_t a;
  uint32_t t = start;
  memset(&a, 0, sizeof(a));

  // links: 2 s Nachricht, dann still; nach 45 s ohne Nachricht beendet
  ab_blinker(&a, BLINKER_LINKS, t);
  PRUEFE(sendet(&a, 7, 0x10));
  PRUEFE(bis(&a, &t, start + 60000) == AB_FERTIG && t - start == 2000 && !a.sendet && a.blinker == BLINKER_LINKS);
  PRUEFE(ab_bremse(&a, true, t) == AB_BLINKER_AN && ab_bremse(&a, false, t) == AB_BLINKER_AN && !a.sendet);
  PRUEFE(ab_koppeln(&a, t) == AB_ERST_AUS && ab_gruppe(&a, t) == AB_ERST_AUS && !a.sendet);
  PRUEFE(bis(&a, &t, start + 60000) == AB_BLINKER_ZEIT && t - start == 45000 && !a.sendet && !a.neu && a.blinker == 0);

  // rechts, nochmal rechts = aus; Wechsel links -> rechts; Warnblinker ohne Zeitgrenze
  ab_blinker(&a, BLINKER_RECHTS, t); PRUEFE(sendet(&a, 7, 0x20));
  ab_blinker(&a, BLINKER_RECHTS, t); PRUEFE(sendet(&a, 7, 0x00));
  ab_blinker(&a, BLINKER_LINKS, t);  PRUEFE(sendet(&a, 7, 0x10));
  ab_blinker(&a, BLINKER_RECHTS, t); PRUEFE(sendet(&a, 7, 0x20));
  ab_blinker(&a, BLINKER_WARN, t);   PRUEFE(sendet(&a, 7, 0x30));
  PRUEFE(bis(&a, &t, t + 300000) == AB_FERTIG);
  PRUEFE(bis(&a, &t, t + 300000) == AB_NICHTS && a.blinker == BLINKER_WARN);
  ab_aus(&a, t); PRUEFE(sendet(&a, 7, 0x00) && ab_ruhig(&a));

  // kurz bremsen: 1,5 s an, dann 2 s lang ausdruecklich aus
  uint32_t t0 = t;
  PRUEFE(ab_bremse(&a, true, t) == AB_OK && sendet(&a, 7, 0x01));
  PRUEFE(bis(&a, &t, t0 + 9000) == AB_BREMSE_ENDE && t - t0 == 1500 && sendet(&a, 7, 0x00));
  PRUEFE(bis(&a, &t, t0 + 9000) == AB_FERTIG && t - t0 == 3500);

  // Bremse halten: ohne Pause weiter senden, danach ausdruecklich aus
  PRUEFE(ab_bremse(&a, false, t) == AB_OK && sendet(&a, 7, 0x01));
  PRUEFE(ab_bremse(&a, true, t) == AB_BREMSE_AN && ab_bremse(&a, false, t) == AB_BREMSE_AN);
  PRUEFE(bis(&a, &t, t + 60000) == AB_NICHTS && a.sendet && a.wert == 0x01 && !a.neu);
  ab_aus(&a, t); PRUEFE(sendet(&a, 7, 0x00));
  PRUEFE(bis(&a, &t, t + 9000) == AB_FERTIG);

  // Bremse halten, dann blinken: Blinker geht vor
  ab_bremse(&a, false, t); a.neu = false;
  ab_blinker(&a, BLINKER_LINKS, t); PRUEFE(sendet(&a, 7, 0x10) && !a.bremse);
  ab_aus(&a, t);

  // koppeln 5 s, Gruppe wechselt
  t0 = t;
  PRUEFE(ab_koppeln(&a, t) == AB_OK && sendet(&a, 1, 0) && a.laenge == 0);
  PRUEFE(bis(&a, &t, t0 + 9000) == AB_FERTIG && t - t0 == 5000);
  PRUEFE(ab_gruppe(&a, t) == AB_OK && sendet(&a, 6, 1) && ab_gruppe(&a, t) == AB_OK && sendet(&a, 6, 0));
}

// Muster: abwechselnd gedrueckt / losgelassen in ms. Liefert die Meldungen als Text, z. B. "2".
static const char *druecken(const int *muster, int teile, bool blinkt, uint32_t t) {
  static char aus[32];
  static const char zeichen[] = {'.', '1', '2', '3', 'L', 'A'};
  taste_t k;
  int n = 0;
  taste_start(&k, t);
  for (int i = -1; i <= teile; i++) {
    const bool runter = i >= 0 && i < teile && i % 2 == 0;
    const int dauer = i < 0 || i == teile ? 1000 : muster[i];
    for (int ms = 0; ms < dauer; ms += 5, t += 5) {
      const bool prellt = runter && ms < 15 && ms % 10 == 5;
      const taste_ereignis_t e = taste_takt(&k, runter && !prellt, blinkt, t);
      if (e != TA_NICHTS) aus[n++] = zeichen[e];
    }
  }
  aus[n] = 0;
  return aus;
}

#define TASTE(soll, blinkt, ...) do { const int m_[] = {__VA_ARGS__}; \
  PRUEFE(strcmp(druecken(m_, sizeof(m_) / sizeof(int), blinkt, start), soll) == 0); } while (0)

static void taste(uint32_t start) {
  TASTE("1", false, 100);
  TASTE("2", false, 100, 150, 100);
  TASTE("3", false, 100, 150, 100, 150, 100);
  TASTE("11", false, 100, 800, 100);
  TASTE("L", false, 6000);
  TASTE("L", false, 100, 150, 3500);
  TASTE("", false, 15);
  TASTE("A", true, 100);
  TASTE("A", true, 6000);

  taste_t k;                       // beim Start schon gedrueckt: zaehlt nicht
  taste_start(&k, start);
  bool ruhig = true;
  for (uint32_t i = 0; i < 6000; i += 5) ruhig &= taste_takt(&k, i < 5000, false, start + i) == TA_NICHTS;
  PRUEFE(ruhig);
}

int main(void) {
  protokoll();
  ablauf(0);
  ablauf(0xFFFFFFFFu - 10000);     // millis() laeuft nach 49 Tagen ueber
  taste(0);
  taste(0xFFFFFFFFu - 300);
  printf("%d Pruefungen, %d Fehler\n", geprueft, fehler);
  return fehler ? 1 : 0;
}
