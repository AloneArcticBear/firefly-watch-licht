/* #claude
 * Firefly-Firmware 1.16 (Statusbyte 16; nRF52, S132 v2.0, App-Base 0x1C000). Einstellbar mit der Mac-App "Firefly".
 *
 * Die Lampe kann nur EINE Verbindung halten. Darum gibt es drei Rollen mit je eigener Bluetooth-Adresse:
 *   PHONE  iPhone, liest Mitteilungen (ANCS): "Firefly an" / "Firefly aus"
 *   WATCH  Versuch: tut so, als waere sie ein Trittfrequenz-Sensor. Uhr abonniert -> Licht an
 *   SETUP  Einstell-Modus fuer den Mac. Nur per Taste erreichbar, das ist der Zugriffsschutz.
 *
 * Taste kurz: naechster Modus, nach dem letzten aus. 1,5 s halten (blau) und loslassen: Einstell-Modus.
 * 5 s halten (alle Farben): Update-Modus nach weiteren ~4 s.
 * Status-LED blitzt: blau = nicht verbunden, rot = verbunden aber nicht bereit, gruen = bereit,
 * Doppelblitz = Akku unter ca. 20 %. Tuerkis = Einstell-Modus (blinkt: wartet, dauernd: Mac verbunden).
 *
 * Akku: Taste zweimal schnell druecken, dann blinken alle LEDs schwach, einmal je 10 %. Der gelbe Ring warnt beim
 * Ein- und Ausschalten, wenn der Akku fast leer ist oder morgen wahrscheinlich nicht reicht (gelernt aus den letzten Tagen).
 *
 * Einstell-Modus: Taste dreimal schnell oder 2 s halten.
 * Ganz aus: Taste fuenfmal schnell oder Befehl 0x36. Kein Funk, keine LED, Versorgung ab; nur Uhr, Taste und Ladepin leben.
 * Ein Druck oder das Ladepad weckt sie. Zeitlimit (dann 90 Tage), Watchdog und Rueckweg laufen weiter.
 *
 * Signale (ab Werk aus): Hoert auf die Funk-Nachrichten einer Lumos-Fernbedienung und der eigenen Gruppe: Bremslicht, Blinker, Modus.
 * Sie sendet selbst nichts davon, und kein Funk schaltet das Licht an oder aus.
 *
 * Name: Befehl 0x3B gibt ihr einen eigenen Namen, hoechstens 12 Bytes. Ohne heisst sie "Firefly". Die Befehle "Firefly an" / "Firefly aus" bleiben.
 *
 * Zeiten: Auf Wunsch hoert die Lampe nur zu bestimmten Zeiten auf Uhr oder iPhone. Sonst ruht sie: kein Funk,
 * keine Status-LED, Versorgung P0.27 aus (wie Stock beim Ausschalten). Die Taste weckt sie fuer 10 Minuten.
 * Statt fester Wochenzeiten kann der Mac einen Plan aus dem Kalender schicken (bis 6 Wochen, liegt nur im RAM).
 * Ist er abgelaufen oder nach einem Neustart weg, gelten wieder die Wochenzeiten bzw. "immer".
 * Die Uhrzeit stellt der Mac bei jedem Verbinden; ohne Uhrzeit hoert die Lampe immer zu.
 *
 * Rueckweg: Ein Watchdog (4 s) laeuft ab der ersten Zeile. Absturz, Haenger, Taste halten und
 * das Zeitlimit enden alle im Watchdog-Reset; der naechste Start springt dann in den Bootloader.
 * Flash: schreibt nur Seite 0x27000 (liegt im Codebereich der Stock-App, nicht in deren Einstellungen).
 */
#include <stdint.h>
#include <stddef.h>
#ifndef HOST_TEST
/* Eigenes SVCALL: noipa + "memory", damit neue GCC-Versionen Argumente und Rueckgabepuffer nicht wegoptimieren. */
#define SVCALL(number, return_type, signature) \
    _Pragma("GCC diagnostic push") _Pragma("GCC diagnostic ignored \"-Wreturn-type\"") \
    __attribute__((naked, noipa, unused)) static return_type signature \
    { __asm__ volatile("svc %0\n bx lr" :: "i"((int)(number)) : "r0", "memory"); } \
    _Pragma("GCC diagnostic pop")
#endif
#include "nrf_sdm.h"
#include "nrf_soc.h"
#include "ble.h"
#include "ble_hci.h"

#ifdef HOST_TEST
uint32_t rd(uint32_t a); void wr(uint32_t a, uint32_t v);
const void *flash_ptr(uint32_t a);
#define PTR32(p) 0x20003000UL
#else
#define rd(a)        (*(volatile uint32_t *)(a))
#define wr(a, v)     (*(volatile uint32_t *)(a) = (v))
#define flash_ptr(a) ((const void *)(a))
#define PTR32(p)     ((uint32_t)(p))
void *memcpy(void *d, const void *s, size_t n) { uint8_t *a = d; const uint8_t *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, size_t n) { uint8_t *a = d; while (n--) *a++ = (uint8_t)c; return d; }
#endif
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);

/* ---------- Pins ---------- */
#define P0      0x50000000UL
#define OUTSET  (P0 + 0x508)
#define OUTCLR  (P0 + 0x50C)
#define IN      (P0 + 0x510)
#define CNF(n)  (P0 + 0x700 + 4UL * (n))
#define BTN 7
#define PWR 27
#define WHITE 9
#define RING 12
#define S_BLUE  (1UL << 29)          /* Status-LEDs: AN bei LOW */
#define S_GREEN (1UL << 30)
#define S_RED   (1UL << 31)
#define S_ALL   (S_BLUE | S_GREEN | S_RED)

#define HZ 32U                       /* RTC1-Takt */
#define LIMIT_S 3600U                /* spaetestens nach 60 min Update-Modus ... */
#define LIMIT_OK_S (30U * 86400U)    /* ... bzw. 30 Tage nach der letzten Benutzung */
#define LIMIT_OFF_S (90U * 86400U)   /* ganz ausgeschaltet: 90 Tage, reicht ueber die Sommerferien */
#define HOLD_SETUP (HZ * 3U / 2U)
#define HOLD_QUIT  (HZ * 5U)
#define BOND_ADDR 0x27000UL
#define BOND_MAGIC 0x46463031UL

static volatile uint32_t ticks;
enum { ROLE_PHONE, ROLE_WATCH, ROLE_SETUP };
static int role, want_role;
static void light_off(void);

/* ---------- Protokoll fuer die Fehlersuche, in der Mac-App lesbar ---------- */
enum { L_START = 1, L_CONN, L_DISC, L_SECURE, L_READY, L_WSUB, L_WUNSUB, L_AN, L_AUS, L_BTN, L_SETUP, L_SETUP_END,
       L_REFUSED, L_BATCUT, L_AUTOOFF, L_SAVED, L_REST, L_WAKE, L_PLAN, L_BATSHOW, L_BATWARN, L_OFF, L_DIM,
       L_LEARNED, L_LEARNOUT, L_SCANERR };
#define LOG_N 24
static uint32_t log_buf[LOG_N];                /* Sekunden seit Start << 8 | Ereignis, aeltestes zuerst */
static int log_new;
static void note(uint8_t c)
{
    for (int i = 1; i < LOG_N; i++) log_buf[i - 1] = log_buf[i];
    log_buf[LOG_N - 1] = ticks / HZ << 8 | c;
    log_new = 1;
}
static int quit;                     /* 1 = Watchdog nicht mehr fuettern */
static int bat_cut;                  /* 1 = Akku fast leer, Licht gesperrt */

static int wait_ev(uint32_t a)       /* wartet begrenzt auf ein Hardware-Ereignis */
{
    for (uint32_t n = 0; n < 20000; n++) if (rd(a)) return 1;
    return 0;
}

/* ---------- Einstellungen ---------- */
#define MODES 5
#define LEDS 5
#define CFG_VER 3                    /* 1 = Firmware 3, 2 = Firmware 4 bis 6: ein Tempo je Modus, 12 Bytes */
#define FXS 11
typedef struct {
    uint8_t level[LEDS];             /* Prozent: Weiss, Rot rechts, Rot links, roter Ring, gelber Ring */
    uint8_t fx[LEDS];                /* Bit 0-3 Muster (level_now), Bit 4-7 Versatz in 1/16 Durchlauf */
    uint8_t speed[LEDS];             /* Dauer eines Durchlaufs in 1/16 s */
} mode_t;
typedef struct {
    uint8_t ver, trigger, start_mode, mode_count, auto_off;
    uint8_t flags;                   /* Bit 0: Status-LED auch wenn alles gut ist; Bit 1-7: Mo-So zuhoeren, 0 = immer */
    uint8_t from, to;                /* in Viertelstunden; to <= from: bis zum naechsten Tag */
    mode_t m[MODES];
} cfg_t;
#define CFG_OLD 68                   /* Laenge von Format 1 und 2 */
_Static_assert(sizeof(mode_t) == 15 && sizeof(cfg_t) == 83, "Format");
static const cfg_t cfg_default = { CFG_VER, ROLE_PHONE, 0, 1, 0, 1, 0, 0, {
    { { 20, 0, 0, 20, 0 },  { 0, 0, 0, 0, 0 },       { 16, 16, 16, 16, 16 } },          /* wie Version 2 */
    { { 40, 0, 0, 40, 0 },  { 0, 0, 0, 5, 0 },       { 32, 32, 32, 32, 32 } },
    { { 0, 60, 60, 30, 0 }, { 0, 0x01, 0x81, 0, 0 }, { 12, 12, 12, 12, 12 } },
    { { 60, 0, 0, 0, 0 },   { 0, 0, 0, 0, 0 },       { 16, 16, 16, 16, 16 } },
    { { 0, 0, 0, 0, 60 },   { 0, 0, 0, 0, 1 },       { 8, 8, 8, 8, 8 } } } };

static void mode_fix(mode_t *m)
{
    /* schnellstes Tempo je Muster: hoechstens gut 3 Blitze pro Sekunde, schneller kann Anfaelle ausloesen */
    static const uint8_t fast[FXS] = { 5, 5, 5, 5, 10, 5, 16, 5, 10, 5, 5 };
    for (int i = 0; i < LEDS; i++) {
        if (m->level[i] > 100) m->level[i] = 100;
        if ((m->fx[i] & 15) >= FXS) m->fx[i] = 0;
        if (m->speed[i] < fast[m->fx[i] & 15]) m->speed[i] = fast[m->fx[i] & 15];
        if (m->speed[i] > 160) m->speed[i] = 160;
    }
}
static void cfg_old(cfg_t *c, const uint8_t *d)          /* Format 1 und 2 uebernehmen, d hat CFG_OLD Bytes */
{
    memset(c, 0, sizeof *c);
    memcpy(c, d, 8);
    for (int i = 0; i < MODES; i++) {
        const uint8_t *o = d + 8 + 12 * i;
        mode_t *m = &c->m[i];
        for (int k = 0; k < (d[0] == 1 ? 4 : LEDS); k++) {
            /* 1: [4 Helligkeiten][4 Muster][gelb][Tempo], 2: [5 Helligkeiten][5 Muster][Tempo] */
            int to = d[0] == 1 && k == 3 && o[8] ? 4 : k;
            uint8_t fx = o[(d[0] == 1 ? 4 : LEDS) + k];
            m->level[to] = o[k];
            m->fx[to] = fx == 2 ? 0x81 : fx > 5 ? 0 : fx;                   /* 2 war "blinken versetzt" */
        }
        memset(m->speed, o[d[0] == 1 ? 9 : 10], LEDS);
    }
}
static void cfg_fix(cfg_t *c)
{
    c->ver = CFG_VER;
    if (c->trigger > ROLE_WATCH) c->trigger = ROLE_PHONE;
    if (c->mode_count < 1 || c->mode_count > MODES) c->mode_count = 1;
    if (c->start_mode >= c->mode_count) c->start_mode = 0;
    if (c->from > 95) c->from = 0;
    if (c->to > 95) c->to = 0;
    for (int i = 0; i < MODES; i++) mode_fix(&c->m[i]);
}

/* ---------- Speicher: Kopplungen + Einstellungen, eine Flash-Seite ---------- */
typedef struct { uint32_t magic; ble_gap_enc_key_t key; uint32_t sum; } bond_t;     /* Platz 0 wie in Version 2 */
#define DAYS 10
typedef struct { uint16_t day, min, load; uint8_t mode, rsv; } day_t;   /* Tag mit Licht: Tag seit 1.1.2024, Minuten, Last in 0,1 %h, Modus */
typedef struct {
    uint16_t since;                  /* erster beobachteter Tag, 0 = noch keiner */
    uint16_t used;                   /* gelernt: so viel Prozent Akku ... */
    uint32_t load;                   /* ... fuer so viel Last (0,01 %h; 1 %h = eine LED mit 1 % eine Stunde lang) */
    day_t h[DAYS];                   /* neuester zuerst */
} use_t;
#define RIDES 66
#define R_WATCH 0x0800U              /* von der Uhr eingeschaltet */
#define R_DIM   0x1000U              /* Akku-Reserve hat gedimmt */
#define R_UP    0x2000U              /* Uhrzeit fehlte: day = Minuten seit dem Start der Lampe */
typedef struct { uint16_t day, at, min, load; } ride_t;     /* Fahrt: Tag seit 1.1.2024 (0 = unbekannt), Minute des Tages + R_..., Minuten mit Licht, Last in 0,1 %h; min 0 = leer */
#define STATS 6
typedef struct { uint16_t id, day, at, min, m_min, m_used, rsv; } stat_t;           /* Statistik je Modus: mode_crc, letzte Benutzung wie bei ride_t, Minuten an; gemessen: in m_min Minuten m_used Zehntel Prozent Akku */
typedef struct { uint16_t day, at, min; uint8_t id, slot; } part_t;                 /* so lange war ein Modus am Stueck an: wie ride_t, dazu mode_id und Platz in der Liste */
typedef struct { uint8_t flags, side, id[4], rsv[2]; } lmm_t;                       /* Signale: Bit 0 empfangen, 1 Bremse, 2 Blinker, 3 Modus der Gruppe; side: 0 Mitte, 1 links, 2 rechts, 3 beide; id: NETID, 0 = keine */
#define NAME_MAX 12
typedef struct { uint8_t n, s[15]; } name_t;                                        /* eigener Name in UTF-8, n 0 = keiner, Rest 0 */
typedef struct { bond_t bond[2]; uint32_t cfg_magic; cfg_t cfg; uint32_t cfg_sum; use_t use; uint32_t use_sum;
                 ride_t trip[RIDES]; uint32_t ride_sum;                             /* ab trip neu in Firmware 14 */
                 stat_t ms[STATS]; uint32_t ms_sum; part_t mp[RIDES]; uint32_t mp_sum;
                 lmm_t lm; uint32_t lm_sum;                                         /* ab ms neu in 1.15 */
                 name_t nm; uint32_t name_sum; } store_t;                           /* neu in 1.16, davor alles wie bisher */
#define CFG_MAGIC 0x46464331UL
#define STORE_WORDS ((sizeof(store_t) + 3) / 4)
static union { store_t s; uint32_t w[STORE_WORDS]; } store, img;                    /* img: Kopie waehrend des Schreibens */
static enum { FL_IDLE, FL_ERASE_REQ, FL_ERASING, FL_WRITE_REQ, FL_WRITING } fl;
static int dirty;
#define cfg (store.s.cfg)
#define use (store.s.use)
#define ride (store.s.trip)
#define mstat (store.s.ms)
#define mpart (store.s.mp)
#define lmm (store.s.lm)
#define own_name (store.s.nm)
_Static_assert(offsetof(store_t, trip) == 256 && offsetof(store_t, ms) == 788 && offsetof(store_t, mp) == 876 && offsetof(store_t, lm) == 1408 && offsetof(store_t, nm) == 1420 && sizeof(store_t) == 1440, "Speicher");
_Static_assert(sizeof(stat_t) == 14 && sizeof(part_t) == 8 && STORE_WORDS <= 1024, "Speicher");

static uint32_t fnv(const void *d, size_t n)
{
    const uint8_t *p = d;
    uint32_t s = 0x811C9DC5UL;
    while (n--) s = (s ^ *p++) * 16777619UL;
    return s;
}
static int bond_ok(int i)
{
    const bond_t *b = &store.s.bond[i];
    return b->magic == BOND_MAGIC && b->sum == fnv(&b->key, sizeof b->key);
}
static void time_lost(uint16_t *day, uint16_t *at)       /* vor dem Neustart fehlte die Uhrzeit: bleibt unbekannt */
{
    if (*at & R_UP) { *day = 0; *at &= R_WATCH | R_DIM; }
}
static int same(const uint8_t *d, unsigned n, const char *s, unsigned k);
/* Darf die Lampe so heissen? Gueltiges UTF-8 ohne Steuerzeichen, kein Leerzeichen am Rand. Verboten sind Woerter, an denen
 * die Lumos-App eine Lampe im Update-Modus erkennen koennte: Sie wuerde dann vielleicht selbst flashen. */
