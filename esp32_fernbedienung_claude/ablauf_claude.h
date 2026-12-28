//#claude
// Der zeitliche Ablauf der Fernbedienung und der Taste, ohne Arduino.
// Alle Zeiten in Millisekunden; "jetzt" kommt von aussen (millis()).
#ifndef ABLAUF_CLAUDE_H
#define ABLAUF_CLAUDE_H

#include <stdbool.h>
#include <stdint.h>

#include "protokoll_claude.h"

#define ZEIT_AENDERUNG_MS 2000     // jede Aenderung wird 2 s lang wiederholt
#define ZEIT_KOPPELN_MS 5000
#define ZEIT_BREMSE_KURZ_MS 1500   // Taste "b"; das Original bremst mindestens etwa 2 s
#define ZEIT_BLINKER_MS 45000      // links/rechts: danach still beendet, OHNE Nachricht

typedef enum {
  AB_OK,
  AB_BLINKER_AN,                   // Bremse gesperrt, solange geblinkt wird
  AB_BREMSE_AN,                    // wird schon gehalten
  AB_ERST_AUS                      // erst Blinker und Bremse ausschalten
} ab_antwort_t;

typedef enum {
  AB_NICHTS,
  AB_FERTIG,                       // Senden ist zu Ende
  AB_BREMSE_ENDE,                  // kurze Bremse vorbei, "aus" wird gesendet
  AB_BLINKER_ZEIT                  // 45 s um
} ab_ereignis_t;

typedef struct {
  uint8_t blinker;
  uint32_t blinker_seit;
  bool bremse;
  bool bremse_kurz;                // geht von selbst aus
  uint32_t bremse_seit;
  bool gruppe_an;

  bool sendet;                     // so soll der Funk gerade sein
  bool neu;                        // Inhalt hat sich geaendert, Paket neu bauen
  uint8_t typ;
  uint8_t wert;
  uint8_t laenge;
  uint32_t sende_seit;
  uint32_t sende_dauer;
} ablauf_t;

static inline void ab_senden(ablauf_t *a, uint8_t typ, uint8_t wert, uint8_t laenge, uint32_t dauer, uint32_t jetzt) {
  a->typ = typ;
  a->wert = wert;
  a->laenge = laenge;
  a->sende_seit = jetzt;
  a->sende_dauer = dauer;
  a->sendet = true;
  a->neu = true;
}

static inline void ab_licht_senden(ablauf_t *a, uint32_t jetzt) {
  ab_senden(a, LUMOS_TYP_LICHT, licht_byte(a->blinker, a->bremse), 1, ZEIT_AENDERUNG_MS, jetzt);
}

static inline bool ab_ruhig(const ablauf_t *a) { return a->blinker == BLINKER_AUS && !a->bremse; }

// Wie am Original: dieselbe Seite noch einmal = aus. Blinken beendet die Bremse.
static inline void ab_blinker(ablauf_t *a, uint8_t seite, uint32_t jetzt) {
  a->blinker = a->blinker == seite ? BLINKER_AUS : seite;
  a->blinker_seit = jetzt;
  a->bremse = false;
  ab_licht_senden(a, jetzt);
}

static inline void ab_aus(ablauf_t *a, uint32_t jetzt) {
  a->blinker = BLINKER_AUS;
  a->bremse = false;
  ab_licht_senden(a, jetzt);
}

static inline ab_antwort_t ab_bremse(ablauf_t *a, bool kurz, uint32_t jetzt) {
  if (a->blinker != BLINKER_AUS) {
    return AB_BLINKER_AN;
  }
  if (a->bremse && !a->bremse_kurz) {
    return AB_BREMSE_AN;
  }
  a->bremse = true;
  a->bremse_kurz = kurz;
  a->bremse_seit = jetzt;
  ab_licht_senden(a, jetzt);
  return AB_OK;
}

static inline ab_antwort_t ab_koppeln(ablauf_t *a, uint32_t jetzt) {
  if (!ab_ruhig(a)) {
    return AB_ERST_AUS;
  }
  ab_senden(a, LUMOS_TYP_KOPPELN, 0, 0, ZEIT_KOPPELN_MS, jetzt);
  return AB_OK;
}

