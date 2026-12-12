# Magpie M1A RISC-V CPU

Magpie M1A is a single-issue, in-order **32-bit RISC-V core** for embedded systems.
It implements RV32IMC with Zba, Zbb, Zbs, Zicond, Zicsr and Zifencei. You can integrate
the core through its native instruction and data ports, use the AXI4-Lite wrapper,
or start with the [reference SoC](#architecture).

> **P1 development snapshot.** This revision includes the load bypass and arithmetic
> changes. Formality, SpyGlass and SymbiYosys release sign-off are pending for this RTL.
> Earlier sign-off reports apply to the v2.0 baseline.

[CPU pipeline](#cpu-pipeline) · [Performance](#performance) · [Memory map](#memory-map) ·
[Integration options](#top-level-modules) · [Getting started](#getting-started)

## Architecture

**Reference SoC** — The CPU and the JTAG Debug Module share an AXI4 crossbar.
The optional shadow core checks the main core without adding a second stream of bus requests.

![M1A reference SoC with CPU instruction and data paths, JTAG system-bus access, AXI4 crossbar, memories, interrupt controllers, APB4 peripherals and optional lockstep and flash](docs/images/soc.svg)

The [reference SoC](soc/rtl/magpie_soc_top.v) connects three initiators to the AXI4 crossbar.
Two carry CPU instruction and data traffic. The third lets the JTAG Debug Module access
the system bus (SBA). The crossbar routes transactions to ROM, SRAM, CLINT, PLIC and
the APB4 bridge. Enabling execute-in-place adds a sixth target for QSPI flash.

**Memory paths** — With `MEM_FASTPATH=1`, local ROM and SRAM requests bypass the
AXI bridge. Peripheral transactions still use the crossbar.

![CPU memory routing through the optional local path or the AXI4 crossbar](docs/images/memory.svg)

## CPU pipeline

**Three stages** — Fetch, execute and write back overlap. The execution stage resolves
branches and can forward an arithmetic result to the next instruction.

![Three-stage M1A pipeline with a fetch queue, branch redirect and ALU forwarding](docs/images/blockdiagram.svg)

The [core](rtl/core.v) issues up to one instruction per cycle. Fetch runs ahead of
execution so the next instruction can already be in the queue when the execute stage is ready.

| Stage | What happens each cycle |
| --- | --- |
| **F · Fetch** | A [direct-mapped branch target buffer (BTB)](rtl/bp_fa.v) predicts branch targets and an [eight-entry return stack](rtl/ras.v) predicts returns. The [fetch queue](rtl/fetch.v) holds four 32-bit words by default. The aligner assembles instructions across word boundaries and the decoder expands compressed instructions. |
| **X · Execute** | The core reads operands, forwards available results, executes arithmetic and resolves branches. It redirects fetch on a misprediction, checks traps and issues load or store requests. |
| **W · Write back** | The core accepts memory responses and multiply results, updates the register file and reports the retired instruction for verification. |

A returning load can feed a following `BEQ`, `BNE` or store data operand directly.
Other immediate load dependencies and uses of a multiply result incur a one-cycle stall with single-cycle memory.

## Performance

### Configuration

The columns compare two memory paths. The rows show two ways to compile
the same CoreMark program. Both configurations use the same single-issue
M1A P1 core. The local fast path lets the CPU reach ROM and SRAM directly.
Peripheral accesses use AXI4 in both configurations.

| M1A SoC configuration | AXI4 bridge | Local fast path |
| --- | --- | --- |
| CPU access to ROM and SRAM | Through the AXI4 crossbar | Direct to local memory |
| RTL setting | `MEM_FASTPATH=0` (default) | `MEM_FASTPATH=1` |
| Balanced build · CoreMark/MHz | **0.844** | 3.078 |
| Speed-tuned build · CoreMark/MHz | 0.795 | **3.355** |
| Verification | CRC and lockstep passed | CRC and lockstep passed |

**Balanced** is a good starting point for the default 16 KiB boot ROM. Its CoreMark
image uses 12,788 bytes and was faster on the AXI4 bridge. **Speed-tuned** uses
33,740 bytes and delivered the highest throughput on the local fast path.
It needs a larger ROM.

CoreMark/MHz estimates how much benchmark work the CPU completes at a given
clock rate. Higher is better. The simulations ran four iterations each, below
CoreMark's ten-second minimum for an official score.

<details>
<summary>Compiler settings, test conditions and cycle counts</summary>

Both builds used GCC 13.2 targeting RV32IMC on Magpie M1A.

- **Balanced** uses `-O2`, a general-purpose optimization level that balances
  execution speed and code size.
- **Speed-tuned** uses the compiler options from the Ibex CoreMark benchmark.
  GCC expands loops and inlines functions to reduce execution overhead at the
  cost of a larger program. All measurements here are for M1A.

```text
-mtune=sifive-3-series -O3 -falign-functions=16 -funroll-all-loops
-finline-functions -falign-jumps=4 -mstrict-align
```

The SoC simulations used one-cycle synchronous memories, a 64 KiB ROM,
128 KiB SRAM and dual-core lockstep. Each run returned CRC `0x9f95`.
The estimate is 4,000,000 divided by the measured cycle count.

| Timed cycles | Balanced | Speed-tuned |
| --- | ---: | ---: |
| P1 · AXI4 bridge | 4,739,945 | 5,034,047 |
| P1 · Local fast path | 1,299,499 | 1,192,339 |

In a separate core-level comparison with the same one-cycle memory model,
P1 improved throughput over v2.0 by **4.32%** for Balanced and **4.87%**
for Speed-tuned. The v2.0 runs took 1,355,638 and 1,250,418 cycles respectively.

</details>

### Core area and timing

At the same 28 nm SVT synthesis corner, estimated core area fell from 62.2 to
61.2 thousand gate equivalents (kGE). The P1 core still misses the 2 ns target by
0.269 ns on the worst I/O path. The 500 MHz SoC estimate in the v2.0 reports
applies to a different build.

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

## Memory and integration options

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
| IP-XACT | [`release/ipxact/index.html`](release/ipxact/index.html) |

## Getting started

With FuseSoC, PyYAML and Verilator on your path, run from the project root.

```bash
fusesoc --cores-root . run --target=lint wisilicon:m1a:top
fusesoc --cores-root . run --target=lint_fast wisilicon:m1a:soc
python3 tools/check_fusesoc.py
```

The checker compares six FuseSoC targets against the source lists used by
the existing flows. See [CPU](rtl/m1a_core.core), [wrappers](rtl/m1a_top.core),
[platform](ip/magpie_platform.core) and [SoC](magpie_m1a_soc.core) for the manifests.

For RTL simulation, install VCS, RISC-V GCC, Spike and Python 3.12.
Set `ARCH_TEST` to a riscv-arch-test checkout at revision
`a3b7f0c2cf89652b8a0cba3146890c512ff8ba44` for the architecture regression.
For technology-specific runs, create `flow/asic/tech/process.cfg` from
[the template](flow/asic/tech/process.cfg.example) and fill in your site values.

```bash
source flow/lib/env.sh
make -C dv/cpu/regress all
bash dv/soc/run_soc_tests.sh
bash sw/sim/run_examples.sh
```

## Repository layout

```text
rtl/       CPU, DCLS and bus adapters
ip/        Shared IP, buses, peripherals and memory
soc/       Reference SoC RTL, configuration and legacy wrappers
dv/        CPU and SoC verification, shared drivers, formal and performance
sw/        BSP, HAL, examples, board support and verification firmware
flow/      ASIC, FPGA, lint and tool environment
tools/     Generation, checks and packaging
docs/      Architecture diagrams, datasheets, errata and reports
release/   IP-XACT component and design descriptions
```

## License

Copyright © WiSilicon. All rights reserved. Proprietary — see [`LICENSE`](LICENSE). Files derived from
open-source projects keep their original license notice and name their source in the file header.
