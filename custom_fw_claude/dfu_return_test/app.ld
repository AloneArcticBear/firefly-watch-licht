/* #claude  App direkt hinter dem SoftDevice */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x0001C000, LENGTH = 0x1000
}
_estack = 0x20005670;  /* wie Stock-App; unterer RAM bleibt unberuehrt (MBR/SoftDevice) */
ENTRY(Reset_Handler)
SECTIONS
{
  .text : { KEEP(*(.isr_vector)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .data : { *(.data*) *(.bss*) *(COMMON) }
  ASSERT(SIZEOF(.data) == 0, "Kein RAM-Datenbereich erlaubt")
  /DISCARD/ : { *(.ARM.exidx*) *(.comment*) }
}
