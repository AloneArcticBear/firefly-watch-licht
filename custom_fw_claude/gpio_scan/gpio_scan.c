/* #claude
 * GPIO-Scan-Firmware fuer Lumos Firefly (nRF52810, bare-metal, ohne SoftDevice-Nutzung).
 *
 * Zweck: herausfinden, welcher GPIO-Pin welche LED/Farbe ansteuert.
 * Ablauf (Endlosschleife):
 *   1) MARKIERUNG: alle Pins aus, 4 s dunkel  -> Startpunkt zum Mitzaehlen.
 *   2) Dann Pin P0.00 .. P0.31 nacheinander:
 *        - Pin als Output, 1 s HIGH  (leuchtet eine aktive-HIGH-LED?)
 *        - 1 s LOW                   (leuchtet eine aktive-LOW-LED?)
 *        - Pin wieder freigeben
 * Mitzaehlen: nach der 4-s-Dunkelphase ist Schritt 1 = P0.00, Schritt 2 = P0.01, ...
 *
 * STOPP: NICHT FLASHEN! Kein BLE und kein DFU-Einstieg enthalten -> der Rueckweg
 * zum Original ist nicht gesichert (siehe ZURUECK_ZUM_ORIGINAL_claude.md).
 */
#error "Nicht bauen/flashen: Rueckweg in den DFU-Modus fehlt (siehe FINDINGS_claude.md, DFU-Rueckweg)"
#include <stdint.h>

#define P0_BASE   0x50000000UL
#define OUT       (*(volatile uint32_t *)(P0_BASE + 0x504))
#define OUTSET    (*(volatile uint32_t *)(P0_BASE + 0x508))
#define OUTCLR    (*(volatile uint32_t *)(P0_BASE + 0x50C))
#define DIRSET    (*(volatile uint32_t *)(P0_BASE + 0x518))
#define DIRCLR    (*(volatile uint32_t *)(P0_BASE + 0x51C))
#define PIN_CNF(n) (*(volatile uint32_t *)(P0_BASE + 0x700 + 4UL * (n)))
#define SCB_VTOR  (*(volatile uint32_t *)0xE000ED08UL)

#define APP_ADDR  0x1C000UL

/* grober Busy-Delay; HFINT ~64 MHz nach Reset. Fuer menschliche Beobachtung genau genug. */
static void delay_ms(uint32_t ms)
{
    for (uint32_t i = 0; i < ms; i++) {
        volatile uint32_t c = 8000; /* ~1 ms bei 64 MHz, grob */
        while (c--) { __asm__ volatile("nop"); }
    }
}

static void pin_output(int p)   { PIN_CNF(p) = 1UL; }   /* DIR=Output, Input connect, no pull */
static void pin_release(int p)  { PIN_CNF(p) = 2UL; }   /* DIR=Input, Input disconnect */

int main(void)
{
    for (;;) {
        /* 1) Markierung: alles aus, 4 s dunkel */
        for (int p = 0; p < 32; p++) { pin_release(p); }
        OUTCLR = 0xFFFFFFFFUL;
        delay_ms(4000);

        /* 2) jeden Pin einzeln: 1 s HIGH, 1 s LOW */
        for (int p = 0; p < 32; p++) {
            pin_output(p);
            OUTSET = (1UL << p);   /* HIGH */
            delay_ms(1000);
            OUTCLR = (1UL << p);   /* LOW  */
            delay_ms(1000);
            pin_release(p);
        }
    }
    return 0;
}

/* ---- minimaler Startup (kein SDK) ---- */
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

void Reset_Handler(void)
{
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata) { *dst++ = *src++; }
    for (dst = &_sbss; dst < &_ebss; ) { *dst++ = 0; }
    SCB_VTOR = APP_ADDR;           /* Vektortabelle der App aktiv setzen */
    (void)main();
    for (;;) { }
}

void Default_Handler(void) { for (;;) { } }

/* Vektortabelle an Flash-Anfang (0x1C000): SP, Reset, NMI, HardFault */
__attribute__((section(".isr_vector"), used))
void (*const g_vectors[])(void) = {
    (void (*)(void))(&_estack),
    Reset_Handler,
    Default_Handler,   /* NMI */
    Default_Handler,   /* HardFault */
};
