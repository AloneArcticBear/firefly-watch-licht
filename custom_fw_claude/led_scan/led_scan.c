#error "FEHLERHAFT: falsche Pins als Ausgang, kein Rueckweg. Stattdessen ../led_step benutzen."
/* #claude
 * LED-Scan-Firmware fuer Lumos Firefly (nRF52810, bare-metal, Flash-Base 0x1C000).
 * Leuchtet die 9 bekannten LED-Kanaele EINZELN nacheinander an, damit sichtbar wird,
 * welcher Kanal welche LED/Farbe/Position ist. Fasst nur diese 9 Pins an.
 * Kein Flash-Schreiben. Bei Absturz: Sprung in den Update-Modus (GPREGRET=0xB1 + Reset).
 * Rueckweg jederzeit auch per Hardware: Power-Taste halten + aufs Ladepad.
 */
#include <stdint.h>

#define P0        0x50000000UL
#define OUTSET    (*(volatile uint32_t *)(P0 + 0x508))
#define OUTCLR    (*(volatile uint32_t *)(P0 + 0x50C))
#define PIN_CNF(n) (*(volatile uint32_t *)(P0 + 0x700 + 4UL * (n)))
#define GPREGRET  (*(volatile uint32_t *)0x4000051CUL)
#define SCB_AIRCR (*(volatile uint32_t *)0xE000ED0CUL)
#define SCB_VTOR  (*(volatile uint32_t *)0xE000ED08UL)
#define WDT_RR0   (*(volatile uint32_t *)0x40010600UL)
#define APP_ADDR  0x1C000UL

/* Kanal 0..8 -> GPIO-Pin (aus der Original-Firmware gelesen) */
static const uint8_t pin[9]  = { 29,  9, 10,  8, 12, 13, 18, 30, 31 };
/* 1 = LED leuchtet bei HIGH, 0 = LED leuchtet bei LOW */
static const uint8_t ah[9]   = {  1,  0,  0,  0,  0,  0,  0,  1,  1 };

static void feed(void) { WDT_RR0 = 0x6E524635UL; }  /* Watchdog fuettern, falls aktiv */

static void delay_ms(uint32_t ms)
{
    for (uint32_t i = 0; i < ms; i++) {
        volatile uint32_t c = 8000;          /* ~1 ms bei 64 MHz, grob */
        while (c--) { __asm__ volatile("nop"); }
        if ((i & 0x3F) == 0) feed();
    }
}

static void pin_out(int p)  { PIN_CNF(p) = 1UL; }   /* Output */
static void pin_rel(int p)  { PIN_CNF(p) = 2UL; }   /* Input, getrennt */
static void led_on(int ch)  { if (ah[ch]) OUTSET = (1UL << pin[ch]); else OUTCLR = (1UL << pin[ch]); }
static void led_off(int ch) { if (ah[ch]) OUTCLR = (1UL << pin[ch]); else OUTSET = (1UL << pin[ch]); }

int main(void)
{
    for (;;) {
        /* Markierung: alle 9 Kanaele AUS, 3 s dunkel */
        for (int ch = 0; ch < 9; ch++) { pin_out(ch); led_off(ch); }
        delay_ms(3000);

        /* jeden Kanal einzeln: 1,5 s AN, dann 0,5 s AUS */
        for (int ch = 0; ch < 9; ch++) {
            led_on(ch);
            delay_ms(1500);
            led_off(ch);
            delay_ms(500);
        }
    }
    return 0;
}

/* ---- minimaler Startup ---- */
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

__attribute__((noreturn)) void Fault_Handler(void)
{
    GPREGRET = 0xB1UL;                 /* Merker: Update-Modus starten */
    __asm__ volatile("dsb");
    SCB_AIRCR = 0x05FA0004UL;          /* System-Reset -> Bootloader */
    __asm__ volatile("dsb");
    for (;;) { }
}

void Reset_Handler(void)
{
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata) { *dst++ = *src++; }
    for (dst = &_sbss; dst < &_ebss; ) { *dst++ = 0; }
    SCB_VTOR = APP_ADDR;
    (void)main();
    Fault_Handler();
}

__attribute__((section(".isr_vector"), used))
void (*const g_vectors[16])(void) = {
    (void (*)(void))(&_estack),
    Reset_Handler,
    [2 ... 15] = Fault_Handler
};
