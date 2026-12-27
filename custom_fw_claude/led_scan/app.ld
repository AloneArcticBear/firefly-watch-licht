/* #claude  LED-Scan-App hinter dem SoftDevice */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x0001C000, LENGTH = 0x0000B000
  RAM  (rwx) : ORIGIN = 0x20000000, LENGTH = 0x00006000
}
_estack = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(Reset_Handler)
SECTIONS
{
  .text : { KEEP(*(.isr_vector)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .data : { . = ALIGN(4); _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT > FLASH
  _sidata = LOADADDR(.data);
  .bss : { . = ALIGN(4); _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; } > RAM
  /DISCARD/ : { *(.ARM.exidx*) *(.comment*) }
}
