/* #claude
 * Firefly-Watch-Licht, Testversion 2 (nRF52, S132 v2.0, App-Base 0x1C000).
 * Koppelt sich mit dem iPhone und liest Mitteilungen per ANCS:
 *   Text enthaelt "Firefly an" -> Licht an, "Firefly aus" -> Licht aus.
 * Taste kurz: Licht umschalten. Taste halten (~3 s + 4 s): Update-Modus.
 * Status-LED blitzt (erst alle 2 s, spaeter alle 8 s): blau = nicht verbunden, rot = verbunden aber
 * nicht bereit, gruen = bereit. Doppelblitz = Akku unter ca. 20 %. Akku fast leer: Licht geht aus.
 * Neu koppeln: geht nur ohne gespeicherte Kopplung oder bis 60 s nach einem Tastendruck.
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
#define LIMIT_OK_S (12U * 3600U)     /* ... bzw. 12 h, sobald die Taste nachweislich geht */
#define BOND_ADDR 0x27000UL
#define BOND_MAGIC 0x46463031UL

static volatile uint32_t ticks;
static int quit;                     /* 1 = Watchdog nicht mehr fuettern */
static int bat_cut;                  /* 1 = Akku fast leer, Licht gesperrt */

static int wait_ev(uint32_t a)       /* wartet begrenzt auf ein Hardware-Ereignis */
{
    for (uint32_t n = 0; n < 20000; n++) if (rd(a)) return 1;
    return 0;
}

/* ---------- Licht (PWM0, 20 %) ---------- */
#define PWM 0x4001C000UL
static uint16_t duty;
static int light;

static void light_set(int on)
{
    if (on == light || (on && (quit || bat_cut))) return;
    light = on;
    if (on) {
        duty = 800;                  /* wie Stock: Wert = AUS-Anteil von 1000 */
        wr(PWM + 0x560, WHITE);
        wr(PWM + 0x564, RING);
        wr(PWM + 0x568, 0xFFFFFFFFUL);
        wr(PWM + 0x56C, 0xFFFFFFFFUL);
        wr(PWM + 0x500, 1);
        wr(PWM + 0x504, 0);
        wr(PWM + 0x50C, 4);          /* 1 MHz */
        wr(PWM + 0x508, 1000);
        wr(PWM + 0x510, 0);
        wr(PWM + 0x514, 0);
        wr(PWM + 0x520, PTR32(&duty));
        wr(PWM + 0x524, 1);
        wr(PWM + 0x528, 0);
        wr(PWM + 0x52C, 0);
        wr(PWM + 0x008, 1);
    } else {
        wr(PWM + 0x104, 0);
        wr(PWM + 0x004, 1);
        (void)wait_ev(PWM + 0x104);  /* laufende Periode (1 ms) zu Ende bringen */
        wr(PWM + 0x500, 0);
        wr(PWM + 0x560, 0xFFFFFFFFUL);
        wr(PWM + 0x564, 0xFFFFFFFFUL);
        wr(OUTCLR, (1UL << WHITE) | (1UL << RING));
    }
}

/* ---------- Akku ----------
 * Messung wie im Original: AIN4, Verstaerkung 1/2, 0,6 V intern, 10 Bit.
 * Stock-Tabelle ohne Ladegeraet: 874 = 100 %, 853 = 98 %, 725 = 1 %. */
#define ADC 0x40007000UL
#define CHG 4                        /* LOW = wird geladen */
static volatile int16_t adc_buf;
static int bat_low;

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

static void bat_tick(void)
{
    static uint32_t next = 2 * HZ;
    static int low_n;
    if ((int32_t)(ticks - next) < 0) return;
    next = ticks + 10 * HZ;
    int v = adc_read();
    if (!v) return;                  /* lieber keine Aussage als ein falsches Abschalten */
    if (!(rd(IN) & (1UL << CHG))) { low_n = 0; bat_low = 0; bat_cut = 0; return; }
    bat_low = v <= (bat_low ? 765 : 750);
    if (v > 730) low_n = 0;
    else if (low_n < 3 && ++low_n == 3) { light_set(0); bat_cut = 1; }   /* 3 x in Folge */
    if (v >= 760) bat_cut = 0;
}

/* ---------- Kopplung speichern ---------- */
typedef struct { uint32_t magic; ble_gap_enc_key_t key; uint32_t sum; } bond_t;
#define BOND_WORDS ((sizeof(bond_t) + 3) / 4)
static union { bond_t b; uint32_t w[BOND_WORDS]; } bond;
static enum { FL_IDLE, FL_ERASE_REQ, FL_ERASING, FL_WRITE_REQ, FL_WRITING } fl;

