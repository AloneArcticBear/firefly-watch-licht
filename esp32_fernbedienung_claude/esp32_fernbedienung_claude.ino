//#claude
// Test-Fernbedienung für die eigene Lumos-Firefly-Lampe (ESP32 mit Bluetooth).
// Spielt die Lumos-Fernbedienung nach: Blinker, Bremse, Koppeln, Gruppe an/aus.
// Nur für Tests, nicht für den Straßenverkehr. Bedienung: siehe README_claude.md

#if defined(ARDUINO_ARCH_ESP8266) || defined(ESP8266)
#error "Der ESP8266 hat kein Bluetooth. Bitte einen ESP32, ESP32-S3, ESP32-C3 oder ESP32-C6 nehmen."
#elif !defined(ARDUINO_ARCH_ESP32)
#error "Falsches Board gewaehlt. Bitte unter Werkzeuge > Board > esp32 das eigene ESP32-Board auswaehlen."
#else
#include "sdkconfig.h"
#include "soc/soc_caps.h"
#if defined(CONFIG_IDF_TARGET_ESP32S2)
#error "Der ESP32-S2 hat kein Bluetooth. Bitte einen ESP32, ESP32-S3, ESP32-C3 oder ESP32-C6 nehmen."
#elif !defined(SOC_BLE_SUPPORTED) && !defined(CONFIG_ESP_HOSTED_ENABLE_BT_NIMBLE)
#error "Dieses Board hat kein Bluetooth. Bitte einen ESP32, ESP32-S3, ESP32-C3 oder ESP32-C6 nehmen."
#endif
#endif

#include <BLEAdvertisedDevice.h>
#include <BLEAdvertising.h>
#include <BLEDevice.h>
#include <BLEScan.h>
#include <Preferences.h>
#include <esp_mac.h>

#include "ablauf_claude.h"
#include "protokoll_claude.h"

// Hat dein Board eine LED, die nicht von selbst angeht? Dann // entfernen und den Pin eintragen:
// #define EIGENER_LED_PIN 2

#define SENDE_ABSTAND 160          // 160 x 0,625 ms = 100 ms
#define ANZEIGE_ALLE_MS 5000       // Gleiches beim Mithören nur so oft zeigen
#define SUCHE_NEU_MS 30000         // Suche ab und zu neu starten, das gibt Speicher frei

struct Empfang {                   // kommt aus dem Bluetooth-Teil, gedruckt wird in loop()
  bool lampe;
  int8_t dbm;
  uint8_t adresse[6];
  lumos_nachricht_t lumos;
  firefly_akku_t akku;
};

struct Gemerkt {                   // was schon angezeigt wurde
  bool belegt;
  uint8_t von[7];
  uint8_t inhalt[8];
  uint32_t zuletzt;
};

static ablauf_t ablauf;
static taste_t taste;
static Preferences speicher;
static QueueHandle_t empfangen;
static Gemerkt gemerkt[8];

static uint8_t netid[4];
static uint8_t netidStandard[4];
static bool bereit = false;
static bool funkAn = false;        // so ist der Funk gerade wirklich
static bool sucheAn = false;
static bool mithoeren = false;
static bool etwasGehoert = false;
static uint32_t mithoerenSeit = 0;
static uint32_t sucheSeit = 0;

// ---------------------------------------------------------------- Anzeige

static void hexText(char *ziel, size_t platz, const uint8_t *daten, size_t laenge) {
  size_t n = 0;
  ziel[0] = 0;
  for (size_t i = 0; i < laenge && n + 4 <= platz; i++) {
    n += snprintf(ziel + n, platz - n, i ? " %02X" : "%02X", daten[i]);
  }
}

