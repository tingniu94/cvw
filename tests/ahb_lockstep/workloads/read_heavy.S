// 32 cold 64-byte cache lines. Each first word is its one-based index.
.option norvc
.section .text
.globl _start
_start:
    la t0, targets
    li t1, 32
    li t2, 0
loop:
    ld t3, 0(t0)
    add t2, t2, t3
    addi t0, t0, 64
    addi t1, t1, -1
    bnez t1, loop
    li t0, 528
    bne t2, t0, fail
    li t2, 1
    j finish
fail:
    li t2, 3
finish:
    la t0, tohost
    sd t2, 0(t0)
1:  j 1b

.section .data
.globl tohost
tohost: .dword 0
.globl fromhost
fromhost: .dword 0

.section .targets,"a"
.balign 64
targets:
.set index, 1
.rept 32
    .dword index
    .zero 56
    .set index, index + 1
.endr
