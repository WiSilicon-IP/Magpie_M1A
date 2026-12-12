#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -u
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
export PATH="${FPV_OSS:-$HOME/tools/oss/oss-cad-suite}/bin:$PATH"
source "$ROOT/flow/lib/throttle.sh"
cd "$ROOT"
OUT="$ROOT/build/formal/apb"
mkdir -p "$OUT"
ips=("$@")
if [ ${#ips[@]} -eq 0 ]; then ips=(uart gpio timer wdt spi i2c can); fi
if [ -z "${APB_GROUP:-}" ]; then
  APB_GROUP=main "$ROOT/dv/formal/fpv/apb/run_apb.sh" "${ips[@]}"
  APB_GROUP=irq "$ROOT/dv/formal/fpv/apb/run_apb.sh" "${ips[@]}"
  /usr/bin/python3 "$ROOT/dv/formal/fpv/apb/summarize.py"
  result=0
  for ip in "${ips[@]}"; do
    for group in main irq; do
      p=$(cut -d" " -f1 "$OUT/${ip}_${group}_prove/status" 2>/dev/null || true)
      b=$(cut -d" " -f1 "$OUT/${ip}_${group}_bmc/status" 2>/dev/null || true)
      b16=$(cut -d" " -f1 "$OUT/${ip}_${group}_bmc16/status" 2>/dev/null || true)
      if [ "$p" = PASS ]; then continue; fi
      if [ "$p" = FAIL ]; then result=1; continue; fi
      if [ "$b" = PASS ]; then continue; fi
      if [ "$b" = FAIL ]; then result=1; continue; fi
      if [ "$b16" != PASS ]; then result=1; fi
    done
  done
  exit "$result"
fi
group=$APB_GROUP
case "$group" in main) define="" ;; irq) define="-D APB_IRQ" ;; *) echo "Invalid APB_GROUP" >&2; exit 2 ;; esac
for ip in "${ips[@]}"; do
  case "$ip" in uart|gpio|timer|wdt|spi|i2c|can) ;; *) echo "Unknown IP: $ip" >&2; exit 2;; esac
  files=()
  while IFS= read -r f; do [ -n "$f" ] && files+=("$f"); done < "ip/periph/apb_$ip/rtl/apb_$ip.f"
  files+=("dv/formal/fpv/apb/fv_apb_$ip.sv")
  for mode in prove bmc bmc16; do
    depth=12; sby_mode=$mode
    [ "$mode" = bmc ] && depth=20
    if [ "$mode" = bmc16 ]; then depth=16; sby_mode=bmc; fi
    config="$OUT/${ip}_${group}_${mode}.sby"
    {
      printf '[options]\nmode %s\ndepth %s\n\n[engines]\nsmtbmc bitwuzla\n\n[script]\nplugin -i slang\nread_slang -D SYNTHESIS -D FORMAL %s --top fv_apb_%s' "$sby_mode" "$depth" "$define" "$ip"
      for f in "${files[@]}"; do printf ' %s' "$(basename "$f")"; done
      printf '\nprep -top fv_apb_%s\n\n[files]\n' "$ip"
      for f in "${files[@]}"; do printf '%s\n' "$ROOT/$f"; done
    } > "$config"
    magpie_throttle
    echo "Running $ip $mode"
    nice -n 10 timeout "${APB_TIMEOUT:-600}" sby -f -d "$OUT/${ip}_${group}_${mode}" "$config" > "$OUT/${ip}_${group}_${mode}.log" 2>&1 || true
    status=$(cut -d" " -f1 "$OUT/${ip}_${group}_${mode}/status" 2>/dev/null || true)
    [ "$status" = PASS ] && break
    [ "$status" = FAIL ] && break
  done
done

/usr/bin/python3 "$ROOT/dv/formal/fpv/apb/summarize.py"
