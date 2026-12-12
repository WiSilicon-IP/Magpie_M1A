#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Collect completed checks; interrupted solver steps do not count as checked."""
import collections, html, json, re
from pathlib import Path
P=Path(__file__).resolve().parent
ROOT=P.parents[3]
BASE=ROOT/'build/formal/fpv'
cells=json.loads((P/'cells.json').read_text())
groups=json.loads((P/'proof_groups.json').read_text())
passed={}
for group in groups:
    cfg=group.get('config','a0p0')
    prooflog=BASE/f"xcells_proof_{group['name']}/unr_{cfg}_prove.log"
    if prooflog.exists() and 'DONE (PASS' in prooflog.read_text(errors='replace'):
        for idx in group['indices']: passed[idx]=str(prooflog.relative_to(ROOT))
results=[]
for c in cells:
    r=dict(c); cfg=c['config']; found=None; bound=None; logpath=None
    runs=[(BASE/f'xcells{depth}_{cfg}', False) for depth in (24,30)]
    if c['idx'] in (72,89): runs.append((BASE/f"xcells_single{c['idx']}", True))
    if c['idx'] in (82,95): runs.append((BASE/'xcells_final', True))
    if (P/'retry_indices.json').exists() and c['idx'] in json.loads((P/'retry_indices.json').read_text()): runs.append((BASE/'xcells_retry', True))
    for run, focused in runs:
        job=f'unr_{cfg}_cover'; log=run/f'{job}.log'
        if not log.exists(): continue
        s=log.read_text(errors='replace'); steps=[int(x) for x in re.findall(r'Checking cover reachability in step (\d+)',s)]
        done=bool(re.search(r'DONE \((?:PASS|FAIL)',s))
        n=(max(steps) if done else max(steps)-1) if steps else None
        if n is not None and (bound is None or n>bound): bound=n; logpath=str(log.relative_to(ROOT))
        pending=[]; trace=None
        for line in s.splitlines():
            m=re.search(r'Reached cover statement in step (\d+) at .*?u_unr\.(X\d+_\w+)',line)
            if m: pending.append((m[2],int(m[1])))
            m=re.search(r'Writing trace to VCD file: (engine_0/trace\d+\.vcd)',line)
            if m:
                trace=run/job/m[1]
            if 'Writing trace to Verilog testbench:' in line:
                for label,step in pending:
                    if label==c['label'] and trace and trace.exists(): found=(step,str(trace.relative_to(ROOT)))
                pending=[]; trace=None
    proof=BASE/'xcells_proof_ecall_all/unr_a0p0_prove.log'
    proved = c['class']=='ecall_ebreak' and proof.exists() and 'DONE (PASS' in proof.read_text(errors='replace')
    if found:
        r.update(status='REACHABLE',step=found[0],trace=found[1],engine='smtbmc bitwuzla')
    elif proved:
        r.update(status='UNREACHABLE',engine='abc pdr',evidence=str(proof.relative_to(ROOT)),reason='ECALL/EBREAK encodings are decoded illegal (rtl/idu.v:405-411); core.v:1335 registers that flag and the observer class override assigns K_ILLEGAL before sampling or saving the window class.')
    elif c['idx'] in passed:
        reason = ('An independent PDR invariant proves armed AMO/LR/SC implies !ex_wb_valid_r; this WB event requires ex_wb_valid_r (rtl/core.v:1410, 1416, 1419, 1696, 1801). Invariant evidence: build/formal/fpv/xcells_proof_atomic_wb/unr_a1p0_prove.log.' if c['config']=='a1p0' and c['event'] in ('wb_irq','wb_data_trap','wb_sync_trap','wb_mret','wfi_enter','dbg_halt','dbg_step') else 'PDR proves the saved non-memory class cannot see a WB trap during the three-cycle window. Consistent RTL explanation: fetch-PMP faults suppress arming, data misalignment is memory-only, the observer overrides illegal classes, and redirect flush/refetch bubbles delay younger instructions (rtl/core.v:191, 413, 869, 1410, 1416); the precise causal invariant was not separately proven.' if c['event']=='win_trap' else 'PDR proves that a redirect saved as MRET cannot be followed by a WB IRQ in the three-cycle window; WB IRQ excludes MRET and the redirect flushes and delays refetch (rtl/core.v:191, 413, 1695, 1699). This is the inferred structural explanation.' if c['idx']==95 else 'PDR proves the combination unreachable in the pipeline state machine (rtl/core.v:1219, 1391, 1696); a more specific structural explanation has not been isolated.')
        r.update(status='UNREACHABLE',engine='abc pdr',evidence=passed[c['idx']],reason=reason)
    elif bound is not None and bound>=0:
        r.update(status='BOUNDED',depth=bound,reason='No cover through the last completed step; no unbounded proof has passed.',evidence=logpath)
    else:
        r.update(status='PENDING',reason='No completed cover step or unbounded proof.')
    results.append(r)