static uint32_t bond_sum(const bond_t *b)
{
    const uint8_t *p = (const uint8_t *)&b->key;
    uint32_t s = 0x811C9DC5UL;
    for (size_t i = 0; i < sizeof b->key; i++) s = (s ^ p[i]) * 16777619UL;
    return s;
}
static int bond_ok(void) { return bond.b.magic == BOND_MAGIC && bond.b.sum == bond_sum(&bond.b); }

static void flash_step(void)
{
    if (fl == FL_ERASE_REQ && sd_flash_page_erase(BOND_ADDR / 0x1000) == NRF_SUCCESS) fl = FL_ERASING;
    else if (fl == FL_WRITE_REQ &&
             sd_flash_write((uint32_t *)(uintptr_t)BOND_ADDR, bond.w, BOND_WORDS) == NRF_SUCCESS) fl = FL_WRITING;
}

/* ---------- Bluetooth ---------- */
static const uint8_t uuid_base[4][16] = {
    { 0xd0,0x00,0x2d,0x12,0x1e,0x4b,0x0f,0xa4,0x99,0x4e,0xce,0xb5,0x31,0xf4,0x05,0x79 },  /* ANCS */
    { 0xbd,0x1d,0xa2,0x99,0xe6,0x25,0x58,0x8c,0xd9,0x42,0x01,0x63,0x0d,0x12,0xbf,0x9f },  /* NS */
    { 0xd9,0xd9,0xaa,0xfd,0xbd,0x9b,0x21,0x98,0xa8,0x49,0xe1,0x45,0xf3,0xd8,0xd1,0x69 },  /* CP */
    { 0xfb,0x7b,0x7c,0xce,0x6a,0xb3,0x44,0xbe,0xb5,0x4b,0xd6,0x24,0xe9,0xc6,0xea,0x22 },  /* DS */
};
static ble_uuid_t uuid[4];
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
static uint32_t t_btn;
static int btn_ok;                             /* Taste wurde schon einmal erfolgreich gedrueckt */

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

