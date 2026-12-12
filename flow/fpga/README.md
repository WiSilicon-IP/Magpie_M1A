# fpga — FPGA build of the Magpie M1A SoC

Vivado 2025.1 non-project flow for the full SoC (CPU + AXI/APB + 7 peripherals),
using the unchanged `soc/rtl/magpie_soc.f` and the unchanged `sw/` examples.

```bash
flow/fpga/build.sh -b pynq_z2 -d 20 all   # 50 MHz: firmware, implementation, one .bit per example
```

Bring-up guide (board wiring, LEDs, results, programming): `flow/fpga/docs/magpie_fpga_bringup.html`.

| Path | Purpose |
|---|---|
| `build.sh` | driver: `fw`, `bit`, `swap` (updatemem), `all` |
| `rtl/` | BRAM `soc_mem_t28`, self-test SPI/I2C slaves, board-independent core shell |
| `boards/pynq_z2/` | PYNQ-Z2 top, XDC, part settings |
| `scripts/` | Vivado build / file list / MMI / board run, firmware build |
| `sw/board_exit.c` | PASS/FAIL console line + LED for the examples |
| `pynq_z2/` | legacy M1 core-only demo from the original release (not used by this flow) |