static inline ab_antwort_t ab_gruppe(ablauf_t *a, uint32_t jetzt) {
  if (!ab_ruhig(a)) {
    return AB_ERST_AUS;
  }
  a->gruppe_an = !a->gruppe_an;
  ab_senden(a, LUMOS_TYP_GRUPPE, a->gruppe_an ? 1 : 0, 1, ZEIT_AENDERUNG_MS, jetzt);
  return AB_OK;
}

// Regelmaessig aufrufen.
static inline ab_ereignis_t ab_takt(ablauf_t *a, uint32_t jetzt) {
  if (a->bremse && a->bremse_kurz && jetzt - a->bremse_seit >= ZEIT_BREMSE_KURZ_MS) {
    a->bremse = false;
    ab_licht_senden(a, jetzt);
    return AB_BREMSE_ENDE;
  }
  if ((a->blinker == BLINKER_LINKS || a->blinker == BLINKER_RECHTS) && jetzt - a->blinker_seit >= ZEIT_BLINKER_MS) {
    a->blinker = BLINKER_AUS;
    return AB_BLINKER_ZEIT;
  }
  if (a->sendet && jetzt - a->sende_seit >= a->sende_dauer) {
    if (a->bremse) {                                        // gehaltene Bremse: gleich noch einmal 2 s
      a->sende_seit = jetzt;
      return AB_NICHTS;
    }
    a->sendet = false;
    return AB_FERTIG;
  }
  return AB_NICHTS;
}

// ---------------------------------------------------------------- Taste

#define TASTE_PRELLEN_MS 30
#define TASTE_PAUSE_MS 400         // so lange auf den naechsten Druck warten
#define TASTE_LANG_MS 3000

typedef enum { TA_NICHTS, TA_EINMAL, TA_ZWEIMAL, TA_DREIMAL, TA_LANG, TA_AUS } taste_ereignis_t;

typedef struct {
  bool roh;
  bool stabil;
  bool sperre;                     // bis zum Loslassen nichts mehr melden
  uint8_t anzahl;
  uint32_t roh_seit;
  uint32_t gedrueckt_seit;
  uint32_t los_seit;
} taste_t;

// Zaehlt erst, wenn die Taste einmal losgelassen war (der Seriell-Monitor kann sie beim Start festhalten).
static inline void taste_start(taste_t *t, uint32_t jetzt) {
  memset(t, 0, sizeof(*t));
  t->roh = t->stabil = t->sperre = true;
  t->roh_seit = jetzt;
}

static inline taste_ereignis_t taste_takt(taste_t *t, bool gedrueckt, bool blinker_an, uint32_t jetzt) {
  if (gedrueckt != t->roh) {
    t->roh = gedrueckt;
    t->roh_seit = jetzt;
  }
  if (t->roh != t->stabil && jetzt - t->roh_seit >= TASTE_PRELLEN_MS) {
    t->stabil = t->roh;
    if (t->stabil) {
      t->gedrueckt_seit = jetzt;
      if (blinker_an) {                                     // waehrend des Blinkens: jeder Druck = aus
        t->anzahl = 0;
        t->sperre = true;
        return TA_AUS;
      }
    } else if (t->sperre) {
      t->sperre = false;
      t->anzahl = 0;
    } else {
      t->anzahl++;
      t->los_seit = jetzt;
      if (t->anzahl >= 3) {
        t->anzahl = 0;
        return TA_DREIMAL;
      }
    }
  }
  if (t->stabil && !t->sperre && jetzt - t->gedrueckt_seit >= TASTE_LANG_MS) {
    t->sperre = true;
    t->anzahl = 0;
    return TA_LANG;
  }
  if (!t->stabil && t->anzahl > 0 && jetzt - t->los_seit >= TASTE_PAUSE_MS) {
    const uint8_t n = t->anzahl;
    t->anzahl = 0;
    return n == 1 ? TA_EINMAL : TA_ZWEIMAL;
  }
  return TA_NICHTS;
}

#endif