static void hilfeZeigen() {
  Serial.print(
    "\n"
    "=== Test-Fernbedienung für die Firefly-Lampe ===\n"
    "Nur zum Testen, nicht für den Straßenverkehr.\n"
    "\n"
    "  l  links blinken (nochmal l = aus)\n"
    "  r  rechts blinken (nochmal r = aus)\n"
    "  w  Warnblinker (nochmal w = aus)\n"
    "  a  alles aus\n"
    "  b  einmal kurz bremsen\n"
    "  B  Bremse halten, nochmal B = loslassen\n"
    "  k  koppeln (5 Sekunden)\n"
    "  z  Gruppe an, nochmal z = Gruppe aus\n"
    "  h  mithören an/aus\n"
    "  n  NETID anzeigen\n"
    "  N  NETID ändern, zum Beispiel N11223344\n"
    "  ?  diese Hilfe\n"
    "\n"
    "BOOT-Taste: 1x kurz = bremsen, 2x = links, 3x = rechts, 3 Sekunden halten = koppeln.\n"
    "Während geblinkt wird: jeder Druck = aus.\n"
    "\n"
  );
}

static void netidZeigen() {
  Serial.printf("NETID: %02X%02X%02X%02X", netid[0], netid[1], netid[2], netid[3]);
  if (memcmp(netid, netidStandard, 4) == 0) {
    Serial.println(" (Standard von diesem ESP)");
  } else {
    Serial.printf(" (von dir gesetzt, Standard wäre %02X%02X%02X%02X)\n", netidStandard[0], netidStandard[1], netidStandard[2], netidStandard[3]);
  }
}

// ---------------------------------------------------------------- LED

static void ledSetzen(uint8_t rot, uint8_t gruen, uint8_t blau) {
  static uint32_t vorher = 0xFFFFFFFF;
  const uint32_t jetzt = ((uint32_t)rot << 16) | ((uint32_t)gruen << 8) | blau;
  if (jetzt == vorher) {
    return;
  }
  vorher = jetzt;
#if defined(EIGENER_LED_PIN)
  digitalWrite(EIGENER_LED_PIN, jetzt ? HIGH : LOW);
#elif defined(RGB_BUILTIN)
  rgbLedWrite(RGB_BUILTIN, rot, gruen, blau);
#elif defined(LED_BUILTIN)
  digitalWrite(LED_BUILTIN, jetzt ? HIGH : LOW);
#endif
}

static void ledStart() {
#if defined(EIGENER_LED_PIN)
  pinMode(EIGENER_LED_PIN, OUTPUT);
#elif !defined(RGB_BUILTIN) && defined(LED_BUILTIN)
  pinMode(LED_BUILTIN, OUTPUT);
#endif
  ledSetzen(0, 0, 0);
}

// Bremse = dauernd an (rot), Blinker = blinkt (orange), koppeln = flackert (blau), sonst beim Senden kurz an.
static void ledTakt(uint32_t jetzt) {
  if (ablauf.blinker != BLINKER_AUS) {
    const bool an = ((jetzt - ablauf.blinker_seit) / 400) % 2 == 0;
    ledSetzen(an ? 40 : 0, an ? 15 : 0, 0);
  } else if (ablauf.bremse) {
    ledSetzen(40, 0, 0);
  } else if (ablauf.sendet && ablauf.typ == LUMOS_TYP_KOPPELN) {
    ledSetzen(0, 0, (jetzt / 100) % 2 == 0 ? 40 : 0);
  } else if (ablauf.sendet && ablauf.typ == LUMOS_TYP_GRUPPE) {
    ledSetzen(0, 30, 0);
  } else {
    ledSetzen(0, 0, 0);
  }
}

// ---------------------------------------------------------------- Senden

static void funkStart() {
  uint8_t paket[FUNK_PAKET_MAX];
  const size_t laenge = lumos_paket_bauen(paket, sizeof(paket), ablauf.typ, netid, &ablauf.wert, ablauf.laenge);
  BLEAdvertisementData daten;
  daten.addData((char *)paket, laenge);

  BLEAdvertising *sender = BLEDevice::getAdvertising();
  if (funkAn) {
    sender->stop();
    delay(20);                     // dem Bluetooth-Teil Zeit lassen
  }
  bool gut = laenge > 0 && sender->setAdvertisementData(daten);
  delay(20);
  gut = sender->start() && gut;
  funkAn = true;
  if (!gut) {
    Serial.println("Fehler: Das Senden hat nicht geklappt. Bitte die RESET-Taste (EN) drücken.");
  }
}

static void funkStopp() {
  BLEDevice::getAdvertising()->stop();
  funkAn = false;
}

// ---------------------------------------------------------------- Mithören

