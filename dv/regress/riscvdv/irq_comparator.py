#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Interrupt interval validation for the riscv-dv architectural trace.

Trap indices identify the next retirement index; mret itself is retired at the
mret index. The event trace must sample pending/enable state at trap entry.
"""
from collections import Counter


class InterruptTraceError(ValueError):
    pass


def validate_resumed_traps(events, exceptions, firmware=None, image_base=0):
    """Cross-check synchronous traps immediately following interrupt returns."""
    active = False
    synchronous_index = 0      # position of this synchronous trap among ALL synchronous traps
    resumed_at = None          # (Spike sees the same program, so the k-th DUT exception is Spike's k-th)
    for event in events:
        cause = int(event['mcause'])
        if event['event'] == 'enter' and cause & 0x80000000:
            active = True
        elif event['event'] == 'mret' and active:
            resumed_at = (int(event['idx']) + 1, int(event['mepc']))
            active = False
        elif event['event'] == 'enter':
            if resumed_at == (int(event['idx']), int(event['pc'])):
                if synchronous_index >= len(exceptions):
                    raise InterruptTraceError('missing Spike exception at interrupt resume')
                spike = exceptions[synchronous_index]
                same_instruction = int(event['instr']) == int(spike['instr'])
                # The DUT reports a compressed instruction expanded (or zero when it is
                # illegal); Spike reports the 16-bit encoding. Check Spike's encoding against
                # the actual image, rather than waiving the mismatch.
                encoding = int(spike['instr'])
                offset = int(event['pc']) - image_base
                if (not same_instruction and 0 < encoding <= 0xffff and encoding & 3 != 3
                        and firmware is not None and 0 <= offset <= len(firmware) - 2):
                    same_instruction = int.from_bytes(firmware[offset:offset + 2], 'little') == encoding
                if (int(event['pc']) != int(spike['pc']) or cause != int(spike['cause'])
                        or not same_instruction):
                    raise InterruptTraceError('Spike exception differs at interrupt resume')
            synchronous_index += 1
            resumed_at = None


def strip_interrupts(commits, events):
    """Return (program commits, synchronous events, interrupt counts).

    Never infer a resume address from the trace itself: the recorded entry mepc
    is the independent expectation. A missing or nested event is an error.
    """
    by_idx = {int(c['idx']): c for c in commits}
    if len(by_idx) != len(commits):
        raise InterruptTraceError('duplicate commit index')
    if [int(c['idx']) for c in commits] != list(range(len(commits))):
        raise InterruptTraceError('non-contiguous commit indices')
    previous = -1
    active = None
    removed = set()
    sync = []
    counts = Counter()
    for position, event in enumerate(events):
        idx = int(event['idx'])
        if idx < previous or idx > len(commits):
            raise InterruptTraceError('event index out of order or out of range')
        previous = idx
        kind = event['event']
        cause = int(event['mcause'])
        if kind == 'enter' and cause & 0x80000000:
            if active is not None:
                raise InterruptTraceError('nested interrupt')
            code = cause & 0x7fffffff
            if code not in (3, 7, 11):
                raise InterruptTraceError('unexpected interrupt cause')
            bit = 1 << code
            if not (int(event['mip']) & bit and int(event['mie']) & bit and int(event['mstatus']) & 8):
                raise InterruptTraceError('interrupt was not pending and enabled')
            active = (idx, int(event['mepc']), code)
        elif kind == 'mret' and active is not None:
            start, mepc, code = active
            if idx < start or idx not in by_idx or by_idx[idx]['instr'] != 0x30200073:
                raise InterruptTraceError('missing interrupt mret retirement')
            if int(event['mepc']) != mepc:
                raise InterruptTraceError('mret mepc differs from entry')
            if idx + 1 not in by_idx or int(by_idx[idx + 1]['pc']) != mepc:
                # The resumed instruction may trap before retiring. Require
                # the immediately following event to be a trap at the exact
                # resume address: a synchronous trap (its handler remains in
                # the program stream for normal comparison against Spike), or
                # an interrupt that was already pending and is enabled again by
                # this mret (legal: MIE is restored, so it may be taken before
                # the resume instruction; its own envelope is validated when the
                # event is processed). The 3-stage M1A v2.0 does the latter.
                following = events[position + 1] if position + 1 < len(events) else None
                if not (following is not None and following['event'] == 'enter'
                        and int(following['idx']) == idx + 1
                        and int(following['pc']) == mepc
                        and int(following['mepc']) == mepc):
                    raise InterruptTraceError('first retirement after mret does not resume at entry mepc')
            removed.update(range(start, idx + 1))
            counts[code] += 1
            active = None
        elif active is not None:
            raise InterruptTraceError('unexpected trap inside interrupt handler')
        else:
            sync.append(event)
    if active is not None:
        raise InterruptTraceError('interrupt handler did not return')
    return [c for c in commits if int(c['idx']) not in removed], sync, dict(counts)


def compare_interrupt_transparent(commits, spike, events, exceptions, firmware=None, image_base=0):
    """Validate interrupt envelopes then compare every remaining retirement."""
    from runner import compare_with_mtval_rule
    try:
        program, sync, counts = strip_interrupts(commits, events)
        validate_resumed_traps(events, exceptions, firmware, image_base)
    except InterruptTraceError as exc:
        return False, str(exc), 0, 0, {}
    ok, message, matched, accepted = compare_with_mtval_rule(program, spike, sync, exceptions)
    return ok, message, matched, accepted, counts
