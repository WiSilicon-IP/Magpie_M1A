// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
/*
 * bsp_selftest -- regression checks for BSP helpers: BSP_WAIT evaluates a
 * side-effecting condition exactly until it is met (no extra evaluation
 * after the loop), honours its retry limit, and the retained mailbox was
 * zeroed after the power-on reset.
 */
#include "bsp.h"

static volatile uint32_t calls;
static int pop_third(void) { return ++calls == 3; }   /* true only on the 3rd call */

int main(void)
{
    /* met on the 3rd evaluation: result 1, exactly 3 calls */
    calls = 0;
    BSP_CHECK(BSP_WAIT(pop_third(), 10) == 1, 1);
    BSP_CHECK(calls == 3, 2);

    /* never met: n = 5 retries -> 6 evaluations, result 0 */
    calls = 100;
    BSP_CHECK(BSP_WAIT(pop_third(), 5) == 0, 3);
    BSP_CHECK(calls == 106, 4);

    /* met immediately: one evaluation, no retries */
    calls = 2;
    BSP_CHECK(BSP_WAIT(pop_third(), 0) == 1, 5);
    BSP_CHECK(calls == 3, 6);

    /* mailbox zeroed by crt0 after POR (signature word excluded: TB watches it) */
    BSP_CHECK(BSP_SIM_MARKER == 0, 7);

    bsp_printf("bsp_selftest ok\n");
    return 0;
}
