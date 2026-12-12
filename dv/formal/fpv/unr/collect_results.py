#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Collect completed cover steps and existing traces; do not infer a proof."""
import json, re
from pathlib import Path
P=Path(__file__).resolve().parent
ROOT=P.parents[3]
BASE=ROOT/'build/formal/fpv/v12'
holes=json.loads((P/'holes.json').read_text())
runs={}
for job in ('unr_a0p0_cover','unr_a1p0_cover','unr_a1p8_cover','unr_a0p0_remaining','unr_a1p0_remaining','unr_a1p8_remaining'):
    config=job.rsplit('_',1)[0]
    log=BASE/(job+'.log')
    if not log.exists(): continue
    text=log.read_text(errors='replace')
    steps=[int(x) for x in re.findall(r'Checking cover reachability in step (\d+)',text)]
    depth=max(steps)-1 if steps else None
    if 'DONE (FAIL' in text or 'DONE (PASS' in text:
        depth=max(steps) if steps else None
    found={}; pending=[]; trace=None
    for line in text.splitlines():
        m=re.search(r'Reached cover statement in step (\d+) at .*?u_unr\.(U\d+_\w+)',line)
        if m: pending.append((m[2],int(m[1])))
        v=re.search(r'Writing trace to VCD file: (engine_0/trace\d+\.vcd)',line)
        if v: trace=BASE/job/v[1]
        if 'Writing trace to Verilog testbench:' in line:
            if pending and trace and trace.exists():
                for label,step in pending: found[label]={'status':'REACHABLE','step':step,'evidence_path':str(trace.relative_to(ROOT))}
            pending=[]
            trace=None
    if config in runs:
        old_depth,old_found,old_log=runs[config]
        old_found.update(found)
        if depth is None or (old_depth is not None and old_depth>=depth): depth,log_path=old_depth,old_log
        else: log_path=str(log.relative_to(ROOT))
        runs[config]=(depth,old_found,log_path)
    else: runs[config]=(depth,found,str(log.relative_to(ROOT)))
results=[]
for h in holes:
    r={k:h[k] for k in ('idx','label','module','version','line','expression','row')}
    if not h['sv_expr']:
        r.update(status='UNMAPPED',reason=h['reason'],config=None,depth=None,engine=None,evidence_path='dv/formal/fpv/unr/holes.json')
    else:
        checks={}
        for cfg,(depth,found,log) in runs.items():
            if h['label'] in found: checks[cfg]=found[h['label']]
            elif depth is not None and depth>=0: checks[cfg]={'status':'BOUNDED','depth':depth,'evidence_path':log}
        reached=next(((cfg,x) for cfg,x in checks.items() if x['status']=='REACHABLE'),None)
        if reached:
            cfg,x=reached; r.update(x,config=cfg,engine='smtbmc bitwuzla')
        elif checks:
            cfg=next(iter(checks)); r.update(checks[cfg],config=cfg,engine='smtbmc bitwuzla')
        else:
            r.update(status='PENDING',config=None,depth=None,engine=None,evidence_path=None)
        proof_name=({23:'unr_U23_U24_U25_isolated.log',24:'unr_U23_U24_U25_isolated.log',25:'unr_U23_U24_U25_isolated.log',10:'unr_U10_U11_U20_isolated.log',11:'unr_U10_U11_U20_isolated.log',20:'unr_U10_U11_U20_isolated.log',110:'unr_U110_U112_isolated.log',112:'unr_U110_U112_isolated.log',66:'unr_U66_U100_isolated.log',100:'unr_U66_U100_isolated.log',26:'unr_U26_U27_U99_isolated.log',27:'unr_U26_U27_U99_isolated.log',99:'unr_U26_U27_U99_isolated.log',0:'unr_U0_U2_U28_isolated.log',2:'unr_U0_U2_U28_isolated.log',28:'unr_U0_U2_U28_isolated.log',5:'unr_U5_isolated.log',36:'unr_U36_U39_isolated.log',37:'unr_U36_U39_isolated.log',38:'unr_U36_U39_isolated.log',39:'unr_U36_U39_isolated.log',62:'unr_U62_U65_isolated.log',63:'unr_U62_U65_isolated.log',64:'unr_U62_U65_isolated.log',65:'unr_U62_U65_isolated.log'}).get(h['idx'])
        proof=BASE/proof_name if proof_name else None
        if proof and proof.exists() and 'DONE (PASS' in proof.read_text(errors='replace'):
            checks['unr_a0p0']={'status':'UNREACHABLE','engine':'abc pdr','evidence_path':str(proof.relative_to(ROOT))}
            if not reached: r.update(checks['unr_a0p0'],config='unr_a0p0')
        r['config_results']=checks
    results.append(r)
(P/'results.json').write_text(json.dumps(results,indent=2)+'\n')
waivers=[]
for r in results:
    if r['status']=='UNREACHABLE':
        reason = ('warmup, redirect warmup, and debug mode flush IF/EX, preventing the requested valid divide-start row (core.v:365, 693-696).' if r['idx'] in (23,24,25) else 'reset PC is aligned while reset warmup is active (core.v:70-71, 180-183; ifu.v:59).' if r['idx']==10 else 'debug halt entry implies a redirect, which drives flush_if_next (core.v:398, 1635-1638).' if r['idx']==11 else 'debug mode flushes IF/EX, preventing a committing RAS push (core.v:365, 667-669).' if r['idx']==20 else 'load/store trigger hits are included in the combined memory trigger hit (trigger.v:171-175).' if r['idx'] in (110,112) else 'writeback trigger-taking enables debug entry (core.v:1305-1312, 1674-1677).' if r['idx']==66 else 'writeback trap entry requires a PC redirect under the row guards (core.v:1623-1628, 1326).' if r['idx']==100 else 'debug halt entry drives pc_redirect (core.v:1635-1638).' if r['idx'] in (26,27,99) else 'under these row guards the cross-boundary assembly state and fetch PC cannot take the requested values (core.v:183-197, 317-335).' if r['idx'] in (0,2) else 'md_start includes id_md_is_div as a conjunct (core.v:693).' if r['idx']==28 else 'cdec defaults expanded to zero and illegal paths leave it zero (cdec.v:92, core.v:222-226).' if r['idx']==5 else f"both terms are the same comparison, so opposite values are impossible (core.v:{r['line']}).")
        waivers.append({'waiver_id':f"CW-UNR-{r['idx']:03d}",'metric':'cond','module':r['module']+'.v','dut_scope':'core','line':r['line'],'expression':r['expression'],'combination':r['row'],'config':r['config'],'evidence_path':r['evidence_path'],'structural_basis':'formal UNR proof (SBY abc pdr, fv_core all-inputs-free env, RTL v1.2) + '+reason,'stimulus_considered':'all input sequences from reset (formal)','spike_impact':'none','approved':False,'approver':None})
(P/'cond_unr_waivers.json').write_text(json.dumps({'stage':'formal_unr','waivers':waivers},indent=2)+'\n')
from collections import Counter
print(Counter(r['status'] for r in results))