static void adv_start(void)
{
    ble_gap_adv_params_t p;
    memset(&p, 0, sizeof p);
    p.type = BLE_GAP_ADV_TYPE_ADV_IND;
    p.fp = BLE_GAP_ADV_FP_ANY;
    p.interval = 338;                          /* 211,25 ms */
    adv_on = sd_ble_gap_adv_start(&p) == NRF_SUCCESS;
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
    if (cur_old && !seeded) return;
    light_set(cmd == 1);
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
            t_ready = ticks;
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

static ble_gap_enc_key_t new_key;
static ble_gap_id_key_t peer_id;

static void on_ble(const ble_evt_t *e)
{
    const ble_gap_evt_t *g = &e->evt.gap_evt;
    switch (e->header.evt_id) {
    case BLE_GAP_EVT_CONNECTED:
        conn = g->conn_handle;
        adv_on = 0; secured = 0; want_auth = 1; cp_done = 0; t_conn = ticks;
        anc_reset();
        (void)sd_ble_gatts_sys_attr_set(conn, NULL, 0, 0);
        break;
    case BLE_GAP_EVT_DISCONNECTED:
        conn = BLE_CONN_HANDLE_INVALID;
        secured = 0; want_auth = 0;
        anc_reset();
        adv_start();
        break;
    case BLE_GAP_EVT_TIMEOUT:
        if (g->params.timeout.src == BLE_GAP_TIMEOUT_SRC_ADVERTISING) adv_on = 0;
        break;
    case BLE_GAP_EVT_SEC_PARAMS_REQUEST: {
        ble_gap_sec_params_t s;
        ble_gap_sec_keyset_t k;
        want_auth = 0;
        if (bond_ok() && !(btn_ok && ticks - t_btn < 60 * HZ)) {      /* Fremde duerfen nicht koppeln */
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
        int hit = bond_ok() && m->ediv == bond.b.key.master_id.ediv;
        for (int i = 0; i < BLE_GAP_SEC_RAND_LEN; i++) hit &= m->rand[i] == bond.b.key.master_id.rand[i];
        want_auth = 0;
        (void)sd_ble_gap_sec_info_reply(conn, hit ? &bond.b.key.enc_info : NULL, NULL, NULL);
        break; }
    case BLE_GAP_EVT_AUTH_STATUS:
        if (g->params.auth_status.auth_status == BLE_GAP_SEC_STATUS_SUCCESS && g->params.auth_status.bonded &&
            fl != FL_WRITING) {
            memset(&bond, 0xFF, sizeof bond);
            bond.b.key = new_key;
            bond.b.magic = BOND_MAGIC;
            bond.b.sum = bond_sum(&bond.b);
            fl = FL_ERASE_REQ;
        }
        break;
    case BLE_GAP_EVT_CONN_SEC_UPDATE:
        if (g->params.conn_sec_update.conn_sec.sec_mode.lv >= 2) {
            secured = 1;
            want_auth = 0;
            t_try = ticks - 5 * HZ;             /* sofort suchen */
        }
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

static void ble_tick(void)
{
    if (conn == BLE_CONN_HANDLE_INVALID) {
        if (!adv_on) adv_start();
        return;
    }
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

static void ble_init(void)
{
    static const nrf_clock_lf_cfg_t lf = { NRF_CLOCK_LF_SRC_RC, 16, 2, 0 };
    CHECK(sd_softdevice_enable(&lf, sd_fault));
    ble_enable_params_t p;
    memset(&p, 0, sizeof p);
    p.common_enable_params.vs_uuid_count = 4;
    p.gatts_enable_params.attr_tab_size = BLE_GATTS_ATTR_TAB_SIZE_DEFAULT;
    p.gap_enable_params.periph_conn_count = 1;
    uint32_t ram = 0x20002080UL;
    CHECK(sd_ble_enable(&p, &ram));

    ble_gap_conn_sec_mode_t sm;
    BLE_GAP_CONN_SEC_MODE_SET_NO_ACCESS(&sm);
    CHECK(sd_ble_gap_device_name_set(&sm, (const uint8_t *)"Firefly", 7));
    for (int i = 0; i < 4; i++) {
        ble_uuid128_t b;
        memcpy(b.uuid128, uuid_base[i], 16);
        uuid[i].uuid = b.uuid128[12] | b.uuid128[13] << 8;
        CHECK(sd_ble_uuid_vs_add(&b, &uuid[i].type));
    }
    uint8_t ad[21] = { 2, 0x01, 0x06, 17, 0x15 };                    /* Flags + "sucht ANCS" */
    memcpy(ad + 5, uuid_base[0], 16);
    static const uint8_t sr[9] = { 8, 0x09, 'F', 'i', 'r', 'e', 'f', 'l', 'y' };
    CHECK(sd_ble_gap_adv_data_set(ad, sizeof ad, sr, sizeof sr));
}

/* ---------- Taste und Status-LED ---------- */
static void ui_tick(void)
{
    static uint32_t down, t_ui, col_was;
    static int armed;
    if (!(rd(IN) & (1UL << BTN))) {
        down++;
        if (armed && down >= 3 * HZ) quit = 1;
    } else {
        if (armed && down >= 1 && down < 3 * HZ) { light_set(!light); btn_ok = 1; t_btn = t_ui = ticks; }
        armed = 1;
        down = 0;
    }
    if (ticks >= (btn_ok ? LIMIT_OK_S : LIMIT_S) * HZ) quit = 1;

    uint32_t col = conn == BLE_CONN_HANDLE_INVALID ? S_BLUE : anc == A_READY ? S_GREEN : S_RED;
    if (col != col_was) { col_was = col; t_ui = ticks; }
    if (quit) { light_set(0); col = S_ALL; }
    uint32_t ph = (ticks - t_ui) % (ticks - t_ui < 120 * HZ ? 2 * HZ : 8 * HZ);
    wr(OUTSET, S_ALL);
    if (quit || ph < 2 || (bat_low && ph >= 10 && ph < 12)) wr(OUTCLR, col);
}

void app_init(void)
{
    memcpy(&bond, flash_ptr(BOND_ADDR), sizeof bond);
    wr(OUTSET, S_ALL | (1UL << PWR));
    wr(OUTCLR, (1UL << WHITE) | (1UL << RING));
    static const uint8_t outs[] = { WHITE, RING, PWR, 29, 30, 31 };
    for (unsigned i = 0; i < sizeof outs; i++) wr(CNF(outs[i]), 3);
    wr(CNF(BTN), 0xC);
    wr(CNF(CHG), 0xC);
    ble_init();
}

void app_poll(void)
{
    static uint32_t last;
    static union { ble_evt_t e; uint8_t b[sizeof(ble_evt_t) + GATT_MTU_SIZE_DEFAULT]; uint32_t align; } ev;
    uint32_t soc;
    uint16_t len = sizeof ev;
    while (sd_evt_get(&soc) == NRF_SUCCESS) {
        if (soc == NRF_EVT_FLASH_OPERATION_SUCCESS)
            fl = fl == FL_ERASING ? FL_WRITE_REQ : fl == FL_WRITING ? FL_IDLE : fl;
        else if (soc == NRF_EVT_FLASH_OPERATION_ERROR && (fl == FL_ERASING || fl == FL_WRITING))
            fl = FL_ERASE_REQ;
    }
    while (sd_ble_evt_get(ev.b, &len) == NRF_SUCCESS) { on_ble(&ev.e); len = sizeof ev; }
    if (ticks != last) {
        last = ticks;
        ui_tick();
        flash_step();
        bat_tick();
        ble_tick();
        if (!quit) wr(0x40010600UL, 0x6E524635UL);
    }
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