class Mithoerer : public BLEAdvertisedDeviceCallbacks {
  void onResult(BLEAdvertisedDevice geraet) override {
    Empfang e = {};
    const uint8_t *daten = geraet.getPayload();
    const size_t laenge = geraet.getPayloadLength();
    if (daten == nullptr) {
      return;
    }
    if (firefly_lesen(daten, laenge, &e.akku)) {
      e.lampe = true;
    } else if (!lumos_lesen(daten, laenge, &e.lumos)) {
      return;
    }
    e.dbm = (int8_t)constrain(geraet.getRSSI(), -127, 20);
    BLEAddress adresse = geraet.getAddress();
    memcpy(e.adresse, adresse.getNative(), sizeof(e.adresse));
    xQueueSend(empfangen, &e, 0);
  }
};

static Mithoerer mithoerer;

static void sucheStart(uint32_t jetzt) {
  sucheAn = BLEDevice::getScan()->start(0, nullptr, false);
  sucheSeit = jetzt;
  if (!sucheAn) {
    mithoeren = false;
    Serial.println("Fehler: Mithören hat nicht geklappt. Bitte noch einmal h senden.");
  }
}

static void sucheStopp() {
  BLEDevice::getScan()->stop();
  sucheAn = false;
  delay(20);
}

static void lumosText(char *ziel, size_t platz, const lumos_nachricht_t &n) {
  static const char *const seiten[] = {"Blinker aus", "links", "rechts", "Warnblinker"};
  const uint8_t wert = n.nutzlast[0];
  char hex[3 * FUNK_NUTZLAST_MAX + 1];
  hexText(hex, sizeof(hex), n.nutzlast, n.laenge);
  if (n.typ == LUMOS_TYP_KOPPELN) {
    snprintf(ziel, platz, "koppeln");
  } else if (n.typ == LUMOS_TYP_LICHT && n.laenge >= 1 && licht_blinker(wert) <= BLINKER_WARN) {
    snprintf(ziel, platz, "%s, Bremse %s", seiten[licht_blinker(wert)], licht_bremse(wert) ? "an" : "aus");
  } else if (n.typ == LUMOS_TYP_AKKU && n.laenge >= 1) {
    snprintf(ziel, platz, "Akku %u %%", wert);
  } else if (n.typ == LUMOS_TYP_ZEIT) {
    snprintf(ziel, platz, "Zeit-Zähler %s", hex);
  } else if (n.typ == LUMOS_TYP_GRUPPE && n.laenge >= 1) {
    snprintf(ziel, platz, "Gruppe %s", wert ? "an" : "aus");
  } else {
    snprintf(ziel, platz, "Art %u, Daten %s", n.typ, n.laenge ? hex : "keine");
  }
}

// Nur zeigen, wenn es neu ist, sich geändert hat oder die letzte Anzeige schon etwas her ist.
static bool istNeu(const uint8_t von[7], const uint8_t inhalt[8], uint32_t jetzt) {
  Gemerkt *platz = &gemerkt[0];
  for (Gemerkt &g : gemerkt) {
    if (g.belegt && memcmp(g.von, von, sizeof(g.von)) == 0) {
      if (memcmp(g.inhalt, inhalt, sizeof(g.inhalt)) == 0 && jetzt - g.zuletzt < ANZEIGE_ALLE_MS) {
        return false;
      }
      platz = &g;
      break;
    }
    if (platz->belegt && (!g.belegt || jetzt - g.zuletzt > jetzt - platz->zuletzt)) {
      platz = &g;                  // freier oder ältester Platz
    }
  }
  platz->belegt = true;
  memcpy(platz->von, von, sizeof(platz->von));
  memcpy(platz->inhalt, inhalt, sizeof(platz->inhalt));
  platz->zuletzt = jetzt;
  return true;
}

