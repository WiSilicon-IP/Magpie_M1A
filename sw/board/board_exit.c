// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
/*
 * board_exit.c -- FPGA board reporting for the unmodified sw/examples.
 *
 * Linked in by fpga/scripts/build_fw.sh with
 *   -Wl,--wrap=bsp_sim_pass -Wl,--wrap=bsp_sim_fail
 * so BSP_CHECK() failures and main()'s return reach these functions. They
 * print a result line on the console, light the board status LED through
 * GPIO 28 (PASS) / GPIO 29 (FAIL), then fall through to the original BSP
 * routine, which writes the simulation mailbox and parks the core.
 */
#include "bsp.h"
#include "hal_gpio.h"

#ifndef FW_NAME
#define FW_NAME "firmware"
#endif

#define BOARD_PASS_PIN (1u << 28)
#define BOARD_FAIL_PIN (1u << 29)

void __real_bsp_sim_pass(void) __attribute__((noreturn));
void __real_bsp_sim_fail(uint32_t code) __attribute__((noreturn));

static void board_led(uint32_t pin)
{
    gpio_clear(GPIO0, BOARD_PASS_PIN | BOARD_FAIL_PIN);
    gpio_set(GPIO0, pin);
    gpio_set_dir(GPIO0, BOARD_PASS_PIN | BOARD_FAIL_PIN, true);
}

void __wrap_bsp_sim_pass(void)
{
    bsp_printf("\n[" FW_NAME "] PASS\n");
    bsp_console_flush();
    board_led(BOARD_PASS_PIN);
    __real_bsp_sim_pass();
}

void __wrap_bsp_sim_fail(uint32_t code)
{
    bsp_printf("\n[" FW_NAME "] FAIL code %u\n", (unsigned)code);
    bsp_console_flush();
    board_led(BOARD_FAIL_PIN);
    __real_bsp_sim_fail(code);
}

/* Overrides the weak BSP version: its calls to bsp_sim_* are inside bsp.o and
 * so are not redirected by --wrap. */
void bsp_exit(int code)
{
    if (code == 0) __wrap_bsp_sim_pass();
    __wrap_bsp_sim_fail((uint32_t)code & 0xFFFFu);
}
