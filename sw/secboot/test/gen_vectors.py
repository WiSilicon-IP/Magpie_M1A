#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""ECDSA P-256 vectors for host_test: one line per case
   <expect 0|1> <hash> <qx> <qy> <r> <s>   (hex, 32 bytes each)
Good signatures (python signer, cross-checked with openssl when available)
and bad ones: flipped hash bit, r/s swapped, r = 0, s = n, key off-curve."""
import hashlib
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import ecdsa_p256 as ec  # noqa: E402


def openssl_check(d, msg, r, s):
    """Verify (r, s) with openssl; returns None when openssl is unusable."""
    try:
        with tempfile.TemporaryDirectory() as t:
            q = ec.mul(d)
            # SEC1 DER private key: 30 77 02 01 01 04 20 <d> a0 0a 06 08 <prime256v1> a1 44 03 42 00 04 <x><y>
            der = (bytes.fromhex("30770201010420") + ec.b32(d) +
                   bytes.fromhex("a00a06082a8648ce3d030107a14403420004") + ec.b32(q[0]) + ec.b32(q[1]))
            open(t + "/k.der", "wb").write(der)
            open(t + "/m", "wb").write(msg)

            def i2(v):
                b = v.to_bytes(33, "big").lstrip(b"\x00")
                if b[0] & 0x80:
                    b = b"\x00" + b
                return b"\x02" + bytes([len(b)]) + b
            body = i2(r) + i2(s)
            open(t + "/sig", "wb").write(b"\x30" + bytes([len(body)]) + body)
            subprocess.run(["openssl", "ec", "-inform", "DER", "-in", t + "/k.der", "-pubout",
                            "-out", t + "/pub.pem"], check=True, capture_output=True)
            p = subprocess.run(["openssl", "dgst", "-sha256", "-verify", t + "/pub.pem",
                                "-signature", t + "/sig", t + "/m"], capture_output=True)
            return p.returncode == 0
    except (OSError, subprocess.CalledProcessError):
        return None


def main(out, ngood=12):
    lines, ossl = [], 0
    for i in range(ngood):
        d, q = ec.keygen()
        msg = os.urandom(17 + 31 * i)
        h = hashlib.sha256(msg).digest()
        r, s = ec.sign_hash(d, h)
        assert ec.verify_hash(q, h, r, s)
        ok = openssl_check(d, msg, r, s)
        if ok is False:
            sys.exit("openssl rejects python signature %d" % i)
        ossl += ok is True
        good = [h, ec.b32(q[0]), ec.b32(q[1]), ec.b32(r), ec.b32(s)]
        lines.append((1, good))
        if i < 4:
            bad_h = bytes([h[0] ^ 1]) + h[1:]
            lines.append((0, [bad_h] + good[1:]))
            lines.append((0, good[:3] + [good[4], good[3]]))
            lines.append((0, good[:3] + [ec.b32(0), good[4]]))
            lines.append((0, good[:3] + [good[3], ec.b32(ec.N)]))
            lines.append((0, [h, good[1], ec.b32((q[1] + 1) % ec.P)] + good[3:]))
    with open(out, "w") as f:
        for exp, v in lines:
            f.write("%d %s\n" % (exp, " ".join(x.hex() for x in v)))
    print("vectors %d (good %d, openssl-checked %d)" % (len(lines), ngood, ossl))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "p256_vectors.txt")
