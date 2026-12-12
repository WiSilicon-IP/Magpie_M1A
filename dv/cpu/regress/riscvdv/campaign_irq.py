#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Stop-on-first-divergence interrupt campaign. Requires setup and simv_irq."""
import argparse
import concurrent.futures
import csv
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

import runner
from inject_irq import inject_irq
from inject_zb import inject_zb
from irq_comparator import InterruptTraceError, strip_interrupts, validate_resumed_traps
from spike_commit import _is_timing_csr_read


def run_seed(seed):
    work = runner.WORK / 'irq_runs' / f'seed_{seed}'
    # Optional replay of this work directory's already-generated raw input.
    # All adaptation, simulation and comparison are still performed anew.
    raw = work / 'riscv_dv_out/asm_test/m1_rv32imc_arith_0.S'
    cached = raw.read_bytes() if os.environ.get('RISCVDV_REUSE_GENERATED') == '1' and raw.is_file() else None
    generation_log = (work/'riscvdv_gen.log').read_bytes() if cached is not None and (work/'riscvdv_gen.log').is_file() else None
    if work.exists(): shutil.rmtree(work)
    work.mkdir(parents=True)
    row = {'seed': seed, 'dlat_mode': runner.dlat_mode_for_seed(seed), 'dlat': runner.latency_for_seed(seed), 'retired': 0, 'matched': 0, 'interrupts': {},
           'stall_cycles': 0, 'accepted_differences': {}, 'divergences': None,
           'generation': 'reused' if cached is not None else 'new'}
    try:
        if cached is None:
            src = runner.gen_core(seed, work, 4000)
        else:
            src = work / 'riscv_dv_out/asm_test/m1_rv32imc_arith_0.S'
            src.parent.mkdir(parents=True)
            src.write_bytes(cached)
            if generation_log is not None:
                (work/'riscvdv_gen.log').write_bytes(generation_log)
        runner.adapt_asm(src, work / 'firmware.S')
        inject_zb(work / 'firmware.S', rot0=seed % 100)
        inject_irq(work / 'firmware.S')
        runner.build_firmware(work)
        addr = runner.elf_symbol(work, 'tohost')
        cmd = [str(runner.WORK/'simv_irq'), '+vcs+lic+wait', f'+HEX={work}/firmware.hex',
               f'+TRACE={work}/dut_commit.trace', f'+TRAP_TRACE={work}/dut_trap.trace',
               f'+IRQ_TRACE={work}/dut_irq.trace', f'+STOP_ADDR={addr:08x}',
               '+MAX_CYCLES=2000000', f'+SEED={seed}',
               f'+DLAT_MIN={row["dlat"]}', f'+DLAT_MAX={row["dlat"]}', f'+DLAT_MODE={row["dlat_mode"]}']
        cmd += shlex.split(os.environ.get('RISCVDV_SIM_ARGS', '').replace('{seed}', str(seed)))
        runner.wait_for_load()
        with (work/'sim.log').open('w') as log:
            proc = subprocess.run(cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        log = (work/'sim.log').read_text(errors='replace')
        timed_out = 'FAIL: watchdog timeout' in log
        if (proc.returncode or 'PASS: riscv-dv DUT trace wrote' not in log) and not timed_out:
            raise RuntimeError('simulation failed or timed out; see sim.log')
        stats = re.search(r'IRQ_STATS stall_cycles=(\d+)', log)
        if not stats: raise RuntimeError('missing stall statistics')
        row['stall_cycles'] = int(stats.group(1))
        dut = runner.parse_dut_commits(work/'dut_commit.trace')
        end = runner.elf_symbol(work, 'write_tohost')
        for i, c in enumerate(dut):
            if c['pc'] == end:
                dut = dut[:i+1]
                break
        # The TB observes the tohost store in MEM, before the exit stub
        # necessarily retires; matching the full available prefix is valid.
        row['retired'] = len(dut)
        with (work/'dut_irq.trace').open() as f:
            events = [{k: int(v) if k == 'idx' else v if k == 'event' else int(v, 16)
                       for k, v in event.items()} for event in csv.DictReader(f)]
        events = [e for e in events if e['idx'] < len(dut)]
        if timed_out:
            # A skipped branch/loop update can prevent completion. Check the
            # earliest complete interrupt prefix before classifying a timeout;
            # never treat an unmatched timeout as a pass.
            entered = False
            end_idx = None
            for event in events:
                if event['event'] == 'enter' and event['mcause'] & 0x80000000:
                    entered = True
                elif entered and event['event'] == 'mret':
                    end_idx = event['idx'] + 2
                    break
            if end_idx is None or end_idx > len(dut):
                raise RuntimeError('watchdog before a complete interrupt prefix')
            dut = dut[:end_idx]
            events = [e for e in events if e['idx'] < end_idx]
        row['interrupts'] = {str(code): sum(e['event'] == 'enter' and e['mcause'] == 0x80000000 | code for e in events) for code in (3,7,11)}
        program, sync, _ = strip_interrupts(dut, events)
        runner.run_spike(work, 10_000_000)
        runner.check_text_stores(work)
        spike = runner.parse_spike_commits(work/'spike.log', limit=len(program), pc_base=0,
                                           stop_instrs=set(), normalize_wdata_base=False)
        runner.write_commit_csv(work/'spike_commit.trace', spike)
        exceptions = runner.spike_exceptions(work/'spike.log')
        validate_resumed_traps(events, exceptions, (work/'firmware.bin').read_bytes(), runner.SPIKE_PC_BASE)
        ok, message, matched, accepted = runner.compare_with_mtval_rule(
            program, spike, sync, exceptions)
        # The shared synchronous comparator deliberately ignores timing CSR
        # values. Interrupt handler retirements and random stalls change these;
        # count actual differing values in the verified prefix, not all reads.
        timing = sum(_is_timing_csr_read(d) and _is_timing_csr_read(s)
                     and d['wdata'] != s['wdata']
                     for d, s in zip(program[:matched], spike[:matched]))
        row.update(matched=matched, accepted_differences={'illegal_16_mtval': accepted,
                                                         'timing_csr_value': timing},
                   divergences=0 if ok else 1, status='PASS' if ok else 'DIVERGENCE', message=message)
        if timed_out and ok:
            row.update(divergences=None, status='ERROR', message='watchdog after matching first interrupt prefix')
    except InterruptTraceError as exc:
        row.update(divergences=1, status='DIVERGENCE', message=str(exc))
    except Exception as exc:
        row.update(status='ERROR', message=str(exc))
    (work/'result.json').write_text(json.dumps(row, indent=2)+'\n')
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--seeds', type=int, default=160)
    p.add_argument('--jobs', type=int, default=1)
    p.add_argument('--start-seed', type=int, default=2026090001)
    a = p.parse_args()
    if not 1 <= a.jobs <= 4: p.error('--jobs must be 1..4')
    # Run bounded batches; never submit another batch after a failure. Every
    # started seed is recorded, including those concurrent with a failure.
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for start in range(a.start_seed, a.start_seed + a.seeds, a.jobs):
            seeds = range(start, min(start + a.jobs, a.start_seed + a.seeds))
            batch = list(pool.map(run_seed, seeds))
            for row in batch:
                rows.append(row)
                print(json.dumps(row), flush=True)
            if any(row['status'] != 'PASS' for row in batch): break
            counts = [sum(r['interrupts'].get(str(c), 0) for r in rows) for c in (3,7,11)]
            if sum(r['matched'] for r in rows) >= 100000 and sum(counts) >= 2000 and all(counts): break
    out = runner.WORK/'irq_runs'/'summary.json'
    out.write_text(json.dumps({'seeds': rows}, indent=2)+'\n')
    counts = [sum(r['interrupts'].get(str(c), 0) for r in rows) for c in (3,7,11)]
    return 0 if rows and all(r['status']=='PASS' for r in rows) and sum(r['matched'] for r in rows)>=100000 and sum(counts)>=2000 and all(counts) else 1

if __name__ == '__main__':
    raise SystemExit(main())
