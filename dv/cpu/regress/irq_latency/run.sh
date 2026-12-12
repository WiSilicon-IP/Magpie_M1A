#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
source "$ROOT/flow/lib/env.sh"
OUT=${1:-"$ROOT/build/jobs/m2-timer-dbg-09/sweep"}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
cd "$ROOT"
riscv64-unknown-elf-gcc -march=rv32ic_zicsr -mabi=ilp32 -nostdlib -Wl,-Ttext=0 -Wl,--no-relax -o "$OUT/program.elf" dv/cpu/regress/irq_latency/program.S
riscv64-unknown-elf-objcopy -O binary "$OUT/program.elf" "$OUT/program.bin"
"$PYTHON" - "$OUT" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); b=(p/'program.bin').read_bytes().ljust(1024,b'\0')
(p/'program.hex').write_text(''.join(f'{int.from_bytes(b[i:i+4],"little"):08x}\n' for i in range(0,len(b),4)))
PY
vcs -full64 -sverilog -timescale=1ns/1ps -f rtl/filelist.f dv/cpu/regress/irq_latency/tb.sv -top tb -Mdir="$OUT/csrc" -o "$OUT/simv" -l "$OUT/build.log" >"$OUT/build.stdout" 2>&1
cd "$OUT"
: > results.csv
printf 'latency,irq_cycle,result,collisions,wrong_redirect\n' >> results.csv
for latency in {0..6}; do
  for irq in {80..119}; do
    magpie_throttle; ./simv +vcs+lic+wait +latency=$latency +irq=$irq > run.log 2>&1
    result=$(grep -E '^PASS |^FAIL ' run.log | tail -1)
    collisions=$(echo "$result" | sed -n 's/.*collisions=\([0-9]*\).*/\1/p')
    wrong=$(grep -c '^WRONG_REDIRECT' run.log || true)
    printf '%s,%s,%s,%s,%s\n' "$latency" "$irq" "${result%% *}" "${collisions:-0}" "$wrong" >> results.csv
  done
done
"$PYTHON" - <<'PY'
import csv,sys
r=list(csv.DictReader(open('results.csv')))
for l in range(7):
 rows=[x for x in r if int(x['latency'])==l]
 print('latency',l,'pass',sum(x['result']=='PASS' for x in rows),'fail',sum(x['result']!='PASS' for x in rows),'wrong_redirect',sum(int(x['wrong_redirect'])>0 for x in rows),'failed_irq_cycles',','.join(x['irq_cycle'] for x in rows if x['result']!='PASS'))
sys.exit(any(x['result'] != 'PASS' for x in r))
PY
