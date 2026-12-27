/* #claude
 * Rueckweg-Test fuer Lumos Firefly: springt nach dem Start sofort in den DFU-Bootloader.
 * Fasst keine GPIO-/LED-Pins an und schreibt nichts in den Flash.
 * Bildet den Ablauf der Stock-App nach (Funktion 0x212E8, siehe FINDINGS_claude.md).
 * NOCH NICHT AUF DEM GERAET GETESTET.
 */
#include <stdint.h>

#define REG(a)        (*(volatile uint32_t *)(a))
#define GPREGRET      REG(0x4000051CUL)
#define UICR_BOOTADDR REG(0x10001014UL)
#define NVIC_ISER     REG(0xE000E100UL)
#define NVIC_ICER     REG(0xE000E180UL)
#define NVIC_ICPR     REG(0xE000E280UL)
#define SCB_AIRCR     REG(0xE000ED0CUL)
#define DFU_START     0xB1UL
#define APP_START     0x1C000UL

extern uint32_t _estack;

/* Notnagel: DFU-Merker setzen und Chip neu starten. */
__attribute__((noreturn)) void Fault_Handler(void)
{
    GPREGRET = DFU_START;
    __asm__ volatile("dsb");
    SCB_AIRCR = 0x05FA0004UL;
    __asm__ volatile("dsb");
    for (;;) { }
}

__attribute__((noreturn)) void Reset_Handler(void)
{
    /* SoftDevice sicher abschalten (SVC 0x11), danach ist POWER direkt beschreibbar. */
    __asm__ volatile("svc 0x11" ::: "r0", "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    GPREGRET = DFU_START;

    uint32_t boot = UICR_BOOTADDR;
    if ((boot & 0x3FFUL) || boot <= APP_START || boot >= 0x80000UL) {
        Fault_Handler();
    }
    uint32_t sp = REG(boot), pc = REG(boot + 4);
    if ((sp & 3UL) || sp <= 0x20000000UL || sp > 0x20010000UL ||
        !(pc & 1UL) || pc <= boot || pc >= 0x80000UL) {
        Fault_Handler();
    }

    /* Interrupts an den Bootloader weiterleiten (SVC 0x13). */
    register uint32_t r0 __asm__("r0") = boot;
    __asm__ volatile("svc 0x13" : "+r"(r0) :: "r1", "r2", "r3", "r12", "lr", "cc", "memory");
    if (r0 != 0) {
        Fault_Handler();
    }

    NVIC_ICER = NVIC_ISER;
    NVIC_ICPR = 0xFFFFFFFFUL;
    __asm__ volatile("dsb\n isb\n"
                     "msr msp, %0\n"
                     "mov lr, %2\n"
                     "bx %1\n"
                     :: "r"(sp), "r"(pc), "r"(0xFFFFFFFFUL) : "lr");
    __builtin_unreachable();
}

/* 16 Systemvektoren + 48 Interrupts; Eintrag 0 = Stackpointer. */
__attribute__((section(".isr_vector"), used))
void (*const g_vectors[64])(void) = {
    (void (*)(void))(&_estack),
    Reset_Handler,
    [2 ... 63] = Fault_Handler
};
