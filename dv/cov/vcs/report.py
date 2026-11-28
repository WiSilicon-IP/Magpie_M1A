#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import re,json,html,pathlib,collections
R=pathlib.Path(__file__).resolve().parents[3]; W=R/'flow/sim/work/m1-coverage-03'; J=R/'flow/jobs/m1-coverage-03'; mods='rfu alu bmu idu ifu lsu csr trigger pmp mul div forward hazard bp ras cdec core'.split(); metrics=['line','cond','toggle','fsm','branch']
pat=re.compile(r'(?:\d+\.\d+\s+\d+/\d+|--\s+--)')
def cells(line):
 vals=pat.findall(line)
 if len(vals)!=5: return None
 out={}
 for k,v in zip(metrics,vals):
  m=re.search(r'(\d+\.\d+)\s+(\d+)/(\d+)',v); out[k]={'percent':float(m[1]),'covered':int(m[2]),'total':int(m[3])} if m else None
 return out
def read_report(which):
 s=(W/which/'modlist.txt').read_text().splitlines(); total=None; out={}
 for line in s:
  match=re.match(r'^\s*(?:\d+\.\d+|--)\s+.*?\s+(\w+)\s*$',line)
  if not total and cells(line): total=cells(line)
  if match and match[1] in mods and match[1] not in out and cells(line): out[match[1]]=cells(line)
 return {'total':total,'modules':out}
raw=read_report('raw'); adj=read_report('adjusted')
assert len(raw['modules'])==17 and raw['total'] and len(adj['modules'])==17
s=(W/'raw/modinfo.txt').read_text(errors='replace'); grouped=collections.defaultdict(list)
for m in re.finditer(r'Line Coverage for Module : (\w+)\n(.*?)(?=\n(?:Line|Condition|Toggle|FSM|Branch) Coverage for |\Z)',s,re.S):
 name=m[1]
 if name not in mods: continue
 for no,code in re.findall(r'^\s*(\d+)\s+0/\d+\s+==>\s+(.+)$',m[2],re.M):
  cause={'pmp':'PMP disabled in default configuration; verify optional configuration separately','bmu':'No dedicated bit-manipulation stimulus in this test set','trigger':'Debug trigger stimulus absent from this regression','core':'Control path not reached by selected test programs','csr':'CSR, trap, interrupt or debug stimulus not exercised','idu':'Decode arm not selected by the selected instruction mix','cdec':'Compressed decode corner or reserved encoding not exercised','div':'Defensive or arithmetic corner not reached'}.get(name,'Selected tests did not exercise this source block')
  grouped[name].append({'module':name,'line':int(no),'source':code.strip(),'likely_cause':cause})
holes=[]
# Select across modules first; these are examples, not a severity ranking.
for idx in range(max(map(len,grouped.values()),default=0)):
 for module in sorted(grouped,key=lambda x: -len(grouped[x])):
  if idx<len(grouped[module]) and len(holes)<30: holes.append(grouped[module][idx])
