# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Secure-boot ROM and its host tests.
#   make rom        -> $(OUT)/secboot.elf/.bin/.hex (ROM_WORDS = 8192 hex, one 32-bit word per line)
#   make host-test  -> p256 vectors + full image flow on the host (software SHA)
CROSS  ?= /opt/riscv/bin/riscv64-unknown-elf-
PYTHON ?= /usr/bin/python3.12
OUT    ?= ../../flow/sim/work/secboot
ARCH   := -march=rv32imc_zicsr_zifencei_zba_zbb_zbs_zicond -mabi=ilp32
CFLAGS := $(ARCH) -Os -ffreestanding -fno-builtin -ffunction-sections -fdata-sections \
          -msmall-data-limit=8 -Wall -Wextra
ROMSRC := crt0.S main.c secboot_core.c sha256.c sha256_hw.c p256.c mem.c
HOSTSRC:= test/host_flow.c secboot_core.c sha256.c sha256_sw.c p256.c

.PHONY: rom host-test
rom: $(OUT)/secboot.hex
$(OUT)/secboot.elf: $(ROMSRC) secboot.ld *.h
	mkdir -p $(OUT)
	$(CROSS)gcc $(CFLAGS) -nostdlib -nostartfiles -Wl,-T,secboot.ld -Wl,--gc-sections -o $@ $(ROMSRC) -lgcc
	$(CROSS)size $@
$(OUT)/secboot.hex: $(OUT)/secboot.elf
	$(CROSS)objcopy -O binary $< $(OUT)/secboot.bin
	$(PYTHON) tools/bin2hex.py $(OUT)/secboot.bin $@ 8192

host-test:
	mkdir -p $(OUT)
	$(PYTHON) test/gen_vectors.py $(OUT)/p256_vectors.txt
	gcc -O2 -Wall -Wextra -o $(OUT)/host_test test/host_test.c p256.c
	$(OUT)/host_test $(OUT)/p256_vectors.txt
	gcc -O2 -Wall -Wextra -o $(OUT)/host_flow $(HOSTSRC)
	$(PYTHON) test/run_host_flow.py $(OUT)
