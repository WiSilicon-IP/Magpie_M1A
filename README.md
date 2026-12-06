# Magpie_M1A  RISC-V CPU
1. RV32IMC + Zba/Zbb/Zbs + Zicond, 3-stage (F / X / W), optional dual-core lockstep (DCLS)
2. PLIC / CLINT / JTAG / AXI4 / RISC-V Debug Module / APB4 peripherals / XIP QSPI flash
3. CoreMark/MHz **2.95** · **500 MHz** @ 28 nm (LVT+SVT synthesis) · ≈ 64 kGE core

Magpie_M1A is a small 32-bit RISC-V CPU core (**RV32IMC + Zba/Zbb/Zbs + Zicond**) written in
Verilog, with a reference SoC that adds an AXI4 interconnect, memories, interrupt controllers, an XIP
QSPI flash controller and eight APB4 peripherals. The core targets embedded control and safety
applications: a 3-stage in-order pipeline, req / gnt buses with in-order responses and an AXI4-Lite
wrapper, M-mode with optional PMP and A extension, RISC-V debug, and an optional dual-core lockstep
top. It is verified against the Spike instruction-set simulator by per-instruction lockstep. This
release is **v2.0**: the 3-stage core replaces the 4-stage core of v1.x.

<p align="center"><img src="docs/images/blockdiagram.svg" width="860"></p>

The decoupled fetch stage (**F**) runs ahead of execution through a fetch queue, a fully associative
BTB and a return-address stack, and expands RV32C instructions; a correctly predicted taken branch
costs no bubble. The execute stage (**X**) decodes, reads the 31×32 register file with bypass,
executes on the ALU, bit-manipulation unit, multiplier and iterative divider, resolves branches with
an immediate fetch redirect, handles CSRs, traps and interrupts, and sends the load / store request.
The write-back stage (**W**) takes the memory response and the multiply result, writes the register
file and reports the commit used for lockstep (load-use penalty 1 cycle).

## Performance

| Index | Magpie_M1A v2.0 | Conditions |
| --- | --- | --- |
| CoreMark/MHz | **2.951** (`-O2`) / **3.199** (Ibex flag set) | core with a 1-cycle synchronous memory model, CRC-validated |
| Frequency | **500 MHz** @ 28 nm | SoC, all features (DCLS + fast path), DC synthesis WNS = 0 at 2.0 ns, LVT+SVT (LVT ≤ 10 %), SS 0.81 V −40 °C + 5 % derate <sup>1</sup> |
| CoreMark @ 500 MHz | ≈ **1,475** | 2.951 CoreMark/MHz × 500 MHz (derived) |
| Core area | ≈ **64.3 kGE** (`cpu_m1_top`), ≈ **112.9 kGE** (`cpu_m1_dcls_top`, LOCKSTEP=1) | DC synthesis, 28 nm SVT, SS 0.81 V 125 °C; NAND2 equivalent, no memories <sup>1</sup> |
| SoC area | ≈ 798 kGE incl. 144 KB memory macros (all features, 500 MHz) | same as Frequency <sup>1</sup> |
| Sign-off | Formality + SpyGlass + SymbiYosys: **PASS** | reports in [`docs/html/reports/`](docs/html/reports) <sup>2</sup> |

1. Synthesis estimates, not guaranteed: v2.0 has no post-route (APR / STA / power) sign-off. Exact
   conditions are in the CPU and SoC datasheets, section 9.
2. Delivery sign-off for the exact RTL of this release: Formality RTL→netlist equivalence, SpyGlass
   lint + clock/reset, SymbiYosys property proofs (core properties bounded, depth 20).

## Supported Instruction Sets

| Extension | Status | Notes |
| --------- | ------ | ----- |
| RV32I | ✔ | Base integer instruction set |
| RV32M | ✔ | Multiply (throughput 1), iterative divide |
| RV32C | ✔ | Compressed instructions, expanded in the fetch stage |
| Zba / Zbb / Zbs | ✔ | Address generation, basic bit-manipulation, single-bit ops (`bmu`) |
| Zicond | ✔ | Conditional zero (`czero.eqz` / `czero.nez`) |
| Zicsr / Zifencei | ✔ | M-mode CSRs, `fence.i` |
| RV32A | optional | `RV32A=1`: AMO and LR/SC |
| PMP | optional | `PMP_ENTRIES` = 0 / 4 / 8 regions |
| Privilege | M-mode | Machine mode only; `WFI` with clock-gate output `core_wfi`; optional NMI |
| Debug | ✔ | RISC-V debug: JTAG DTM + Debug Module, 4 triggers |

