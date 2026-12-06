# Magpie_M1A — RISC-V CPU IP and reference SoC

Magpie_M1A is a 32-bit RISC-V CPU core (**RV32IMC + Zba/Zbb/Zbs + Zicond**, M-mode) with an optional
dual-core lockstep (DCLS) top, and a reference SoC built around it: an AXI4 interconnect, boot ROM / SRAM, CLINT, PLIC and eight APB4
peripherals (UART, I2C, SPI, GPIO, Timer, WDT, CAN 2.0A/B, SYSCTL), with JTAG debug. Everything is
written in Verilog-2001, verified against the Spike ISS by per-commit lockstep, and synthesised in a
28 nm flow (foundry and library are configured in `tech/*.cfg`).

**v2.0** replaces the 4-stage core with a 3-stage core (F / X / W). Public module names stay `cpu_m1_*`;
integrators add the `dbus_gnt` pin and drop the `BTB_WAYS` / `BTB_TAG_BITS` / `BTB_ALLOC_ON_TAKEN` /
`FETCH_*` parameters (see the CPU datasheet section 3 and the errata).

Full documentation is in HTML (self-contained, open in any browser):

| Document | Path |
| --- | --- |
| CPU datasheet | [`docs/html/datasheet/magpie_m1a_cpu_datasheet.html`](docs/html/datasheet/magpie_m1a_cpu_datasheet.html) |
| SoC datasheet | [`docs/html/datasheet/magpie_m1a_soc_datasheet.html`](docs/html/datasheet/magpie_m1a_soc_datasheet.html) |
| IP datasheets | `ip/<group>/<ip>/docs/<ip>_datasheet.html` |
| Software manual (BSP / HAL) | [`sw/docs/magpie_sw_manual.html`](sw/docs/magpie_sw_manual.html) |
| Architecture decisions | [`docs/html/adr/`](docs/html/adr) |
| Verification reports | [`docs/html/reports/`](docs/html/reports) |
| IP-XACT | [`ipxact/index.html`](ipxact/index.html) |

## CPU

| Item | Value |
| --- | --- |
| ISA | RV32I, M, C, Zba, Zbb, Zbs, Zicond, Zicsr, Zifencei; A and PMP (0/4/8 regions) as build options |
| Pipeline | 3-stage in-order (F / X / W), decoupled fetch queue, fully associative BTB + RAS, load-use 1 |
| Multiply / divide | MUL (throughput 1), iterative DIV |
| Privilege | M-mode; RISC-V debug (DM/DTM over JTAG), 4 triggers |
| Interfaces | native pipelined Harvard I/D, req / gnt with in-order responses (`cpu_m1_top`), AXI4-Lite masters (`cpu_m1_axil_top`), dual-core lockstep (`cpu_m1_dcls_top`) |
| Performance | CoreMark/MHz 2.951 (-O2) / 3.199 (Ibex flag set), core with a 1-cycle synchronous memory model |
| Version | v2.0 (`mimpid` 0x0002_0000) — see [`docs/html/errata/index.html`](docs/html/errata/index.html) |

Implementation figures are **synthesis estimates** (no post-route sign-off for v2.0); their exact
conditions are in the CPU datasheet section 9 and the SoC datasheet section 9.

## Reference SoC (`soc/rtl/magpie_soc_top.v`)

| Region | Base | Size |
| --- | --- | --- |
| Boot ROM | `0x0000_0000` | 16 KB |
| CLINT | `0x0200_0000` | 64 KB |
| PLIC (15 sources, level gateways) | `0x0C00_0000` | 64 MB |
| APB: UART / I2C / SPI / GPIO / Timer / WDT / CAN / SYSCTL | `0x1000_0000` + n × 4 KB | 32 KB |
| SRAM | `0x2000_0000` | 128 KB |

PLIC sources: 1 UART, 2 I2C, 3 SPI, 4 GPIO, 5 Timer, 6 WDT, 7 CAN, 8 bus error (SYSCTL).
`MEM_READ_LATENCY=1` selects the foundry SRAM/ROM macro wrappers (`ip/sys/soc_mem`).

## Getting started

Tools: Synopsys VCS (simulation), riscv64-unknown-elf-gcc and Spike (lockstep). From the
repository root:

```bash
source flow/lib/env.sh                 # tool paths, license queueing, load throttle
make -C dv/regress all                 # CPU: random + directed Spike lockstep, riscv-arch-test
bash soc/dv/run_soc_tests.sh           # SoC: 17 firmware tests (SOC_MEM=t28 for macro models)
bash sw/sim/run_examples.sh            # BSP/HAL examples on the SoC
```

## Repository layout

```
rtl/        CPU core RTL (+ rtl/soc: CLINT, DM/DTM used by the SoC)
ip/         bus (axi_xbar, axi2apb), periph (apb_*), sys (soc_mem), common (regtool)
soc/        reference SoC RTL, firmware tests, testbench
sw/         BSP, HAL drivers, examples, software manual
dv/         CPU testbenches, lockstep / arch-test / riscv-dv regressions, coverage
flow/lib/   shared environment scripts
docs/html/  datasheets, ADRs, reports (HTML)
ipxact/     IP-XACT descriptions
```

## License

Copyright © WiSilicon. All rights reserved. Proprietary — see [`LICENSE`](LICENSE). Files derived from
open-source projects keep their original license notice and name their source in the file header.