static int name_ok(const uint8_t *s, unsigned n)
{
    if (n > NAME_MAX) return 0;
    if (n && (s[0] == ' ' || s[n - 1] == ' ')) return 0;
    for (unsigned i = 0; i < n; i++)
        if (same(s + i, n - i, "ffpvt", 5) || same(s + i, n - i, "dfu", 3) || same(s + i, n - i, "lumos", 5) || same(s + i, n - i, "lmm", 3)) return 0;
    for (unsigned i = 0; i < n; ) {
        unsigned c = s[i++], more = c < 0x80 ? 0 : c < 0xC2 ? 9 : c < 0xE0 ? 1 : c < 0xF0 ? 2 : c < 0xF5 ? 3 : 9;      /* 9: gibt es nicht */
        if (more > n - i) return 0;
        uint32_t u = more ? c & (0x3FU >> more) : c;
        for (unsigned k = 0; k < more; k++, i++) { if ((s[i] & 0xC0) != 0x80) return 0; u = u << 6 | (s[i] & 0x3FU); }
        if (u < 0x20 || (u >= 0x7F && u < 0xA0) || (u >= 0xD800 && u < 0xE000) || u > 0x10FFFF) return 0;
        if ((more == 2 && u < 0x800) || (more == 3 && u < 0x10000)) return 0;                    /* laenger geschrieben als noetig */
    }
    return 1;
}
static void store_load(void)
{
    memcpy(&store, flash_ptr(BOND_ADDR), sizeof store);
    if (store.s.cfg_magic != CFG_MAGIC) cfg = cfg_default;
    else if (store.s.cfg_sum != fnv(&cfg, sizeof cfg) || cfg.ver != CFG_VER) {
        uint8_t old[CFG_OLD];
        uint32_t sum;
        memcpy(old, &cfg, sizeof old);
        memcpy(&sum, (const uint8_t *)&cfg + CFG_OLD, 4);                   /* dort lag die Pruefsumme bis Firmware 6 */
        if (sum == fnv(old, sizeof old) && (old[0] == 1 || old[0] == 2)) cfg_old(&cfg, old);
        else cfg = cfg_default;
    }
    cfg_fix(&cfg);
    if (store.s.use_sum != fnv(&use, sizeof use)) memset(&use, 0, sizeof use);
    if (store.s.ride_sum != fnv(ride, sizeof ride)) memset(ride, 0, sizeof ride);
    if (store.s.ms_sum != fnv(mstat, sizeof mstat)) memset(mstat, 0, sizeof mstat);
    if (store.s.mp_sum != fnv(mpart, sizeof mpart)) memset(mpart, 0, sizeof mpart);
    if (store.s.lm_sum != fnv(&lmm, sizeof lmm)) memset(&lmm, 0, sizeof lmm);
    if (store.s.name_sum != fnv(&own_name, sizeof own_name) || !name_ok(own_name.s, own_name.n)) memset(&own_name, 0, sizeof own_name);
    memset(own_name.s + own_name.n, 0, sizeof own_name.s - own_name.n);
    for (int i = 0; i < RIDES; i++) { time_lost(&ride[i].day, &ride[i].at); time_lost(&mpart[i].day, &mpart[i].at); }
    for (int i = 0; i < STATS; i++) time_lost(&mstat[i].day, &mstat[i].at);
}
static int light, preview;
static int use_dirty;                          /* neuer Tag im Verlauf: speichern, sobald es dunkel ist */
static int lmm_new;                            /* Signale oder Name umgestellt: speichern, sobald 2 s nichts mehr kommt */
static void scan_stop(void);
static void flash_step(void)
{
    if (use_dirty && !light && !preview) { use_dirty = 0; dirty = 1; }
    if (fl == FL_IDLE && dirty) {
        dirty = lmm_new = 0;
        scan_stop();                           /* Loeschen und Schreiben brauchen Pausen im Funk */
        store.s.cfg_magic = CFG_MAGIC;
        store.s.cfg_sum = fnv(&cfg, sizeof cfg);
        store.s.use_sum = fnv(&use, sizeof use);
        store.s.ride_sum = fnv(ride, sizeof ride);
        store.s.ms_sum = fnv(mstat, sizeof mstat);
        store.s.mp_sum = fnv(mpart, sizeof mpart);
        store.s.lm_sum = fnv(&lmm, sizeof lmm);
        store.s.name_sum = fnv(&own_name, sizeof own_name);
        img = store;
        fl = FL_ERASE_REQ;
    }
    if (fl == FL_ERASE_REQ && sd_flash_page_erase(BOND_ADDR / 0x1000) == NRF_SUCCESS) fl = FL_ERASING;
    else if (fl == FL_WRITE_REQ &&
             sd_flash_write((uint32_t *)(uintptr_t)BOND_ADDR, img.w, STORE_WORDS) == NRF_SUCCESS) fl = FL_WRITING;
}

/* ---------- Licht (PWM0 mit 4 Kanaelen; gelber Ring: TIMER1 schaltet den Pin ueber PPI + GPIOTE) ---------- */
#define PWM 0x4001C000UL
#define RED_R 10
#define RED_L 8
#define YELLOW 13
#define LIGHTS (1UL << WHITE | 1UL << RED_R | 1UL << RED_L | 1UL << RING | 1UL << YELLOW)
static volatile uint16_t seq[4];
static int pwm_on;
static unsigned y_now;                         /* gelber Ring in Prozent, 0 = aus */
static int cur_mode, by_watch;
static mode_t pv;
static uint32_t t_fx, t_on, t_use;

/* Grenze wie im Original: laufen die hellen roten LEDs mit, darf jede LED im Mittel hoechstens 40 % haben.
 * Gelb kennt das Original nur blinkend, deshalb im Mittel hoechstens 50 %.
 * Beide Ringe zusammen duerfen nie mehr als ein Ring allein. */
static unsigned level_max(const mode_t *m, int k)
{
    static const uint8_t share[FXS] = { 10, 20, 17, 80, 40, 20, 30, 30, 24, 20, 25 };   /* 10 / Leuchtanteil, abgerundet */
    unsigned top = 100, lim = m->level[1] || m->level[2] ? 40 : k == 4 ? 50 : 100;
    if (k >= 3 && m->level[3] && m->level[4]) { top = 50; lim = lim == 40 ? 20 : 50; }
    lim = lim * share[m->fx[k] & 15] / 10;
    if (lim > top) lim = top;
    return m->level[k] < lim ? m->level[k] : lim;
}
static unsigned level_now(const mode_t *m, int k, uint32_t t)
{
    unsigned n = m->speed[k] * 2U, v = level_max(m, k), x, w = n / 10;
    unsigned p = (t % n + n - n * (m->fx[k] >> 4) / 16) % n;                /* Versatz: faengt spaeter an */
    int blitz = p < n / 8, zwei = blitz || (p >= n / 4 && p < n / 4 + n / 8);
    x = (p < n / 2 ? p : n - p) * 200U / n;
    switch (m->fx[k] & 15) {
    case 1: return p < n / 2 ? v : 0;                                       /* blinken */
    case 2: return p < n / 2 ? v : (v + 9) / 10;                            /* hell und schwach, 10 zu 1, nie ganz aus */
    case 3: return blitz ? v : 0;                                           /* kurz blitzen */
    case 4: return zwei ? v : 0;                                            /* Doppelblitz */
    case 5: return v * x * x / 10000U;                                      /* pulsieren */
    case 6: return p < 5 * w && !(p / w & 1) ? v : 0;                       /* Dreifachblitz */
    case 7: return blitz ? v : (v + 4) / 5;                                 /* Dauerlicht mit Blitz */
    case 8: return zwei ? v : (v + 4) / 5;                                  /* Dauerlicht mit Doppelblitz */
    case 9: x = v * x * x / 10000U; return x > v / 10 ? x : (v + 9) / 10;   /* atmen, nie ganz aus */
    case 10: x = 100U - p * 100U / n; return v * x * x / 10000U;            /* hell an, langsam ausklingen */
    default: return v;
    }
}
#define TMR 0x40009000UL
#define GTE 0x40006000UL
static void yellow_set(unsigned v)
{
    if (v > 99) v = 99;                        /* 100 % waere Ein- und Ausschalten im selben Moment */
    if (v == y_now) return;
    if (v) {
        wr(TMR + 0x540, v * 10);               /* CC0: Pin aus */
        if (y_now) {
            if (v < y_now) {                   /* Zeitpunkt schon vorbei? Dann von Hand aus, sonst blitzt es */
                wr(TMR + 0x048, 1);
                if (rd(TMR + 0x548) >= v * 10) wr(GTE + 0x060, 1);
            }
            y_now = v;
            return;
        }
        wr(TMR + 0x504, 0);
        wr(TMR + 0x508, 0);                    /* 16 Bit */
        wr(TMR + 0x510, 4);                    /* 1 MHz */
        wr(TMR + 0x544, 1000);                 /* CC1: Pin an, Zaehler auf 0 */
        wr(TMR + 0x200, 2);
        wr(TMR + 0x00C, 1);
        wr(GTE + 0x510, 3UL | YELLOW << 8);    /* Pin startet aus: ohne PPI bleibt die LED dunkel */
        if (sd_ppi_channel_assign(0, (const volatile void *)(TMR + 0x140), (const volatile void *)(GTE + 0x060)) == NRF_SUCCESS &&
            sd_ppi_channel_assign(1, (const volatile void *)(TMR + 0x144), (const volatile void *)(GTE + 0x030)) == NRF_SUCCESS &&
            sd_ppi_channel_enable_set(3) == NRF_SUCCESS) {
            wr(TMR + 0x000, 1);
            y_now = v;
            return;
        }
    }
    (void)sd_ppi_channel_enable_clr(3);
    wr(TMR + 0x010, 1);                        /* SHUTDOWN: STOP allein kostet weiter Strom */
    wr(GTE + 0x510, 0);
    wr(OUTCLR, 1UL << YELLOW);
    y_now = 0;
}
static void pwm_stop(void)
{
    if (!pwm_on) return;
    pwm_on = 0;
    yellow_set(0);
    wr(PWM + 0x104, 0);
    wr(PWM + 0x004, 1);
    (void)wait_ev(PWM + 0x104);      /* laufende Periode (1 ms) zu Ende bringen */
    wr(PWM + 0x500, 0);
    for (int i = 0; i < 4; i++) wr(PWM + 0x560 + 4UL * i, 0xFFFFFFFFUL);
    wr(OUTCLR, LIGHTS);
}
/* Akku-Anzeige und Warnung legen sich kurz ueber das normale Licht */
enum { SH_NONE, SH_BAT, SH_WARN, SH_OFF };
static int asleep;                             /* ganz aus */
static int off_check;                          /* Licht ging gerade aus: gleich pruefen, ob der Akku noch reicht */
static int show, show_n;                       /* show_n: so oft blinken; 0 = Akkustand unbekannt, einmal lang */
static uint32_t t_show;
static int show_len(void)
{
    return show == SH_OFF ? 40 : show == SH_WARN ? 6 + show_n * 16 : !show_n ? 24 + 64 : 24 + show_n * 20 + (show_n > 5 ? 16 : 0) + 12;
}
static unsigned show_level(int k)
{
    uint32_t t = ticks - t_show;
    if (show == SH_OFF) return k == 3 && t < 40 ? 10 - t / 4 : 0;             /* roter Ring geht langsam aus */
    if (show == SH_WARN) return k == 4 && t >= 6 && (t - 6) / 16 < (uint32_t)show_n && (t - 6) % 16 < 8 ? 10 : 0;
    if (t < 24) return 0;                      /* erst dunkel, dabei wird gemessen */
    t -= 24;
    if (!show_n) return t < 64 ? 5 : 0;
    if (t >= 100) { if (t < 116) return 0; t -= 16; }                       /* nach 5 kurz Pause, dann zaehlt es sich leichter */
    return t / 20 < (uint32_t)show_n && t % 20 < 9 ? 5 : 0;
}
static uint8_t lv[LEDS];                       /* so hell sind die LEDs gerade, in Prozent */
/* Akku-Reserve: Reicht der Akku bei diesem Modus keine Stunde mehr, wird das Licht langsam dunkler (dim_tick) */
#define DIM_MIN 30
static int dim = 100, dim_to = 100;            /* jetzt und Ziel, in Prozent der eingestellten Helligkeit */
static int dimmed(int v) { v = v * dim / 100; return v ? v : 1; }
/* Signale legen sich ueber das Licht und die Akku-Anzeige; t_fx bleibt, danach geht der Modus im Takt weiter */
static int sig_turn, sig_brake;                /* 0, 1 links, 2 rechts, 3 Warnblinker; Bremse 0/1 */
static uint32_t t_turn, t_brake;
static int sig_mute;                           /* Taste hat es beendet: Wiederholungen bringen es nicht zurueck */
static int sig_s;                              /* das zeigen die LEDs: 0 nichts, 1 Bremse, 2 Gelb hell, 3 Gelb dunkel */
static int grp = -1;                           /* Modus der Gruppe, der noch wartet */
/* Blitzgrenze, egal was gefunkt wird: Rot, roter und gelber Ring werden fruehestens alle 11 Schritte wieder heller, also hoechstens 3 mal je Sekunde */
#define FLASH 11
static const uint8_t rang[4][3] = { { 1, 1, 1 }, { 2, 2, 0 }, { 1, 0, 2 }, { 1, 1, 0 } };      /* 0 dunkel, 1 wie im Modus, 2 voll */
static uint32_t t_rise[3];                     /* zuletzt heller geworden */
static uint8_t rising[3];                      /* seitdem nicht dunkler: noch derselbe Blitz */
static int sig_on(void) { return sig_turn || sig_brake || sig_s; }
static void sig_set(int z)
{
    for (int g = 0; g < 3; g++) {
        if (rang[z][g] > rang[sig_s][g]) { rising[g] |= ticks - t_rise[g] >= FLASH; t_rise[g] = ticks; }      /* zu frueh (sig_end): der naechste wartet */
        else if (rang[z][g] < rang[sig_s][g]) rising[g] = 0;
    }
    sig_s = z;
}
static void sig_end(void) { sig_turn = sig_brake = 0; grp = -1; sig_set(0); }
static void sig_btn(void) { sig_mute |= sig_on(); sig_end(); }
static void sig_step(void)                     /* zeigen, was gelten soll, sobald die Blitzgrenze es zulaesst */
{
    int z = sig_turn ? 2 + (int)((ticks - t_turn) / (HZ / 4) & 1) : sig_brake;
    if (z == sig_s || (sig_s == 1 && ticks - t_rise[0] < FLASH)) return;     /* Bremse mindestens 1/3 s: danach darf sie sofort wieder an */
    for (int g = 0; g < 3; g++) if (rang[z][g] > rang[sig_s][g] && !rising[g] && ticks - t_rise[g] < FLASH) return;
    sig_set(z);
}
static int sig_level(int k, int v)             /* Beide Ringe zusammen nie mehr als einer: leuchtet der eine voll, ist der andere dunkel */
{
    int a = k ? rang[sig_s][k < 3 ? 0 : k - 2] : 1;
    return a == 1 ? v : a ? 100 : 0;
}
static void render(void)
{
    const mode_t *m = preview ? &pv : light ? &cfg.m[cur_mode] : NULL;
    int s = sig_s && show != SH_OFF && !bat_cut;
    if (quit || (!show && !s && (!m || bat_cut))) { pwm_stop(); memset(lv, 0, sizeof lv); return; }
    for (int k = 0; k < LEDS; k++) {
        int v = (int)(show ? show_level(k) : m ? level_now(m, k, ticks - t_fx) : 0);
        if (s) v = sig_level(k, v);
        lv[k] = (uint8_t)(v && (!show || s) && !preview ? dimmed(v) : v);
    }
    int neu = !pwm_on;
    for (int k = 0; k < 4; k++) {
        uint16_t v = (uint16_t)((100U - lv[k]) * 10U);      /* wie Stock: AUS-Anteil von 1000 */
        if (seq[k] != v) { seq[k] = v; neu = 1; }
    }
    if (!pwm_on) {
        pwm_on = 1;
        wr(PWM + 0x560, WHITE);
        wr(PWM + 0x564, RED_R);
        wr(PWM + 0x568, RED_L);
        wr(PWM + 0x56C, RING);
        wr(PWM + 0x500, 1);
        wr(PWM + 0x504, 0);
        wr(PWM + 0x50C, 4);          /* 1 MHz */
        wr(PWM + 0x508, 1000);
        wr(PWM + 0x510, 2);          /* ein Wert je Kanal */
        wr(PWM + 0x514, 0);
        wr(PWM + 0x520, PTR32(seq));
        wr(PWM + 0x524, 4);
        wr(PWM + 0x528, 0);
        wr(PWM + 0x52C, 0);
    }
    if (neu) wr(PWM + 0x008, 1);
    yellow_set(lv[4]);
}
static void show_start(int what, int n) { show = what; show_n = n; t_show = ticks; note(what == SH_OFF ? L_OFF : what == SH_BAT ? L_BATSHOW : L_BATWARN); }
static void sleep_now(void)
{
    light = by_watch = preview = off_check = 0;
    sig_end();
    asleep = 1;
    show_start(SH_OFF, 0);
    render();
}
static uint32_t t_off;
static int bat_empty_soon(void);
static void light_on(int mode)
{
    if (quit || bat_cut || asleep) return;
    if (!light && !preview && bat_empty_soon()) show_start(SH_WARN, 3);
    off_check = 0;
    cur_mode = mode < cfg.mode_count ? mode : 0;
    if (!light) dim = dim_to = 100;
    light = 1;
    t_on = t_fx = t_use = ticks;
    render();
}
static void light_off(void)
{
    if (light) { off_check = 1; t_off = ticks; }
    light = 0;
    by_watch = 0;
    sig_end();
    render();
}
static void light_tick(void)
{
    if (light && cfg.auto_off && ticks - t_on >= cfg.auto_off * 60U * HZ) { note(L_AUTOOFF); light_off(); }
    render();
}

/* ---------- Akku ----------
 * Messung wie im Original: AIN4, Verstaerkung 1/2, 0,6 V intern, 10 Bit.
 * Stock-Tabelle ohne Ladegeraet: 874 = 100 %, 853 = 98 %, 725 = 1 %. */
#define ADC 0x40007000UL
#define CHG 4                        /* LOW = wird geladen */
static volatile int16_t adc_buf;
#define WEEK 604800UL
static uint32_t clock0, t_adv;                 /* Ortszeit bei ticks = 0, in Sekunden seit Mo 1.1.2024 0:00 */
static int clock_ok, awake = 1, pwr = 1, btn_down;
static uint32_t t_btn;
static int btn_ok;                             /* Taste wurde schon einmal erfolgreich gedrueckt */
#define PLAN_MAX 128
#define PLAN_LEN (45U * 1440)                  /* Minuten, passt in 16 Bit */
static struct { uint16_t on, off; } plan[PLAN_MAX];   /* Minuten ab plan0, hier hoert die Lampe zu */
static uint32_t plan0;
static uint16_t plan_len;                      /* so viele Minuten gilt der Plan; 0 = kein Plan */
static uint8_t plan_n;
static uint32_t local_now(void) { return clock0 + ticks / HZ; }
static int plan_left(void)                     /* Minuten, die der Plan noch gilt; 0 = gilt nicht */
{
    uint32_t m = (local_now() - plan0) / 60;   /* vor dem Anfang laeuft das ueber und gilt auch nicht */
    return plan_len && clock_ok && m < plan_len ? (int)(plan_len - m) : 0;
}
static int pad;
static int bat_low, bat_raw, bat_chg;
static int chg_new;                            /* gerade aufs Ladepad gelegt */
static uint32_t t_bat = 2 * HZ;

