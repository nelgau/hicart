INCLUDE memory.ld

SECTIONS
{
    .text : {
        KEEP(*crt0.S.o(.init))
        KEEP(*(.init))
        *(.text .text.*)
        *(.rodata .rodata.* .srodata .srodata.*)
        . = ALIGN(4);
    } > ROM

    .data : {
        . = ALIGN(4);
        _data = . ;
        *(.data .data.*)
        __global_pointer$ = . + 0x800;
        *(.sdata .sdata.*)
        . = ALIGN(4);
        _edata = . ;
    } > RAM AT > ROM

    _data_load = LOADADDR(.data);

    /* Relocations. A fully linked bare-metal program has none left: ld
       resolves them all. Named here so ld doesn't warn about placing
       them itself (the input .rela.init that crt0's .init gives each
       object), and asserted empty so that one ever appearing is an
       error, not a silent surprise. The Linux kernel does the same. */
    .rela.dyn : { *(.rela.*) } > ROM
    ASSERT(SIZEOF(.rela.dyn) == 0, "link.ld: unexpected relocations in the firmware")

    .fill : {
        FILL(0x00);
        . = ORIGIN(ROM) + LENGTH(ROM) - 1;
        BYTE(0x00)
    } > ROM

    .bss (NOLOAD) : {
        . = ALIGN(4);
        _bss = . ;
        *(.sbss .sbss.*)
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = . ;
    } > RAM

    .stack (NOLOAD) : {
        . = ALIGN(4);
        . = . + STACK_SIZE;
        __stack_top = . ;
        . = ALIGN(4);
    } > RAM

    _end = . ;

    .riscv.attributes 0 : { *(.riscv.attributes) }
    /DISCARD/ : { *(.comment) *(.note.GNU-stack) }
}
