#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Inventory version-union condition holes and conservatively translate URG terms."""
import collections, json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
REPORT = ROOT.parent / 'cpuvc/flow/sim/work/cpuv-cov-merged/raw/modinfo.txt'
OUT = Path(__file__).resolve().parent
MODS = {'core': 'fv_core.u_core', 'csr': 'fv_core.u_core.u_csr', 'trigger': 'fv_core.u_core.u_trigger', 'idu': 'fv_core.u_core.u_idu'}
HEADER = '// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary\n// Copyright (c) 2026 WiSilicon. All rights reserved.\n// Magpie_M1A — see LICENSE for terms.\n'

def terms_from_block(blk, expr, count):
    lines = blk.splitlines()
    for i, line in enumerate(lines):
        if re.match(r'\s*Number\s+Term\s*$', line):
            terms=[]
            for s in lines[i+1:]:
                m=re.match(r'\s*\d+\s+(.*)',s)
                if not m: break
                t=re.sub(r'\s*(?:&&|\|\|)\s*$', '', m[1].strip())
                # URG prints outer closing parentheses on the last term.
                while t.count(')') > t.count('('): t=t[:-1].rstrip()
                terms.append(t)
            return terms if len(terms)==count else []
    for i,line in enumerate(lines[:-1]):
        m=re.match(r'\s*(?:SUB-)?EXPRESSION\s+(.+)',line)
        if not m: continue
        marks=list(re.finditer(r'-*\d+-*',lines[i+1]))
        if len(marks)!=count: return []
        return [line[x.start():x.end()].strip() for x in marks]
    return []

def translate(t, mod):
    # Function locals and procedural locals are not hierarchical module signals.
    local={'addr','wdata','idx','exec_slot','data_slot','cur_hit0','old_val','rs2_val_f','new_val'}
    def replace(m):
        token=m.group(0)
        if token in local: raise ValueError('function or procedural local: '+token)
        return MODS[mod]+'.'+token
    # Do not prefix numeric literals; expression syntax is otherwise preserved.
    return re.sub(r"(?<![\w'])\b[A-Za-z_]\w*\b",replace,t)

def main():
    s=REPORT.read_text(errors='replace'); data={}
    pat=r'^Cond Coverage for Module : (\w+)(?: \(version = (\d+)\))?\n(.*?)(?=^(?:Line|Cond|Toggle|FSM|Branch) Coverage for (?:Module|Instance) : |\Z)'
    for m in re.finditer(pat,s,re.M|re.S):
        mod,ver,body=m.groups()
        if mod not in MODS: continue
        for blk in re.split(r'\n\s*\n(?=\s*LINE\s+\d+)',body):
            lm=re.search(r'LINE\s+(\d+)\s*\n\s*(?:SUB-)?EXPRESSION\s+(.+)',blk)
            hdr=re.search(r'^(-\d+-(?:\s+-\d+-)*)\s+Status\s*$',blk,re.M)
            if not lm or not hdr: continue
            expr=lm[2].strip(); count=len(re.findall(r'-\d+-',hdr[1])); terms=terms_from_block(blk,expr,count)
            for combo,status in re.findall(r'^\s*([01x\-](?:\s+[01x\-])*)\s+(Covered|Not Covered|Excluded)\b',blk[hdr.end():],re.M):
                if status=='Excluded': continue
                row=' '.join(combo.split()); key=(mod,int(lm[1]),expr,row)
                rec=data.setdefault(key,{'covered':False,'versions':[], 'terms':terms})
                rec['covered'] |= status=='Covered'; rec['versions'].append(ver)
    holes=[]
    for (mod,line,expr,row),v in sorted(data.items()):
        if v['covered']: continue
        h=dict(idx=len(holes),module=mod,version=sorted(set(v['versions']),key=lambda x: x or ''),line=line,expression=expr,terms=v['terms'],row=row,sv_expr=None)
        try:
            if len(v['terms']) != len(row.split()): raise ValueError('URG term annotations unavailable or ambiguous')
            checks=[f'(({translate(t,mod)}) == 1\'b{b})' for t,b in zip(v['terms'],row.split()) if b in '01']
            h['sv_expr']=' && '.join(checks) or "1'b1"
        except ValueError as e: h['reason']=str(e)
        h['label']=f"U{h['idx']}_{mod}_L{line}_{row.replace(' ','').replace('-','d').replace('x','x')}"
        holes.append(h)
    (OUT/'holes.json').write_text(json.dumps(holes,indent=2)+'\n')
    with (OUT/'unr_props.sv').open('w') as f:
        f.write(HEADER+'module unr_props(input wire clk, input wire resetn);\n')
        for h in holes:
            if h['sv_expr']: f.write(f"  {h['label']}: cover property (@(posedge clk) resetn && ({h['sv_expr']}));\n")
        f.write('endmodule\n')
    print(f"{len(holes)} holes; {sum(bool(h['sv_expr']) for h in holes)} candidate translations")
if __name__=='__main__': main()
