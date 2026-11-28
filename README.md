# Magpie_M1A  RISC-V CPU
1. RV32IMC + Zba/Zbb/Zbs + Zicond, 4-stage
2. PLIC / CLINT / JTAG / AXI4 / RISC-V Debug Module / APB4 peripherals
3. 500 MHz target @ 28 nm SVT

Magpie_M1A is a small 32-bit RISC-V CPU core (**RV32IMC + Zba/Zbb/Zbs + Zicond**) written in
Verilog, with a reference SoC that adds an AXI4 interconnect, memories, interrupt controllers and
eight APB4 peripherals. The core targets embedded control and edge applications: a 4-stage in-order
pipeline, a native `valid/ready` bus with an AXI4-Lite wrapper, M-mode with optional PMP and A
extension, and RISC-V debug. It is verified against the Spike instruction-set simulator by
per-commit lockstep. This release is **v1.3b**.

<p align="center"><img src="docs/images/blockdiagram.svg" width="860"></p>

The pipeline fetches through a branch predictor, return-address stack and RV32C decompressor with
cross-boundary prefetch (**IF**); decodes and reads the 31×32 register file and CSRs (**ID**);
executes on the ALU, bit-manipulation unit, pipelined multiplier, iterative divider and load/store
unit with full forwarding and hazard interlocks (**EX**); and retires with an architectural commit
trace used for lockstep (**WB**).

## Supported Instruction Sets

| Extension | Status | Notes |
| --------- | ------ | ----- |
| RV32I | ✔ | Base integer instruction set |
| RV32M | ✔ | Pipelined multiply (latency 2 / throughput 1), iterative divide |
| RV32C | ✔ | Compressed instructions, cross-boundary prefetch |
| Zba / Zbb / Zbs | ✔ | Address generation, basic bit-manipulation, single-bit ops (`bmu`) |
| Zicond | ✔ | Conditional zero (`czero.eqz` / `czero.nez`) |
| Zicsr / Zifencei | ✔ | M-mode CSRs, `fence.i` |
| RV32A | optional | `RV32A=1`: AMO and LR/SC |
| PMP | optional | `PMP_ENTRIES` = 0 / 4 / 8 regions |
| Privilege | M-mode | Machine mode only; `WFI` with clock-gate output `core_wfi` |
| Debug | ✔ | RISC-V debug: JTAG DTM + Debug Module, 4 triggers |

## Configuration

| | Magpie_M1A v1.3b |
| --- | --- |
| Features | RV32IMC + Zba/Zbb/Zbs + Zicond, 4-stage, BP + RAS, pipelined mult (2/1) |
| Build options | `RV32A`, `PMP_ENTRIES` / `PMP_GRANULARITY`; SoC: `LOCKSTEP` (dual-core lockstep), `MEM_ECC` (SRAM SECDED) |
| Performance (CoreMark/MHz) | 3.23 <sup>1</sup> |
| Frequency | 500 MHz design target <sup>2</sup> |
| Area (kGE) | ≈ 81–86 <sup>2</sup> |
| Power | 1.74 mW @ 500 MHz <sup>3</sup> |
| Sign-off | Formality + SpyGlass + SymbiYosys: PASS <sup>4</sup> |

1. CoreMark compiled at `-O3` with Zb, cycles measured in simulation and CRC-validated (measured on the v1.0 core).
2. Synthesis **trial** (DC, 28 nm SVT library, slow corner 0.81 V / 125 °C): WNS = 0 at 2.0 ns; area 30.6–32.4 k µm² across the 2.0–1.3 ns clock sweep. kGE = NAND2-equivalent; excludes memory macros.
3. CPU core, typical corner 25 °C, vector-based (SAIF) power on the routed netlist of v1.3a.2. Physical sign-off is not part of v1.3b.
4. Delivery sign-off for this RTL: Formality RTL→netlist equivalence, SpyGlass lint + clock/reset, SymbiYosys property proofs. Reports in [`docs/reports/`](docs/reports).

## System integration

The core exposes a native `valid/ready` bus, or AXI4-Lite masters (`M_AXI_I` / `M_AXI_D`) via the
wrapper. The reference SoC (`soc/rtl/magpie_soc_top.v`) connects the CPU and the Debug Module's
system-bus access to a 3 × 5 AXI4 crossbar with boot ROM, SRAM, CLINT, PLIC and an AXI4 → APB4 bridge
for the peripherals.

<p align="center"><img src="docs/images/soc.svg" width="860"></p>

| Region | Base address | Size |
| --- | --- | --- |
| Boot ROM | `0x0000_0000` | 16 KB |
| CLINT (timer / software IRQ) | `0x0200_0000` | 64 KB |
| PLIC (external IRQ, 15 sources) | `0x0C00_0000` | 64 MB |
| APB4 peripherals (UART, I2C, SPI, GPIO, Timer, WDT, CAN, SYSCTL) | `0x1000_0000` + n × 4 KB | 32 KB |
| RAM / SRAM | `0x2000_0000` | 128 KB |

PLIC sources: 1 UART, 2 I2C, 3 SPI, 4 GPIO, 5 Timer, 6 WDT, 7 CAN, 8 bus error (SYSCTL).

## Top-level modules

