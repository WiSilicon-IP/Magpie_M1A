# Control pipeline interrupt stress

Deterministic seeds 20–22 mix slow-window loads, dependent ALU operations,
branches, calls/returns, divide, CSR forwarding and stores in repeated loops.
The irq_sweep harness samples each of the three interrupt sources across each
block under two instruction/data wait-state configurations. Its no-interrupt
reference is checked against Spike; interrupted commits, bus writes, trap cause
and resume PC are checked against that reference. The test passes only if all
points pass. CTL2_ARGS can override the default sweep sampling and latencies.
