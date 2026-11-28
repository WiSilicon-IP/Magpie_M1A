# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Named in-order scoreboard.

A reference model calls sb.expect(stream, obj) with what the DUT should
produce; a protocol monitor calls sb.observe(stream, obj) with what it did
produce.  Objects are compared with == (or a per-stream compare function).
At the end, sb.final_check() flags leftovers in either direction.

Streams are independent (e.g. "uart.tx", "uart.rxdata", "irq").
"""


class Scoreboard:
    def __init__(self, name="sb", log=None):
        self.name = name
        self.log = log
        self.exp = {}
        self.obs = {}
        self.cmp = {}
        self.matches = {}
        self.errors = []

    def set_compare(self, stream, fn):
        """fn(expected, observed) -> True / False / str (mismatch reason)."""
        self.cmp[stream] = fn

    def _err(self, msg):
        self.errors.append(msg)
        if self.log:
            self.log.error("[%s] %s" % (self.name, msg))

    def _try(self, stream):
        e, o = self.exp.setdefault(stream, []), self.obs.setdefault(stream, [])
        while e and o:
            a, b = e.pop(0), o.pop(0)
            fn = self.cmp.get(stream)
            res = fn(a, b) if fn else (a == b)
            if res is True:
                self.matches[stream] = self.matches.get(stream, 0) + 1
            else:
                why = "" if res is False else " (%s)" % res
                self._err("%s mismatch: expected %r observed %r%s" % (stream, a, b, why))

    def expect(self, stream, obj):
        self.exp.setdefault(stream, []).append(obj)
        self._try(stream)

    def observe(self, stream, obj):
        self.obs.setdefault(stream, []).append(obj)
        self._try(stream)

    def pending(self, stream):
        return len(self.exp.get(stream, [])), len(self.obs.get(stream, []))

    def flush(self, stream):
        self.exp[stream] = []
        self.obs[stream] = []

    def final_check(self):
        for s in sorted(set(self.exp) | set(self.obs)):
            ne, no = self.pending(s)
            if ne:
                self._err("%s: %d expected item(s) never observed: %r" % (s, ne, self.exp[s][:4]))
            if no:
                self._err("%s: %d unexpected observed item(s): %r" % (s, no, self.obs[s][:4]))
        return not self.errors

    def summary(self):
        return {"matches": dict(self.matches), "errors": len(self.errors)}