(P/'results.json').write_text(json.dumps(results,indent=2)+'\n')
counts=collections.Counter(r['status'] for r in results)
esc=html.escape
rows='\n'.join('<tr><td>{idx}</td><td>{cls}</td><td>{event}</td><td>{config}</td><td>{status}</td><td>{evidence}</td></tr>'.format(idx=r['idx'], cls=esc(r['class']),event=esc(r['event']),config=r['config'],status=r['status'],evidence=esc(('step '+str(r['step'])+'; '+r['trace']) if r['status']=='REACHABLE' else ('through step '+str(r['depth'])+'; '+r['reason']) if r['status']=='BOUNDED' else (r['reason']+'; '+r['evidence']) if r['status']=='UNREACHABLE' else r['reason'])) for r in results)
out='''<!doctype html>
<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
<html lang="en"><head><meta charset="utf-8"><title>Fault cross-cell formal results</title><style>body{font:15px sans-serif;max-width:1200px;margin:auto}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:.3em;text-align:left}</style></head><body>
<h1>Fault cross-cell formal results</h1><p>Counts: COUNTS. This report is generated from completed solver evidence; PENDING means work has not yet reached even a completed bounded check.</p>
<p>Input: <code>../fault/flow/sim/work/spec/all.json</code>, 241 required, 119 hit; 122 holes. <code>cells.json</code> records predicates and source lines. Configurations are per row; atomic PMP uses a1p8 so both features exist. Results apply only to the stated configuration and the free-input fv_core harness. A cover is a stimulus hint, not necessarily a realizable memory-system test. Step numbers are solver steps from reset; a reported bound is the last fully checked step, not the requested depth. A timeout or failed group proof is not an unreachability proof. For window events the observer stores the class at the preceding redirect and samples the event in the next 1–3 cycles.</p>
<p>The observer's armed predicate does not require a MEM redirect to win priority. For example X2 has MRET in WB and a taken mispredicted branch in MEM at step 6. An older WB redirect wins over the younger recovery in core.v:1749–1772; the simultaneous observer cell is expected and does not itself establish a bug. In that witness the input supplies 0x30200073 (MRET), then 0x105f8fe3 (branch); the older instruction reaches WB as the younger branch enters MEM. A memory stall holds the overlap for one cycle, then the WB redirect wins. The witness uses unconstrained instruction and memory-stall inputs; replay in a realistic memory model is needed.</p>
<p>Run cover with <code>UNR_PROPS=xcells/cover_a0p0.sv bash dv/formal/fpv/run_fpv.sh -r xcells24_a0p0 -m cover -d 24 -t 1200 unr_a0p0</code> (substitute the row configuration). The ECALL proof uses <code>assert_ecall_all.sv</code> and abc pdr; the runner removes the unrelated checks originating in core_props.sv via FPV_SCRIPT_EXTRA, leaving the generated assertions. No environmental assumptions are added. A positive control asserting the negation of reached X41 failed in bounded mode at step 9 with the same isolation script, as expected; the abc pdr attempt on that control timed out and is inconclusive. A separate abc pdr reset-release control failed as expected at step 2. The class-independent window/trap invariant timed out, so the window/trap proofs remain limited to their individual classes and their exact structural mechanism is not yet isolated. The merged simulation already hits window/trap for memory and illegal classes. Run logs and VCD paths are relative to the repository root.</p><table><thead><tr><th>Index</th><th>Class</th><th>Event</th><th>Configuration</th><th>Status</th><th>Evidence / reason</th></tr></thead><tbody>ROWS</tbody></table></body></html>
'''.replace('COUNTS',esc(', '.join(f'{k}: {counts.get(k,0)}' for k in ('REACHABLE','UNREACHABLE','BOUNDED','UNMAPPED','PENDING')))).replace('ROWS',rows)
(P/'README.html').write_text(out)
print(dict(counts))
