#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
source "$ROOT/flow/lib/env.sh"
OUT=${1:-"$ROOT/build/jobs/m2-irqstarve-10/standalone"}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
cd "$ROOT"
vcs -full64 -sverilog -timescale=1ns/1ps -f rtl/filelist.f dv/cpu/regress/irq_starve/tb.sv -top tb -Mdir="$OUT/csrc" -o "$OUT/simv" -l "$OUT/build.log" >"$OUT/build.stdout" 2>&1
printf 'loop,latency,irq_cycle,result,cycles\n' > "$OUT/results.csv"
for loop in {0..3}; do
 riscv64-unknown-elf-gcc -DLOOP=$loop -march=rv32im_zicsr -mabi=ilp32 -nostdlib -Wl,-Ttext=0 -Wl,--no-relax -o "$OUT/program.elf" dv/cpu/regress/irq_starve/program.S
 riscv64-unknown-elf-objcopy -O binary "$OUT/program.elf" "$OUT/program.bin"
 "$PYTHON" - "$OUT" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); b=(p/'program.bin').read_bytes().ljust(1024,b'\0'); (p/'program.hex').write_text(''.join(f'{int.from_bytes(b[i:i+4],"little"):08x}\n' for i in range(0,len(b),4)))
PY
 for latency in {0..4}; do
  for irq in {300..339}; do
   magpie_throttle; (cd "$OUT" && ./simv +vcs+lic+wait +latency=$latency +irq=$irq > run.log 2>&1)
   result=$(sed -n 's/^RESULT \([^ ]*\) cycles=\([^ ]*\).*/\1,\2/p' "$OUT/run.log" | tail -1)
   printf '%s,%s,%s,%s\n' "$loop" "$latency" "$irq" "${result:-ERROR,missing}" >> "$OUT/results.csv"
  done
 done
done
"$PYTHON" - "$OUT/results.csv" <<'PY'
import csv,sys
rows=list(csv.DictReader(open(sys.argv[1])))
for loop in range(4):
 for latency in range(5):
  r=[x for x in rows if int(x['loop'])==loop and int(x['latency'])==latency]; vals=[int(x['cycles']) for x in r if x['cycles'].isdigit()]
  print(f"loop={loop} latency={latency} pass={sum(x['result']=='PASS' for x in r)} slow={sum(x['result']=='SLOW' for x in r)} error={sum(x['result'] not in ('PASS','SLOW') for x in r)} range={min(vals,default='-')}..{max(vals,default='-')}")
sys.exit(any(x['result']!='PASS' for x in rows))
PY
