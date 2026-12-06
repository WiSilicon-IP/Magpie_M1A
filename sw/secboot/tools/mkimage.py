#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Build and sign a Magpie secure-boot flash image (format v1, sw/secboot/image.h).

  mkimage.py keygen KEY                          raw 32-byte private key + prints OTP key hash
  mkimage.py sign KEY APP.bin OUT.bin [--version N] [--entry OFF]
  mkimage.py keyhash KEY                         SHA-256(qx||qy) for otp_rot_key_hash_i

APP.bin is linked for XIP 0x3000_0200 (right after the 512-byte header);
--entry is the entry offset inside APP.bin (default 0). The private key format
(raw big-endian scalar) is for development only; production signing belongs
in an HSM, which only has to produce (r, s) over the same SHA-256 digest.
"""
import argparse
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecdsa_p256 as ec  # noqa: E402

MAGIC, HDR_SIZE, SIGNED_HDR = 0x4253314D, 0x200, 0x100
SIG_ECDSA = 1


def load_key(path):
    d = int.from_bytes(open(path, "rb").read(), "big")
    if not 1 <= d < ec.N:
        sys.exit("bad key")
    return d, ec.mul(d)


def key_hash(q):
    return hashlib.sha256(ec.b32(q[0]) + ec.b32(q[1])).digest()


def build(d, q, app, version, entry, lms_pub=b"", lms_sig=b""):
    app += b"\x00" * (-len(app) % 4)
    lms_off = HDR_SIZE + len(app) if lms_sig else 0
    hdr = struct.pack("<IHHIIIIII", MAGIC, 1, HDR_SIZE, version, len(app), HDR_SIZE + entry,
                      SIG_ECDSA | (2 if lms_sig else 0), lms_off, len(lms_sig))
    hdr += ec.b32(q[0]) + ec.b32(q[1]) + lms_pub.ljust(64, b"\x00")
    hdr = hdr.ljust(SIGNED_HDR, b"\x00")
    digest = hashlib.sha256(hdr + app).digest()
    r, s = ec.sign_hash(d, digest)
    hdr = (hdr + ec.b32(r) + ec.b32(s)).ljust(HDR_SIZE, b"\x00")
    return hdr + app + lms_sig, digest


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen"); k.add_argument("key")
    h = sub.add_parser("keyhash"); h.add_argument("key")
    s = sub.add_parser("sign"); s.add_argument("key"); s.add_argument("app"); s.add_argument("out")
    s.add_argument("--version", type=int, default=0); s.add_argument("--entry", type=lambda x: int(x, 0), default=0)
    a = ap.parse_args()
    if a.cmd == "keygen":
        d, q = ec.keygen()
        fd = os.open(a.key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, ec.b32(d)); os.close(fd)
        print(key_hash(q).hex())
    elif a.cmd == "keyhash":
        print(key_hash(load_key(a.key)[1]).hex())
    else:
        d, q = load_key(a.key)
        img, dig = build(d, q, open(a.app, "rb").read(), a.version, a.entry)
        open(a.out, "wb").write(img)
        print("image %d bytes, digest %s, key hash %s" % (len(img), dig.hex(), key_hash(q).hex()))


if __name__ == "__main__":
    main()
