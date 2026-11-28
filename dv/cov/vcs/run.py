#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import concurrent.futures, os, pathlib, subprocess, sys, json, re, shutil
R=pathlib.Path(__file__).resolve().parents[3]; W=R/'flow/sim/work/m1-coverage-03'; J=R/'flow/jobs/m1-coverage-03'
RTL=[R/'rtl'/x for x in 'rfu.v alu.v bmu.v idu.v ifu.v lsu.v csr.v trigger.v pmp.v mul.v div.v forward.v hazard.v bp.v ras.v cdec.v core.v'.split()]
CM='line+cond+branch+tgl+fsm'
sys.path.insert(0,str(R/'tools/env'))
from throttle import wait_for_load, DEFAULT_JOBS   # shared CPU-load throttle
_sp_run=subprocess.run
def _throttled_run(*a,**k):
 wait_for_load(); return _sp_run(*a,**k)
subprocess.run=_throttled_run   # every build/sim launch in this script waits for load < 70 %
tops={p.stem:p for p in (R/'dv/tb').glob('tb_*_unit.v')}
tops.update({'tb_random_lockstep':R/'dv/regress/random/tb_random_lockstep.v','tb_spike_lockstep':R/'dv/tb/tb_spike_lockstep.v','tb_archtest':R/'dv/regress/arch/tb_archtest.v'})
def build(item):
 name,tb=item; d=W/'build'/name; d.mkdir(parents=True,exist_ok=True); exe=W/'bin'/name; exe.parent.mkdir(parents=True,exist_ok=True)
 cmd=['vcs','-full64','-sverilog','-timescale=1ns/1ns','+incdir+'+str(R/'rtl'),'-cm',CM,'-cm_dir',str(W/'vdb'/name)+'.vdb','-top',name,*map(str,RTL),str(tb),'-o',str(exe)]
 with (d/'build.log').open('w') as f: p=subprocess.run(cmd,cwd=d,stdout=f,stderr=subprocess.STDOUT)
 return name,p.returncode

def unit(name):
 d=W/'unit'/name; d.mkdir(parents=True,exist_ok=True)
 with (d/'sim.log').open('w') as f: p=subprocess.run([str(W/'bin'/name),'-cm',CM,'-cm_name',name],cwd=d,stdout=f,stderr=subprocess.STDOUT,timeout=300)
 s=(d/'sim.log').read_text(errors='replace'); return {'name':name,'exit':p.returncode,'pass':bool(re.search(r'\bPASS\b',s,re.I)) and p.returncode==0,'log':str(d/'sim.log')}

def main():
 W.mkdir(parents=True,exist_ok=True); (W/'vdb').mkdir(exist_ok=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=DEFAULT_JOBS) as ex: builds=dict(ex.map(build,tops.items()))
 print('Build results',builds,flush=True); (W/'build-results.json').write_text(json.dumps(builds,indent=2))
 units=[n for n in tops if n.endswith('_unit') and builds[n]==0]
 with concurrent.futures.ThreadPoolExecutor(max_workers=DEFAULT_JOBS) as ex: results=list(ex.map(unit,units))
 (W/'unit-results.json').write_text(json.dumps(results,indent=2)); print('Unit results',results,flush=True)
 if any(builds[n] for n in ('tb_random_lockstep','tb_spike_lockstep','tb_archtest')): return 1
 for kind,top in [('random','tb_random_lockstep'),('directed','tb_spike_lockstep'),('arch','tb_archtest')]:
  p=W/('simv_'+kind); p.write_text('#!/bin/bash\nname=$(printf "%s" "$PWD" | sha256sum | cut -c1-20)\nexec '+str(W/'bin'/top)+' -cm '+CM+' -cm_name "test_$name" "$@"\n'); p.chmod(0o755)
 # The regression scripts take their work/report dirs from REGRESS_WORK / REGRESS_REPORT; the coverage
 # wrappers simv_random/simv_directed/simv_arch above live in W, so point REGRESS_WORK there.
 env=os.environ.copy(); env['PYTHONPATH']=str(R/'dv/regress'); env['REGRESS_WORK']=str(W); env['REGRESS_REPORT']=str(W/'regression-report')
 with (W/'regression.log').open('w') as f: p=subprocess.run(['python3.12',str(R/'dv/regress/run_regression.py')],cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT)
 print('Regression exit',p.returncode,flush=True); return p.returncode or int(any(x['exit'] or not x['pass'] for x in results) or any(builds.values()))
if __name__=='__main__': sys.exit(main())
