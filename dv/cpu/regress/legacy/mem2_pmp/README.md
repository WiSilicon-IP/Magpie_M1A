# mem2_pmp

Derived from pmp_directed and its eight-entry PMP testbench.
Checks PMP fetch, load, store and AMO faults and region priority.
Adds an AMO targeting a read-denied region and a fetch denied at its
first halfword. The trap handler checks cause, address and selected PC.
The firmware and testbench signal pass only after all checks succeed.
