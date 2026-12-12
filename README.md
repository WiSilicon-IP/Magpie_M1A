# Magpie M1A RISC-V CPU

Magpie M1A is a single-issue, in-order **32-bit RISC-V core** for embedded systems.
It implements RV32IMC with Zba, Zbb, Zbs, Zicond, Zicsr and Zifencei. You can integrate
the core through its native instruction and data ports, use the AXI4-Lite wrapper,
or start with the [reference SoC](#system-integration).

[CPU pipeline](#cpu-pipeline) · [Performance](#performance) · [Memory map](#memory-map) ·
[Integration options](#top-level-modules) · [Getting started](#getting-started)

## CPU pipeline

![Three-stage M1A pipeline with a fetch queue, branch redirect, ALU forwarding and separate instruction and data ports](docs/images/blockdiagram.svg)

The [core](rtl/core.v) issues up to one instruction per cycle. Fetch runs ahead of
execution so the next instruction can already be in the queue when the execute stage is ready.

| Stage | What happens each cycle |
| --- | --- |
| **F · Fetch** | A [direct-mapped branch target buffer (BTB)](rtl/bp_fa.v) predicts branch targets and an [eight-entry return stack](rtl/ras.v) predicts returns. The [fetch queue](rtl/fetch.v) holds four 32-bit words by default. The aligner assembles instructions across word boundaries and the decoder expands compressed instructions. |
| **X · Execute** | The core reads operands, forwards available results, executes arithmetic and resolves branches. It redirects fetch on a misprediction, checks traps and issues load or store requests. |
| **W · Write back** | The core accepts memory responses and multiply results, updates the register file and reports the retired instruction for verification. |

For example, an `ADD` can forward its result to the next instruction. With single-cycle
memory, a consumer immediately following a load or multiply waits one cycle for its result.

## Performance

The v2.0 core measured **2.951 CoreMark/MHz** with `-O2` and **3.199** with the Ibex compiler flags.
The 500 MHz figure comes from SoC synthesis.

| Index | Magpie_M1A v2.0 | Conditions |
| --- | --- | --- |
| CoreMark/MHz | **2.951** (`-O2`) / **3.199** (Ibex flag set) | core with a 1-cycle synchronous memory model, CRC-validated |
| Frequency | **500 MHz** @ 28 nm | SoC with DCLS and fast path, DC synthesis WNS = 0 at 2.0 ns, LVT+SVT (LVT ≤ 10 %), SS 0.81 V −40 °C + 5 % derate <sup>1</sup> |
| CoreMark @ 500 MHz | ≈ **1,475** | 2.951 CoreMark/MHz × 500 MHz (derived) |
| Core area | ≈ **64.3 kGE** (`cpu_m1_top`), ≈ **112.9 kGE** (`cpu_m1_dcls_top`, LOCKSTEP=1) | DC synthesis, 28 nm SVT, SS 0.81 V 125 °C; NAND2 equivalent, no memories <sup>1</sup> |
| SoC area | ≈ 798 kGE incl. 144 KB memory macros (all features, 500 MHz) | same as Frequency <sup>1</sup> |
| Sign-off | Formality + SpyGlass + SymbiYosys: **PASS** | reports in [`docs/html/reports/`](docs/html/reports) <sup>2</sup> |

1. The figures are synthesis estimates. Post-route sign-off remains open for v2.0. Exact
   conditions are in the CPU and SoC datasheets, section 9.
2. Delivery sign-off for the v2.0 baseline covers Formality RTL→netlist equivalence, SpyGlass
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
| RV32A | optional | `RV32A=1` enables AMO and LR/SC |
| PMP | optional | `PMP_ENTRIES` = 0 / 4 / 8 regions |
| Privilege | M-mode | Machine mode with `WFI`, clock-gate output `core_wfi` and optional NMI |
| Debug | ✔ | RISC-V debug: JTAG DTM + Debug Module, 4 triggers |

## System integration

![M1A reference SoC with CPU instruction and data paths, JTAG system-bus access, AXI4 crossbar, memories, interrupt controllers, APB4 peripherals and optional lockstep and flash](docs/images/soc.svg)

The [reference SoC](soc/rtl/magpie_soc_top.v) connects three initiators to the AXI4 crossbar.
Two carry CPU instruction and data traffic. The third lets the JTAG Debug Module access
the system bus (SBA). The crossbar routes transactions to ROM, SRAM, CLINT, PLIC and
the APB4 bridge. Enabling execute-in-place adds a sixth target for QSPI flash.

| Option | Configuration | Effect |
| --- | --- | --- |
| Local memory fast path | `MEM_FASTPATH=1` | CPU accesses to local ROM and SRAM bypass the AXI bridge. Peripheral traffic still uses the crossbar. |
| Execute in place | `FLASH_XIP=1` | The CPU can fetch code from QSPI flash. Set `ICACHE_BYTES` to a supported nonzero size to cache flash instructions. |
| Dual-core lockstep | `LOCKSTEP=1` | A [shadow core](rtl/cpu_m1_lockstep.v) receives the same inputs two cycles later by default. The checker compares time-aligned outputs and signals mismatches. The shadow generates no independent bus traffic. |

### Memory map

| Region | Base address | Size |
| --- | --- | --- |
| Boot ROM | `0x0000_0000` | 16 KB |
| CLINT (timer / software IRQ) | `0x0200_0000` | 64 KB |
| PLIC (external IRQ, 15 sources) | `0x0C00_0000` | 64 MB |
| APB4 peripherals (UART, I2C, SPI, GPIO, Timer, WDT, CAN, SYSCTL and optional XIP registers) | `0x1000_0000` + n × 4 KB | 64 KB |
| RAM / SRAM | `0x2000_0000` | 128 KB |
| XIP QSPI flash (`FLASH_XIP=1`) | `0x3000_0000` | 16 MB |

PLIC sources: 1 UART, 2 I2C, 3 SPI, 4 GPIO, 5 Timer, 6 WDT, 7 CAN, 8 bus error (SYSCTL), 9 XIP, 10 safety.

## Top-level modules

| Module | Interface | Use when |
| --- | --- | --- |
| `cpu_m1_top` | Pipelined Harvard I/D, req / gnt with in-order responses | Tightly-coupled memory or a custom bus fabric |
| `cpu_m1_axil_top` | AXI4-Lite master (`M_AXI_I` / `M_AXI_D`) | Standard AXI SoC interconnect |
| `cpu_m1_dcls_top` | Native bus, dual-core lockstep | Safety applications (`LOCKSTEP=1`) |
| `magpie_soc_top` | Reference SoC (core + interconnect + memories + CLINT/PLIC + XIP + APB peripherals + debug) | Bring-up / evaluation |

When upgrading from v1.x, keep the module names, add the `dbus_gnt` pin and drop the `BTB_WAYS` /
`BTB_TAG_BITS` / `BTB_ALLOC_ON_TAKEN` / `FETCH_*` parameters (CPU datasheet section 3, errata).

## Documentation

Open the HTML documents locally in a browser.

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

From the repository root, check the CPU and SoC with Python 3 and Verilator.

```bash
python3 tools/check_verilator.py
```

For simulation, install Synopsys VCS, the RISC-V GCC toolchain and Spike.
Create `tech/process.cfg` from [the template](tech/process.cfg.example) and
set the paths for your installation before loading the environment.

```bash
source flow/lib/env.sh
bash dv/scripts/build_lockstep.sh "$PWD/build/lockstep"
python3.12 dv/scripts/run_lockstep.py "$PWD/build/lockstep"
bash soc/dv/run_soc_tests.sh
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
