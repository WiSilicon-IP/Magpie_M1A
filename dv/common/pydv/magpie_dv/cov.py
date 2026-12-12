# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Lightweight functional coverage with merge-friendly JSON export.

Why not only cocotb-coverage: its decorator API makes run-time-built groups
(e.g. one bin per register of a spec) awkward and its XML merge does not keep
bin definitions for never-hit bins across tests.  This module keeps every bin
(hit or not) in the JSON so `dv/common/pydv/run.py` can merge any set of test results and
compute closure correctly.  cocotb-coverage stays installed for users who
prefer its API; its coverage_db can be dumped next to ours.

    cg = Covergroup("uart.cfg")
    cg.point("dbits", {"5": 0, "6": 1, "7": 2, "8": 3})
    cg.point("div",   {"min": 1, "small": (2, 15), "big": (16, 0xFFFF)})
    cg.point("par",   {"none": lambda s: not s["paren"],
                       "even": lambda s: s["paren"] and not s["parodd"],
                       "odd":  lambda s: s["paren"] and s["parodd"]})
    cg.cross("dbits_x_par", ["dbits", "par"])
    cg.sample(dbits=3, div=53, paren=1, parodd=0)

Bin spec forms: int (equal), (lo, hi) inclusive range, list/set (membership),
callable(sample_dict) -> bool (callable bins see the whole sample).
"""
import json
import os


def _match(spec, v, sample):
    if callable(spec):
        return bool(spec(sample))
    if v is None:
        return False
    if isinstance(spec, tuple):
        return spec[0] <= v <= spec[1]
    if isinstance(spec, (list, set, frozenset)):
        return v in spec
    return v == spec


class Coverpoint:
    def __init__(self, name, bins, at_least=1, illegal=None, key=None):
        self.name = name
        self.key = key or name          # sample dict key
        self.bins = dict(bins)
        self.illegal = dict(illegal or {})
        self.at_least = at_least
        self.hits = {b: 0 for b in self.bins}

    def which(self, sample):
        v = sample.get(self.key)
        return [b for b, s in self.bins.items() if _match(s, v, sample)]


class Cross:
    def __init__(self, name, points, ignore=None, at_least=1):
        self.name = name
        self.points = points
        self.ignore = ignore            # fn(tuple_of_bin_names) -> bool
        self.at_least = at_least
        self.hits = {}

    def all_bins(self, cg):
        combos = [()]
        for p in self.points:
            combos = [c + (b,) for c in combos for b in cg.points[p].bins]
        return [c for c in combos if not (self.ignore and self.ignore(c))]


class Covergroup:
    def __init__(self, name, desc=""):
        self.name = name
        self.desc = desc
        self.points = {}
        self.crosses = {}
        self.errors = []
        CoverageDB.inst().add(self)

    def point(self, name, bins, at_least=1, illegal=None, key=None):
        self.points[name] = Coverpoint(name, bins, at_least, illegal, key)
        return self

    def cross(self, name, points, ignore=None, at_least=1):
        x = Cross(name, points, ignore, at_least)
        for c in x.all_bins(self):
            x.hits[c] = 0
        self.crosses[name] = x
        return self

    def sample(self, **sample):
        got = {}
        for p in self.points.values():
            v = sample.get(p.key)
            for b, s in p.illegal.items():
                if _match(s, v, sample):
                    self.errors.append("%s.%s illegal bin %s (value %r)" % (self.name, p.name, b, v))
            if p.key not in sample and not any(callable(s) for s in p.bins.values()):
                continue
            hit = p.which(sample)
            for b in hit:
                p.hits[b] += 1
            got[p.name] = hit
        for x in self.crosses.values():
            if not all(p in got for p in x.points):
                continue
            combos = [()]
            for p in x.points:
                combos = [c + (b,) for c in combos for b in got[p]]
            for c in combos:
                if c in x.hits:
                    x.hits[c] += 1

    def to_dict(self):
        d = {"desc": self.desc, "points": {}, "crosses": {}}
        for p in self.points.values():
            d["points"][p.name] = {"at_least": p.at_least, "bins": dict(p.hits)}
        for x in self.crosses.values():
            d["crosses"][x.name] = {"at_least": x.at_least, "points": x.points,
                                    "bins": {"|".join(c): n for c, n in x.hits.items()}}
        return d


class CoverageDB:
    _inst = None

    def __init__(self):
        self.groups = {}

    @classmethod
    def inst(cls):
        if cls._inst is None:
            cls._inst = CoverageDB()
        return cls._inst

    @classmethod
    def clear(cls):
        cls._inst = CoverageDB()

    def add(self, cg):
        self.groups[cg.name] = cg

    def to_dict(self):
        return {n: g.to_dict() for n, g in self.groups.items()}

    def export(self, path, meta=None):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w") as f:
            json.dump({"meta": meta or {}, "groups": self.to_dict()}, f, indent=1)

    def errors(self):
        return [e for g in self.groups.values() for e in g.errors]


# ------------------------------------------------------------- merge / score --
def merge(dicts):
    """Merge exported 'groups' dicts (sum hits, union of bins)."""
    out = {}
    for d in dicts:
        for gn, g in d.items():
            og = out.setdefault(gn, {"desc": g.get("desc", ""), "points": {}, "crosses": {}})
            for kind in ("points", "crosses"):
                for pn, p in g[kind].items():
                    op = og[kind].setdefault(pn, {k: v for k, v in p.items() if k != "bins"})
                    ob = op.setdefault("bins", {})
                    for b, n in p["bins"].items():
                        ob[b] = ob.get(b, 0) + n
    return out


def score(groups):
    """-> {group: {"pct": float, "items": {name: (hit, total)}}}, overall pct"""
    res = {}
    th = tt = 0
    for gn, g in groups.items():
        items = {}
        gh = gt = 0
        for kind in ("points", "crosses"):
            for pn, p in g[kind].items():
                al = p.get("at_least", 1)
                h = sum(1 for n in p["bins"].values() if n >= al)
                t = len(p["bins"])
                items["%s%s" % ("x:" if kind == "crosses" else "", pn)] = (h, t)
                gh += h
                gt += t
        res[gn] = {"pct": 100.0 * gh / gt if gt else 100.0, "items": items, "hit": gh, "total": gt}
        th += gh
        tt += gt
    return res, (100.0 * th / tt if tt else 100.0)
