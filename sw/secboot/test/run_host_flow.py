#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Secure-boot image flow on the host (sb_verify + software SHA): good image,
tampering in every signed field class, key / rollback / format errors, the
unsigned area, and the DEV blank-key path.  HSR: HSR-XIP-05"""
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import ecdsa_p256 as ec  # noqa: E402
import mkimage  # noqa: E402

E = dict(OK=0, MAGIC=3, FORMAT=4, ROLLBACK=5, KEY=6, SIG=7, SIGTYPE=8)


def main(out):
    exe = os.path.join(out, "host_flow")
    d, q = ec.keygen()
    kh = mkimage.key_hash(q).hex()
    app = os.urandom(4096 + 52)
    good, _ = mkimage.build(d, q, app, version=5, entry=0x40)

    def run(img, rot=kh, minv=3, unsigned=0):
        p = os.path.join(out, "flow_img.bin")
        open(p, "wb").write(img)
        r = subprocess.run([exe, p, rot, str(minv), str(unsigned)], capture_output=True, text=True)
        return int(r.stdout.split()[0].split("=")[1])

    def patch(img, off, data):
        b = bytearray(img); b[off:off + len(data)] = data; return bytes(b)

    def flip(img, off):
        b = bytearray(img); b[off] ^= 1; return bytes(b)

    d2, q2 = ec.keygen()
    other, _ = mkimage.build(d2, q2, app, version=5, entry=0x40)
    cases = [
        ("good image", good, {}, "OK"),
        ("app byte flipped", flip(good, 0x200 + 1000), {}, "SIG"),
        ("last app byte flipped", flip(good, len(good) - 1), {}, "SIG"),
        ("version field changed", patch(good, 8, struct.pack("<I", 6)), {}, "SIG"),
        ("key replaced (other key, valid sig)", other, {}, "KEY"),
        ("signed reserved byte", flip(good, 0xA0), {}, "SIG"),
        ("r flipped", flip(good, 0x100), {}, "SIG"),
        ("s flipped", flip(good, 0x13F), {}, "SIG"),
        ("unsigned area changed", flip(good, 0x1F0), {}, "OK"),
        ("rollback (min 6)", good, {"minv": 6}, "ROLLBACK"),
        ("bad magic", flip(good, 0), {}, "MAGIC"),
        ("size not word multiple", patch(good, 12, struct.pack("<I", 4095)), {}, "FORMAT"),
        ("entry beyond image", patch(good, 16, struct.pack("<I", 0x200 + 8192)), {}, "FORMAT"),
        ("entry inside header", patch(good, 16, struct.pack("<I", 0x100)), {}, "FORMAT"),
        ("no ECDSA flag", patch(good, 20, struct.pack("<I", 0)), {}, "SIGTYPE"),
        ("DEV blank key, garbage signature", patch(good, 0x100, b"\x00" * 64), {"unsigned": 1}, "OK"),
        ("blank key hash, not DEV", good, {"rot": "00" * 32}, "KEY"),
    ]
    bad = 0
    for name, img, kw, exp in cases:
        got = run(img, **kw)
        ok = got == E[exp]
        bad += not ok
        if not ok:
            print("FAIL %-40s got %d expect %s" % (name, got, exp))
    print("%s secboot host_flow cases=%d fail=%d" % ("PASS" if not bad else "FAIL", len(cases), bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1])
