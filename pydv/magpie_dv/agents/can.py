# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""CAN frame construction and bit-level transmit and receive helpers.

Identifiers use the register convention: standard identifiers are in bits 28:18.
"""
from dataclasses import dataclass
from cocotb.triggers import FallingEdge


@dataclass(frozen=True)
class CanFrame:
    identifier: int
    extended: bool = False
    remote: bool = False
    dlc: int = 0
    data: bytes = b""

    def __post_init__(self):
        if not 0 <= self.identifier < (1 << 29):
            raise ValueError("identifier must fit 29 bits")
        if not self.extended and self.identifier & ((1 << 18) - 1):
            raise ValueError("standard identifier must occupy bits 28:18")
        if not 0 <= self.dlc <= 8:
            raise ValueError("DLC must be in 0..8")
        if not self.remote and len(self.data) < self.dlc:
            raise ValueError("data shorter than DLC")


def bits(value, width):
    return [(value >> shift) & 1 for shift in range(width - 1, -1, -1)]


def crc15(data):
    crc = 0
    for bit in data:
        feedback = ((crc >> 14) & 1) ^ bit
        crc = (crc << 1) & 0x7fff
        if feedback:
            crc ^= 0x4599
    return crc


def frame_bits(frame, crc_error=False):
    """Return (wire bits including IFS, ACK index, stuffed bit indices)."""
    raw = [0] + bits(frame.identifier >> 18, 11)
    if frame.extended:
        raw += [1, 1] + bits(frame.identifier & 0x3ffff, 18)
        raw += [int(frame.remote), 0, 0]
    else:
        raw += [int(frame.remote), 0, 0]
    raw += bits(frame.dlc, 4)
    if not frame.remote:
        for byte in frame.data[:frame.dlc]:
            raw += bits(byte, 8)
    raw += bits(crc15(raw) ^ int(crc_error), 15)
    wire, stuff = [], []
    last, run = None, 0
    for bit in raw:
        wire.append(bit)
        run = run + 1 if bit == last else 1
        last = bit
        if run == 5:
            last ^= 1
            stuff.append(len(wire))
            wire.append(last)
            run = 1
    wire.append(1)  # CRC delimiter
    ack = len(wire)
    wire += [1, 1] + [1] * 7 + [1] * 3
    return wire, ack, stuff


def bit_cycles(btr):
    """Nominal bit time in pclk periods, derived from the BTR fields."""
    return ((btr & 0x3ff) + 1) * (1 + ((btr >> 16) & 15) + 1 + ((btr >> 20) & 7) + 1)


class CanNode:
    def __init__(self, dut, clk, btr):
        self.dut, self.clk = dut, clk
        self.cycles_per_bit = bit_cycles(btr)

    async def send(self, frame, injection=None, arbitration=False):
        """Send a frame, releasing the bus if arbitration is lost."""
        wire, ack, stuff = frame_bits(frame, crc_error=injection == "crc")
        if injection == "stuff":
            wire[stuff[0]] ^= 1
        elif injection == "form":
            wire[ack - 1] = 0
        elif isinstance(injection, int):
            wire[injection] ^= 1
        acked = False
        arbitration_end = arbitration_wire_end(frame, wire)
        for index, bit in enumerate(wire):
            await FallingEdge(self.clk)
            self.dut.bfm_tx.value = bit
            for cycle in range(self.cycles_per_bit - 1):
                await FallingEdge(self.clk)
                if cycle == self.cycles_per_bit // 2:
                    bus = int(self.dut.can_bus.value)
                    if arbitration and index <= arbitration_end and bit == 1 and bus == 0:
                        self.dut.bfm_tx.value = 1
                        return False, True
                    if index == ack:
                        acked = bus == 0
        await FallingEdge(self.clk)
        self.dut.bfm_tx.value = 1
        return (acked, False) if arbitration else acked


def _number(seq):
    v = 0
    for bit in seq:
        v = (v << 1) | bit
    return v


def decode_raw(raw):
    """Decode an unstuffed SOF through CRC sequence, validating CRC and form."""
    if len(raw) < 34 or raw[0] != 0:
        raise ValueError('short frame or invalid SOF')
    extended = bool(raw[13])
    if extended:
        if raw[12] != 1 or raw[33:35] != [0, 0]:
            raise ValueError('extended control form')
        identifier = (_number(raw[1:12]) << 18) | _number(raw[14:32])
        remote, dlc, start = bool(raw[32]), _number(raw[35:39]), 39
    else:
        if raw[14] != 0:
            raise ValueError('standard reserved bit')
        identifier = _number(raw[1:12]) << 18
        remote, dlc, start = bool(raw[12]), _number(raw[15:19]), 19
    if dlc > 8:
        raise ValueError('unsupported DLC')
    end = start + (0 if remote else 8 * dlc)
    if len(raw) != end + 15 or crc15(raw[:end]) != _number(raw[end:]):
        raise ValueError('CRC mismatch or truncated frame')
    data = bytes(_number(raw[i:i + 8]) for i in range(start, end, 8))
    return CanFrame(identifier, extended, remote, dlc, data)


class CanReceiveError(ValueError):
    pass


async def _edges(clk, count):
    for _ in range(count):
        await FallingEdge(clk)


async def _receive(self, acknowledge=True, timeout_bits=2000):
    """Receive one DUT frame and ACK it; sample in the middle of each bit.

    Raises CanReceiveError on malformed frames. The caller must start this
    coroutine before requesting transmission and leave bfm_tx recessive.
    """
    for _ in range(timeout_bits * self.cycles_per_bit):
        await FallingEdge(self.clk)
        if int(self.dut.can_bus.value) == 0:
            break
    else:
        raise CanReceiveError('timeout waiting for SOF')
    half = self.cycles_per_bit // 2
    await _edges(self.clk, half)
    raw, last, run, need_stuff = [], None, 0, False
    target = None
    while True:
        bit = int(self.dut.can_bus.value)
        if need_stuff:
            if bit == last:
                raise CanReceiveError('stuff error')
            last, run, need_stuff = bit, 1, False
        else:
            raw.append(bit)
            run = run + 1 if bit == last else 1
            last = bit
            need_stuff = run == 5
            if len(raw) >= 19:
                ext = raw[13]
                if len(raw) >= (39 if ext else 19):
                    dlc = _number(raw[35:39] if ext else raw[15:19])
                    remote = raw[32] if ext else raw[12]
                    target = (39 if ext else 19) + (0 if remote else 8 * min(dlc, 8)) + 15
            if target is not None and len(raw) == target and not need_stuff:
                break
        if target is not None and len(raw) == target and not need_stuff:
            break
        await _edges(self.clk, self.cycles_per_bit)
    try:
        frame = decode_raw(raw)
    except ValueError as exc:
        raise CanReceiveError(str(exc)) from exc
    await _edges(self.clk, self.cycles_per_bit)  # CRC delimiter centre
    if int(self.dut.can_bus.value) != 1:
        raise CanReceiveError('CRC delimiter form error')
    await _edges(self.clk, self.cycles_per_bit - half)
    if acknowledge:
        self.dut.bfm_tx.value = 0
    await _edges(self.clk, self.cycles_per_bit)
    self.dut.bfm_tx.value = 1
    if not acknowledge:
        # A missing ACK makes the transmitter send an error flag in EOF.
        return frame
    for _ in range(8):  # ACK delimiter and seven EOF bits
        await _edges(self.clk, half if _ == 0 else self.cycles_per_bit)
        if int(self.dut.can_bus.value) != 1:
            raise CanReceiveError("ACK delimiter or EOF form error")
    await _edges(self.clk, self.cycles_per_bit * 3)
    return frame


CanNode.receive = _receive


def arbitration_wire_end(frame, wire):
    """Last stuffed-wire position in the arbitration field."""
    raw_count = 0
    run = 0
    last = None
    need_stuff = False
    target = 33 if frame.extended else 13
    for index, bit in enumerate(wire):
        if need_stuff:
            need_stuff = False
            last, run = bit, 1
            continue
        raw_count += 1
        run = run + 1 if bit == last else 1
        last = bit
        if raw_count == target:
            return index
        need_stuff = run == 5
    raise ValueError('truncated arbitration field')