static void empfangZeigen(const Empfang &e, uint32_t jetzt) {
  uint8_t von[7] = {};
  uint8_t inhalt[8] = {};
  etwasGehoert = true;
  if (e.lampe) {
    memcpy(&von[1], e.adresse, 6);
    inhalt[0] = e.akku.prozent;
    inhalt[1] = e.akku.status;
    if (!istNeu(von, inhalt, jetzt)) {
      return;
    }
    const bool laedt = e.akku.status & FIREFLY_LAEDT;
    const bool licht = e.akku.status & FIREFLY_LICHT_AN;
    Serial.printf("Firefly: %u %%, %s (%d dBm)\n", e.akku.prozent,
                  laedt && licht ? "Licht an, lädt" : licht ? "Licht an" : laedt ? "lädt" : "Licht aus", e.dbm);
    return;
  }
  von[0] = 1;
  memcpy(&von[1], e.lumos.netid, 4);
  von[5] = e.lumos.typ;
  von[6] = e.lumos.geraet;
  if (e.lumos.typ != LUMOS_TYP_ZEIT) {  // der Zeit-Zähler ändert sich jede Sekunde
    memcpy(inhalt, e.lumos.nutzlast, FUNK_NUTZLAST_MAX);
    inhalt[6] = e.lumos.laenge;
    inhalt[7] = e.lumos.stufe;
  }
  if (!istNeu(von, inhalt, jetzt)) {
    return;
  }
  char text[64];
  lumosText(text, sizeof(text), e.lumos);
  const uint8_t *id = e.lumos.netid;
  Serial.printf("Lumos-Nachricht: %s | NETID %02X%02X%02X%02X (%s) | Gerät %02X%s | %d dBm\n", text, id[0], id[1], id[2], id[3],
                memcmp(id, netid, 4) == 0 ? "gleiche wie hier" : "andere als hier", e.lumos.geraet,
                e.lumos.geraet == LUMOS_GERAET_FERNBEDIENUNG ? " = Fernbedienung" : "", e.dbm);
}

static void mithoerenUmschalten(uint32_t jetzt) {
  mithoeren = !mithoeren;
  if (mithoeren) {
    mithoerenSeit = jetzt;
    etwasGehoert = false;
    memset(gemerkt, 0, sizeof(gemerkt));
    xQueueReset(empfangen);
    Serial.println("Mithören: an (beim Senden macht es kurz Pause)");
  } else {
    Serial.println("Mithören: aus");
  }
}

// ---------------------------------------------------------------- Befehle

static void antwortZeigen(ab_antwort_t antwort, const char *text) {
  switch (antwort) {
    case AB_OK:         Serial.printf("Sende: %s\n", text); break;
    case AB_BLINKER_AN: Serial.println("Nicht gesendet: Beim Blinken gibt es keine Bremse (wie am Original). Erst a = aus."); break;
    case AB_BREMSE_AN:  Serial.println("Nicht gesendet: Die Bremse ist schon an. B = loslassen."); break;
    case AB_ERST_AUS:   Serial.println("Nicht gesendet: Blinker oder Bremse ist noch an. Erst a = aus."); break;
  }
}

static void blinkerBefehl(uint8_t seite, const char *text, uint32_t jetzt) {
  if (ablauf.bremse) {
    Serial.println("Bremse losgelassen, der Blinker geht vor.");
  }
  ab_blinker(&ablauf, seite, jetzt);
  Serial.printf("Sende: %s\n", ablauf.blinker == BLINKER_AUS ? "Blinker aus" : text);
}

static void ausBefehl(uint32_t jetzt) {
  ab_aus(&ablauf, jetzt);
  Serial.println("Sende: alles aus");
}

static void koppelnBefehl(uint32_t jetzt) {
  antwortZeigen(ab_koppeln(&ablauf, jetzt), "koppeln (5 Sekunden)");
}

static void netidSetzen(const char *text) {
  uint8_t neu[4];
  if (!ab_ruhig(&ablauf)) {
    Serial.println("Nicht geändert: Blinker oder Bremse ist noch an. Erst a = aus.");
    return;
  }
  if (!netid_aus_text(text, neu)) {
    Serial.println("Nicht geändert: Nach N kommen genau 8 Zeichen aus 0-9 und A-F, zum Beispiel N11223344. Nur Nullen oder nur F gehen nicht.");
    return;
  }
  memcpy(netid, neu, sizeof(netid));
  if (speicher.putBytes("netid", netid, sizeof(netid)) != sizeof(netid)) {
    Serial.println("Achtung: Speichern hat nicht geklappt, die NETID gilt nur bis zum Ausschalten.");
  }
  netidZeigen();
}

