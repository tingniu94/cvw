.section .text
.global _start
_start:
  la s0, dirty_region
  li s1, 4096
  li s2, 0x5a17000000000000
  li s3, 2
1:
  mv t0, s0
  li t1, 4
2:
  ld t3, 0(t0)
  bnez t3, fail
  mv t3, t0
  li t4, 8
3:
  sd s2, 0(t3)
  addi s2, s2, 1
  addi t3, t3, 8
  addi t4, t4, -1
  bnez t4, 3b
  add t0, t0, s1
  addi t1, t1, -1
  bnez t1, 2b
  # Fifth same-set line forces a dirty victim. Check its initial value.
  ld t3, 0(t0)
  bnez t3, fail
  # Write back the remaining dirty lines so every target byte can be checked.
  mv t0, s0
  li t1, 4
4:
  cbo.clean (t0)
  add t0, t0, s1
  addi t1, t1, -1
  bnez t1, 4b
  addi s0, s0, 64
  addi s3, s3, -1
  bnez s3, 1b
  fence rw,rw
  li t0, 1
  j finish
fail:
  li t0, 3
finish:
  la t1, tohost
  sw t0, 0(t1)
5:
  j 5b

.section .data
.balign 64
.global tohost
tohost:
  .dword 0
.section .targets,"aw",@progbits
.global dirty_region
dirty_region:
  .zero 0x5000
