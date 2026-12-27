/* #claude  Linker-Script: App hinter SoftDevice auf nRF52810 */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x0001C000, LENGTH = 0x0000BF00  /* max. Groesse der Stock-App; Bootloader-Adresse unbekannt */
  RAM  (rwx) : ORIGIN = 0x20000000, LENGTH = 0x00006000  /* 24 KB (SoftDevice nicht aktiv) */
}
_estack = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(Reset_Handler)

SECTIONS
{
  .isr_vector : { KEEP(*(.isr_vector)) } > FLASH
  .text :
  {
    *(.text*)
    *(.rodata*)
    . = ALIGN(4);
  } > FLASH

  .data :
  {
    . = ALIGN(4);
    _sdata = .;
    *(.data*)
    . = ALIGN(4);
    _edata = .;
  } > RAM AT > FLASH
  _sidata = LOADADDR(.data);

  .bss :
  {
    . = ALIGN(4);
    _sbss = .;
    *(.bss*)
    *(COMMON)
    . = ALIGN(4);
    _ebss = .;
  } > RAM
}
