/* #claude  App hinter S132 v2.0; Seite 0x27000 ist fuer die Kopplung reserviert */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x0001C000, LENGTH = 0xB000
  RAM  (rwx) : ORIGIN = 0x20002080, LENGTH = 0x35F0
}
_estack = 0x20005670;
ENTRY(Reset_Handler)
SECTIONS
{
  .text : { KEEP(*(.isr_vector)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .data : { . = ALIGN(4); _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT > FLASH
  _sidata = LOADADDR(.data);
  .bss (NOLOAD) : { . = ALIGN(4); _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; } > RAM
  ASSERT(_ebss < _estack - 0x1000, "Zu wenig Stack")
  /DISCARD/ : { *(.ARM.exidx*) *(.comment*) }
}