static int adc_read(void)            /* 0 = keine brauchbare Messung */
{
    adc_buf = 0;
    wr(ADC + 0x5F0, 1);
    wr(ADC + 0x5F4, 0);
    wr(ADC + 0x550, 5);
    wr(ADC + 0x554, 0);
    wr(ADC + 0x558, 4UL << 8 | 2UL << 16);
    wr(ADC + 0x62C, PTR32(&adc_buf));
    wr(ADC + 0x630, 1);
    wr(ADC + 0x100, 0);
    wr(ADC + 0x104, 0);
    wr(ADC + 0x114, 0);
    wr(ADC + 0x500, 1);
    wr(ADC + 0x000, 1);
    int ok = wait_ev(ADC + 0x100);
    if (ok) { wr(ADC + 0x004, 1); ok = wait_ev(ADC + 0x104); }
    wr(ADC + 0x008, 1);
    (void)wait_ev(ADC + 0x114);
    wr(ADC + 0x500, 0);
    int v = adc_buf;
    return ok && v >= 500 && v <= 1023 ? v : 0;
}

static uint16_t adc_four[4], bat_four[4];       /* die 4 Einzelmessungen: zuletzt, und die von bat_raw */
static uint32_t t_raw;                         /* da wurde bat_raw gemessen */
static int adc_avg(void)
{
    int sum = 0;
    memset(adc_four, 0, sizeof adc_four);
    for (int i = 0; i < 4; i++) { int v = adc_read(); if (!v) return 0; adc_four[i] = (uint16_t)v; sum += v; }
    return (sum + 2) / 4;
}
/* Leuchten LEDs, sinkt die Spannung. Deshalb zaehlen nur Messungen im Dunkeln (mittlerer Wert der letzten 5);
 * solange Licht an ist, rechnet die Lampe mit dem gelernten Verbrauch weiter. */
#define CHG_OFFSET 22                /* am Lader liegt der Messwert laut Original ueberall etwa 22 hoeher */
static int rest_v[5], rest_n, bat_v;           /* bat_v: ruhiger Messwert ohne Licht und Lader, 0 = unbekannt */
static uint32_t t_dark = 0U - 12U * HZ;        /* zuletzt Licht oder Wechsel am Lader */
static uint32_t load_acc, load_since;          /* Last seit der letzten Messung im Dunkeln, in 0,01 %h */
static uint32_t seg_load, seg_lm, seg_on;      /* Last seit dem letzten Laden, dieselbe bei der letzten Messung, Schritte wach */
static int seg_p, seg_used;                    /* Akku am Anfang davon (0 = unbekannt), bisher verbraucht */

static int pct(int v)                          /* Stuetzstellen aus dem Original */
{
    int p = v >= 853 ? 98 + (v - 853) * 2 / (874 - 853) : 1 + (v - 725) * 97 / (853 - 725);
    return p < 1 ? 1 : p > 100 ? 100 : p;
}
/* Gelernter Verbrauch in Tausendstel Prozent Akku je %h. Startwert aus den Herstellerangaben (etwa 35 h mit 20 %). */
static unsigned rate(void)
{
    unsigned k = (15000U + (use.used + (unsigned)seg_used) * 1000U) / (100U + (use.load + seg_lm) / 100U);
    return k < 30 ? 30 : k > 900 ? 900 : k;
}
static uint8_t bat_percent(void)               /* 255 = unbekannt */
{
    if (!bat_v) return (uint8_t)(bat_raw ? pct(bat_raw - (bat_chg ? CHG_OFFSET : 0)) : 255);
    int p = pct(bat_v) - (bat_chg ? 0 : (int)(load_since * rate() / 100000U));
    return (uint8_t)(p < 1 ? 1 : p);
}
static void learn(void)                        /* nach mindestens 5 min im Dunkeln */
{
    int p = pct(bat_v);
    if (bat_chg) return;
    if (!seg_p || !seg_load) { seg_p = p; seg_load = seg_lm = 0; seg_used = 0; seg_on = 0; return; }
    int u = seg_p - p - (int)(seg_on / (86400U * HZ));             /* etwa 1 % am Tag braucht sie auch ohne Licht */
    seg_used = u < 0 ? 0 : u;
    seg_lm = seg_load;
}
/* Strecke zwischen zwei ruhigen Messungen: Akku am Anfang (0,1 %, 0 = unbekannt), Modus und Sekunden, bad: nicht nur dieser eine Modus in voller Helligkeit */
static struct { uint32_t t0, sec, sig; int base, bad, open, now; uint16_t id, min, used; } span;                  /* sig: Sekunden davon mit Signal */
/* Nach dem Licht erholt sich der Akku noch lange: open = eingetragen, wird aber mit jeder ruhigen Messung (now) berichtigt, bis wieder Licht
   kommt, geladen wird oder eine Stunde um ist. min, used: so stand es vorher in der Statistik */
static void part_end(void);
static void span_close(int save)
{
    if (!span.open) return;
    span.base = span.now;
    span.open = span.bad = 0;
    span.sec = span.sig = 0;
    if (save) use_dirty = 1;                   /* kommt vorher Licht, wird es mit der naechsten Fahrt gespeichert */
}
static void span_rest(int v)                   /* Messwert nach mindestens 5 min im Dunkeln, ohne Lader */
{
    int p = v >= 853 ? 980 + (v - 853) * 20 / 21 : 10 + (v - 725) * 970 / 128;                  /* wie pct, aber in 0,1 % */
    p = p < 1 ? 1 : p > 1000 ? 1000 : p;
    if (!light) part_end();
    int i = 0, ok = span.base && !span.bad && span.sig * 20 <= span.sec && span.sec >= 60 && span.base - p > -30;     /* 3 % mehr als vorher: da hat jemand geladen */
    while (i < STATS && !(mstat[i].min && mstat[i].id == span.id)) i++;
    if (i < STATS && (ok || span.open)) {
        if (!span.open) { span.min = mstat[i].m_min; span.used = mstat[i].m_used; }
        int a = span.min, b = span.used;
        if (ok) { a += (int)((span.sec + 30) / 60); b += span.base - p; }
        if (b < 0) b = 0;                      /* mal misst sie etwas zu viel, mal zu wenig: im Mittel stimmt es */
        while (a > 60000 || b > 60000) { a /= 2; b /= 2; }
        mstat[i].m_min = (uint16_t)a;
        mstat[i].m_used = (uint16_t)b;
        span.open = ok;
    }
    span.now = p;
    if (span.open && ticks - t_dark < 3600 * HZ) return;
    span_close(1);
    span.base = p;
    span.bad = 0;
    span.sec = span.sig = 0;
}
static int median(const int *v, int n)         /* n hoechstens 5 */
{
    int a[5];
    for (int i = 0; i < n; i++) { int j = i; for (; j > 0 && a[j - 1] > v[i]; j--) a[j] = a[j - 1]; a[j] = v[i]; }
    return a[n / 2];
}
static void rest_add(int v)
{
    for (int i = 4; i > 0; i--) rest_v[i] = rest_v[i - 1];
    rest_v[0] = v;
    if (rest_n < 5) rest_n++;
    int now = median(rest_v, rest_n), d = now - bat_v;
    if (!bat_v || (d < 0 ? -d : d) >= ((d > 0) == bat_chg ? 3 : 6)) bat_v = now;
    load_since = 0;
    if (!seg_load || ticks - t_dark >= 300 * HZ) learn();
    if (!bat_chg && ticks - t_dark >= 300 * HZ && ticks - span.t0 >= 300 * HZ) span_rest(now);
}
static void bat_now(void)                      /* kurz nach dem Licht: nur uebernehmen, wenn die Schaetzung deutlich daneben liegt */
{
    int v = adc_avg(), chg = !(rd(IN) & (1UL << CHG)), p = bat_percent();
    if (!v || chg != bat_chg || sig_on()) return;                            /* ein Signal zieht die Spannung herunter */
    v -= chg ? CHG_OFFSET : 0;
    int d = pct(v) - p;
    if (p == 255 || d > 10 || d < -10) { bat_v = v; load_since = 0; rest_n = 0; }
}
/* Akku-Reserve, alle 10 s mit einem neuen Messwert v (0 = keiner). Bei 730 unter Licht (etwa 5 %) schaltet bat_tick ab,
 * also zaehlt hier dieselbe Spannung: Wie lange reicht es bei diesem Modus noch bis dahin? */
static int dim_fast;                           /* Spannung schon an der Grenze: schnell dunkler */
static void dim_aim(int v)
{
    static int w[5], n, low, mode;
    if (!light || bat_chg) { dim_to = 100; n = low = dim_fast = 0; return; }
    if (!v || preview) return;                               /* die Vorschau vom Mac belastet den Akku anders als die Fahrt */
    if (mode != cur_mode) { mode = cur_mode; n = 0; dim_to = 100; }          /* anderer Modus, anderer Verbrauch */
    for (int i = 4; i > 0; i--) w[i] = w[i - 1];
    w[0] = v;
    if (n < 5) n++;
    if (v > 730) low = 0; else if (low < 2) low++;
    dim_fast = low == 2 && (n < 5 || pct(median(w, n)) <= 30);               /* zwei Ausreisser bei gutem Akku zaehlen nicht */
    if (n < 3 && !dim_fast) return;
    int p = pct(median(w, n)), to = 100;
    if (dim_fast || p <= 5) to = DIM_MIN;
    else if (p <= 30) {
        const mode_t *m = &cfg.m[cur_mode];
        unsigned sum = 0;                                    /* mittlere Helligkeit aller LEDs zusammen, in 1/16 % */
        for (int k = 0; k < LEDS; k++) {
            unsigned len = m->speed[k] * 2U, all = 0;
            if (m->level[k]) for (unsigned t = 0; t < len; t++) all += level_now(m, k, t);
            sum += all * 16 / len;
        }
        unsigned need = sum * rate() / 16;                   /* Verbrauch in Tausendstel Prozent Akku je Stunde */
        unsigned x = need ? (unsigned)(p - 5) * 100000U / need : 100;
        to = x > 100 ? 100 : x < DIM_MIN ? DIM_MIN : (int)x;
    }
    if (to < dim_to || p > 60) dim_to = to;                  /* sonst nicht wieder heller, das wuerde nur schwanken */
}
static void dim_tick(void)                     /* langsam: 1 Punkt alle 2 s, an der Grenze 4 je Sekunde */
{
    static uint32_t t_dim;
    if (dim == dim_to || ticks - t_dim < (dim_fast ? HZ / 4 : 2 * HZ)) return;
    t_dim = ticks;
    if (dim == 100) note(L_DIM);
    dim += dim < dim_to ? 1 : -1;
}
static int pwr_new;                            /* Versorgung war aus: Lader kann laengst gewechselt haben, nicht erst 12 s warten */
static void bat_tick(void)
{
    static int low_n;
    static uint32_t t_sig, late;               /* Bremse und Blinker verfaelschen die Messung: abwarten, zusammen hoechstens 10 s */
    if (sig_on()) t_sig = ticks;
    if (!pwr || (int32_t)(ticks - t_bat) < 0) return;
    if (t_sig && ticks - t_sig < HZ / 2 && late < 10 * HZ) { late++; return; }
    t_bat = ticks + 10 * HZ;
    int v = adc_avg(), chg = !(rd(IN) & (1UL << CHG));
    bat_raw = v;
    memcpy(bat_four, adc_four, sizeof bat_four);
    t_raw = ticks;
    if (chg != bat_chg) {
        bat_chg = chg_new = chg;
        if (!pwr_new) t_dark = ticks;
        rest_n = 0;
        if (chg) {                             /* Laden beginnt: Gelerntes festhalten */
            use.used = (uint16_t)(use.used + seg_used);
            use.load += seg_lm;
            if (use.load > 60000) { use.load /= 2; use.used /= 2; }
        }
        seg_p = seg_used = 0;
        seg_load = seg_lm = 0;
        span_close(1);
        span.base = 0;
        span.t0 = ticks;
    }
    pwr_new = 0;
    dim_aim(v);
    if (!v) return;                  /* lieber keine Aussage als ein falsches Abschalten */
    if (v > 730) late = 0;
    if (ticks - t_dark >= 12 * HZ) rest_add(v - (chg ? CHG_OFFSET : 0));
    else if (chg && bat_v && ticks - t_dark < HZ && v - CHG_OFFSET >= bat_v + 3) bat_v = v - CHG_OFFSET;      /* laedt mit Licht */
    if (bat_chg) { low_n = 0; bat_low = 0; bat_cut = 0; return; }
    bat_low = v <= (bat_low ? 765 : 750);
    if (v > 730) low_n = 0;
    else if (light && !preview && dim > DIM_MIN) { }                     /* erst dimmen, das entlastet den Akku; solange nicht weiterzaehlen */
    else if (low_n < 3 && ++low_n == 3) { note(L_BATCUT); light_off(); bat_cut = 1; preview = 0; }   /* 3 x in Folge */
    if (v >= 760) bat_cut = 0;
}

