#!/usr/bin/env python3
"""Check a Magpie_M1A HTML datasheet against docs/html/datasheet/datasheet_guide.html.

Usage: python3.12 tools/check_datasheet.py <datasheet.html> [...]
Exit 0 when every file passes.
"""
import re
import sys

SECTIONS = ["overview", "block-diagram", "interfaces", "parameters", "registers",
            "operation", "timing", "clock-reset-irq", "ppa", "verification",
            "limitations", "integration", "revision"]
FORBIDDEN = re.compile(r"Synopsys, Inc|SYNOPSYS, INC|ARM Limited|OnlyOne|GISChip|DesignWare|a9soc",
                       re.IGNORECASE)


FOUNDRY = re.compile(r"TSMC|tcbn28|tsn28|tphn28|TS1N28|TS3N28|temn28", re.IGNORECASE)


def check(path):
    text = open(path, encoding="utf-8").read()
    errs = []
    ids = re.findall(r'<section\s+id="([^"]+)"', text)
    if ids != SECTIONS:
        missing = [s for s in SECTIONS if s not in ids]
        errs.append(f"sections must be exactly {SECTIONS} in order; found {ids}; missing {missing}")
    if "{{" in text:
        n = text.count("{{")
        errs.append(f"{n} unreplaced '{{{{' placeholder(s)")
    for pat, what in [(r'<link[^>]+href="https?:', "external stylesheet"),
                      (r'<script[^>]+src=', "external script"),
                      (r'<img[^>]+src="https?:', "external image")]:
        if re.search(pat, text, re.IGNORECASE):
            errs.append(f"{what} not allowed (file must be self-contained)")
    if not re.search(r'<meta name="magpie:ip" content="[^"{]+"', text):
        errs.append('missing <meta name="magpie:ip">')
    m = FORBIDDEN.search(text)
    if m:
        errs.append(f"third-party name found: {m.group(0)!r}")
    f = FOUNDRY.search(text)
    if f:
        errs.append(f"foundry/library name found: {f.group(0)!r} (use generic wording; real names only in flow/asic/tech/*.cfg)")
    if 'id="ppa"' in text and not re.search(r"trial|sign-off|N/A", text.split('id="ppa"')[1][:4000]):
        errs.append("PPA section must state trial / sign-off (or N/A)")
    return errs


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    bad = 0
    for p in argv[1:]:
        errs = check(p)
        print(f"{'OK  ' if not errs else 'FAIL'} {p}")
        for e in errs:
            print(f"     - {e}")
        bad += bool(errs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