## System integration

The core exposes pipelined req / gnt buses with in-order responses, or AXI4-Lite masters
(`M_AXI_I` / `M_AXI_D`) through the wrapper. The reference SoC (`soc/rtl/magpie_soc_top.v`) connects
the CPU and the Debug Module's system-bus access to an AXI4 crossbar with boot ROM, SRAM, CLINT,
PLIC, an optional XIP QSPI flash controller with instruction cache, and an AXI4 → APB4 bridge for
the peripherals. An optional fast path lets the CPU reach ROM and SRAM directly.

<p align="center"><img src="docs/images/soc.svg" width="860"></p>

| Region | Base address | Size |
| --- | --- | --- |
| Boot ROM | `0x0000_0000` | 16 KB |
| CLINT (timer / software IRQ) | `0x0200_0000` | 64 KB |
| PLIC (external IRQ, 15 sources) | `0x0C00_0000` | 64 MB |
| APB4 peripherals (UART, I2C, SPI, GPIO, Timer, WDT, CAN, SYSCTL; XIP registers) | `0x1000_0000` + n × 4 KB | 64 KB |
| RAM / SRAM | `0x2000_0000` | 128 KB |
| XIP QSPI flash (`FLASH_XIP=1`) | `0x3000_0000` | 16 MB |

PLIC sources: 1 UART, 2 I2C, 3 SPI, 4 GPIO, 5 Timer, 6 WDT, 7 CAN, 8 bus error (SYSCTL), 9 XIP.

## Top-level modules

| Module | Interface | Use when |
| --- | --- | --- |
| `cpu_m1_top` | Pipelined Harvard I/D, req / gnt with in-order responses | Tightly-coupled memory or a custom bus fabric |
| `cpu_m1_axil_top` | AXI4-Lite master (`M_AXI_I` / `M_AXI_D`) | Standard AXI SoC interconnect |
| `cpu_m1_dcls_top` | Native bus, dual-core lockstep | Safety applications (`LOCKSTEP=1`) |
| `magpie_soc_top` | Reference SoC (core + interconnect + memories + CLINT/PLIC + XIP + APB peripherals + debug) | Bring-up / evaluation |

Upgrading from v1.x: module names are unchanged; add the `dbus_gnt` pin and drop the `BTB_WAYS` /
`BTB_TAG_BITS` / `BTB_ALLOC_ON_TAKEN` / `FETCH_*` parameters (CPU datasheet section 3, errata).

## Documentation

Full documentation is in HTML (self-contained, open in any browser):

| Document | Path |
| --- | --- |
| CPU datasheet | [`docs/html/datasheet/magpie_m1a_cpu_datasheet.html`](docs/html/datasheet/magpie_m1a_cpu_datasheet.html) |
| SoC datasheet | [`docs/html/datasheet/magpie_m1a_soc_datasheet.html`](docs/html/datasheet/magpie_m1a_soc_datasheet.html) |
| Versions and errata | [`docs/html/errata/index.html`](docs/html/errata/index.html) |
| IP datasheets | `ip/<group>/<ip>/docs/<ip>_datasheet.html` |
| Software manual (BSP / HAL) | [`sw/docs/magpie_sw_manual.html`](sw/docs/magpie_sw_manual.html) |
| Architecture decisions | [`docs/html/adr/`](docs/html/adr) |
| Verification and sign-off reports | [`docs/html/reports/`](docs/html/reports) |
| IP-XACT | [`ipxact/index.html`](ipxact/index.html) |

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
ip/         bus (axi_xbar, axi2apb), periph (apb_*, xip_qspi), sys (soc_mem), common (regtool)
soc/        reference SoC RTL, firmware tests, testbench
sw/         BSP, HAL drivers, examples, software manual
dv/         CPU testbenches, lockstep / arch-test / riscv-dv regressions
formal/     SymbiYosys property proofs
fpga/       PYNQ-Z2 FPGA flow (source only)
docs/html/  datasheets, ADRs, reports (HTML); docs/images: block diagrams
ipxact/     IP-XACT descriptions
```

## License

Copyright © WiSilicon. All rights reserved. Proprietary — see [`LICENSE`](LICENSE). Files derived from
open-source projects keep their original license notice and name their source in the file header.