static void zeichenBefehl(char c, uint32_t jetzt) {
  switch (c) {
    case 'l': blinkerBefehl(BLINKER_LINKS, "links", jetzt); break;
    case 'r': blinkerBefehl(BLINKER_RECHTS, "rechts", jetzt); break;
    case 'w': blinkerBefehl(BLINKER_WARN, "Warnblinker", jetzt); break;
    case 'a': ausBefehl(jetzt); break;
    case 'b': antwortZeigen(ab_bremse(&ablauf, true, jetzt), "Bremse an (kurz)"); break;
    case 'B':
      if (ablauf.bremse && !ablauf.bremse_kurz) {
        ab_aus(&ablauf, jetzt);
        Serial.println("Sende: Bremse aus");
      } else {
        antwortZeigen(ab_bremse(&ablauf, false, jetzt), "Bremse an (bleibt an, B = loslassen)");
      }
      break;
    case 'k': koppelnBefehl(jetzt); break;
    case 'z': {
      const ab_antwort_t antwort = ab_gruppe(&ablauf, jetzt);
      antwortZeigen(antwort, ablauf.gruppe_an ? "Gruppe an" : "Gruppe aus");
      break;
    }
    case 'h': mithoerenUmschalten(jetzt); break;
    case 'n': netidZeigen(); break;
    case '?': hilfeZeigen(); break;
    case ' ':
    case '\t':
    case '\r':
    case '\n': break;
    default:  Serial.println("Diesen Buchstaben kenne ich nicht. ? zeigt die Hilfe."); break;
  }
}

// Nach N werden 8 Zeichen gesammelt, alles andere gilt sofort.
static void seriellLesen(uint32_t jetzt) {
  static char text[9];
  static uint8_t anzahl = 0;
  static bool sammeln = false;
  static uint32_t sammelnSeit = 0;

  while (Serial.available() > 0) {
    const char c = (char)Serial.read();
    if (!sammeln) {
      if (c == 'N') {
        sammeln = true;
        sammelnSeit = jetzt;
        anzahl = 0;
      } else {
        zeichenBefehl(c, jetzt);
      }
      continue;
    }
    const bool ende = c == '\n' || c == '\r';
    if (!ende && c != ' ') {
      text[anzahl++] = c;
    }
    if (ende || anzahl == 8) {
      text[anzahl] = 0;            // zu kurz oder falsch: das merkt netid_aus_text
      sammeln = false;
      netidSetzen(text);
    }
  }
  if (sammeln && jetzt - sammelnSeit >= 10000) {
    sammeln = false;
    Serial.println("NETID nicht geändert: Es kamen keine 8 Zeichen nach dem N.");
  }
}

static void tasteLesen(uint32_t jetzt) {
  const bool gedrueckt = digitalRead(BOOT_PIN) == LOW;
  switch (taste_takt(&taste, gedrueckt, ablauf.blinker != BLINKER_AUS, jetzt)) {
    case TA_EINMAL:  antwortZeigen(ab_bremse(&ablauf, true, jetzt), "Bremse an (kurz)"); break;
    case TA_ZWEIMAL: blinkerBefehl(BLINKER_LINKS, "links", jetzt); break;
    case TA_DREIMAL: blinkerBefehl(BLINKER_RECHTS, "rechts", jetzt); break;
    case TA_LANG:    koppelnBefehl(jetzt); break;
    case TA_AUS:     ausBefehl(jetzt); break;
    case TA_NICHTS:  break;
  }
}

// ---------------------------------------------------------------- Start und Schleife

// Baut jede Nachricht einmal und liest sie wieder. Ergebnis: größte Länge, 0 = Fehler.
static size_t selbsttest() {
  static const uint8_t arten[][2] = {{LUMOS_TYP_KOPPELN, 0}, {LUMOS_TYP_GRUPPE, 1}, {LUMOS_TYP_LICHT, 1}};
  size_t groesste = 0;
  for (const auto &art : arten) {
    uint8_t paket[FUNK_PAKET_MAX];
    const uint8_t wert = 0x10;
    lumos_nachricht_t n;
    const size_t laenge = lumos_paket_bauen(paket, sizeof(paket), art[0], netid, &wert, art[1]);
    if (laenge == 0 || laenge > FUNK_PAKET_MAX || !lumos_lesen(paket, laenge, &n)) {
      return 0;
    }
    if (n.typ != art[0] || n.laenge != art[1] || memcmp(n.netid, netid, 4) != 0) {
      return 0;
    }
    groesste = max(groesste, laenge);
  }
  return groesste;
}