/* ---------- Gewohnheit: wie viel Akku braucht morgen? ---------- */
static uint16_t today, today_s[MODES];         /* heutiger Tag, Sekunden je Modus */
static uint32_t today_load;                    /* 0,01 %h */
static uint16_t crc16(const uint8_t *d, unsigned n);
static cfg_t stage;                            /* Einstellungen, die gerade vom Mac kommen */
static uint16_t mode_crc(int i) { return crc16((const uint8_t *)&cfg.m[i], sizeof(mode_t)); }            /* bleibt beim Umsortieren gleich */
static uint8_t mode_id(int i) { return (uint8_t)mode_crc(i); }
static day_t today_get(void)
{
    uint32_t sum = 0, l = today_load / 10;
    int best = 0;
    for (int i = 0; i < MODES; i++) { sum += today_s[i]; if (today_s[i] > today_s[best]) best = i; }
    return (day_t){ today, (uint16_t)(sum / 60), (uint16_t)(l > 65535 ? 65535 : l), mode_id(best), 0 };
}
/* Neue Einstellungen uebernehmen. Wurden Modi verschoben, wandern die heutigen Zeiten und das laufende Licht mit. */
static void cfg_take(void)
{
    uint16_t s[MODES];
    int on = cur_mode;
    memcpy(s, today_s, sizeof s);
    memset(today_s, 0, sizeof today_s);
    for (int j = 0; j < MODES; j++) {
        int to = j;
        for (int i = 0; i < MODES && i < stage.mode_count; i++)
            if (fnv(&stage.m[i], sizeof(mode_t)) == fnv(&cfg.m[j], sizeof(mode_t))) { to = i; break; }
        today_s[to] = (uint16_t)(today_s[to] + s[j]);
        if (j == on) cur_mode = to;
    }
    cfg = stage;
}
static int weekend(uint32_t d) { return d % 7 >= 5; }
/* Schaetzung fuer Tag d: Schnitt der letzten 3 Wochen, Mo-Fr und Wochenende getrennt. -1 = noch nichts gelernt */
static int predict(uint32_t d, day_t *out)
{
    unsigned seen = 0, n = 0, load = 0, min = 0;
    memset(out, 0, sizeof *out);
    if (!clock_ok || !use.since) return -1;
    for (uint32_t x = d - 1; x + 21 >= d && x >= use.since; x--) {
        if (use.h[DAYS - 1].day && x < use.h[DAYS - 1].day) break;          /* aelter als der Verlauf: unbekannt */
        if (weekend(x) != weekend(d) || x > today) continue;
        day_t t = today_get();
        const day_t *e = x == today && t.min >= 3 ? &t : NULL;
        for (int i = 0; i < DAYS && !e; i++) if (use.h[i].day == x) e = &use.h[i];
        if (!e && x == today) continue;        /* heute kann noch etwas kommen */
        seen++;
        if (!e) continue;
        if (!n++) out->mode = e->mode;
        load += e->load;
        min += e->min;
    }
    if (!seen) return -1;
    if (n * 2 < seen) return 0;                /* an solchen Tagen meistens kein Licht */
    out->min = (uint16_t)(min / n);
    out->load = (uint16_t)(load / n);
    unsigned p = (out->load * rate() + 9999U) / 10000U;
    return p > 100 ? 100 : (int)p;
}
static int bat_empty_soon(void) { int p = bat_percent(); return !bat_chg && p <= 20; }
static int bat_warn(void)                      /* fast leer, oder morgen bleiben keine 10 % Reserve */
{
    day_t e;
    int p = bat_percent(), need = predict(today + 1U, &e);
    if (bat_chg || p == 255) return 0;
    if (need > 80) need = 80;
    return p <= 20 || (need > 0 && p < need + 10);
}
static void use_day(void)                      /* neuer Tag? */
{
    if (!clock_ok) return;                     /* ohne Uhrzeit wird nichts gelernt */
    uint16_t d = (uint16_t)(local_now() / 86400);
    if (d == today) return;
    if (today && d > today) {
        day_t t = today_get();
        if (t.min >= 3) {
            for (int i = DAYS - 1; i > 0; i--) use.h[i] = use.h[i - 1];
            use.h[0] = t;
            use_dirty = 1;
        }
    }
    if (!today || d > today) { memset(today_s, 0, sizeof today_s); today_load = 0; }
    if (!use.since || use.since > d) { use.since = d; use_dirty = 1; }
    today = d;
}
/* ---------- Fahrten: wann, wie lange mit Licht, wie viel Last ---------- */
#define GAP (300U * HZ)                        /* bis 5 min dunkel: dieselbe Fahrt */
static uint32_t r_t0, r_last, r_sec, r_load;   /* laufende Fahrt: Beginn, zuletzt Licht, Sekunden mit Licht, 0,01 %h; r_sec 0 = keine */
static unsigned r_flag;
static ride_t ride_make(uint32_t t0, unsigned flag, uint32_t sec, uint32_t load)
{
    uint32_t t = t0 / HZ, l = load / 10, m = sec / 60;
    ride_t r = { 0, (uint16_t)flag, (uint16_t)(m > 65535 ? 65535 : m), (uint16_t)(l > 65535 ? 65535 : l) };
    if (clock_ok) { t += clock0; r.day = (uint16_t)(t / 86400); r.at |= (uint16_t)(t % 86400 / 60); }
    else if (t / 60 <= 65535) { r.day = (uint16_t)(t / 60); r.at |= R_UP; }
    return r;
}
/* Welcher Modus war wann an? Gespeichert wird das zusammen mit der Fahrt, nicht oefter. */
static uint32_t p_t0, p_sec, p_wait;           /* laufender Modus: Beginn, Sekunden (0 = keiner); p_wait: Sekunden, solange noch durchgeschaltet wird */
static unsigned p_flag;
static uint16_t p_id;
static uint8_t p_slot;
static void part_end(void)
{
    static struct { uint16_t id, sec; } rest[STATS];                         /* was je Modus noch unter einer Minute liegt */
    uint32_t sec = p_sec;
    int i;
    p_sec = p_wait = 0;
    if (!sec) return;
    ride_t r = ride_make(p_t0, p_flag, sec, 0);
    if (r.min) {
        for (i = RIDES - 1; i > 0; i--) mpart[i] = mpart[i - 1];
        mpart[0] = (part_t){ r.day, r.at, r.min, (uint8_t)p_id, p_slot };
    }
    for (i = 0; i < STATS - 1 && !(rest[i].sec && rest[i].id == p_id); i++) { }
    if (rest[i].id == p_id) sec += rest[i].sec;
    for (; i > 0; i--) rest[i] = rest[i - 1];
    rest[0].id = p_id;
    rest[0].sec = (uint16_t)(sec % 60);
    for (i = 0; i < STATS && !(mstat[i].min && mstat[i].id == p_id); i++) { }
    if (i == STATS && sec < 60) return;                                      /* neu und zusammen noch keine Minute */
    stat_t s = { p_id, 0, 0, 0, 0, 0, 0 };
    if (i < STATS) s = mstat[i]; else i--;                                    /* neu: der am laengsten nicht benutzte fliegt raus */
    s.day = r.day;
    s.at = r.at;
    sec = s.min + sec / 60;
    s.min = (uint16_t)(sec > 65535 ? 65535 : sec);
    for (; i > 0; i--) mstat[i] = mstat[i - 1];
    mstat[0] = s;
}
static void part_add(uint32_t sec, int on)
{
    if (light || preview || sig_on()) span_close(0);
    if (!on && (light || preview || sig_on())) span.bad = 1;                             /* Licht vom Mac kostet auch Akku, gehoert aber zu keinem Modus */
    if (on) p_wait += sec;
    if (btn_down || (btn_ok && ticks - t_btn < 2 * HZ)) return;              /* wird gerade durchgeschaltet: erst zaehlen, wenn der Modus bleibt */
    uint32_t w = p_wait;
    uint16_t id = mode_crc(cur_mode);
    if (p_sec && (!on || id != p_id || cur_mode != p_slot)) part_end();
    p_wait = 0;
    if (!on) return;
    if (!p_sec) { p_t0 = ticks - w * HZ; p_id = id; p_slot = (uint8_t)cur_mode; p_flag = 0; }
    p_sec += w;
    if (by_watch) p_flag |= R_WATCH;
    if (dim < 100) p_flag |= R_DIM;
    if (dim < 100 || (span.sec && span.id != id)) span.bad = 1;
    span.id = id;
    span.sec += w;
    if (sig_on()) span.sig += w;
}
static void ride_end(void)
{
    part_end();
    if (r_sec >= 180) {                        /* kuerzer war nur ein Test */
        for (int i = RIDES - 1; i > 0; i--) ride[i] = ride[i - 1];
        ride[0] = ride_make(r_t0, r_flag, r_sec, r_load);
        use_dirty = 1;
    }
    r_sec = 0;
}
static void ride_add(uint32_t sec, uint32_t load, int on)
{
    if (on) {
        if (!r_sec) { r_t0 = ticks - sec * HZ; r_load = r_flag = 0; }
        r_sec += sec;
        r_load += load;
        r_last = ticks;
        if (by_watch) r_flag |= R_WATCH;
        if (dim < 100) r_flag |= R_DIM;
    } else if (r_sec && (ticks - r_last > GAP || asleep || role == ROLE_SETUP)) ride_end();
}
static int time_set(uint16_t *day, uint16_t *at)
{
    if (!(*at & R_UP)) return 0;
    uint32_t t = clock0 + *day * 60U;
    *day = (uint16_t)(t / 86400);
    *at = (uint16_t)((*at & (R_WATCH | R_DIM)) | t % 86400 / 60);
    return 1;
}
static void ride_clock(void)                   /* Uhrzeit ist jetzt bekannt: Fahrten und Modi seit dem Start nachtragen */
{
    for (int i = 0; i < RIDES; i++) { if (time_set(&ride[i].day, &ride[i].at)) use_dirty = 1; (void)time_set(&mpart[i].day, &mpart[i].at); }
    for (int i = 0; i < STATS; i++) (void)time_set(&mstat[i].day, &mstat[i].at);
}
static void use_tick(void)
{
    static uint32_t r_part;
    static uint32_t t_last, sec;
    uint32_t dt = ticks - t_last, sum = 0, n;
    t_last = ticks;
    for (int k = 0; k < LEDS; k++) sum += lv[k];
    if (sum) { t_dark = ticks; rest_n = 0; }   /* Messungen von vor dem Licht gelten nicht mehr */
    if (pwr) seg_on += dt;
    load_acc += sum * dt;
    n = load_acc / (HZ * 36);                  /* in 0,01 %h */
    load_acc %= HZ * 36;
    load_since += n;
    seg_load += n;
    if (light) today_load += n;
    r_part += n;
    sec += dt;
    if (sec < HZ) return;
    n = sec / HZ;
    sec %= HZ;
    int on = light && !preview && role != ROLE_SETUP;
    part_add(n, on);
    ride_add(n, r_part, on);
    r_part = 0;
    if (light) { n += today_s[cur_mode]; today_s[cur_mode] = (uint16_t)(n > 65535 ? 65535 : n); }
    use_day();
}
/* Akku-Verlauf: jede Stunde ein Wert, 7 Tage, nur im RAM. Bit 7 = in dieser Stunde am Lader, 255 = unbekannt */
#define HIST 168
#define HOUR (3600U * HZ)
static uint8_t hist[HIST];
static int hist_n, hist_p, hist_chg;
static uint32_t hist_acc = HOUR - 60 * HZ;     /* erster Wert nach 1 min */
static int hist_soon(void) { return hist_acc >= HOUR - HZ; }                 /* auch in der Ruhe 1 s vorher kurz messen */
static void hist_tick(void)
{
    static uint32_t last;
    hist_acc += ticks - last;
    last = ticks;
    hist_chg |= bat_chg;
    for (; hist_acc >= HOUR; hist_acc -= HOUR) {
        int p = bat_percent();
        hist[hist_p] = (uint8_t)(p == 255 ? 255 : p | hist_chg << 7);
        hist_p = (hist_p + 1) % HIST;
        if (hist_n < HIST) hist_n++;
        hist_chg = bat_chg;
    }
}
static void show_tick(void)
{
    if (show == SH_BAT && ticks - t_show == 16) {
        bat_now();
        int p = bat_percent();
        show_n = p == 255 ? 0 : p < 15 ? 1 : (p + 5) / 10;
    }
    if (show && ticks - t_show >= (uint32_t)show_len()) { show = SH_NONE; t_fx = ticks; render(); }
    if (off_check && !show && ticks - t_off >= HZ * 3 / 2) {
        off_check = 0;
        if (light || preview || quit || bat_cut) return;
        bat_now();
        if (bat_warn()) show_start(SH_WARN, 5);
    }
}

/* ---------- Bluetooth ---------- */
static const uint8_t uuid_base[4][16] = {
    { 0xd0,0x00,0x2d,0x12,0x1e,0x4b,0x0f,0xa4,0x99,0x4e,0xce,0xb5,0x31,0xf4,0x05,0x79 },  /* ANCS */
    { 0xbd,0x1d,0xa2,0x99,0xe6,0x25,0x58,0x8c,0xd9,0x42,0x01,0x63,0x0d,0x12,0xbf,0x9f },  /* NS */
    { 0xd9,0xd9,0xaa,0xfd,0xbd,0x9b,0x21,0x98,0xa8,0x49,0xe1,0x45,0xf3,0xd8,0xd1,0x69 },  /* CP */
    { 0xfb,0x7b,0x7c,0xce,0x6a,0xb3,0x44,0xbe,0xb5,0x4b,0xd6,0x24,0xe9,0xc6,0xea,0x22 },  /* DS */
};
static ble_uuid_t uuid[4];
/* Dienst fuer die Mac-App: 854F0001-0084-467D-8F10-CCD6211ED290, Merkmale 0002 Befehl, 0003 Status, 0004 Einstellungen, 0005 Protokoll */
static const uint8_t mac_base[16] = { 0x90,0xd2,0x1e,0x21,0xd6,0xcc,0x10,0x8f,0x7d,0x46,0x84,0x00,0x01,0x00,0x4f,0x85 };
static ble_gatts_char_handles_t h_cmd, h_status, h_cfg, h_log, h_csc;
static ble_gap_addr_t addr0;
static uint32_t t_setup, t_drop;
static uint8_t last_cmd, last_ok;
static int view;                               /* Merkmal 0005 zeigt: 0 Protokoll, 1 Verbrauch */
static int push;                               /* Status sofort melden */
static int st_sub, w_sub, w_lost;
static uint32_t t_lost;
/* Auf dem Ladepad gehoert die Lampe dem iPhone (Akkustand), sonst dem eingestellten Ausloeser */
static int pad_on;
static ble_gatts_char_handles_t h_bas;         /* 0 = Dienst liess sich nicht anlegen, dann eben ohne */
static int bas_sub, bas_new = 1;
static uint8_t bas_attr[40];                   /* Abo des gekoppelten iPhones: gilt nach dem Wiederverbinden weiter */
static uint16_t bas_attr_n;
static int resumed;
/* Knopf "iPhone koppeln" in der App: 3 min lang darf sich ein neues iPhone koppeln, auch ohne Ladepad. Ein Tastendruck bricht ab. */
static int pairing;                            /* 0 nein, 1 wartet aufs iPhone, 2 hat geklappt */
static int by_app;                             /* zuletzt kam der Knopf, nicht die Taste: keine 2 min Pause fuer die Uhr, und das Zeitfenster der Taste gilt nicht mehr */
static uint32_t t_pair;
static int base_role(void) { return cfg.trigger == ROLE_WATCH && !pad_on && !pairing ? ROLE_WATCH : ROLE_PHONE; }
static uint16_t conn = BLE_CONN_HANDLE_INVALID;
static int adv_on, secured, want_auth;
static uint32_t t_conn, t_try;

static enum { A_IDLE, A_SRV, A_CHAR, A_DESC, A_SUB_DS, A_SUB_NS, A_READY } anc;
static uint16_t h_end, h_val[4], h_cccd[4];
static ble_gattc_handle_range_t range;
static uint8_t cccd_on[2] = { 1, 0 };

/* Neue Mitteilungen haben Vorrang vor solchen, die beim Verbinden schon da waren. */
typedef struct { uint32_t *u; unsigned size, h, t; } ring_t;
static uint32_t buf_new[16], buf_old[128];
static ring_t q_new = { buf_new, 16, 0, 0 }, q_old = { buf_old, 128, 0, 0 };
static int cur_on, cur_old, cur_try;           /* Mitteilung, die gerade abgefragt wird */
static uint32_t cur_uid;
static int req_busy;
static uint32_t t_req, t_ready;
static uint8_t req[12], resp[128];
static unsigned resp_n;
static uint8_t last_date[15];                  /* Zeitstempel des letzten Befehls */
static int seeded;                             /* 0 = nach dem Start alte Befehle nur merken */
static int cp_done;

static void ring_put(ring_t *r, uint32_t u)
{
    if (r->h - r->t == r->size) r->t++;        /* voll: aeltesten verwerfen */
    r->u[r->h++ % r->size] = u;
}

static int write_req(uint16_t h, uint8_t *p, uint16_t n)
{
    ble_gattc_write_params_t w;
    memset(&w, 0, sizeof w);
    w.write_op = BLE_GATT_OP_WRITE_REQ;
    w.handle = h; w.len = n; w.p_value = p;
    return sd_ble_gattc_write(conn, &w) == NRF_SUCCESS;
}

static void anc_reset(void)
{
    anc = A_IDLE; t_try = ticks;
    req_busy = 0; resp_n = 0; cur_on = 0;
    q_new.h = q_new.t = q_old.h = q_old.t = 0;
}

static void sec_params(ble_gap_sec_params_t *s)
{
    memset(s, 0, sizeof *s);
    s->bond = 1;
    s->io_caps = BLE_GAP_IO_CAPS_NONE;
    s->min_key_size = 7;
    s->max_key_size = 16;
    s->kdist_own.enc = 1;
    s->kdist_peer.id = 1;
}

/* ---------- Signale: Funk-Nachrichten von Lumos empfangen ----------
 * Werbepakete der Firma 0x0F04: Art, CC, NETID (4), Gruppe, Geraet, Wert. Gehoert wird nur, solange scan_want es will. */
