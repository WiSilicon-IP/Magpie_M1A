# mem2_atomic

Directed RV32A memory-pipeline coverage derived from rv32a_directed.
Checks signed min/max operand ordering, LR/SC address mismatch and success,
and reservation invalidation by a same-address store and preservation across a
different-address store. Checks misaligned AMO trap
cause and address. Deterministic bus stalls exercise memory operations.
The firmware checks values and reports failure via the testbench mailbox.
Pass requires all checks and at least two injected stalls.