legacy={'line':{'raw':'75.7% (318/420)','effective':'100.0% (318/318)'},'cond':{'raw':'61.0% (205/336)','effective':'95.3% (205/215)'},'branch':{'raw':'70.2% (309/440)','effective':'94.8% (309/326)'},'toggle':{'raw':'59.9% (12704/21218)','effective':'92.9% (12704/13672)'},'fsm':{'raw':None,'effective':None}}
reg=json.loads((W/'regression-report/summary.json').read_text()); units=json.loads((W/'unit-results.json').read_text()); trans=json.loads((R/'dv/cov/vcs/waiver_translation.json').read_text())
commands=['source tools/env/env.sh','python3 dv/cov/vcs/run.py','cd flow/sim/work/m1-coverage-03','urg -lca -dir vdb/*.vdb -flex_merge modules -dbname merged.vdb -noreport -log merge.log','urg -lca -dir vdb/*.vdb -flex_merge modules -hier ../../../../dv/cov/vcs/core.hier -dump full_exclusions -format text -report dump -log dump.log','cd ../../../..','python3 dv/cov/vcs/waivers.py','urg -lca -dir flow/sim/work/m1-coverage-03/vdb/*.vdb -flex_merge modules -hier dv/cov/vcs/core.hier -format both -show ratios -report flow/sim/work/m1-coverage-03/raw -log flow/sim/work/m1-coverage-03/urg-raw.log','urg -lca -dir flow/sim/work/m1-coverage-03/vdb/*.vdb -flex_merge modules -hier dv/cov/vcs/core.hier -elfile dv/cov/vcs/approved_toggle.el -format both -show ratios -report flow/sim/work/m1-coverage-03/adjusted -log flow/sim/work/m1-coverage-03/urg-adjusted.log','python3 dv/cov/vcs/report.py']
summary={'status':'partial','limitation':'Instance-level toggle exclusions are applied, but URG module-definition aggregates do not reflect them; line/branch waivers require reconciliation and are not applied. No adjusted in-SKU module or total is claimed.','raw':raw,'after_instance_toggle_exclusions':adj,'legacy_verilator':legacy,'uncovered_examples':holes,'tests':{'unit':{'passed':sum(x['pass'] for x in units),'total':len(units)},'random':reg['random'],'directed':reg['directed'],'arch':reg['arch']},'waiver_translation':trans,'commands':commands,'artifacts':{'raw_urg':'flow/sim/work/m1-coverage-03/raw/modlist.txt','adjusted_urg':'flow/sim/work/m1-coverage-03/adjusted/hierarchy.txt','merged_vdb':'flow/sim/work/m1-coverage-03/merged.vdb'}}
(J/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
e=html.escape
def fmt(x): return '—' if x is None else f"{x['percent']:.2f}% ({x['covered']}/{x['total']})"
def table(headers,rows):return '<table><tr>'+''.join('<th>'+e(str(x))+'</th>' for x in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+e(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
rows=[]
for n in ['total']+sorted(mods):
 a=raw['total'] if n=='total' else raw['modules'][n]; b=adj['total'] if n=='total' else adj['modules'][n]
 rows.append([n]+[fmt(a[k]) for k in metrics]+[fmt(b[k]) for k in metrics])
comp=[[k,legacy[k]['raw'] or 'not reported',legacy[k]['effective'] or 'not reported',fmt(raw['total'][k]),'unavailable'] for k in metrics]
text='''<!doctype html><html><head><meta charset="utf-8"><title>M1A VCS code coverage</title><style>body{font:14px sans-serif;line-height:1.45;margin:2em}table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:.3em;vertical-align:top}th{background:#eee}pre{white-space:pre-wrap;overflow-wrap:anywhere}code{overflow-wrap:anywhere}</style></head><body><h1>M1A VCS code coverage baseline — partial</h1><p>URG module-definition coverage across 13 unit benches and the coverage-instrumented regression: 20/20 random lockstep, 2/2 directed lockstep, 74/74 architecture tests pass. URG reports 109 tests. Core RTL modules only; no testbench coverage in module totals.</p><p><strong>Limitation:</strong> approved bit-bounded toggle exclusions were translated into instance-level URG exclusions in core instances. They are visible in the adjusted hierarchy and detail reports, but URG module-definition aggregates do not incorporate these instance exclusions. Therefore the unchanged right-hand columns are URG module-definition aggregates under exclusions, not a valid in-SKU adjusted total. The three approved line/branch waivers have not been converted: source coordinates changed in div and idu, and the cdec scope needs careful review. Four structural entries have pending DV-lead approval and are not applied. The requested fully adjusted baseline remains incomplete.</p><p>Module definitions union hits across instances, including standalone unit tests and differing parameterizations. URG reports multiple condition-shape versions for some modules; its condition denominator counts those versions. The standalone IDU bench enables RV32A. This broader union is not equivalent to a default-SKU core-instance result. Modules with no recognized FSM points show —. VCS and legacy Verilator count different objects and use different tests; percentages are not directly comparable.</p><h2>URG module-definition results, before and with instance exclusions</h2>'''
text+=table(['Module']+[x.upper()+' raw' for x in metrics]+[x.upper()+' with exclusions*' for x in metrics],rows)+'<p>* Instance exclusions do not propagate into these module-definition totals; see adjusted URG hierarchy and detail reports for their effect.</p><h2>Legacy comparison</h2>'+table(['Metric','Legacy raw','Legacy effective','VCS raw','VCS effective'],comp)
text+='<p>Legacy values are transcribed from docs/coverage.md; the earlier legacy toggle exclusion list presents a different intermediate 92.4% result. Its DV-lead sign-off is pending. The legacy 100% effective line claim is not established by this VCS run.</p><h2>Uncovered examples</h2><p>First 30 uncovered module-level line points sampled across modules with the largest numbers of uncovered lines; ordering is not a severity ranking. Causes are hypotheses, not proofs.</p>'
text+=table(['Module','Line','Source','Likely cause'],[[x['module'],x['line'],x['source'],x['likely_cause']] for x in holes])
text+='<h2>Commands</h2><pre>'+e('\n'.join(commands))+'</pre><p>The Python wrapper builds the original benches with <code>-cm line+cond+branch+tgl+fsm</code>, runs isolated copies of the existing regression scripts, and stores all simulator artifacts under flow/sim/work/m1-coverage-03. Full raw and adjusted URG reports, the merged VDB, test logs, exclusion dump, and regression summaries are there. Exact translated candidates and omissions are in dv/cov/vcs/waiver_translation.json. URG emits missing FSM-shape warnings for benches without inferred FSMs.</p></body></html>'
(J/'report.html').write_text(text)