| Module | Interface | Use when |
| --- | --- | --- |
| `cpu_m1_top` | Native `valid/ready` Harvard I/D | Tightly-coupled memory or a custom bus fabric |
| `cpu_m1_axil_top` | AXI4-Lite master (`M_AXI_I` / `M_AXI_D`) | Standard AXI SoC interconnect |
| `cpu_m1_dcls_top` | Native bus, dual-core lockstep | Safety applications (`LOCKSTEP=1`) |
| `magpie_soc_top` | Reference SoC (core + interconnect + memories + CLINT/PLIC + APB peripherals + debug) | Bring-up / evaluation |

Key `cpu_m1_top` ports: `clk`, `resetn`, `reset_pc`, `trap`, `core_wfi`,
`ibus_{req,addr,ready,rdata}`, `dbus_{req,addr,we,wstrb,wdata,ready,rdata}`, `mtip`, `msip`, `meip`,
and the Debug Module interface `dm_*`. The reset vector is the `reset_pc` input. Both busses are
single-outstanding and ready-gated: hold `*_req` until `*_ready`; read data returns on the cycle
after `*_ready`.

## Getting started

Set up the tool environment (from the repository root):

```bash
cp tools/env/process.cfg.example tools/env/process.cfg   # your process / library names
source tools/env/env.sh
```

Lint / elaborate the RTL with Verilator:

```bash
verilator --lint-only -Wno-fatal -f soc/rtl/magpie_soc.f --top-module magpie_soc_top
```

Run the regressions (Synopsys VCS, riscv64-unknown-elf-gcc and Spike):

```bash
make -C dv/regress all            # CPU: Spike lockstep, riscv-arch-test
bash soc/dv/run_soc_tests.sh      # SoC firmware tests
make -C examples                  # customer examples, PASS/FAIL per test
dv/pydv/run.sh                    # IP tests with cocotb + pyuvm (Icarus / Verilator)
```

## Verification

Correctness is established against the Spike ISS by per-commit lockstep, plus riscv-arch-test
(RV32IMC), riscv-dv random streams with asynchronous interrupts, directed tests and SoC firmware
tests. IP blocks have unit testbenches and a Python cocotb + pyuvm environment ([`dv/pydv`](dv/pydv)).
Formal property proofs live in [`formal/`](formal), lint / CDC setup in [`lint/`](lint). Results and
sign-off reports are in [`docs/reports/`](docs/reports).

## Directory structure

```
Magpie_M1A/
├── rtl/       CPU core RTL + filelist; rtl/soc: CLINT, Debug Module / DTM
├── soc/       Reference SoC: rtl (magpie_soc.f), firmware tests, testbench, lint
├── ip/        Reusable IP, one folder each (rtl, dv, docs, syn, lint, regs, sw)
│              bus/ axi_xbar, axi2apb · periph/ apb_uart, apb_i2c, apb_spi, apb_gpio,
│              apb_timer, apb_wdt, apb_can · sys/ soc_mem · common/ register generator
├── sw/        BSP, HAL drivers, examples, software manual
├── examples/  Customer example tests (one folder per feature)
├── dv/        Verification: testbenches, regressions, coverage; dv/pydv (cocotb + pyuvm)
├── formal/    Formal property verification — SymbiYosys
├── lint/      RTL lint / CDC — Synopsys SpyGlass
├── syn/       ASIC synthesis — Synopsys Design Compiler
├── fpga/      FPGA build — Xilinx Vivado, PYNQ-Z2
├── docs/      Datasheets, integration guide, errata, reports (HTML) + block diagrams
├── ipxact/    IP-XACT (IEEE 1685-2009)
├── config/    Single configuration file and generated headers / SDC / filelists
├── tools/     Environment (tools/env), generators, release checkers
└── ip.json    Machine-readable IP manifest
```

| Flow | Tools |
| --- | --- |
| Simulation | Synopsys VCS · Verilator · Icarus Verilog (pydv) |
| Lint / CDC | Synopsys SpyGlass · Verilator |
| Synthesis / equivalence | Synopsys Design Compiler · Formality |
| Formal | SymbiYosys |
| FPGA | Xilinx Vivado (PYNQ-Z2) |

## Documentation

All documents are self-contained HTML. Start at [`docs/index.html`](docs/index.html).

| Document | Contents |
| --- | --- |
| [`docs/datasheet/magpie_m1a_cpu_datasheet.html`](docs/datasheet/magpie_m1a_cpu_datasheet.html) | CPU datasheet |
| [`docs/datasheet/magpie_m1a_soc_datasheet.html`](docs/datasheet/magpie_m1a_soc_datasheet.html) | SoC datasheet |
| `ip/<group>/<ip>/docs/<ip>_datasheet.html` | Datasheet of every IP (listed in `docs/index.html`) |
| [`docs/integration/magpie_soc_integration_guide.html`](docs/integration/magpie_soc_integration_guide.html) | SoC integration guide |
| [`docs/release/versions_errata.html`](docs/release/versions_errata.html) | Versions and errata |
| [`sw/docs/magpie_sw_manual.html`](sw/docs/magpie_sw_manual.html) | Software manual (BSP / HAL) |
| [`ipxact/index.html`](ipxact/index.html) | IP-XACT descriptions |
| [`ip.json`](ip.json) | Machine-readable IP manifest |

## License

Copyright © WiSilicon. All rights reserved. Proprietary — see [`LICENSE`](LICENSE). Files derived
from open-source projects keep their original license and are listed in
[`THIRD_PARTY_NOTICES.html`](THIRD_PARTY_NOTICES.html).