static int scan_on;                            /* 0 = aus, sonst das Fenster in 0,625 ms */
static int scan_err;                           /* klappte zuletzt nicht: 10 s Pause */
static uint32_t t_scan;
static int scan_said;                          /* Fehler steht schon im Protokoll, hoechstens einmal je Verbindung */
static enum { LE_NO, LE_ON = 2, LE_OK, LE_OUT } learn_st;      /* Fernbedienung lernen, Zahlen wie in Ansicht 17 */
static uint32_t t_learn, t_lmm, t_view;
static unsigned hrd_all, hrd_own, hrd_weak;    /* Zaehler, bleiben bei 65535 stehen */
static struct { uint32_t t; uint8_t id[4], type, val; int8_t rssi; uint16_t n; } hrd[8];       /* zuletzt gehoert, neuestes zuerst; n 0 = leer */
static void inc(unsigned *n) { if (*n < 65535) ++*n; }
static uint32_t id_get(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static int id_ok(uint32_t id) { return id && id != 0xFFFFFFFFUL; }
static void scan_stop(void) { if (scan_on) { scan_on = 0; (void)sd_ble_gap_scan_stop(); } }      /* einziger Fehler: laeuft gar nicht */
static void scan_bad(void) { scan_stop(); if (!scan_said) note(L_SCANERR); scan_said = scan_err = 1; t_scan = ticks; }
static int scan_want(void)
{
    if (quit || asleep || w_lost || dirty || fl != FL_IDLE || role != want_role) return 0;       /* w_lost: die Uhr soll sie schnell wiederfinden */
    if (learn_st != LE_ON) {
        if (bat_cut || !(lmm.flags & 1) || !id_ok(id_get(lmm.id))) return 0;
        if (!light && !(role == ROLE_SETUP && view == 17 && ticks - t_view < 5 * HZ)) return 0;
    }
    return conn == BLE_CONN_HANDLE_INVALID ? 96 : 60;                         /* 60 oder 37,5 ms */
}
static void scan_tick(void)
{
    if (learn_st == LE_ON && ticks - t_learn >= 60 * HZ) { learn_st = LE_OUT; note(L_LEARNOUT); }
    if (lmm_new && (ticks - t_lmm >= 2 * HZ || want_role != ROLE_SETUP || quit)) { lmm_new = 0; dirty = 1; }
    int w = scan_want();
    if (w != scan_on) scan_stop();
    if (!w || scan_on || (scan_err && ticks - t_scan < 10 * HZ)) return;
    ble_gap_scan_params_t p;
    memset(&p, 0, sizeof p);                   /* nur zuhoeren, nichts anfragen, ohne Zeitlimit */
    p.interval = 208;                          /* 130 ms */
    p.window = (uint16_t)w;
    if (sd_ble_gap_scan_start(&p) != NRF_SUCCESS) { scan_on = 1; scan_bad(); return; }           /* laeuft noch eine alte? Dann ist sie jetzt aus */
    scan_on = w;
    scan_err = 0;
}
/* Wiederholung ist, was in den letzten 3 s schon einmal kam: 1 bis 3 Blinker, 4 Bremse. So stoeren sich auch zwei Sender nicht */
static uint32_t t_had[5], t_from[4], t_run, t_shown;       /* t_from: Beginn je Blinker, t_run: es blinkt ohne 3 s Pause, t_shown: zuletzt geblinkt */
static int sig_new(int i)
{
    static uint8_t had;
    int n = !(had >> i & 1) || ticks - t_had[i] >= 3 * HZ;
    had |= (uint8_t)(1 << i);
    t_had[i] = ticks;
    return n;
}
static int sig_over(int t)                     /* 45 s, Warnblinker 10 min; auch abwechselnd nie laenger als 10 min ohne Pause */
{
    return ticks - t_from[t] >= (t == 3 ? 600U : 45U) * HZ || (ticks - t_shown < 3 * HZ && ticks - t_run >= 600 * HZ);
}
static void group_step(void)                   /* hoechstens einmal je Sekunde, und nur wenn es die Blitzgrenze zulaesst */
{
    static uint32_t t_grp;
    if (grp < 0) return;
    if (!light || grp >= cfg.mode_count || grp == cur_mode) { grp = -1; return; }
    if (ticks - t_grp < HZ) return;
    for (int g = 0; g < 3; g++) if (rang[sig_s][g] == 1 && ticks - t_rise[g] < FLASH) return;
    for (int g = 0; g < 3; g++) if (rang[sig_s][g] == 1) { t_rise[g] = ticks; rising[g] = 1; }
    cur_mode = grp;
    grp = -1;
    t_grp = t_fx = ticks;
    render();
}
static void sig_tick(void)
{
    if (sig_turn && sig_over(sig_turn)) sig_turn = 0;
    if (sig_turn) { t_shown = ticks; (void)sig_new(sig_turn); }
    if (sig_brake && ticks - t_brake >= 5 * HZ / 2) sig_brake = 0;
    sig_step();
    group_step();
}
static int sig_put(unsigned v, int flags)      /* Wert der Nachricht 7: Blinker * 16 + Bremse; 0 = gibt es nicht */
{
    int turn = (int)(v >> 4), brake = (v & 15) != 0, neu = !v;                /* nach "aus" gilt auch dasselbe Signal wieder, die 45 s laufen aber weiter */
    if (turn > 3) return 0;
    if (turn && sig_new(turn)) { t_from[turn] = ticks; neu = 1; }
    if (brake && sig_new(4)) neu = 1;
    if (neu) sig_mute = 0;
    if (sig_mute) return 1;
    int t = flags & 4 && (turn == 3 || turn & lmm.side) ? turn : 0;
    if (t && sig_over(t)) t = sig_turn;        /* Zeit ist um: stoert auch ein anderes nicht */
    if (t && !sig_turn) {
        t_turn = ticks;
        if (ticks - t_shown >= 3 * HZ) t_run = ticks;
        t_shown = ticks;
    }
    sig_turn = t;
    sig_brake = brake && flags & 2;
    t_brake = ticks;
    sig_step();
    render();
    return 1;
}
static void group_put(int i, unsigned m)       /* Modus der Gruppe, i: 0 = Nachricht 8, 1 = Nachricht 9 */
{
    static uint32_t t_last[2];
    static int had[2] = { -1, -1 };
    if (!(lmm.flags & 8)) return;
    int again = had[i] == (int)m && ticks - t_last[i] < 3 * HZ;
    had[i] = (int)m;
    t_last[i] = ticks;
    if (again || m >= cfg.mode_count) return;
    grp = (int)m;
    group_step();
}
static const uint8_t *lumos_find(const uint8_t *d, unsigned n, unsigned *len)     /* Daten hinter der Firma, mindestens 8 Bytes */
{
    for (unsigned i = 0; i < n; i += d[i] + 1U) {
        if (d[i] > n - i - 1) return NULL;     /* abgeschnitten */
        if (d[i] >= 11 && d[i + 1] == 0xFF && d[i + 2] == 0x04 && d[i + 3] == 0x0F) { *len = d[i] - 3U; return d + i + 4; }
    }
    return NULL;
}
static void on_report(const ble_gap_evt_adv_report_t *r)       /* kommt in der Stadt hunderte Male je Sekunde: das meiste ist nach wenigen Schritten erledigt */
{
    unsigned n = 0;
    const uint8_t *p = scan_on ? lumos_find(r->data, r->dlen, &n) : NULL;
    if (!p || p[1] != 0xCC) return;
    int type = p[0], dev = p[7] >> 4, lamp = type == 8 || type == 9;
    if (!lamp && dev != 4 && dev != 0xB) return;
    uint32_t id = id_get(p + 2);
    uint8_t v = n > 8 ? p[8] : 0;
    int own = id_ok(id) && id == id_get(lmm.id), i;
    inc(&hrd_all);
    if (own) inc(&hrd_own);
    for (i = 0; i < 8 && !(hrd[i].n && hrd[i].type == type && hrd[i].val == v && id_get(hrd[i].id) == id && ticks - hrd[i].t < 3 * HZ); i++) { }
    unsigned c = i < 8 ? hrd[i].n : 0;
    for (i = i < 8 ? i : 7; i > 0; i--) hrd[i] = hrd[i - 1];
    inc(&c);
    memcpy(hrd[0].id, p + 2, 4);
    hrd[0].t = ticks; hrd[0].type = (uint8_t)type; hrd[0].val = v; hrd[0].rssi = r->rssi; hrd[0].n = (uint16_t)c;
    if (type == 1 && learn_st == LE_ON && id_ok(id)) {
        if (r->rssi < -65) { inc(&hrd_weak); return; }                       /* gelernt wird nur aus der Naehe */
        memcpy(lmm.id, p + 2, 4);
        lmm.flags |= lmm.flags & 14 ? 1 : 7;
        lmm_new = 1;
        t_lmm = ticks;
        learn_st = LE_OK;
        note(L_LEARNED);
        return;
    }
    if (!own || !light || !(lmm.flags & 1)) return;                          /* Funk wirkt nur, solange das Licht an ist */
    if (type == 7 && n > 8) (void)sig_put(v, lmm.flags);
    else if (type == 9 && n > 8) group_put(1, v);
    else if (type == 8) group_put(0, p[6] >> 5 & 3);
}
static void lmm_view(uint8_t *b)               /* Ansicht 17, 96 Bytes */
{
    uint32_t left = learn_st == LE_ON ? 60U - (ticks - t_learn) / HZ : 0;
    memset(b, 0, 96);
    memcpy(b, "LMM1", 4);
    memcpy(b + 4, &lmm, 6);
    b[10] = (uint8_t)(scan_err && scan_want() ? 5 : learn_st ? (int)learn_st : scan_on != 0);
    b[11] = (uint8_t)(left > 60 ? 0 : left);
    b[12] = (uint8_t)(bat_cut ? 0 : sig_turn << 4 | sig_brake);
    b[14] = (uint8_t)hrd_all; b[15] = (uint8_t)(hrd_all >> 8);
    b[16] = (uint8_t)hrd_own; b[17] = (uint8_t)(hrd_own >> 8);
    b[18] = (uint8_t)hrd_weak; b[19] = (uint8_t)(hrd_weak >> 8);
    for (int i = 0; i < 8 && hrd[i].n; i++) {
        uint8_t *e = b + 32 + 8 * i;
        uint32_t id = id_get(hrd[i].id), ago = (ticks - hrd[i].t) / HZ;
        if (ago > 65535) ago = 65535;
        e[0] = hrd[i].type; e[1] = hrd[i].val; e[2] = (uint8_t)hrd[i].rssi; e[3] = id_ok(id) && id == id_get(lmm.id);
        e[4] = (uint8_t)ago; e[5] = (uint8_t)(ago >> 8); e[6] = (uint8_t)hrd[i].n; e[7] = (uint8_t)(hrd[i].n >> 8);
    }
}

static int adv_slow, beacon;                   /* beacon: 0 = normal, sonst Akkustand + 1 der Lade-Durchsage, bei Licht mit B_... */
static int adv_go(uint8_t type, uint16_t interval)      /* 1 = laeuft */
{
    ble_gap_adv_params_t p;
    memset(&p, 0, sizeof p);
    p.type = type;
    p.fp = BLE_GAP_ADV_FP_ANY;
    p.interval = interval;
    uint32_t e = sd_ble_gap_adv_start(&p);
    if (e == NRF_ERROR_INVALID_STATE && sd_ble_gap_adv_stop() == NRF_SUCCESS) e = sd_ble_gap_adv_start(&p);     /* da lief noch eine alte */
    static uint32_t t_try2;
    static int own;                            /* die Werbung ging auch ohne Zuhoeren nicht: 10 s lang nicht noch einmal dafuer aufhoeren */
    if (e == NRF_SUCCESS || ticks - t_try2 >= 10 * HZ) own = 0;
    if (e != NRF_SUCCESS && scan_on && !own && type == BLE_GAP_ADV_TYPE_ADV_IND) {      /* gefunden werden geht vor; das Akku-Signal nicht */
        scan_stop();
        e = sd_ble_gap_adv_start(&p);
        if (e == NRF_SUCCESS) scan_bad(); else { own = 1; t_try2 = ticks; }
    }
    return e == NRF_SUCCESS;
}
static void adv_start(void)
{
    adv_slow = ticks - t_adv >= 180 * HZ;
    adv_on = adv_go(BLE_GAP_ADV_TYPE_ADV_IND, adv_slow ? 874 : 338);          /* 546,25 oder 211,25 ms, beide von Apple empfohlen */
}

static int letter(uint8_t c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c >= 0x80; }
static int same(const uint8_t *d, unsigned n, const char *s, unsigned k)
{
    if (n < k) return 0;
    for (unsigned i = 0; i < k; i++) if ((d[i] >= 'A' && d[i] <= 'Z' ? d[i] + 32 : d[i]) != (uint8_t)s[i]) return 0;
    return 1;
}

/* Sucht "Firefly" + ganzes Wort "an"/"aus": 0 = nichts, 1 = an, 2 = aus (aus gewinnt) */
static int command(const uint8_t *d, unsigned n)
{
    int cmd = 0;
    for (unsigned i = 0; i < n; i++) {
        if (!same(d + i, n - i, "firefly", 7)) continue;
        unsigned a = i + 7;
        while (a < n && !letter(d[a])) a++;
        if (a == i + 7) continue;              /* "Fireflyan" */
        unsigned e = a;
        while (e < n && letter(d[e])) e++;
        if (e - a == 3 && same(d + a, 3, "aus", 3)) return 2;
        if (e - a == 2 && same(d + a, 2, "an", 2)) cmd = 1;
    }
    return cmd;
}

/* Neue Mitteilungen gelten immer. Schon vorhandene nur, wenn sie juenger sind als der letzte
 * Befehl: so wird ein Trainingsstart nachgeholt, bei dem die Lampe nicht verbunden war. */
static void apply(int cmd, const uint8_t *date)
{
    int newer = 0;
    if (!cmd) return;
    if (date) for (int i = 0; i < 15; i++) if (date[i] != last_date[i]) { newer = date[i] > last_date[i]; break; }
    if (cur_old && !newer) return;
    if (newer) memcpy(last_date, date, 15);
    if (!awake || (cur_old && !seeded)) return;    /* Ruhezeit auf dem Pad: gemerkt ist es, aber kein Licht */
    note(cmd == 1 ? L_AN : L_AUS);
    if (cmd == 2) light_off();
    else if (!light) light_on(cfg.start_mode);
}

static void on_data(const uint8_t *d, unsigned n)
{
    if (!req_busy) return;
    if (!resp_n) {                             /* Anfang muss zur Anfrage passen, sonst alter Rest */
        if (n < 5) return;
        for (int i = 0; i < 5; i++) if (d[i] != req[i]) return;
    }
    if (n > sizeof resp - resp_n) { req_busy = 0; cur_on = 0; return; }
    memcpy(resp + resp_n, d, n);
    resp_n += n;
    uint8_t text[72];
    unsigned o = 5, tn = 0;
    const uint8_t *date = NULL;
    for (int a = 0; a < 3; a++) {              /* Titel, Text, Datum */
        if (resp_n < o + 3) return;
        unsigned len = resp[o + 1] | (unsigned)resp[o + 2] << 8;
        if (len > 32) { req_busy = 0; cur_on = 0; return; }
        if (resp_n < o + 3 + len) return;      /* Rest kommt noch */
        if (resp[o] == 5) { if (len == 15) date = resp + o + 3; }
        else { memcpy(text + tn, resp + o + 3, len); tn += len; text[tn++] = ' '; }
        o += 3 + len;
    }
    apply(command(text, tn), date);
    req_busy = 0;
    cur_on = 0;
}

static void on_hvx(const ble_gattc_evt_hvx_t *h)
{
    if (cfg.trigger == ROLE_WATCH) return;     /* nur wegen des Akkustands verbunden: Mitteilungen gehen uns nichts an */
    if (h->handle == h_val[1] && h->len == 8) {
        const uint8_t *d = h->data;
        uint32_t u = d[4] | d[5] << 8 | d[6] << 16 | (uint32_t)d[7] << 24;
        if (d[0] == 0 && !(d[1] & 4)) ring_put(&q_new, u);
        else if (d[0] <= 1) ring_put(&q_old, u);          /* war schon da oder geaendert */
    } else if (h->handle == h_val[3]) {
        on_data(h->data, h->len);
    }
}

static void anc_next(void)                      /* naechsten Schritt anstossen */
{
    int ok = 0;
    switch (anc) {
    case A_SRV:    ok = sd_ble_gattc_primary_services_discover(conn, 1, &uuid[0]) == NRF_SUCCESS; break;
    case A_CHAR:   ok = sd_ble_gattc_characteristics_discover(conn, &range) == NRF_SUCCESS; break;
    case A_DESC:   ok = sd_ble_gattc_descriptors_discover(conn, &range) == NRF_SUCCESS; break;
    case A_SUB_DS: ok = write_req(h_cccd[3], cccd_on, 2); break;
    case A_SUB_NS: ok = write_req(h_cccd[1], cccd_on, 2); break;
    default: return;
    }
    if (!ok) anc_reset();
}

static void on_gattc(const ble_evt_t *e)
{
    const ble_gattc_evt_t *g = &e->evt.gattc_evt;
    int ok = g->gatt_status == BLE_GATT_STATUS_SUCCESS;
    switch (e->header.evt_id) {
    case BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP:
        if (anc != A_SRV) break;
        if (!ok || !g->params.prim_srvc_disc_rsp.count) { anc_reset(); break; }
        range = g->params.prim_srvc_disc_rsp.services[0].handle_range;
        h_end = range.end_handle;
        memset(h_val, 0, sizeof h_val);
        memset(h_cccd, 0, sizeof h_cccd);
        anc = A_CHAR;
        anc_next();
        break;
    case BLE_GATTC_EVT_CHAR_DISC_RSP: {
        if (anc != A_CHAR) break;
        const ble_gattc_evt_char_disc_rsp_t *r = &g->params.char_disc_rsp;
        uint16_t last = 0;
        if (ok) for (int i = 0; i < r->count; i++) {
            const ble_gattc_char_t *c = &r->chars[i];
            for (int k = 1; k < 4; k++)
                if (c->uuid.type == uuid[k].type && c->uuid.uuid == uuid[k].uuid) h_val[k] = c->handle_value;
            last = c->handle_value;
        }
        if (last && last < h_end) { range.start_handle = last + 1; anc_next(); break; }
        if (!h_val[1] || !h_val[2] || !h_val[3]) { anc_reset(); break; }
        range.start_handle = h_val[1] < h_val[3] ? h_val[1] : h_val[3];
        range.end_handle = h_end;
        anc = A_DESC;
        anc_next();
        break; }
    case BLE_GATTC_EVT_DESC_DISC_RSP: {
        if (anc != A_DESC) break;
        const ble_gattc_evt_desc_disc_rsp_t *r = &g->params.desc_disc_rsp;
        uint16_t last = 0;
        if (ok) for (int i = 0; i < r->count; i++) {
            const ble_gattc_desc_t *d = &r->descs[i];
            last = d->handle;
            if (d->uuid.type != BLE_UUID_TYPE_BLE || d->uuid.uuid != BLE_UUID_DESCRIPTOR_CLIENT_CHAR_CONFIG) continue;
            int best = 0;                       /* gehoert zum naechsten Wert darunter */
            for (int k = 1; k < 4; k++)
                if (h_val[k] < d->handle && (!best || h_val[k] > h_val[best])) best = k;
            if (best) h_cccd[best] = d->handle;
        }
        if (last && last < h_end) { range.start_handle = last + 1; anc_next(); break; }
        if (!h_cccd[1] || !h_cccd[3]) { anc_reset(); break; }
        anc = A_SUB_DS;
        anc_next();
        break; }
    case BLE_GATTC_EVT_WRITE_RSP:
        if (anc == A_SUB_DS || anc == A_SUB_NS) {
            if (!ok) { anc_reset(); break; }    /* z. B. noch keine Erlaubnis: spaeter nochmal */
            anc = anc == A_SUB_DS ? A_SUB_NS : A_READY;
            if (anc == A_READY) { t_ready = ticks; note(L_READY); }
            anc_next();
        } else if (!ok) {
            req_busy = 0;                       /* Mitteilung gibt es nicht mehr */
            cur_on = 0;
        }
        break;
    case BLE_GATTC_EVT_HVX:
        if (g->params.hvx.type == BLE_GATT_HVX_INDICATION) (void)sd_ble_gattc_hv_confirm(conn, g->params.hvx.handle);
        on_hvx(&g->params.hvx);
        break;
    case BLE_GATTC_EVT_TIMEOUT:
        (void)sd_ble_gap_disconnect(conn, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
        break;
    default: break;
    }
}

/* ---------- Rollen: eigene Adresse und Werbung je Rolle, sonst wuerde sich das iPhone vordraengeln ---------- */
static uint8_t role_ad(int r, uint8_t *ad)                 /* Werbung der Rolle, hoechstens 21 Bytes */
{
    static const uint8_t csc[11] = { 2, 0x01, 0x06, 3, 0x03, 0x16, 0x18, 3, 0x19, 0x83, 0x04 };    /* Trittfrequenz-Sensor */
    memcpy(ad, csc, sizeof csc);
    if (r == ROLE_WATCH) return sizeof csc;
    ad[3] = 17;
    ad[4] = r == ROLE_SETUP ? 0x07 : 0x15;                  /* bietet Mac-Dienst / sucht ANCS */
    memcpy(ad + 5, r == ROLE_SETUP ? mac_base : uuid_base[0], 16);
    return 21;
}
/* Eigener Name. Klappt etwas damit nicht, heisst sie so lange "Firefly": Finden und Verbinden gehen immer vor. */
static int name_new;                           /* noch zu erledigen: Bit 0 Geraetename, Bit 1 Werbung */
static int name_err;                           /* klappte nicht: 10 s Pause */
static uint32_t t_name;
static uint8_t name_put(uint8_t *d, int own)   /* schreibt den Namen, hoechstens NAME_MAX Bytes, und gibt die Laenge zurueck */
{
    uint8_t n = own && own_name.n ? own_name.n : 7;
    memcpy(d, own && own_name.n ? own_name.s : (const uint8_t *)"Firefly", n);
    return n;
}
static uint32_t gap_name(int own)
{
    ble_gap_conn_sec_mode_t sm;
    uint8_t d[NAME_MAX], n = name_put(d, own);
    BLE_GAP_CONN_SEC_MODE_SET_NO_ACCESS(&sm);
    return sd_ble_gap_device_name_set(&sm, d, n);
}
static int adv_name(int r, int own)
{
    uint8_t ad[21], n = role_ad(r, ad), sr[2 + NAME_MAX] = { 0, 0x09 }, k = name_put(sr + 2, own);
    sr[0] = (uint8_t)(k + 1);
    return sd_ble_gap_adv_data_set(ad, n, sr, (uint8_t)(k + 2)) == NRF_SUCCESS;
}
static int adv_data(int r)
{
    if (adv_name(r, 1)) { name_new &= ~2; return 1; }
    if (!own_name.n || !adv_name(r, 0)) return 0;
    name_new |= 2;
    name_err = 1;
    t_name = ticks;
    return 1;
}
static int role_apply(int r)
{
    ble_gap_addr_t a = addr0;
    a.addr[0] ^= (uint8_t)(r << 4);
    if (sd_ble_gap_address_set(BLE_GAP_ADDR_CYCLE_MODE_NONE, &a) != NRF_SUCCESS || !adv_data(r)) return 0;
    beacon = 0;
    return 1;
}
/* Liegt sie ruhig auf dem Ladepad? Licht, Training, Einstell-Modus und 2 min nach der Taste gehen vor */
static int pad_want(void)
{
    if (!bat_chg || !pwr || asleep || light || preview || quit || btn_down || w_sub || w_lost || bat_percent() == 255) return 0;
    return role != ROLE_SETUP && want_role != ROLE_SETUP && !(btn_ok && !by_app && ticks - t_btn < 120 * HZ);
}
/* Lade-Durchsage: Akkustand fuer alle in der Naehe, auch ohne Kopplung. Dabei kann sich das iPhone verbinden.
   Name "Firefly 50 %" (oder der eigene), dazu Herstellerdaten FFFF "FFLY" Prozent 1 */
/* Dasselbe bei Licht, Stand 2 (mit Lader 3). Die verbindbare Werbung bleibt dabei, wie sie ist, nur die Scan-Antwort nennt den Akku.
   Ist die Uhr oder das iPhone verbunden, laeuft daneben eine Werbung nur zum Mithoeren (ext_tick). */
#define B_CHG   0x080
#define B_LIGHT 0x100
#define B_LINK  0x200                          /* neben einer Verbindung: ohne Dienste, damit niemand eine freie Lampe vermutet */
static int light_want(void)
{
    if (!light || quit || !awake || role == ROLE_SETUP || role != want_role || bat_percent() == 255) return 0;
    return B_LIGHT | (bat_chg ? B_CHG : 0) | (bat_percent() + 1);
}
static int beacon_want(void) { return pad_on && role == ROLE_PHONE && role == want_role && bat_percent() != 255 ? bat_percent() + 1 : light_want(); }
static int beacon_data(int b)
{
    int p = (b & 127) - 1;
    static const uint8_t mfr[9] = { 9, 0xFF, 0xFF, 0xFF, 'F', 'F', 'L', 'Y', 0 };
    uint8_t ad[25] = { 2, 0x01, 0x06, 3, 0x03, 0x0F, 0x18, 17, 0x15 }, an = b & B_LINK ? 3 : sizeof ad;
    memcpy(ad + 9, uuid_base[0], 16);          /* sucht ANCS: nur so zeigt das iPhone sie zum Koppeln an */
    if ((b & (B_LIGHT | B_LINK)) == B_LIGHT) an = role_ad(role, ad);
    uint8_t sr[31] = { 0, 0x09 };              /* laengster Fall: 2 + 12 + " 100 %" + 10 = 30 */
    int n = 2 + name_put(sr + 2, 1);
    _Static_assert(2 + NAME_MAX + 6 + 1 + sizeof mfr <= 31, "Scan-Antwort");
    sr[n++] = ' ';
    if (p >= 100) sr[n++] = '1';
    if (p >= 10) sr[n++] = (uint8_t)('0' + p / 10 % 10);
    sr[n++] = (uint8_t)('0' + p % 10);
    sr[n++] = ' ';
    sr[n] = '%';
    sr[0] = (uint8_t)n;
    memcpy(sr + n + 1, mfr, sizeof mfr);
    n += 9;
    sr[n++] = (uint8_t)p;
    sr[n] = b & B_LIGHT ? b & B_CHG ? 3 : 2 : 1;
    return sd_ble_gap_adv_data_set(ad, an, sr, (uint8_t)(n + 1)) == NRF_SUCCESS;
}
static int ext_on;                             /* Akku-Signal laeuft neben einer Verbindung */
static int ext_err;                            /* Akku-Signal bei Licht klappte nicht: 10 s Pause, bevor sie es wieder versucht */
static uint32_t t_ext;
static int ext_bad(void) { ext_err = 1; t_ext = ticks; return 0; }
static int ext_wait(void) { if (ticks - t_ext >= 10 * HZ) ext_err = 0; return ext_err; }
static int adv_put(int b)                      /* 1 = Daten stehen. Geht der Akkustand nicht, dann eben ohne: verbinden ist wichtiger */
{
    if (!(b && !(b & B_LIGHT && ext_wait()) && beacon_data(b))) {
        if (b & B_LIGHT) { b = 0; (void)(ext_err || ext_bad()); }
        if (!adv_data(role)) return 0;
    }
    beacon = b;
    return 1;
}
static void ext_stop(void) { if (ext_on) { ext_on = 0; (void)sd_ble_gap_adv_stop(); } }     /* einziger Fehler: laeuft gar nicht */
static void ext_tick(void)                     /* Licht an und verbunden: Akku-Signal etwa jede Sekunde, die Verbindung merkt davon nichts */
{
    if (conn == BLE_CONN_HANDLE_INVALID) return;
    int b = light_want();
    if (!b) { ext_stop(); return; }
    if (ticks - t_conn < 3 * HZ || ext_wait()) return;                        /* erst in Ruhe verbinden */
    b |= B_LINK;
    if (b != beacon) { if (!beacon_data(b)) { (void)ext_bad(); return; } beacon = b; }
    if (!ext_on && !(ext_on = adv_go(BLE_GAP_ADV_TYPE_ADV_SCAN_IND, 1636))) (void)ext_bad();      /* 1022,5 ms */
}
static void name_tick(void)                    /* nach dem Umbenennen, auch waehrend der Mac verbunden ist */
{
    int err = 0;
    if (!name_new || (name_err && ticks - t_name < 10 * HZ)) return;
    if (name_new & 1) { if (gap_name(1) == NRF_SUCCESS) name_new &= ~1; else err = 1; }
    if (name_new & 2 && conn == BLE_CONN_HANDLE_INVALID && role == want_role) {
        if (beacon) name_new &= ~2;            /* wer den Akkustand wieder wegnimmt, setzt auch den Namen neu */
        else if (!adv_data(role) || name_new & 2) err = 1;
    }
    name_err = err;
    if (err) t_name = ticks;
}
static void setup_enter(void) { note(L_SETUP); sig_btn(); learn_st = LE_NO; asleep = pairing = by_app = 0; show = off_check = 0; view = 0; want_role = ROLE_SETUP; t_setup = ticks; stage = cfg; last_cmd = last_ok = 0; }
static void setup_exit(void) { note(L_SETUP_END); want_role = base_role(); preview = 0; learn_st = LE_NO; sig_end(); render(); }      /* auch ein Test vom Mac ist dann vorbei */

/* ---------- Uhr als Ausloeser (Versuch) ---------- */
static void watch_sub(int on)
{
    if (on == w_sub) return;
    w_sub = on;
    note(on ? L_WSUB : L_WUNSUB);
    if (!on) { w_lost = 1; t_lost = ticks; return; }
    if (!w_lost && !light) { light_on(cfg.start_mode); by_watch = light; }
    w_lost = 0;
}
static void watch_tick(void)
{
    static uint32_t next;
    if (w_lost && ticks - t_lost >= 30 * HZ) { w_lost = 0; if (light && by_watch) light_off(); }
    if (!w_sub || (int32_t)(ticks - next) < 0) return;
    next = ticks + HZ;
    uint8_t d[5] = { 2, 0, 0, 0, 0 };          /* Kurbel steht still */
    uint16_t n = sizeof d;
    ble_gatts_hvx_params_t h = { h_csc.value_handle, BLE_GATT_HVX_NOTIFICATION, 0, &n, d };
    (void)sd_ble_gatts_hvx(conn, &h);
}

/* ---------- Schnittstelle zur Mac-App ---------- */
static uint16_t crc16(const uint8_t *d, unsigned n)
{
    uint16_t c = 0xFFFF;
    while (n--) { c ^= (uint16_t)(*d++ << 8); for (int i = 0; i < 8; i++) c = (uint16_t)(c & 0x8000 ? c << 1 ^ 0x1021 : c << 1); }
    return c;
}
static void value_set(uint16_t h, const void *d, uint16_t n)
{
    ble_gatts_value_t v = { n, 0, (uint8_t *)(uintptr_t)d };
    (void)sd_ble_gatts_value_set(BLE_CONN_HANDLE_INVALID, h, &v);
}
static int mac_cmd(const uint8_t *d, unsigned n)               /* 1 = ausgefuehrt */
{
    switch (d[0]) {
    case 0x02:                                                 /* Licht an/aus, Modus */
        if (n != 3) return 0;
        preview = 0;
        if (d[1]) light_on(d[2]); else light_off();
        return light == !!d[1];
    case 0x03:                                                 /* Vorschau, wird nicht gespeichert */
        if (n != 1 + sizeof(mode_t) || bat_cut) return 0;
        memcpy(&pv, d + 1, sizeof pv);
        mode_fix(&pv);
        if (!preview) t_fx = ticks;
        preview = 1;
        render();
        return 1;
    case 0x04: preview = 0; render(); return 1;
    case 0x10:                                                 /* Einstellungen in Stuecken */
        if (n < 3 || d[1] + (n - 2) > sizeof stage) return 0;
        memcpy((uint8_t *)&stage + d[1], d + 2, n - 2);
        return 1;
    case 0x11:                                                 /* pruefen, uebernehmen, speichern */
        if (n != 3 || crc16((const uint8_t *)&stage, sizeof stage) != (d[1] | d[2] << 8) || stage.ver != CFG_VER) return 0;
        cfg_take();
        break;
    case 0x12: if (n != 1) return 0; cfg = cfg_default; break; /* Grundeinstellung */
    case 0x20:                                                 /* Update-Modus */
        if (n != 4 || d[1] != 'D' || d[2] != 'F' || d[3] != 'U') return 0;
        quit = 1;
        return 1;
    case 0x21:                                                 /* Kopplungen vergessen */
        if (n != 1) return 0;
        memset(store.s.bond, 0xFF, sizeof store.s.bond);
        dirty = 1;
        return 1;
    case 0x30: setup_exit(); return 1;
    case 0x36: if (n != 1) return 0; setup_exit(); sleep_now(); return 1;      /* ganz aus */
    case 0x37: if (n != 1) return 0; pairing = by_app = 1; t_pair = ticks; setup_exit(); return 1;      /* iPhone koppeln */
    case 0x31: {                                               /* Uhr stellen: Ortszeit in Sekunden seit Mo 1.1.2024 */
        uint32_t t;
        if (n != 5) return 0;
        memcpy(&t, d + 1, 4);
        clock0 = t - ticks / HZ;
        clock_ok = 1;
        ride_clock();
        return 1;
    }
    case 0x38: {                                               /* Signale: Schalter, Seite, NETID */
        lmm_t a = { 0 };
        if (n != 7 || d[1] > 15 || d[2] > 3) return 0;
        memcpy(&a, d + 1, 6);
        if (!id_get(a.id)) a.flags &= 14;                      /* ohne Fernbedienung gibt es nichts zu empfangen */
        if (learn_st != LE_ON) learn_st = LE_NO;
        if (fnv(&a, sizeof a) == fnv(&lmm, sizeof a)) return 1;
        lmm = a;
        lmm_new = 1;
        t_lmm = ticks;
        sig_end();
        render();
        return 1;
    }
    case 0x39:                                                 /* Fernbedienung lernen: 1 an, 0 aus */
        if (n != 2 || d[1] > 1) return 0;
        learn_st = d[1] ? LE_ON : LE_NO;
        t_learn = ticks;
        if (d[1]) hrd_weak = 0;
        return 1;
    case 0x3B: {                                               /* Name, ohne Bytes wieder "Firefly" */
        name_t a = { 0 };
        if (!name_ok(d + 1, n - 1)) return 0;
        a.n = (uint8_t)(n - 1);
        memcpy(a.s, d + 1, n - 1);
        if (fnv(&a, sizeof a) == fnv(&own_name, sizeof a)) return 1;
        own_name = a;
        lmm_new = 1;                                           /* gleich speichern, wie bei 0x38 */
        t_lmm = ticks;
        name_new = 3;
        name_err = 0;
        return 1;
    }
    case 0x3A: return n == 2 && !bat_cut && !quit && sig_put(d[1], 6);       /* Test, auch ohne Licht und Empfang */
    case 0x32:                                                 /* Plan in Stuecken: Nummer, dann je von/bis */
        plan_len = 0;                                          /* halb uebertragen gilt nichts */
        if (n < 6 || (n - 2) % 4 || d[1] + (n - 2) / 4 > PLAN_MAX) return 0;
        memcpy(&plan[d[1]], d + 2, n - 2);
        return 1;
    case 0x33: {                                               /* Plan pruefen und benutzen; Laenge 0 = loeschen */
        uint16_t len;
        plan_len = 0;
        if (n != 10 || d[1] > PLAN_MAX || crc16((const uint8_t *)plan, d[1] * 4U) != (d[8] | d[9] << 8)) return 0;
        memcpy(&len, d + 6, 2);
        if (len > PLAN_LEN) return 0;
        for (int i = 0; i < d[1]; i++) if (plan[i].on >= plan[i].off || plan[i].off > len) return 0;
        memcpy(&plan0, d + 2, 4);
        plan_n = d[1];
        plan_len = len;
        if (len) note(L_PLAN);
        return 1;
    }
    case 0x35: {                                               /* Merkmal 0005: 0 Protokoll, 1 Verbrauch und Gewohnheit */
        struct { char id[4]; uint16_t rate; uint8_t need, mode; uint16_t min, today_min, today_load; uint8_t sure, since; day_t h[DAYS]; } u;
        _Static_assert(sizeof u == sizeof log_buf, "Merkmal 0005");
        if (n != 2 || d[1] > 19) return 0;
        use_day();
        day_t e, t = today_get();
        view = d[1];
        if (!view) { log_new = 0; value_set(h_log.value_handle, log_buf, sizeof log_buf); return 1; }
        if (view == 10) {                                      /* 10: Statistik je Modus, zuletzt benutzter zuerst */
            struct { char id[4]; uint8_t all, size, rsv[2]; stat_t s[STATS]; uint8_t end[4]; } b;
            _Static_assert(sizeof b == sizeof log_buf, "Modi");
            part_end();
            memset(&b, 0, sizeof b);
            memcpy(b.id, "MOD1", 4);
            b.all = STATS;
            b.size = sizeof(stat_t);
            memcpy(b.s, mstat, sizeof b.s);
            value_set(h_log.value_handle, &b, sizeof b);
            return 1;
        }
        if (view == 17) {                                      /* 17: Signale */
            uint8_t b[96];
            _Static_assert(sizeof b == sizeof log_buf, "Signale");
            t_view = ticks;
            lmm_view(b);
            value_set(h_log.value_handle, b, sizeof b);
            return 1;
        }
        if (view == 18) {                                      /* 18: Name */
            uint8_t b[96] = { 'N', 'A', 'M', '1', own_name.n, NAME_MAX };
            _Static_assert(sizeof b == sizeof log_buf, "Name");
            memcpy(b + 8, own_name.s, own_name.n);
            value_set(h_log.value_handle, b, sizeof b);
            return 1;
        }
        if (view == 19) {                                      /* 19: Messwerte, so wie sie sind; hier wird nichts gemessen */
            struct { char id[4]; uint16_t v[46]; } b;
            _Static_assert(sizeof b == sizeof log_buf, "Messwerte");
            uint32_t ago = (ticks - t_raw) / HZ;
            memset(&b, 0, sizeof b);
            memcpy(b.id, "MES1", 4);
            b.v[0] = (uint16_t)bat_raw;
            memcpy(b.v + 1, bat_four, sizeof bat_four);
            b.v[5] = (uint16_t)bat_v;
            for (int i = 0; i < rest_n; i++) b.v[6 + i] = (uint16_t)rest_v[i];
            b.v[11] = (uint16_t)(ago > 65535 ? 65535 : ago);
            value_set(h_log.value_handle, &b, sizeof b);
            return 1;
        }
        if (view >= 4) {                                       /* 4 bis 9: Fahrten, 11 bis 16: welcher Modus wann an war; neueste zuerst */
            struct { char id[4]; uint8_t page, all, per, rsv; ride_t r[11]; } b;
            _Static_assert(sizeof b == sizeof log_buf && RIDES == 6 * 11 && sizeof(part_t) == sizeof(ride_t), "Fahrten");
            int m = view > 10;
            if (view == 4) ride_end();                         /* die letzte Fahrt gleich mitzeigen */
            if (view == 11) part_end();
            memset(&b, 0, sizeof b);
            memcpy(b.id, m ? "SEG1" : "RID1", 4);
            b.page = (uint8_t)(view - (m ? 11 : 4));
            b.all = RIDES;
            b.per = 11;
            memcpy(b.r, m ? (const void *)&mpart[b.page * 11] : &ride[b.page * 11], sizeof b.r);
            value_set(h_log.value_handle, &b, sizeof b);
            return 1;
        }
        if (view >= 2) {                                       /* 2 und 3: Akku-Verlauf, neuester Wert zuerst */
            uint32_t age = hist_acc / (60 * HZ);
            uint8_t b[96] = { 'B', 'A', 'T', '1', (uint8_t)(view - 2), (uint8_t)hist_n, (uint8_t)age, bat_percent(), (uint8_t)bat_chg };
            _Static_assert(sizeof b == sizeof log_buf && HIST == 2 * (sizeof b - 12), "Verlauf");
            for (int i = 0; i < 84; i++) {
                int k = i + (view - 2) * 84;
                b[12 + i] = k < hist_n ? hist[(hist_p + HIST - 1 - k) % HIST] : 255;
            }
            value_set(h_log.value_handle, b, sizeof b);
            return 1;
        }
        int need = predict(today + 1U, &e);
        uint32_t l = (use.load + seg_lm) / 100, w = use.since && today >= use.since ? today - use.since + 1U : 0;
        memcpy(u.id, "USE1", 4);
        u.rate = (uint16_t)rate();
        u.need = (uint8_t)(need < 0 ? 255 : need);
        u.mode = e.mode;
        u.min = e.min;
        u.today_min = t.min;
        u.today_load = t.load;
        u.sure = (uint8_t)(l > 255 ? 255 : l);
        u.since = (uint8_t)(w > 255 ? 255 : w);
        memcpy(u.h, use.h, sizeof u.h);
        value_set(h_log.value_handle, &u, sizeof u);
        return 1;
    }
    default: return 0;
    }
    cfg_fix(&cfg);
    stage = cfg;
    value_set(h_cfg.value_handle, &cfg, sizeof cfg);
    if (cur_mode >= cfg.mode_count) cur_mode = 0;
    t_on = ticks;
    dirty = 1;
    note(L_SAVED);
    render();
    return 1;
}
static void on_write(const ble_gatts_evt_write_t *w)
{
    int sub = w->len >= 1 && (w->data[0] & 1);
    if (w->handle == h_csc.cccd_handle) { if (role == ROLE_WATCH) watch_sub(sub); return; }
    if (h_bas.cccd_handle && w->handle == h_bas.cccd_handle) {
        bas_sub = sub;
        if (role != ROLE_PHONE) return;
        bas_attr_n = sizeof bas_attr;
        if (!sub || !secured || sd_ble_gatts_sys_attr_get(conn, bas_attr, &bas_attr_n, 0) != NRF_SUCCESS) bas_attr_n = 0;
        return;
    }
    if (role != ROLE_SETUP || want_role != ROLE_SETUP) return;      /* beim Beenden nichts mehr annehmen */
    if (w->handle == h_status.cccd_handle) { st_sub = sub; push = 1; }
    else if (w->handle == h_cmd.value_handle && w->len >= 1 && w->len <= 20) {
        last_cmd = w->data[0];
        last_ok = (uint8_t)mac_cmd(w->data, w->len);
        push = 1;
    }
}
static void mac_tick(void)
{
    static uint32_t next;
    if (role != ROLE_SETUP || want_role != ROLE_SETUP) return;
    if (conn != BLE_CONN_HANDLE_INVALID) t_setup = ticks;
    else if (ticks - t_setup >= 120 * HZ) { setup_exit(); return; }
    if (log_new && !view) { log_new = 0; value_set(h_log.value_handle, log_buf, sizeof log_buf); }
    if (!push && (int32_t)(ticks - next) < 0) return;
    uint32_t up = ticks / HZ;
    uint32_t fx = ticks - t_fx;                                /* damit das Bild am Mac im Takt laeuft */
    int left = (plan_left() + 1439) / 1440;                    /* Tage, die der Plan noch reicht */
    uint8_t d[20] = { 1, 16, bat_percent(),
        (uint8_t)(light | bat_chg << 1 | bat_low << 2 | (fl == FL_IDLE && !dirty && !lmm_new) << 3 | preview << 4 | bat_cut << 5),
        (uint8_t)cur_mode, (uint8_t)(bond_ok(0) | bond_ok(1) << 1), (uint8_t)bat_raw, (uint8_t)(bat_raw >> 8),
        (uint8_t)up, (uint8_t)(up >> 8), (uint8_t)(up >> 16), (uint8_t)(up >> 24), last_cmd, last_ok, (uint8_t)clock_ok, (uint8_t)left,
        (uint8_t)fx, (uint8_t)(fx >> 8), (uint8_t)(fx >> 16), (uint8_t)(fx >> 24) };
    uint16_t n = sizeof d;
    if (st_sub) {
        ble_gatts_hvx_params_t h = { h_status.value_handle, BLE_GATT_HVX_NOTIFICATION, 0, &n, d };
        if (sd_ble_gatts_hvx(conn, &h) != NRF_SUCCESS) return;           /* gleich nochmal */
    } else value_set(h_status.value_handle, d, sizeof d);
    push = 0;
    next = ticks + HZ;
}

/* Akkudienst 180F: das iPhone zeigt damit den Akkustand, wenn es verbunden ist */
static void bas_tick(void)
{
    static uint8_t was;
    uint8_t p = (uint8_t)bat_percent();
    uint16_t n = 1;
    if (!h_bas.value_handle || p == 255 || (p == was && !bas_new)) return;
    if (conn != BLE_CONN_HANDLE_INVALID && bas_sub) {
        ble_gatts_hvx_params_t h = { h_bas.value_handle, BLE_GATT_HVX_NOTIFICATION, 0, &n, &p };
        uint32_t e = sd_ble_gatts_hvx(conn, &h);
        if (e == BLE_ERROR_NO_TX_PACKETS) return;            /* gleich nochmal */
        if (e != NRF_SUCCESS) value_set(h_bas.value_handle, &p, 1);
    } else value_set(h_bas.value_handle, &p, 1);
    was = p;
    bas_new = 0;
}

static ble_gap_enc_key_t new_key;
static ble_gap_id_key_t peer_id;

/* Fremde duerfen nicht koppeln. Ohne Kopplung immer; sonst nach dem Knopf in der App (3 min) oder
   nach der Taste: 60 s, auf dem Ladepad 2 bis 6 min danach. */
static int may_pair(void)
{
    if (role == ROLE_SETUP) return 0;
    if (!bond_ok(role)) return 1;
    if (by_app) return pairing == 1;
    return btn_ok && ticks - t_btn < (pad_on ? 360U : 60U) * HZ;
}
static void on_ble(const ble_evt_t *e)
{
    const ble_gap_evt_t *g = &e->evt.gap_evt;
    switch (e->header.evt_id) {
    case BLE_GAP_EVT_ADV_REPORT: on_report(&g->params.adv_report); break;
    case BLE_GAP_EVT_CONNECTED:
        conn = g->conn_handle;
        scan_said = 0;
        adv_on = 0; secured = 0; want_auth = role == ROLE_PHONE; cp_done = 0; t_conn = ticks; note(L_CONN); st_sub = bas_sub = resumed = 0;
        anc_reset();
        (void)sd_ble_gatts_sys_attr_set(conn, NULL, 0, 0);
        break;
    case BLE_GAP_EVT_DISCONNECTED:
        conn = BLE_CONN_HANDLE_INVALID;
        secured = 0; want_auth = 0; st_sub = bas_sub = 0;
        note(L_DISC);
        watch_sub(0);
        scan_stop();                            /* erst wieder gefunden werden, dann zuhoeren */
        if (role == ROLE_SETUP) { if (learn_st == LE_ON) learn_st = LE_NO; sig_end(); render(); }
        if (preview) { preview = 0; render(); }
        anc_reset();
        ext_stop();                             /* es geht nur eine Werbung: Platz fuer die verbindbare */
        t_adv = ticks;
        if (role == want_role && awake && (!beacon || beacon & B_LIGHT)) { int b = beacon ? beacon_want() : light_want(); if (!b && !beacon && name_new & 2) (void)adv_data(role); if (b == beacon || adv_put(b)) adv_start(); }
        break;
    case BLE_GAP_EVT_TIMEOUT:
        if (g->params.timeout.src == BLE_GAP_TIMEOUT_SRC_ADVERTISING) adv_on = 0;
        if (g->params.timeout.src == BLE_GAP_TIMEOUT_SRC_SCAN) scan_on = 0;
        break;
    case BLE_GAP_EVT_SEC_PARAMS_REQUEST: {
        ble_gap_sec_params_t s;
        ble_gap_sec_keyset_t k;
        want_auth = 0;
        if (!may_pair()) {
            note(L_REFUSED);
            (void)sd_ble_gap_sec_params_reply(conn, BLE_GAP_SEC_STATUS_PAIRING_NOT_SUPP, NULL, NULL);
            break;
        }
        sec_params(&s);
        memset(&k, 0, sizeof k);
        k.keys_own.p_enc_key = &new_key;
        k.keys_peer.p_id_key = &peer_id;
        (void)sd_ble_gap_sec_params_reply(conn, BLE_GAP_SEC_STATUS_SUCCESS, &s, &k);
        break; }
    case BLE_GAP_EVT_SEC_INFO_REQUEST: {
        const ble_gap_master_id_t *m = &g->params.sec_info_request.master_id;
        const ble_gap_enc_key_t *k = &store.s.bond[role & 1].key;
        int hit = role != ROLE_SETUP && bond_ok(role) && m->ediv == k->master_id.ediv;
        for (int i = 0; i < BLE_GAP_SEC_RAND_LEN; i++) hit &= m->rand[i] == k->master_id.rand[i];
        want_auth = 0;
        resumed = hit;
        (void)sd_ble_gap_sec_info_reply(conn, hit ? &k->enc_info : NULL, NULL, NULL);
        break; }
    case BLE_GAP_EVT_AUTH_STATUS:
        if (g->params.auth_status.auth_status == BLE_GAP_SEC_STATUS_SUCCESS && g->params.auth_status.bonded &&
            role != ROLE_SETUP) {
            bond_t *b = &store.s.bond[role];
            if (role == ROLE_PHONE && !bas_sub) bas_attr_n = 0;              /* neues iPhone, altes Abo vergessen */
            b->key = new_key;
            b->magic = BOND_MAGIC;
            b->sum = fnv(&b->key, sizeof b->key);
            dirty = 1;
            if (pairing == 1 && role == ROLE_PHONE) { pairing = 2; t_pair = ticks; }      /* erst jetzt ist wirklich ein neues iPhone gekoppelt */
        }
        break;
    case BLE_GAP_EVT_CONN_SEC_UPDATE:
        if (g->params.conn_sec_update.conn_sec.sec_mode.lv >= 2) {
            if (!secured) note(L_SECURE);
            if (!secured && resumed && role == ROLE_PHONE && bas_attr_n) {
                bas_sub = bas_new = sd_ble_gatts_sys_attr_set(conn, bas_attr, bas_attr_n, 0) == NRF_SUCCESS;
                if (!bas_sub) { bas_attr_n = 0; (void)sd_ble_gatts_sys_attr_set(conn, NULL, 0, 0); }
            }
            secured = 1;
            want_auth = 0;
            t_try = ticks - 5 * HZ;             /* sofort suchen */
        }
        break;
    case BLE_GATTS_EVT_WRITE:
        on_write(&e->evt.gatts_evt.params.write);
        break;
    case BLE_GATTS_EVT_TIMEOUT:
        (void)sd_ble_gap_disconnect(conn, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
        break;
    case BLE_GATTS_EVT_SYS_ATTR_MISSING:
        (void)sd_ble_gatts_sys_attr_set(conn, NULL, 0, 0);
        break;
    case BLE_EVT_USER_MEM_REQUEST:
        (void)sd_ble_user_mem_reply(conn, NULL);
        break;
    default:
        on_gattc(e);
        break;
    }
}

/* ---------- Zeiten: ausserhalb ruht die Lampe ---------- */
static int in_window(void)
{
    uint32_t w = local_now() % WEEK;
    int left = plan_left();
    if (left) {
        int m = plan_len - left;
        for (int i = 0; i < plan_n; i++) if (m >= plan[i].on && m < plan[i].off) return 1;
        return 0;
    }
    if (!(cfg.flags >> 1)) return 1;
    unsigned day = w / 86400, q = w % 86400 / 900, days = cfg.flags >> 1;
    int today = days >> day & 1, before = days >> (day + 6) % 7 & 1;
    if (cfg.from < cfg.to) return today && q >= cfg.from && q < cfg.to;
    return (today && q >= cfg.from) || (before && q < cfg.to);
}
static int listening(void)
{
    if (quit || btn_down || pairing || role == ROLE_SETUP || want_role == ROLE_SETUP) return 1;
    if (asleep) return show != 0;
    if (!clock_ok) return 1;
    if (light || w_sub || w_lost || show || off_check) return 1;                          /* nie mitten in der Fahrt */
    if (btn_ok && ticks - t_btn < 600 * HZ) return 1;
    return in_window();
}
/* Ganz aus und dann aufs Ladepad gelegt: wieder an. Zweiter Weg zurueck, falls die Taste klemmt. */
static void pad_tick(void)
{
    static unsigned off, on;
    if (!asleep) { off = on = 0; return; }
    if (rd(IN) & (1UL << CHG)) { on = 0; if (off < 2 * HZ) off++; }
    else if (off >= 2 * HZ && ++on >= 2 * HZ) { asleep = 0; t_use = t_adv = ticks; }
}
static void rest_tick(void)
{
    pad_tick();
    int a = listening();
    if (a != awake) {
        awake = a;
        note(a ? L_WAKE : L_REST);
        t_adv = ticks;
        seeded = 0;                            /* "Firefly an" aus der Ruhezeit nicht nachholen */
    }
    int w = awake || hist_soon() || (pad && !asleep);
    if (w != pwr && (w || (conn == BLE_CONN_HANDLE_INVALID && !adv_on))) {
        pwr = pwr_new = w;
        rest_n = 0;                            /* alte Messungen zaehlen nicht mehr */
        if (!pwr) wr(OUTSET, S_ALL);           /* erst LEDs aus, dann Versorgung */
        wr(pwr ? OUTSET : OUTCLR, 1UL << PWR);
        t_bat = ticks + HZ / 4;                /* erst messen, wenn die Spannung steht */
    }
}
static void ble_tick(void)
{
    int pw = pad_want();
    pad_on = pw;
    /* 3 min; wer kurz vorher verbunden hat, darf noch zu Ende koppeln (ohne Koppeln trennt die Lampe nach 60 s). Danach 20 s, damit das iPhone den Akku lesen kann */
    int busy = role == ROLE_PHONE && conn != BLE_CONN_HANDLE_INVALID && !resumed;
    if (pairing && ticks - t_pair >= (pairing == 2 ? 20U : busy ? 245U : 180U) * HZ) pairing = 0;
    if (want_role != ROLE_SETUP) want_role = base_role();
    bas_tick();
    if (role != want_role) {                            /* erst trennen, dann Werbung aus, dann neue Adresse */
        if (conn != BLE_CONN_HANDLE_INVALID) {
            if ((int32_t)(ticks - t_drop) < 0) return;
            t_drop = ticks + 2 * HZ;
            (void)sd_ble_gap_disconnect(conn, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
            return;
        }
        t_drop = ticks;
        if (adv_on) { adv_on = 0; if (sd_ble_gap_adv_stop() != NRF_SUCCESS) return; }
        t_adv = ticks;
        scan_stop();
        if (role_apply(want_role)) { role = want_role; push = 1; if (role == ROLE_SETUP) value_set(h_cfg.value_handle, &cfg, sizeof cfg); }
        return;
    }
    if (!awake && !pad_on && conn != BLE_CONN_HANDLE_INVALID) {
        if ((int32_t)(ticks - t_drop) < 0) return;
        t_drop = ticks + 2 * HZ;
        (void)sd_ble_gap_disconnect(conn, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
        return;
    }
    if (conn == BLE_CONN_HANDLE_INVALID) {
        int b = beacon_want();
        if (adv_on && b != beacon && (b | beacon) & B_LIGHT) {          /* Text aendern geht im laufenden Betrieb, die Uhr merkt nichts davon */
            if (!ext_wait() && !adv_put(b)) (void)ext_bad();
            b = beacon;
        }
        if (adv_on) {
            if ((b != beacon || (!b && !awake) || adv_slow != (ticks - t_adv >= 180 * HZ)) && sd_ble_gap_adv_stop() == NRF_SUCCESS) adv_on = 0;
        } else if (b || awake) {
            if (b != beacon && !adv_put(b)) return;
            adv_start();
        }
        return;
    }
    if (role != ROLE_PHONE) return;
    if (want_auth && ticks - t_conn >= HZ) {
        ble_gap_sec_params_t s;
        sec_params(&s);
        want_auth = 0;
        (void)sd_ble_gap_authenticate(conn, &s);
    }
    if (secured && anc == A_IDLE && ticks - t_try >= 5 * HZ) {
        anc = A_SRV;
        t_try = ticks;
        anc_next();
    }
    if (!secured && ticks - t_conn >= 60 * HZ) {        /* belegt nur den Platz des iPhones */
        t_conn = ticks;
        (void)sd_ble_gap_disconnect(conn, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
    }
    if (anc != A_READY) return;
    if (req_busy && ticks - t_req >= 6 * HZ) { req_busy = 0; if (++cur_try >= 3) cur_on = 0; }
    if (!req_busy && !cur_on) {
        ring_t *r = q_new.h != q_new.t ? &q_new : q_old.h != q_old.t ? &q_old : NULL;
        if (r) { cur_uid = r->u[r->t++ % r->size]; cur_old = r == &q_old; cur_try = 0; cur_on = 1; }
    }
    if (!req_busy && cur_on) {
        uint32_t u = cur_uid;
        uint8_t c[12] = { 0, (uint8_t)u, (uint8_t)(u >> 8), (uint8_t)(u >> 16), (uint8_t)(u >> 24), 1, 32, 0, 3, 32, 0, 5 };
        memcpy(req, c, sizeof req);
        if (write_req(h_val[2], req, sizeof req)) { req_busy = 1; resp_n = 0; t_req = ticks; }
    }
    if (cur_on || ticks - t_ready < 10 * HZ) return;
    seeded = 1;                                         /* alles Alte ist gesichtet */
    if (!cp_done) {                                     /* ab jetzt Strom sparen: 200-300 ms, Latenz 3 */
        static const ble_gap_conn_params_t cp = { 160, 240, 3, 600 };
        cp_done = sd_ble_gap_conn_param_update(conn, &cp) == NRF_SUCCESS;
    }
}

static void fatal(void) { for (;;) { } }        /* Watchdog uebernimmt */
static void sd_fault(uint32_t id, uint32_t pc, uint32_t info) { (void)id; (void)pc; (void)info; fatal(); }
#define CHECK(x) do { if ((x) != NRF_SUCCESS) fatal(); } while (0)

static int char_try(uint16_t svc, ble_uuid_t u, int rd_, int wr_, int nt, uint16_t init, uint16_t max, const void *val, ble_gatts_char_handles_t *h)
{
    ble_gatts_char_md_t md;
    ble_gatts_attr_md_t am, cm;
    ble_gatts_attr_t at;
    memset(&md, 0, sizeof md); memset(&am, 0, sizeof am); memset(&cm, 0, sizeof cm); memset(&at, 0, sizeof at);
    BLE_GAP_CONN_SEC_MODE_SET_OPEN(&cm.read_perm);
    BLE_GAP_CONN_SEC_MODE_SET_OPEN(&cm.write_perm);
    cm.vloc = BLE_GATTS_VLOC_STACK;
    md.char_props.read = rd_ != 0;
    md.char_props.write = wr_ != 0;
    md.char_props.notify = nt != 0;
    if (nt) md.p_cccd_md = &cm;
    if (rd_) BLE_GAP_CONN_SEC_MODE_SET_OPEN(&am.read_perm); else BLE_GAP_CONN_SEC_MODE_SET_NO_ACCESS(&am.read_perm);
    if (wr_) BLE_GAP_CONN_SEC_MODE_SET_OPEN(&am.write_perm); else BLE_GAP_CONN_SEC_MODE_SET_NO_ACCESS(&am.write_perm);
    am.vlen = 1;
    am.vloc = BLE_GATTS_VLOC_STACK;
    at.p_uuid = &u; at.p_attr_md = &am; at.init_len = init; at.max_len = max; at.p_value = (uint8_t *)(uintptr_t)val;
    return sd_ble_gatts_characteristic_add(svc, &md, &at, h) == NRF_SUCCESS;
}
static void char_add(uint16_t svc, ble_uuid_t u, int rd_, int wr_, int nt, uint16_t init, uint16_t max, const void *val, ble_gatts_char_handles_t *h)
{
    if (!char_try(svc, u, rd_, wr_, nt, init, max, val, h)) fatal();
}

static void ble_init(void)
{
    static const nrf_clock_lf_cfg_t lf = { NRF_CLOCK_LF_SRC_RC, 16, 2, 0 };
    CHECK(sd_softdevice_enable(&lf, sd_fault));
    ble_enable_params_t p;
    memset(&p, 0, sizeof p);
    p.common_enable_params.vs_uuid_count = 5;
    p.gatts_enable_params.attr_tab_size = BLE_GATTS_ATTR_TAB_SIZE_DEFAULT;
    p.gap_enable_params.periph_conn_count = 1;
    uint32_t ram = 0x20002080UL;
    CHECK(sd_ble_enable(&p, &ram));

    if (!own_name.n) CHECK(gap_name(0));
    else if (gap_name(1) != NRF_SUCCESS) { (void)gap_name(0); name_new = name_err = 1; }
    for (int i = 0; i < 4; i++) {
        ble_uuid128_t b;
        memcpy(b.uuid128, uuid_base[i], 16);
        uuid[i].uuid = b.uuid128[12] | b.uuid128[13] << 8;
        CHECK(sd_ble_uuid_vs_add(&b, &uuid[i].type));
    }
    CHECK(sd_ble_gap_address_get(&addr0));

    ble_uuid128_t mb;
    ble_uuid_t u;
    uint16_t svc;
    memcpy(mb.uuid128, mac_base, 16);
    u.uuid = 0x0001;
    CHECK(sd_ble_uuid_vs_add(&mb, &u.type));
    CHECK(sd_ble_gatts_service_add(BLE_GATTS_SRVC_TYPE_PRIMARY, &u, &svc));
    static const uint8_t zero[20];
    u.uuid = 0x0002; char_add(svc, u, 0, 1, 0, 1, 20, zero, &h_cmd);
    u.uuid = 0x0003; char_add(svc, u, 1, 0, 1, 20, 20, zero, &h_status);
    u.uuid = 0x0004; char_add(svc, u, 1, 0, 0, sizeof cfg, sizeof cfg, &cfg, &h_cfg);
    u.uuid = 0x0005; char_add(svc, u, 1, 0, 0, sizeof log_buf, sizeof log_buf, log_buf, &h_log);
    static const uint8_t feat[2] = { 2, 0 };                         /* kann nur Kurbelumdrehungen */
    ble_gatts_char_handles_t dummy;
    u.type = BLE_UUID_TYPE_BLE; u.uuid = 0x1816;
    CHECK(sd_ble_gatts_service_add(BLE_GATTS_SRVC_TYPE_PRIMARY, &u, &svc));
    u.uuid = 0x2A5B; char_add(svc, u, 0, 0, 1, 5, 11, zero, &h_csc);
    u.uuid = 0x2A5C; char_add(svc, u, 1, 0, 0, 2, 2, feat, &dummy);
    static const uint8_t half = 50;                                  /* bis zur ersten Messung */
    u.uuid = 0x180F;                                                 /* ganz hinten: alle alten Handles bleiben gleich */
    if (sd_ble_gatts_service_add(BLE_GATTS_SRVC_TYPE_PRIMARY, &u, &svc) == NRF_SUCCESS) {
        u.uuid = 0x2A19;
        if (!char_try(svc, u, 1, 0, 1, 1, 1, &half, &h_bas)) memset(&h_bas, 0, sizeof h_bas);
    }
    u.uuid = 0x180A;                                                 /* Geraeteinfos, Apple verlangt sie von Zubehoer */
    if (sd_ble_gatts_service_add(BLE_GATTS_SRVC_TYPE_PRIMARY, &u, &svc) == NRF_SUCCESS) {
        u.uuid = 0x2A24; (void)char_try(svc, u, 1, 0, 0, 7, 7, "Firefly", &dummy);
        u.uuid = 0x2A26; (void)char_try(svc, u, 1, 0, 0, 4, 4, "1.16", &dummy);
    }

    role = want_role = base_role();
    if (!role_apply(role)) fatal();
}

/* ---------- Taste und Status-LED ---------- */
/* Schnelle Druecke: 2 = Akku, 3 = Einstell-Modus, 5 = ganz aus. Der erste Druck wirkt sofort und wird ab dem zweiten zurueckgenommen. */
#define TAP 11                                 /* so viele Schritte (0,34 s) darf die Taste dazwischen los sein */
static int tap_n;
static uint32_t tap_t;                         /* zuletzt losgelassen */
static void press(uint32_t held)               /* beim Loslassen, held = so lange war sie gedrueckt */
{
    static uint32_t old_on;
    static int old_light, old_mode, old_by, old_sleep;
    int fast = tap_n && ticks - held - tap_t <= TAP, bat = show == SH_BAT;
    btn_ok = 1;
    t_btn = t_use = t_adv = tap_t = ticks;
    note(L_BTN);
    sig_btn();
    if (fast && tap_n >= 5) return;            /* einmal zu oft gedrueckt: bleibt aus */
    show = off_check = pairing = by_app = 0;
    if (bat && !fast) { tap_n = 0; t_fx = ticks; render(); return; }        /* Anzeige abbrechen */
    if (!fast) { tap_n = 0; old_light = light; old_mode = cur_mode; old_by = by_watch; old_on = t_on; old_sleep = asleep; }
    asleep = 0;
    if (++tap_n == 5) { sleep_now(); return; }
    if (tap_n >= 2) {                          /* Licht wie vor dem ersten Druck; bei 3 wartet tap_tick, ob noch einer kommt */
        light = old_light && !bat_cut;
        cur_mode = old_mode;
        by_watch = old_by;
        t_on = old_on;
        asleep = old_sleep;
        if (tap_n == 2) show_start(SH_BAT, 0);
        render();
        return;
    }
    if (role == ROLE_SETUP) setup_exit();
    else if (!light) light_on(0);
    else if (cur_mode + 1 < cfg.mode_count) light_on(cur_mode + 1);
    else light_off();
}
static void tap_tick(void)
{
    if (tap_n != 3 || btn_down || ticks - tap_t <= TAP) return;
    tap_n = 0;
    setup_enter();
}
/* Lade-Anzeige: beim Auflegen einmal der Akkustand, danach zeigt die Status-LED die Stufe.
   pad: liegt in der Ruhezeit auf dem Ladepad. Dann ist die Versorgung an, aber kein Funk. */
static void charge_tick(void)
{
    static uint32_t t_pad, t_no, t_shown;
    static unsigned n;
    static int locked, shown;
    int low = !(rd(IN) & (1UL << CHG));
    if (locked && ticks - t_no >= 600 * HZ) locked = 0;
    if (low == pad) n = 0;
    else if (++n >= 2 * HZ) {
        n = 0;
        if (low && !locked) { pad = 1; t_pad = ticks; }
        else if (!low) {
            if (ticks - t_pad < 4 * HZ) { locked = 1; t_no = ticks; }       /* falscher Alarm ohne Versorgung: nicht dauernd wecken */
            pad = 0;
        }
    }
    if (!chg_new || light || preview || show || quit || asleep || btn_down || tap_n == 3 || role == ROLE_SETUP || want_role == ROLE_SETUP) return;
    chg_new = 0;
    if (shown && ticks - t_shown < HOUR) return;                             /* Wackeln oder Nachladen: nicht jedes Mal */
    shown = 1;
    t_shown = ticks;
    show_start(SH_BAT, 0);
}
static void ui_tick(void)
{
    static uint32_t down, t_ui, col_was;
    static int armed;
    int hold = 0;
    btn_down = !(rd(IN) & (1UL << BTN));
    if (btn_down) {
        if (armed) { down++; hold = down >= HOLD_SETUP; if (down >= HOLD_QUIT) quit = 1; }
    } else {
        if (armed && down >= HOLD_SETUP && !quit) { tap_n = 0; btn_ok = 1; t_btn = t_use = ticks; if (role != ROLE_SETUP) setup_enter(); }
        else if (armed && down >= 1 && !quit) { press(down); t_ui = ticks; }
        armed = 1;
        down = 0;
    }
    if (!quit) tap_tick();
    charge_tick();
    if (ticks - (btn_ok ? t_use : 0) >= (asleep ? LIMIT_OFF_S : btn_ok ? LIMIT_OK_S : LIMIT_S) * HZ) quit = 1;

    int up = conn != BLE_CONN_HANDLE_INVALID;
    int ready = role == ROLE_WATCH ? up : anc == A_READY;
    uint32_t col = !up ? S_BLUE : ready ? S_GREEN : S_RED;
    if (col != col_was) { col_was = col; t_ui = ticks; }
    int fresh = ticks - t_ui < 120 * HZ;
    uint32_t ph = (ticks - t_ui) % (fresh ? 2 * HZ : 8 * HZ);
    int on = ph < 2 || (bat_low && ph >= 10 && ph < 12);
    if (!(cfg.flags & 1) && ready && !fresh && !bat_low) on = 0;          /* auf Wunsch dunkel, wenn alles gut ist */
    if (!awake) on = 0;
    int p = bat_percent();
    if (bat_chg && !asleep && p != 255) {      /* rot unter 30 %, gelb unter 80 %, gruen, ab 95 % dauernd gruen */
        col = p < 30 ? S_RED : p < 80 ? S_RED | S_GREEN : S_GREEN;
        on = p >= 95 || ticks % (2 * HZ) < HZ;
    }
    if (pairing) {                             /* violett: wartet; gruen: gekoppelt, auch wenn sich ein schon bekanntes iPhone meldet */
        int ok = pairing == 2 || (secured && resumed);
        col = ok ? S_GREEN : S_BLUE | S_RED;
        on = ok || ticks % HZ < HZ / 2;
    }
    if (want_role == ROLE_SETUP) { col = S_BLUE | S_GREEN; on = (role == ROLE_SETUP && up) || ticks % HZ < HZ / 2; }
    if (hold) { col = S_BLUE; on = 1; }
    if (quit) { preview = 0; sig_end(); if (light) light_off(); render(); col = S_ALL; on = 1; }
    wr(OUTSET, S_ALL);
    if (on && pwr) wr(OUTCLR, col);
}

void app_init(void)
{
    store_load();
    note(L_START);
    wr(OUTSET, S_ALL | (1UL << PWR));
    wr(OUTCLR, LIGHTS);
    static const uint8_t outs[] = { WHITE, RED_R, RED_L, RING, YELLOW, PWR, 29, 30, 31 };
    for (unsigned i = 0; i < sizeof outs; i++) wr(CNF(outs[i]), 3);
    wr(CNF(BTN), 0xC);
    wr(CNF(CHG), 0xC);
    ble_init();
}

static void step(void)                         /* 32 mal je Sekunde */
{
    rest_tick();
    ui_tick();
    flash_step();
    bat_tick();
    dim_tick();
    ble_tick();
    ext_tick();
    name_tick();
    watch_tick();
    mac_tick();
    scan_tick();
    sig_tick();
    light_tick();
    use_tick();
    hist_tick();
    show_tick();
    if (!quit) wr(0x40010600UL, 0x6E524635UL);
}
void app_poll(void)
{
    static uint32_t last;
    static union { ble_evt_t e; uint8_t b[sizeof(ble_evt_t) + GATT_MTU_SIZE_DEFAULT]; uint32_t align; } ev;
    _Static_assert(offsetof(ble_evt_t, evt.gap_evt.params) + sizeof(ble_gap_evt_adv_report_t) <= sizeof ev, "Ereignis");
    uint32_t soc;
    uint16_t len = sizeof ev;
    int more;
    while (sd_evt_get(&soc) == NRF_SUCCESS) {
        if (soc == NRF_EVT_FLASH_OPERATION_SUCCESS) {
            fl = fl == FL_ERASING ? FL_WRITE_REQ : fl == FL_WRITING ? FL_IDLE : fl;
            push = 1;                /* Mac sieht sofort, dass gespeichert ist */
        }
        else if (soc == NRF_EVT_FLASH_OPERATION_ERROR && (fl == FL_ERASING || fl == FL_WRITING))
            fl = FL_ERASE_REQ;
    }
    do {
        more = 0;
        while (!more && sd_ble_evt_get(ev.b, &len) == NRF_SUCCESS) {
            on_ble(&ev.e);
            len = sizeof ev;
            more = scan_on && ticks != last;                                /* viel los im Funk, die Schlange wird nicht leer: Taste, Licht und Watchdog gehen vor, dann weiter */
        }
        if (ticks != last) { last = ticks; step(); }
    } while (more);
}

#ifndef HOST_TEST
/* ---------- Start, Rueckweg, Interrupts ---------- */
#define DFU_START 0xB1UL
#define APP_START 0x1C000UL
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

__attribute__((noreturn)) static void plain_reset(void)
{
    wr(0x4000051CUL, DFU_START);
    __asm__ volatile("dsb");
    wr(0xE000ED0CUL, 0x05FA0004UL);
    __asm__ volatile("dsb");
    for (;;) { }
}

/* Ablauf wie in dfu_return_test (am Geraet bewiesen); SoftDevice ist hier schon aus. */
__attribute__((noreturn, noinline)) static void enter_bootloader(void)
{
    wr(0x4000051CUL, DFU_START);
    uint32_t boot = rd(0x10001014UL);
    if ((boot & 0x3FFUL) || boot <= APP_START || boot >= 0x80000UL) plain_reset();
    uint32_t sp = rd(boot), pc = rd(boot + 4);
    if ((sp & 3UL) || sp <= 0x20000000UL || sp > 0x20010000UL ||
        !(pc & 1UL) || pc <= boot || pc >= 0x80000UL) plain_reset();
    register uint32_t r0 __asm__("r0") = boot;
    __asm__ volatile("svc 0x13" : "+r"(r0) :: "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    if (r0 != 0) plain_reset();
    wr(0xE000E180UL, rd(0xE000E100UL));
    wr(0xE000E280UL, 0xFFFFFFFFUL);
    __asm__ volatile("dsb\n isb\n msr msp, %0\n mov lr, %2\n bx %1\n"
                     :: "r"(sp), "r"(pc), "r"(0xFFFFFFFFUL) : "lr");
    __builtin_unreachable();
}

static void Hang(void) { for (;;) { } }         /* Watchdog -> Reset -> Bootloader */

static void RTC1_Handler(void)
{
    wr(0x40011100UL, 0);
    (void)rd(0x40011100UL);
    ticks++;
}
static void SWI2_Handler(void) { }              /* weckt nur die Hauptschleife */

__attribute__((noreturn)) void Reset_Handler(void)
{
    __asm__ volatile("svc 0x11" ::: "r0", "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    uint32_t why = rd(0x40000400UL);
    wr(0x40000400UL, 0xFFFFFFFFUL);

    if (!(rd(0x40010400UL) & 1)) {              /* Watchdog: 4 s, laeuft auch im Schlaf */
        if (why & 2) enter_bootloader();        /* letzter Reset kam vom Watchdog */
        wr(P0 + 0x700 + 4 * BTN, 0xC);
        for (volatile uint32_t i = 0; i < 20000; i++) { }
        if (!(rd(IN) & (1UL << BTN))) enter_bootloader();   /* Taste beim Start gehalten */
        wr(0x4001050CUL, 1);
        wr(0x40010504UL, 4 * 32768UL - 1);
        wr(0x40010508UL, 1);
        wr(0x40010000UL, 1);
    } else {
        Hang();                                 /* unerwarteter Reset mit laufendem Watchdog */
    }

    uint32_t *s = &_sidata, *d = &_sdata;
    while (d < &_edata) *d++ = *s++;
    for (d = &_sbss; d < &_ebss; ) *d++ = 0;
    __asm__ volatile("" ::: "memory");

    CHECK(sd_softdevice_vector_table_base_set(APP_START));
    app_init();

    wr(0xE000E400UL + 0x10, (rd(0xE000E400UL + 0x10) & ~0x0000FF00UL) | 0x0000C000UL);  /* RTC1 (17): Prio 6 */
    wr(0xE000E400UL + 0x14, (rd(0xE000E400UL + 0x14) & ~0x00FF0000UL) | 0x00C00000UL);  /* SWI2 (22): Prio 6 */
    wr(0xE000E100UL, (1UL << 17) | (1UL << 22));
    wr(0x40011508UL, 1023);                     /* RTC1: 32 Hz */
    wr(0x40011304UL, 1);
    wr(0x40011000UL, 1);
    for (;;) { app_poll(); (void)sd_app_evt_wait(); }
}

__attribute__((section(".isr_vector"), used))
void (*const g_vectors[64])(void) = {
    (void (*)(void))(&_estack), Reset_Handler,
    [2 ... 32] = Hang, [33] = RTC1_Handler, [34 ... 37] = Hang, [38] = SWI2_Handler, [39 ... 63] = Hang
};
#endif
