#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import argparse, concurrent.futures, hashlib, html, json, os, shutil, subprocess, sys
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'flow' / 'lib'))
from throttle import wait_for_load, DEFAULT_JOBS  # shared CPU-load throttle
ROOT = Path(__file__).resolve().parents[4]
WORK = Path(os.environ.get('RISCVDV_WORK', str(ROOT / 'build/jobs/m1-riscvdv-07/work')))
REPORT = Path(os.environ.get('RISCVDV_REPORT', str(ROOT / 'build/jobs/m1-riscvdv-07')))
p = argparse.ArgumentParser()
p.add_argument('--seeds', type=int, default=160)
p.add_argument('--jobs', type=int, default=DEFAULT_JOBS)
p.add_argument('--start-seed', type=int, default=2026090001)
p.add_argument('--all-seeds', action='store_true', help='do not stop at 100k matched (stop only on failure)')
a = p.parse_args()
if not 1 <= a.jobs <= 4: p.error('--jobs must be between 1 and 4')
REPORT.mkdir(parents=True, exist_ok=True)
def cmd(*args):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr).strip() else f'exit {r.returncode}'
versions = {'repo': cmd('git','rev-parse','HEAD'), 'riscv_dv': cmd('git','-C',os.environ.get('RISCVDV_SOURCE', str(Path.home() / 'tools/src/riscv-dv')),'rev-parse','HEAD'), 'python': cmd(sys.executable,'--version'), 'gcc': cmd('riscv64-unknown-elf-gcc','--version'), 'spike': cmd('spike','--help'), 'spike_binary_sha256': hashlib.sha256(Path(shutil.which(os.environ.get('SPIKE', 'spike')) or os.environ.get('SPIKE', 'spike')).read_bytes()).hexdigest(), 'spike_source_checkout': (cmd('git','-C',os.environ['SPIKE_SOURCE'],'rev-parse','HEAD') + ' (binary provenance not established)' if os.environ.get('SPIKE_SOURCE') else 'not supplied'), 'vcs': cmd('vcs','-ID')}
rows=[]
def write():
    rows.sort(key=lambda x:x['seed'])
    total=sum(x['matched'] for x in rows)
    div=sum(x['divergences'] or 0 for x in rows)
    errors=sum(x['status']=='ERROR' for x in rows)
    status='DIVERGENCE' if div else ('PASS' if total>=100000 and not errors else 'INCOMPLETE')
    data={'status':status,'target_retired':100000,'total_retired':sum(x['retired'] for x in rows),'total_matched_retired':total,'divergences':div,'rule_applications':sum(x.get('rule_applications',0) for x in rows),'errors':errors,'versions':versions,'commands':['source flow/lib/env.sh', f'make -C dv/cpu/regress/riscvdv campaign SEEDS={a.seeds} JOBS={a.jobs} START_SEED={a.start_seed}'], 'text_store_check':'Spike executed stores are checked for overlap with ELF .text; only observed execution is checked.', 'scope':'Legacy synchronous full mix with fence, CSR, trap and Zb/Zicond injection; async interrupts excluded. Timing CSR writeback values are not compared by the shared comparator.', 'seeds':rows, 'limitations':['Upstream generator revision selected by date; legacy generator revision not recorded.','Legacy testbench aligns at first write_tohost; writeback values of timing CSRs are ignored by shared comparator.']}
    (REPORT/'summary.json').write_text(json.dumps(data,indent=2)+'\n')
    esc=lambda s:html.escape(str(s))
    table=''.join('<tr>'+''.join('<td>'+esc(row.get(k,''))+'</td>' for k in ('test','seed','dlat','retired','matched','rule_applications','divergences','status','message'))+'</tr>' for row in rows)
    (REPORT/'report.html').write_text('<!doctype html><html><head><meta charset="utf-8"><title>riscv-dv VCS lockstep</title></head><body><h1>riscv-dv VCS lockstep</h1><p>'+esc(status)+': '+str(total)+' matched retired instructions; '+str(div)+' divergences; '+str(errors)+' errors.</p><p>'+esc(data['scope'])+'</p><h2>Commands and versions</h2><pre>'+esc('\n'.join(data['commands'])+'\n'+json.dumps(versions,indent=2))+'</pre><h2>Per seed</h2><table border="1"><tr><th>Test</th><th>Seed</th><th>DLAT</th><th>Retired</th><th>Matched</th><th>Rule applications</th><th>Divergences</th><th>Status</th><th>Details</th></tr>'+table+'</table><h2>Limitations</h2><pre>'+esc('\n'.join(data['limitations']))+'</pre></body></html>')
def run(seed):
    result = subprocess.run([sys.executable, str(ROOT/'dv/cpu/regress/riscvdv/runner.py'), '--seed', str(seed)], cwd=ROOT, text=True, capture_output=True)
    path=WORK/'runs'/f'seed_{seed}'/'result.json'
    if path.exists(): return json.loads(path.read_text())
    return {'test':'m1_rv32imc_arith','seed':seed,'retired':0,'matched':0,'rule_applications':0,'divergences':None,'status':'ERROR','message':result.stderr[-1000:]}
write()
# Batches stop after any failure; every started seed is recorded.
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
    for start in range(a.start_seed, a.start_seed+a.seeds,a.jobs):
        seeds=range(start,min(start+a.jobs,a.start_seed+a.seeds))
        for row in ex.map(run,seeds):
            rows.append(row); print(json.dumps(row),flush=True); write()
        if any(r['status']!='PASS' for r in rows) or (not a.all_seeds and sum(r['matched'] for r in rows)>=100000): break
write()
sys.exit(0 if json.loads((REPORT/'summary.json').read_text())['status']=='PASS' else 1)
