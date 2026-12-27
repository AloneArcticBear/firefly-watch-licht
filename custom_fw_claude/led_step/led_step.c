/* #claude
 * LED-Durchschalter fuer Lumos Firefly (nRF52810, App-Base 0x1C000).
 * Kurzer Druck: naechster Kanal. 3 s halten: Update-Modus.
 * Spaetestens 5 min nach dem Start automatisch Update-Modus.
 * Pins aus den Tabellen der Stock-App: Taste P0.07 (0x20002220), LEDs (0x200020B0),
 * P0.27 = vermutlich Versorgung (Stock: beim Start high, beim Ausschalten low).
 * Je Kanal hoechstens 10 s mit 100 %, danach 10 % (Schutz vor Ueberhitzung).
 * Kein Flash-Schreiben. VTOR und unterer RAM bleiben unberuehrt (MBR/SoftDevice).
 */
#include <stdint.h>
#ifdef HOST_TEST
uint32_t rd(uint32_t a); void wr(uint32_t a, uint32_t v); void delay_us(uint32_t us);
void enter_bootloader(void) __attribute__((noreturn));
#else
#define rd(a)    (*(volatile uint32_t *)(a))
#define wr(a, v) (*(volatile uint32_t *)(a) = (v))
#endif

#define P0         0x50000000UL
#define OUTSET     (P0 + 0x508)
#define OUTCLR     (P0 + 0x50C)
#define IN         (P0 + 0x510)
#define PIN_CNF(n) (P0 + 0x700 + 4UL * (n))
#define WDT_RR0    0x40010600UL
#define BTN 7
#define PWR 27
#define N_CH 9

#define PERIOD_US 2000UL
#define ON_US     200UL                       /* 10 % nach Ablauf der Vollgas-Zeit */
#define FULL_MS   10000UL
#define TICKS(ms) ((ms) * 1000UL / PERIOD_US)

static const uint8_t pin[N_CH]  = { 29, 9, 10, 8, 12, 13, 18, 30, 31 };
/* 1 = AN bei HIGH. In der Stock-Tabelle steht der AUS-Pegel (siehe 0x1DAD8 / 0x1DB48). */
static const uint8_t high[N_CH] = {  0, 1,  1, 1,  1,  1,  1,  0,  0 };

static void led(int ch, int on)
{
    if (!!on == high[ch]) wr(OUTSET, 1UL << pin[ch]);
    else                  wr(OUTCLR, 1UL << pin[ch]);
}

#ifndef HOST_TEST
#define DFU_START 0xB1UL
#define APP_START 0x1C000UL
static void delay_us(uint32_t us)
{
    uint32_t n = us * 21;                     /* ~3 Takte je Runde bei 64 MHz */
    __asm__ volatile("1: subs %0, #1\n bne 1b" : "+l"(n) :: "cc");
}

__attribute__((noreturn)) void Fault_Handler(void)
{
    wr(0x4000051CUL, DFU_START);
    __asm__ volatile("dsb");
    wr(0xE000ED0CUL, 0x05FA0004UL);
    __asm__ volatile("dsb");
    for (;;) { }
}

/* Unveraendert aus dfu_return_test uebernommen. */
__attribute__((noreturn)) static void enter_bootloader(void)
{
    __asm__ volatile("svc 0x11" ::: "r0", "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    wr(0x4000051CUL, DFU_START);
    uint32_t boot = rd(0x10001014UL);
    if ((boot & 0x3FFUL) || boot <= APP_START || boot >= 0x80000UL) Fault_Handler();
    uint32_t sp = rd(boot), pc = rd(boot + 4);
    if ((sp & 3UL) || sp <= 0x20000000UL || sp > 0x20010000UL ||
        !(pc & 1UL) || pc <= boot || pc >= 0x80000UL) Fault_Handler();
    register uint32_t r0 __asm__("r0") = boot;
    __asm__ volatile("svc 0x13" : "+r"(r0) :: "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    if (r0 != 0) Fault_Handler();
    wr(0xE000E180UL, rd(0xE000E100UL));
    wr(0xE000E280UL, 0xFFFFFFFFUL);
    __asm__ volatile("dsb\n isb\n msr msp, %0\n mov lr, %2\n bx %1\n"
                     :: "r"(sp), "r"(pc), "r"(0xFFFFFFFFUL) : "lr");
    __builtin_unreachable();
}
#endif

__attribute__((noreturn)) static void leave(void)
{
    for (int i = 0; i < N_CH; i++) { led(i, 0); wr(PIN_CNF(pin[i]), 2); }
    wr(OUTCLR, 1UL << PWR);
    wr(PIN_CNF(PWR), 2);
    wr(PIN_CNF(BTN), 2);
    enter_bootloader();
}

__attribute__((noreturn)) void run(void)
{
    for (int i = 0; i < N_CH; i++) { led(i, 0); wr(PIN_CNF(pin[i]), 3); } /* erst AUS, dann Ausgang */
    wr(OUTSET, 1UL << PWR);
    wr(PIN_CNF(PWR), 3);
    wr(PIN_CNF(BTN), 0xC);                    /* Eingang + Pull-up */

    int ch = 0, armed = 0;                    /* armed: Taste war schon einmal losgelassen */
    uint32_t dark = TICKS(2000), down = 0, up = 0, full = TICKS(FULL_MS);
    for (uint32_t t = 0; t < TICKS(300000UL); t++) {
        wr(WDT_RR0, 0x6E524635UL);
        if (dark) {
            dark--;
            delay_us(PERIOD_US);
        } else if (full) {
            full--;
            led(ch, 1);
            delay_us(PERIOD_US);
        } else {
            led(ch, 1);
            delay_us(ON_US);
            led(ch, 0);
            delay_us(PERIOD_US - ON_US);
        }

        if (!(rd(IN) & (1UL << BTN))) {
            up = 0;
            down++;
            if (armed && down >= TICKS(3000)) break;
        } else if (++up >= TICKS(30)) {       /* stabil losgelassen */
            if (armed && !dark && down >= TICKS(30)) {   /* Druecke in der Dunkelpause zaehlen nicht */
                led(ch, 0);
                full = TICKS(FULL_MS);
                if (++ch == N_CH) { ch = 0; dark = TICKS(2000); }
            }
            armed = 1;
            down = 0;
        }
    }
    leave();
}

#ifndef HOST_TEST
extern uint32_t _estack;
__attribute__((section(".isr_vector"), used))
void (*const g_vectors[64])(void) = {
    (void (*)(void))(&_estack), run, [2 ... 63] = Fault_Handler
};
#endif
