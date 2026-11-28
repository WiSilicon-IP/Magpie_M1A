# Magpie_M1A — RISC-V CPU IP and reference SoC

Magpie_M1A is a 32-bit RISC-V CPU core (**RV32IMC + Zba/Zbb/Zbs + Zicond**, M-mode, RISC-V debug)
and a reference SoC built around it: AXI4 interconnect, boot ROM / SRAM, CLINT, PLIC and eight APB4
peripherals (UART, I2C, SPI, GPIO, Timer, WDT, CAN 2.0A/B, SYSCTL). RTL is Verilog-2001, verified
against the Spike ISS by per-commit lockstep, riscv-arch-test, riscv-dv and formal property proofs.

**This release: v1.3b** (CPU v1.3b, SoC v1.3b). Delivery sign-off: Synopsys Formality (RTL→netlist
equivalence), SpyGlass (lint + clock/reset) and SymbiYosys property proofs — all PASS for this RTL.
Physical sign-off (DRC/LVS, post-route timing/power) is not part of this release.

All documentation is self-contained HTML. Start at **[`docs/index.html`](docs/index.html)**.

| Document | Path |
| --- | --- |
| CPU datasheet | [`docs/datasheet/magpie_m1a_cpu_datasheet.html`](docs/datasheet/magpie_m1a_cpu_datasheet.html) |
| SoC datasheet | [`docs/datasheet/magpie_m1a_soc_datasheet.html`](docs/datasheet/magpie_m1a_soc_datasheet.html) |
| SoC integration guide | [`docs/integration/magpie_soc_integration_guide.html`](docs/integration/magpie_soc_integration_guide.html) |
| IP datasheets | `ip/<group>/<ip>/docs/<ip>_datasheet.html` (listed in `docs/index.html`) |
| Versions and errata | [`docs/release/versions_errata.html`](docs/release/versions_errata.html), [`docs/errata/index.html`](docs/errata/index.html) |
| Software manual (BSP / HAL) | [`sw/docs/magpie_sw_manual.html`](sw/docs/magpie_sw_manual.html) |
| IP-XACT (IEEE 1685-2009) | [`ipxact/index.html`](ipxact/index.html) |

## Repository layout

```
rtl/        CPU core RTL (rtl/filelist.f); rtl/soc: CLINT, debug module/transport used by the SoC
soc/        reference SoC: rtl/ (magpie_soc.f), fw/ (firmware tests), dv/ (testbench), lint/
ip/         reusable IP, one folder each with rtl/ dv/ docs/ (and syn/ lint/ regs/ sw/ where used)
              bus/     axi_xbar, axi2apb
              periph/  apb_uart, apb_i2c, apb_spi, apb_gpio, apb_timer, apb_wdt, apb_can
              sys/     soc_mem (memory wrapper)       common/  regtool register generator
sw/         BSP, HAL drivers, examples, software manual
examples/   customer example tests: one folder per CPU feature / peripheral, `make` prints PASS/FAIL
dv/         CPU verification (testbenches, lockstep / arch-test / riscv-dv regressions, coverage)
              dv/pydv: Python cocotb + pyuvm verification kit for the IPs (open-source simulators)
formal/     property proofs (SymbiYosys)        lint/   SpyGlass setup and waivers
syn/        synthesis scripts                     fpga/   PYNQ-Z2 build, overlay and board scripts
docs/       datasheets, integration guide, ADRs, errata, verification and sign-off reports
ipxact/     IP-XACT component/design XML          config/ single configuration file and generated .vh/.h/SDC/filelists
tools/      environment (tools/env), generators and release checkers
```

## Getting started

Tools: Synopsys VCS (simulation), riscv64-unknown-elf-gcc and Spike; Verilator / Icarus for the
open-source flows. From the repository root:

```bash
cp tools/env/process.cfg.example tools/env/process.cfg   # fill in your process / library names
source tools/env/env.sh                                    # tool paths and settings
make -C dv/regress all                                     # CPU: Spike lockstep, riscv-arch-test
bash soc/dv/run_soc_tests.sh                               # SoC firmware tests
make -C examples                                           # customer examples (PASS/FAIL per test)
```

No foundry data or library names are included; process-specific names are supplied through
`tools/env/process.cfg`.

## License

Copyright © WiSilicon. All rights reserved. Proprietary — see [`LICENSE`](LICENSE). Files derived
from open-source projects keep their original license and are listed in
[`THIRD_PARTY_NOTICES.html`](THIRD_PARTY_NOTICES.html).