static void netidLaden() {
  uint8_t mac[6] = {};
  esp_efuse_mac_get_default(mac);
  netid_aus_mac(mac, netidStandard);
  memcpy(netid, netidStandard, sizeof(netid));
  uint8_t alt[4];
  speicher.begin("fernbedienung", false);
  if (speicher.isKey("netid") && speicher.getBytes("netid", alt, sizeof(alt)) == sizeof(alt) && netid_gueltig(alt)) {
    memcpy(netid, alt, sizeof(netid));
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);
  pinMode(BOOT_PIN, INPUT_PULLUP);
  ledStart();
  taste_start(&taste, millis());
  netidLaden();
  hilfeZeigen();

  const size_t groesse = selbsttest();
  if (groesse == 0) {
    Serial.println("Selbsttest: FEHLER, das Paket stimmt nicht. Es wird nichts gesendet.");
    return;
  }
  Serial.printf("Selbsttest: gut, größtes Paket %u Byte (erlaubt sind %u)\n", (unsigned)groesse, (unsigned)FUNK_PAKET_MAX);

  empfangen = xQueueCreate(16, sizeof(Empfang));
  if (empfangen == nullptr || !BLEDevice::init("LMM")) {
    Serial.println("Fehler: Bluetooth startet nicht. Bitte die RESET-Taste (EN) drücken.");
    return;
  }
  BLEAdvertising *sender = BLEDevice::getAdvertising();
#if defined(CONFIG_NIMBLE_ENABLED)
  sender->setAdvertisementType(BLE_GAP_CONN_MODE_NON);  // niemand kann sich verbinden
#else
  sender->setAdvertisementType(ADV_TYPE_NONCONN_IND);
#endif
  sender->setScanResponse(false);
  sender->setMinInterval(SENDE_ABSTAND);
  sender->setMaxInterval(SENDE_ABSTAND);

  BLEScan *suche = BLEDevice::getScan();
  suche->setAdvertisedDeviceCallbacks(&mithoerer, true, false);
  suche->setActiveScan(true);      // die Lampe schickt den Akkustand erst auf Nachfrage
  suche->setInterval(100);
  suche->setWindow(90);

  bereit = true;
  netidZeigen();
  Serial.println("Bereit.");
}

void loop() {
  if (!bereit) {
    delay(100);
    return;
  }
  const uint32_t jetzt = millis();
  seriellLesen(jetzt);
  tasteLesen(jetzt);

  switch (ab_takt(&ablauf, jetzt)) {
    case AB_BREMSE_ENDE:  Serial.println("Sende: Bremse aus"); break;
    case AB_BLINKER_ZEIT: Serial.println("45 Sekunden um: Blinker hier beendet, ohne Nachricht (wie am Original). Die Lampe muss selbst aufhören."); break;
    case AB_FERTIG:       Serial.println("Fertig gesendet."); break;
    case AB_NICHTS:       break;
  }

  // Senden und Mithören wechseln sich ab.
  if (ablauf.sendet && sucheAn) {
    sucheStopp();
  }
  if (ablauf.neu) {
    ablauf.neu = false;
    funkStart();
  } else if (!ablauf.sendet && funkAn) {
    funkStopp();
  }
  if (sucheAn && (!mithoeren || jetzt - sucheSeit >= SUCHE_NEU_MS)) {
    sucheStopp();
  }
  if (mithoeren && !sucheAn && !ablauf.sendet) {
    sucheStart(jetzt);
  }

  Empfang e;
  while (mithoeren && xQueueReceive(empfangen, &e, 0) == pdTRUE) {
    empfangZeigen(e, jetzt);
  }
  if (mithoeren && !etwasGehoert && jetzt - mithoerenSeit >= 10000) {
    etwasGehoert = true;           // nur einmal sagen
    Serial.println("Noch nichts gehört. Ist das Licht der Lampe an oder liegt sie auf der Ladeplatte?");
  }

  ledTakt(jetzt);
  delay(5);
}
